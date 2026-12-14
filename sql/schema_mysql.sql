-- ============================================================
-- 南京证券财富管理客户经营分析 —— MySQL 8.0 建表脚本
-- 字符集 utf8mb4；金额统一用 DECIMAL，避免浮点误差
-- 执行：mysql -h127.0.0.1 -P3307 -uroot -p njzq < sql/schema_mysql.sql
-- ============================================================
SET NAMES utf8mb4;

-- ---------- 维度：营业部 ----------
CREATE TABLE IF NOT EXISTS dim_branch (
  branch_id     INT           NOT NULL COMMENT '营业部编号',
  branch_name   VARCHAR(64)   NOT NULL COMMENT '营业部名称',
  city          VARCHAR(32)       NULL,
  province      VARCHAR(32)       NULL,
  region        VARCHAR(16)       NULL COMMENT '江苏/宁夏/其他',
  open_date     DATE              NULL,
  staff_cnt     INT           NOT NULL DEFAULT 0 COMMENT '客户经理人数',
  is_real       TINYINT       NOT NULL DEFAULT 0 COMMENT '1=来自官网真实营业部清单',
  PRIMARY KEY (branch_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='营业部维表';

-- ---------- 维度：产品 ----------
CREATE TABLE IF NOT EXISTS dim_product (
  product_code  VARCHAR(24)  NOT NULL,
  product_name  VARCHAR(96)  NOT NULL,
  product_type  VARCHAR(24)  NOT NULL COMMENT '公募基金/ETF/资管计划/理财/债券',
  risk_level    VARCHAR(4)       NULL COMMENT 'R1-R5',
  manager       VARCHAR(64)      NULL,
  is_real       TINYINT      NOT NULL DEFAULT 0 COMMENT '1=来自官网/公开数据',
  PRIMARY KEY (product_code)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='产品维表';

-- ---------- 维度：客户 ----------
CREATE TABLE IF NOT EXISTS dim_customer (
  customer_id   VARCHAR(16)  NOT NULL,
  branch_id     INT          NOT NULL,
  open_date     DATE         NOT NULL,
  risk_level    VARCHAR(4)   NOT NULL,
  age           SMALLINT         NULL,
  occupation    VARCHAR(32)      NULL,
  asset_tier    VARCHAR(16)      NULL,
  exp_group     VARCHAR(16)  NOT NULL DEFAULT 'none' COMMENT 'treatment/control/none，用于活动效果评估',
  is_active     TINYINT      NOT NULL DEFAULT 0,
  PRIMARY KEY (customer_id),
  KEY idx_cust_branch (branch_id),
  KEY idx_cust_open (open_date)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='客户维表（模拟明细）';

-- ---------- 事实：持仓快照 ----------
CREATE TABLE IF NOT EXISTS fact_holding (
  stat_date     DATE          NOT NULL,
  customer_id   VARCHAR(16)   NOT NULL,
  product_code  VARCHAR(24)   NOT NULL,
  market_value  DECIMAL(18,2) NOT NULL,
  PRIMARY KEY (stat_date, customer_id, product_code),
  KEY idx_hold_cust (customer_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='月末持仓快照';

-- ---------- 事实：交易流水 ----------
CREATE TABLE IF NOT EXISTS fact_trade (
  trade_id      BIGINT       NOT NULL AUTO_INCREMENT,
  trade_date    DATE         NOT NULL,
  customer_id   VARCHAR(16)  NOT NULL,
  product_code  VARCHAR(24)  NOT NULL,
  side          VARCHAR(8)   NOT NULL COMMENT 'buy/sell/subscribe/redeem',
  amount        DECIMAL(18,2) NOT NULL,
  fee           DECIMAL(12,2) NOT NULL COMMENT '佣金/手续费',
  PRIMARY KEY (trade_id),
  KEY idx_trade_date (trade_date),
  KEY idx_trade_cust (customer_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='交易流水';



-- ---------- 维度：月份序列（供"连续N月无交易"等口径使用） ----------
CREATE TABLE IF NOT EXISTS dim_month (
  month_id      CHAR(7)      NOT NULL COMMENT 'YYYY-MM',
  month_seq     INT          NOT NULL COMMENT '连续月序号，便于算月度差',
  PRIMARY KEY (month_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='月份维表';
