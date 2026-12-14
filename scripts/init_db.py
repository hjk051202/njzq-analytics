"""初始化数据库：建表 + 建视图。

用法：
    python scripts/init_db.py            # 默认 SQLite（零安装）
    DATABASE_URL=mysql+pymysql://... python scripts/init_db.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from common import SQL_DIR, connect, is_sqlite, read_sql_file  # noqa: E402


def main() -> None:
    conn, dialect = connect()
    schema = SQL_DIR / ("schema_sqlite.sql" if dialect == "sqlite" else "schema_mysql.sql")
    print(f"[1/2] 建表：{schema.name}")
    statements = read_sql_file(schema)
    if dialect == "sqlite":
        conn.executescript(schema.read_text(encoding="utf-8"))
        conn.commit()
    else:
        with conn.begin() as tx:
            for stmt in statements:
                tx.exec_driver_sql(stmt)
    print(f"      {len(statements)} 条语句执行完成")

    print("[2/2] 建视图：views.sql")
    view_stmts = read_sql_file(SQL_DIR / "views.sql")
    if dialect == "sqlite":
        conn.executescript((SQL_DIR / "views.sql").read_text(encoding="utf-8"))
        conn.commit()
    else:
        with conn.begin() as tx:
            for stmt in view_stmts:
                tx.exec_driver_sql(stmt)
    print(f"      {len(view_stmts)} 个视图就绪")
    print("\n完成。下一步：python scripts/generate_data.py")


if __name__ == "__main__":
    main()
