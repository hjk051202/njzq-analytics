-- ============================================================
-- 南京证券财富管理客户经营分析 —— SQLite 建表脚本（本地零安装运行版）
-- 与 schema_mysql.sql 字段一一对应，仅类型按 SQLite 亲和性调整
-- 执行：python scripts/init_db.py
-- ============================================================

DROP TABLE IF EXISTS dim_branch;
CREATE TABLE dim_branch (
  branch_id     INTEGER PRIMARY KEY,
  branch_name   TEXT    NOT NULL,
  city          TEXT,
  province      TEXT,
  region        TEXT,
  open_date     TEXT,
  staff_cnt     INTEGER NOT NULL DEFAULT 0,
  is_real       INTEGER NOT NULL DEFAULT 0
);

DROP TABLE IF EXISTS dim_product;
CREATE TABLE dim_product (
  product_code  TEXT PRIMARY KEY,
  product_name  TEXT NOT NULL,
  product_type  TEXT NOT NULL,
  risk_level    TEXT,
  manager       TEXT,
  is_real       INTEGER NOT NULL DEFAULT 0
);

DROP TABLE IF EXISTS dim_customer;
CREATE TABLE dim_customer (
  customer_id   TEXT PRIMARY KEY,
  branch_id     INTEGER NOT NULL,
  open_date     TEXT NOT NULL,
  risk_level    TEXT NOT NULL,
  age           INTEGER,
  occupation    TEXT,
  asset_tier    TEXT,
  exp_group     TEXT NOT NULL DEFAULT 'none',
  is_active     INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX idx_cust_branch ON dim_customer(branch_id);
CREATE INDEX idx_cust_open   ON dim_customer(open_date);

DROP TABLE IF EXISTS fact_holding;
CREATE TABLE fact_holding (
  stat_date     TEXT NOT NULL,
  customer_id   TEXT NOT NULL,
  product_code  TEXT NOT NULL,
  market_value  REAL NOT NULL,
  PRIMARY KEY (stat_date, customer_id, product_code)
);

DROP TABLE IF EXISTS fact_trade;
CREATE TABLE fact_trade (
  trade_id      INTEGER PRIMARY KEY AUTOINCREMENT,
  trade_date    TEXT NOT NULL,
  customer_id   TEXT NOT NULL,
  product_code  TEXT NOT NULL,
  side          TEXT NOT NULL,
  amount        REAL NOT NULL,
  fee           REAL NOT NULL
);
CREATE INDEX idx_trade_date ON fact_trade(trade_date);
CREATE INDEX idx_trade_cust ON fact_trade(customer_id);


DROP TABLE IF EXISTS dim_month;
CREATE TABLE dim_month (
  month_id      TEXT PRIMARY KEY,
  month_seq     INTEGER NOT NULL
);
