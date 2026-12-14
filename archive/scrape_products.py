"""抓取南京证券官网「资产管理 - 集合资产管理计划」—— 真实产品 + 真实净值。

数据源：
    栏目页  http://njzq.cn/njzq/zg/
    产品页  http://njzq.cn/njzq/zg/jhlc_*.jsp（每只产品一个页面）

输出：
    data/raw/products.csv   产品清单（product_code/product_name/product_type/risk_level/is_real=1）
    data/raw/nav.csv        净值序列（trade_date/product_code/nav）

注意：页面结构可能调整。脚本会保存原始 HTML 到 data/raw/html/，
      解析失败时先看原始页面，再改 parse_detail() 里的选择器。

用法：
    python scripts/scrape_products.py
    python scripts/scrape_products.py --limit 10   # 先小样本试跑
"""
from __future__ import annotations

import argparse
import re
import sys
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin
from urllib.request import Request, urlopen

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))

from common import RAW_DIR  # noqa: E402

BASE = "http://njzq.cn"
INDEX = BASE + "/njzq/zg/"
UA = "Mozilla/5.0 (compatible; njzq-analytics-demo/1.0)"
HTML_DIR = RAW_DIR / "html"


def get(url: str) -> str | None:
    req = Request(url, headers={"User-Agent": UA})
    try:
        with urlopen(req, timeout=20) as r:
            raw = r.read()
        for enc in ("utf-8", "gbk", "gb18030"):
            try:
                return raw.decode(enc)
            except UnicodeDecodeError:
                continue
        return raw.decode("utf-8", "ignore")
    except (HTTPError, URLError, TimeoutError) as e:
        print(f"  抓取失败 {url}：{e}")
        return None


def list_products(index_html: str) -> list[dict]:
    """从栏目页解析出所有产品页链接。"""
    from lxml import html as LH

    doc = LH.fromstring(index_html)
    out = []
    for a in doc.xpath("//a[@href]"):
        href = a.get("href") or ""
        if "jhlc_" not in href:
            continue
        name = " ".join(a.xpath(".//text()")).strip()
        if not name:
            continue
        out.append({"url": urljoin(INDEX, href), "product_name": name})
    # 去重
    seen, uniq = set(), []
    for p in out:
        if p["url"] in seen:
            continue
        seen.add(p["url"])
        uniq.append(p)
    return uniq


def parse_detail(html: str) -> tuple[dict | None, list[tuple[str, float]]]:
    """解析单只产品页：返回 (产品信息, [(日期, 净值), ...])。"""
    from lxml import html as LH

    doc = LH.fromstring(html)
    text = re.sub(r"[ \t\u3000]+", " ", " ".join(doc.xpath("//body//text()")))

    nav_rows: list[tuple[str, float]] = []
    for table in doc.xpath("//table"):
        for tr in table.xpath(".//tr"):
            cells = [" ".join(td.xpath(".//text()")).strip() for td in tr.xpath("./td|./th")]
            if len(cells) < 2:
                continue
            m_date = re.search(r"(20\d{2})[-/年.]?(\d{1,2})[-/月.]?(\d{1,2})", cells[0])
            if not m_date:
                continue
            nums = [c for c in cells[1:] if re.fullmatch(r"\d+(\.\d+)?", c.replace(",", ""))]
            if not nums:
                continue
            y, mo, d = m_date.groups()
            nav_rows.append((f"{int(y):04d}-{int(mo):02d}-{int(d):02d}", float(nums[0])))

    risk = "R3"
    m_risk = re.search(r"风险等级[:：]?\s*(R[1-5])", text)
    if m_risk:
        risk = m_risk.group(1)

    return {"risk_level": risk, "manager": "南京证券"}, nav_rows


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0, help="只抓前 N 只，0 表示全部")
    ap.add_argument("--sleep", type=float, default=1.2)
    args = ap.parse_args()

    HTML_DIR.mkdir(parents=True, exist_ok=True)
    print("[1/2] 读取资管栏目页")
    index_html = get(INDEX)
    if not index_html:
        print("栏目页抓取失败，检查网络或官网是否改版。")
        return
    (HTML_DIR / "zg_index.html").write_text(index_html, encoding="utf-8")
    products = list_products(index_html)
    if args.limit:
        products = products[: args.limit]
    print(f"  发现 {len(products)} 只产品")

    print("[2/2] 逐只抓取产品页")
    prod_rows, nav_rows = [], []
    for i, p in enumerate(products, 1):
        code = "ZG" + re.sub(r"\D", "", p["url"].rsplit("/", 1)[-1]) or f"ZG{i:03d}"
        html = get(p["url"])
        if not html:
            continue
        (HTML_DIR / f"product_{code}.html").write_text(html, encoding="utf-8")
        info, navs = parse_detail(html)
        prod_rows.append(
            {
                "product_code": code,
                "product_name": p["product_name"][:96],
                "product_type": "资管计划",
                "risk_level": info["risk_level"],
                "manager": info["manager"],
                "fee_rate": 0.008,
                "is_real": 1,
            }
        )
        for d, v in navs:
            nav_rows.append({"trade_date": d, "product_code": code, "nav": v})
        print(f"  ✓ {i:>2}/{len(products)}  {p['product_name'][:20]}  净值 {len(navs)} 条")
        time.sleep(args.sleep)

    if not prod_rows:
        print("\n未解析到产品。请打开 data/raw/html 里的原始页，确认表格结构后调整 parse_detail()。")
        return

    pd.DataFrame(prod_rows).drop_duplicates("product_code").to_csv(RAW_DIR / "products.csv", index=False, encoding="utf-8-sig")
    if nav_rows:
        pd.DataFrame(nav_rows).drop_duplicates(["trade_date", "product_code"]).to_csv(RAW_DIR / "nav.csv", index=False, encoding="utf-8-sig")
    print(f"\n完成：{len(prod_rows)} 只产品 / {len(nav_rows)} 条净值 → {RAW_DIR}")


if __name__ == "__main__":
    main()
