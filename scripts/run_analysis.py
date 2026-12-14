"""批量执行 sql/analysis/*.sql，把结果打印成表格。

用法：
    python scripts/run_analysis.py          # 跑全部
    python scripts/run_analysis.py 01       # 只跑 01_customer_structure.sql
    python scripts/run_analysis.py --csv    # 结果同时导出 data/processed/result_*.csv
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from common import PROC_DIR, SQL_DIR, connect, print_table  # noqa: E402


def split_statements(path: Path) -> list[tuple[str, str]]:
    """按分号切分语句，并把紧邻的 '-- Q1 xxx' 注释当作标题。"""
    out: list[tuple[str, str]] = []
    buf: list[str] = []
    label = ""
    for line in path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if stripped.startswith("--"):
            m = re.match(r"--\s*(Q\d+[^\n]*)", stripped)
            if m and not buf:
                label = m.group(1).strip()
            continue
        if not stripped:
            continue
        buf.append(line)
        if stripped.endswith(";"):
            sql = "\n".join(buf).strip().rstrip(";")
            if sql:
                out.append((label, sql))
            buf, label = [], ""
    if buf and "\n".join(buf).strip():
        out.append((label, "\n".join(buf).strip().rstrip(";")))
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("prefix", nargs="?", default="", help="只跑文件名以该前缀开头的 SQL")
    ap.add_argument("--csv", action="store_true", help="导出结果为 CSV")
    ap.add_argument("--limit", type=int, default=20)
    args = ap.parse_args()

    files = sorted((SQL_DIR / "analysis").glob("*.sql"))
    files = [f for f in files if f.name.startswith(args.prefix)]
    if not files:
        sys.exit("没有匹配的 SQL 文件")

    conn, dialect = connect()
    total = 0
    for f in files:
        print("\n" + "=" * 78)
        print(f"  {f.name}")
        print("=" * 78)
        for idx, (label, sql) in enumerate(split_statements(f), 1):
            print(f"\n▸ {label}" if label else f"\n▸ Q{idx}")
            try:
                if dialect == "sqlite":
                    cur = conn.execute(sql)
                    rows = cur.fetchall()
                    headers = [d[0] for d in cur.description] if cur.description else None
                else:
                    from sqlalchemy import text

                    with conn.connect() as c:
                        res = c.execute(text(sql))
                        rows = res.fetchall()
                        headers = list(res.keys())
                print_table(rows, headers, max_rows=args.limit)
                if args.csv:
                    import pandas as pd

                    df = pd.DataFrame([list(r) for r in rows], columns=headers)
                    PROC_DIR.mkdir(parents=True, exist_ok=True)
                    out = PROC_DIR / f"result_{f.stem}_q{idx}.csv"
                    df.to_csv(out, index=False, encoding="utf-8-sig")
                total += 1
            except Exception as e:  # noqa: BLE001
                print(f"  ✗ 执行失败：{type(e).__name__}: {e}")
    print(f"\n共执行 {total} 条查询。")


if __name__ == "__main__":
    main()
