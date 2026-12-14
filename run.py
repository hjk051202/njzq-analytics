"""一键运行：自动找一个装了 pandas/numpy 的 Python，然后依次跑三步。

为什么需要它：
    你机器上的 python 3.13 没装 pandas，而 pip 又被网络（SSL）挡住了。
    但本机其实已经有一份带 pandas/numpy 的 Python（DeepSeek Harness 内置运行时），
    这个脚本会自动找到它，不需要联网安装任何东西。

用法：
    python run.py            # 建表 → 生成数据 → 跑分析
    python run.py --init     # 只建表
    python run.py --analyze  # 只跑分析
"""
from __future__ import annotations

import glob
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DEVNULL = subprocess.DEVNULL


def has_pandas(exe: str) -> bool:
    if not exe or not Path(exe).exists():
        return False
    try:
        r = subprocess.run([exe, "-c", "import pandas, numpy"], stdout=DEVNULL,
                           stderr=DEVNULL, timeout=90)
        return r.returncode == 0
    except Exception:
        return False


def candidates() -> list[str]:
    out: list[str] = []
    out.append(sys.executable)
    for name in ("python", "py", "python3"):
        p = shutil.which(name)
        if p:
            out.append(p)
    # DeepSeek Harness 内置运行时（本项目就是在它上面调通的）
    out += sorted(glob.glob(os.path.expanduser("~/.dsh/dsh-runtimes/*/dependencies/python/python.exe")))
    out += sorted(glob.glob(os.path.expandvars(r"%LOCALAPPDATA%\Programs\Python\Python3*\python.exe")))
    out += sorted(glob.glob(r"C:\Program Files\Python3*\python.exe"))
    return [c for c in dict.fromkeys(out) if c]


def pick() -> str:
    for c in candidates():
        if has_pandas(c):
            return c
    print("[失败] 找不到装了 pandas/numpy 的 Python。")
    print("       可以试试：pip install pandas numpy")
    sys.exit(1)


def run(exe: str, script: str, extra: list[str] | None = None) -> int:
    print(f"\n$ {Path(script).name}", flush=True)
    return subprocess.call([exe, str(ROOT / script)] + (extra or []), cwd=str(ROOT))


def main() -> None:
    args = set(sys.argv[1:])
    exe = pick()
    print(f"使用 Python: {exe}", flush=True)

    steps: list[tuple[str, list[str]]] = []
    if "--scrape" in args:
        # 支持 --max-id N 透传给爬虫，方便先用小样本试跑
        extra: list[str] = []
        if "--max-id" in sys.argv:
            i = sys.argv.index("--max-id")
            if i + 1 < len(sys.argv):
                extra = ["--max-id", sys.argv[i + 1]]
        steps.append(("scripts/scrape_branches.py", extra))
    if not args or "--init" in args:
        steps.append(("scripts/init_db.py", []))
    if not args or "--generate" in args:
        steps.append(("scripts/generate_data.py", []))
    if not args or "--analyze" in args:
        steps.append(("scripts/run_analysis.py", []))
    if not args or "--report" in args:
        steps.append(("scripts/build_report_html.py", []))

    if not steps:
        print("\n没有匹配到步骤。可用参数：")
        print("  python run.py --scrape    只抓官网营业部")
        print("  python run.py --report    只重生成 HTML 报告")
        print("  python run.py             全流程（建表→生成→分析→报告）")
        return

    for s, extra in steps:
        if run(exe, s, extra) != 0:
            print(f"\n[失败] {s} 执行失败", flush=True)
            sys.exit(1)

    if any(s.endswith("run_analysis.py") for s, _ in steps) or any(
        s.endswith("build_report_html.py") for s, _ in steps
    ):
        print("\n全部完成。启动交互式看板（可选）：", flush=True)
        print(f'  "{exe}" -m streamlit run dashboard/app.py   (需先 pip install streamlit plotly)')


if __name__ == "__main__":
    main()
