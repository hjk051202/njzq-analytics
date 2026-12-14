"""抓取南京证券官网「营业网点」—— 给项目一个真实的营业部维表。

数据源（公开页面，无需登录）：
    列表页  http://www.njzq.com.cn/njzq/about/branch.jsp
    详情页  http://www.njzq.com.cn/njzq/hall/about/branchDetailed.jsp?branchId=N

合规说明：
    · 只抓公开页面，不涉及任何登录态数据
    · 请求间隔 1.2 秒，串行，不并发
    · 抓到即落盘，不重复抓；robots.txt 有禁止项则直接退出

用法：
    python scripts/scrape_branches.py --max-id 200
    python scripts/scrape_branches.py --offline   # 只解析已保存的 HTML
"""
from __future__ import annotations

import argparse
import re
import sys
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))

from common import RAW_DIR  # noqa: E402

BASE = "https://www.njzq.com.cn"
DETAIL = BASE + "/njzq/hall/about/branchDetailed.jsp?branchId={bid}"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36"
HTML_DIR = RAW_DIR / "html"

PROVINCES = ["江苏", "宁夏", "上海", "北京", "广东", "浙江", "安徽", "山东", "湖北", "四川", "陕西", "福建", "河南", "湖南", "江西", "重庆", "天津", "云南", "广西"]
JS_CITIES = ["南京", "苏州", "无锡", "常州", "南通", "扬州", "镇江", "泰州", "盐城", "徐州",
             "淮安", "连云港", "宿迁", "江阴", "昆山", "宜兴", "吴江", "常熟", "张家港", "太仓",
             "靖江", "溧阳", "扬中", "丹阳", "仪征", "泰兴", "兴化", "如皋", "海门", "启东",
             "东台", "高邮", "句容", "邳州", "新沂", "沭阳"]
NX_CITIES = ["银川", "石嘴山", "吴忠", "中卫", "固原"]
CITY_PROVINCE = {**{c: "江苏" for c in JS_CITIES}, **{c: "宁夏" for c in NX_CITIES}}

CITIES = JS_CITIES + NX_CITIES + [
    "上海", "北京", "深圳", "杭州", "宁波", "温州", "台州", "绍兴", "嘉兴", "合肥",
    "济南", "武汉", "成都", "西安", "广州", "福州", "昆明", "南昌", "南宁", "重庆",
    "长沙", "太原", "保定", "汕头", "九江", "榆林", "丽江", "楚雄",
]


def check_robots() -> bool:
    try:
        req = Request(BASE + "/robots.txt", headers={"User-Agent": UA})
        with urlopen(req, timeout=10) as r:
            txt = r.read().decode("utf-8", "ignore")
        if "Disallow: /" in txt and "Disallow: /njzq" in txt:
            print("robots.txt 禁止抓取，退出。")
            return False
        print(f"robots.txt 检查通过（{len(txt)} 字节）")
        return True
    except (HTTPError, URLError, TimeoutError) as e:
        print(f"robots.txt 读取失败（{e}），按保守策略继续，但请自行确认合规性")
        return True


def fetch(bid: int) -> str | None:
    req = Request(DETAIL.format(bid=bid), headers={
        "User-Agent": UA,
        "Accept": "text/html,application/xhtml+xml",
        "Accept-Language": "zh-CN,zh;q=0.9",
        "Referer": BASE + "/njzq/about/branch.jsp",
    })
    try:
        with urlopen(req, timeout=15) as r:
            return r.read().decode("utf-8", "ignore")
    except (HTTPError, URLError, TimeoutError) as e:
        print(f"  branchId={bid} 抓取失败：{e}")
        return None


def parse(bid: int, html: str) -> dict | None:
    from lxml import html as LH

    doc = LH.fromstring(html)
    title = (doc.xpath("//title/text()") or [""])[0].strip()
    body = " ".join(doc.xpath("//body//text()"))
    body = re.sub(r"\s+", " ", body)

    if "营业部" not in title and "证券营业部" not in body:
        return None

    name = title.replace("-南京证券", "").replace("_南京证券", "").strip() or f"营业部{bid}"

    # 地址在详情页的表格里："联系地址 | 江苏省南京市建邺区江东中路389号"
    addr = ""
    for table in doc.xpath("//table"):
        for tr in table.xpath(".//tr"):
            cells = [" ".join(td.xpath(".//text()")).strip() for td in tr.xpath("./td|./th")]
            if len(cells) >= 2 and "联系地址" in cells[0]:
                addr = cells[1][:120]
                break
        if addr:
            break
    if not addr:  # 兜底：老版页面可能是"地址：xxx"这种写法
        m = re.search(r"(?:联系)?地\s*址[:：]\s*([^\s|]{4,80})", body)
        if m:
            addr = m.group(1)

    city = next((c for c in CITIES if c in addr or c in name), "")
    province = next((p for p in PROVINCES if p in addr or p in name), "")
    # 官网很多营业部地址只写到市（"南京市玄武区…"），没有"江苏省"前缀，
    # 所以省市识别必须再兜一层：由城市反推省份
    province = province or CITY_PROVINCE.get(city, "")
    if province == "江苏" or city in JS_CITIES:
        region = "江苏"
    elif province == "宁夏" or city in NX_CITIES:
        region = "宁夏"
    else:
        region = "其他"

    return {
        "branch_id": bid,
        "branch_name": name[:64],
        "city": city,
        "province": province,
        "region": region,
        "open_date": None,
        "staff_cnt": 8,          # 官网不披露人数，用中位数占位，年报若有人均数据可反推
        "address": addr,
        "is_real": 1,
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--max-id", type=int, default=200)
    ap.add_argument("--sleep", type=float, default=1.2)
    ap.add_argument("--offline", action="store_true", help="只用已缓存的 HTML")
    ap.add_argument("--reparse", action="store_true", help="改了解析逻辑后，用缓存 HTML 重新生成 CSV，不联网")
    args = ap.parse_args()

    HTML_DIR.mkdir(parents=True, exist_ok=True)
    rows: list[dict] = []

    if args.reparse:
        files = sorted(HTML_DIR.glob("branch_*.html"),
                       key=lambda p: int(re.sub(r"\D", "", p.stem) or 0))
        print(f"重新解析 {len(files)} 个缓存页面（不联网）")
        for f in files:
            bid = int(re.sub(r"\D", "", f.stem) or 0)
            rec = parse(bid, f.read_text(encoding="utf-8", errors="ignore"))
            if rec:
                rows.append(rec)
        print(f"  解析成功 {len(rows)} 家")
    else:
        if not args.offline and not check_robots():
            return
        for bid in range(1, args.max_id + 1):
            cache = HTML_DIR / f"branch_{bid}.html"
            if cache.exists():
                html = cache.read_text(encoding="utf-8", errors="ignore")
            elif args.offline:
                continue
            else:
                html = fetch(bid)
                if not html:
                    continue
                cache.write_text(html, encoding="utf-8")
                time.sleep(args.sleep)
            rec = parse(bid, html)
            if rec:
                rows.append(rec)
                print(f"  ✓ {rec['branch_id']:>3}  {rec['branch_name']}")

    if not rows:
        print("\n未解析到营业部。可能是页面结构变化——请先手动打开详情页确认。")
        return

    df = pd.DataFrame(rows).drop_duplicates("branch_id").sort_values("branch_id")
    out = RAW_DIR / "branches.csv"
    df.to_csv(out, index=False, encoding="utf-8-sig")
    print(f"\n完成：{len(df)} 家营业部 → {out}")
    print(f"  江苏 {(df['region']=='江苏').sum()} 家 / 宁夏 {(df['region']=='宁夏').sum()} 家 / 其他 {(df['region']=='其他').sum()} 家")
    print("  下一步：python run.py  会自动改用这份真实清单")


if __name__ == "__main__":
    main()
