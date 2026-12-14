"""公共工具：配置加载 + 数据库连接 + 目录约定。

设计原则：默认 SQLite 零安装运行；设置环境变量 DATABASE_URL 后自动切 MySQL。
"""
from __future__ import annotations

import os
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
PROC_DIR = DATA_DIR / "processed"
SQL_DIR = ROOT / "sql"
CONFIG_PATH = ROOT / "config" / "benchmark.yaml"
DEFAULT_SQLITE = DATA_DIR / "njzq.db"


def load_config(path: Path | None = None) -> dict:
    """读取 benchmark.yaml。

    优先用 PyYAML；没装时退回到内置的极简解析器，
    保证"零安装也能跑通"（只支持本项目用到的 YAML 子集）。
    """
    p = Path(path) if path else CONFIG_PATH
    text = p.read_text(encoding="utf-8")
    try:
        import yaml
    except ModuleNotFoundError:
        return _mini_yaml(text)
    return yaml.safe_load(text)


# --------------------------------------------------------------------------
# 极简 YAML 解析（仅覆盖 benchmark.yaml 用到的语法：嵌套映射、流式列表、流式映射、块列表）
# --------------------------------------------------------------------------
def _strip_comment(line: str) -> str:
    out, quote = [], None
    for ch in line:
        if quote:
            out.append(ch)
            if ch == quote:
                quote = None
        elif ch in "\"'":
            quote = ch
            out.append(ch)
        elif ch == "#":
            break
        else:
            out.append(ch)
    return "".join(out).rstrip()


def _split_commas(s: str) -> list[str]:
    parts, depth, cur = [], 0, ""
    for ch in s:
        if ch in "[{":
            depth += 1
        elif ch in "]}":
            depth -= 1
        if ch == "," and depth == 0:
            parts.append(cur)
            cur = ""
        else:
            cur += ch
    if cur.strip():
        parts.append(cur)
    return parts


def _scalar(s: str):
    s = s.strip()
    if not s:
        return None
    if len(s) >= 2 and s[0] == s[-1] and s[0] in "\"'":
        return s[1:-1]
    low = s.lower()
    if low in ("null", "~", "none"):
        return None
    if low in ("true", "yes"):
        return True
    if low in ("false", "no"):
        return False
    if s.startswith("[") and s.endswith("]"):
        inner = s[1:-1].strip()
        return [_scalar(x) for x in _split_commas(inner)] if inner else []
    if s.startswith("{") and s.endswith("}"):
        d = {}
        for part in _split_commas(s[1:-1]):
            k, _, v = part.partition(":")
            d[_scalar(k)] = _scalar(v)
        return d
    try:
        return int(s)
    except ValueError:
        pass
    try:
        return float(s)
    except ValueError:
        return s


def _mini_yaml(text: str) -> dict:
    lines = []
    for raw in text.splitlines():
        content = _strip_comment(raw)
        if content.strip():
            lines.append((len(content) - len(content.lstrip(" ")), content.strip()))

    def parse(idx: int, indent: int):
        is_list = lines[idx][1].startswith("- ")
        node: list | dict = [] if is_list else {}
        while idx < len(lines) and lines[idx][0] >= indent:
            ind, content = lines[idx]
            if ind > indent:  # 结构异常，跳过
                idx += 1
                continue
            if content.startswith("- "):
                item = content[2:].strip()
                val = _scalar(item)
                idx += 1
                if val is None and idx < len(lines) and lines[idx][0] > indent:
                    val, idx = parse(idx, lines[idx][0])
                node.append(val)
            else:
                key, _, rest = content.partition(":")
                key, rest = key.strip(), rest.strip()
                idx += 1
                if rest:
                    node[key] = _scalar(rest)
                elif idx < len(lines) and lines[idx][0] > indent:
                    node[key], idx = parse(idx, lines[idx][0])
                else:
                    node[key] = None
        return node, idx

    return parse(0, lines[0][0])[0]


def db_url() -> str:
    return os.getenv("DATABASE_URL", f"sqlite:///{DEFAULT_SQLITE.as_posix()}")


def is_sqlite(url: str | None = None) -> bool:
    return (url or db_url()).startswith("sqlite")


def connect():
    """返回 (连接, 方言)。SQLite 用标准库，MySQL 需要用 SQLAlchemy/PyMySQL。"""
    url = db_url()
    if is_sqlite(url):
        DEFAULT_SQLITE.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(DEFAULT_SQLITE)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys=ON")
        return conn, "sqlite"
    try:
        from sqlalchemy import create_engine
    except ModuleNotFoundError:
        sys.exit("连接 MySQL 需要：pip install sqlalchemy pymysql")
    engine = create_engine(url, pool_pre_ping=True)
    return engine, "mysql"


def read_sql_file(path: Path) -> list[str]:
    """把一个 .sql 文件拆成多条语句（本项目 SQL 不含分号字符串，简单切分即可）。"""
    text = path.read_text(encoding="utf-8")
    lines = [ln for ln in text.splitlines() if not ln.strip().startswith("--")]
    body = "\n".join(lines)
    return [s.strip() for s in body.split(";") if s.strip()]


def print_table(rows, headers=None, max_rows: int = 20) -> None:
    """把查询结果打印成对齐的文本表，不依赖第三方库。"""
    rows = list(rows)[:max_rows]
    if not rows:
        print("  (无数据)")
        return
    if headers is None:
        headers = list(rows[0].keys()) if hasattr(rows[0], "keys") else [f"c{i}" for i in range(len(rows[0]))]
    data = [[_fmt(r[h] if hasattr(r, "keys") else r[i]) for i, h in enumerate(headers)] for r in rows]
    widths = [max(_w(h), *(_w(row[i]) for row in data)) for i, h in enumerate(headers)]
    sep = "+".join("-" * (w + 2) for w in widths)
    print("  " + sep)
    print("  " + " | ".join(h.ljust(widths[i]) for i, h in enumerate(headers)))
    print("  " + sep)
    for row in data:
        print("  " + " | ".join(v.ljust(widths[i]) for i, v in enumerate(row)))
    print("  " + sep)


def _fmt(v) -> str:
    if v is None:
        return "-"
    if isinstance(v, float):
        return f"{v:,.4f}".rstrip("0").rstrip(".")
    return str(v)


def _w(s: str) -> int:
    """中文按 2 个字符宽度计算，保证表格不歪。"""
    return sum(2 if ord(ch) > 127 else 1 for ch in str(s))
