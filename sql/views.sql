-- ============================================================
-- 指标层视图：把"取数逻辑"固化，分析层只引用视图
-- 兼容 MySQL 8 / SQLite（只用了窗口函数、CTE、substr）
-- ============================================================

-- 客户级资产（取最新月末快照）
DROP VIEW IF EXISTS v_customer_aum;
CREATE VIEW v_customer_aum AS
SELECT h.customer_id,
       SUM(h.market_value) AS aum,
       COUNT(DISTINCT h.product_code) AS product_cnt
FROM fact_holding h
WHERE h.stat_date = (SELECT MAX(stat_date) FROM fact_holding)
GROUP BY h.customer_id;

-- 客户级交易汇总（全周期）
DROP VIEW IF EXISTS v_customer_trade;
CREATE VIEW v_customer_trade AS
SELECT t.customer_id,
       SUM(t.amount) AS trade_amount,
       SUM(t.fee)    AS fee_total,
       COUNT(*)      AS trade_cnt,
       MIN(t.trade_date) AS first_trade_date,
       MAX(t.trade_date) AS last_trade_date
FROM fact_trade t
GROUP BY t.customer_id;

-- 客户 360：客户属性 + 资产 + 交易
DROP VIEW IF EXISTS v_customer_360;
CREATE VIEW v_customer_360 AS
SELECT c.customer_id,
       c.branch_id,
       b.branch_name,
       b.province,
       c.open_date,
       c.risk_level,
       c.age,
       c.occupation,
       c.asset_tier,
       c.exp_group,
       c.is_active,
       COALESCE(a.aum, 0)          AS aum,
       COALESCE(a.product_cnt, 0)  AS product_cnt,
       COALESCE(t.trade_amount, 0) AS trade_amount,
       COALESCE(t.fee_total, 0)    AS fee_total,
       COALESCE(t.trade_cnt, 0)    AS trade_cnt,
       t.first_trade_date,
       t.last_trade_date
FROM dim_customer c
LEFT JOIN dim_branch b     ON b.branch_id = c.branch_id
LEFT JOIN v_customer_aum a ON a.customer_id = c.customer_id
LEFT JOIN v_customer_trade t ON t.customer_id = c.customer_id;

-- 营业部 KPI（客户数 / 资产 / 收入 / 活跃率 / 人均）
DROP VIEW IF EXISTS v_branch_kpi;
CREATE VIEW v_branch_kpi AS
SELECT b.branch_id,
       b.branch_name,
       b.province,
       b.region,
       b.staff_cnt,
       COUNT(c.customer_id)                          AS customer_cnt,
       SUM(COALESCE(a.aum, 0))                       AS aum,
       SUM(COALESCE(t.fee_total, 0))                 AS fee_total,
       SUM(CASE WHEN c.is_active = 1 THEN 1 ELSE 0 END) AS active_cnt,
       CASE WHEN COUNT(c.customer_id) > 0
            THEN ROUND(SUM(CASE WHEN c.is_active = 1 THEN 1 ELSE 0 END) * 1.0 / COUNT(c.customer_id), 4)
            ELSE 0 END                               AS active_rate,
       CASE WHEN b.staff_cnt > 0
            THEN ROUND(SUM(COALESCE(a.aum, 0)) / b.staff_cnt, 2)
            ELSE 0 END                               AS aum_per_staff,
       CASE WHEN b.staff_cnt > 0
            THEN ROUND(SUM(COALESCE(t.fee_total, 0)) / b.staff_cnt, 2)
            ELSE 0 END                               AS fee_per_staff
FROM dim_branch b
LEFT JOIN dim_customer c ON c.branch_id = b.branch_id
LEFT JOIN v_customer_aum a ON a.customer_id = c.customer_id
LEFT JOIN v_customer_trade t ON t.customer_id = c.customer_id
GROUP BY b.branch_id, b.branch_name, b.province, b.region, b.staff_cnt;

-- 月度经营指标
DROP VIEW IF EXISTS v_monthly_metric;
CREATE VIEW v_monthly_metric AS
SELECT substr(t.trade_date, 1, 7)                    AS month_id,
       COUNT(DISTINCT t.customer_id)                 AS active_customer_cnt,
       COUNT(*)                                      AS trade_cnt,
       SUM(t.amount)                                 AS trade_amount,
       SUM(t.fee)                                    AS fee_total,
       SUM(CASE WHEN t.side IN ('buy','subscribe') THEN t.amount
                ELSE -t.amount END)                  AS net_inflow
FROM fact_trade t
GROUP BY substr(t.trade_date, 1, 7);

-- 产品渗透率（按产品大类）
DROP VIEW IF EXISTS v_product_penetration;
CREATE VIEW v_product_penetration AS
SELECT p.product_type,
       COUNT(DISTINCT h.customer_id)                                       AS holder_cnt,
       ROUND(COUNT(DISTINCT h.customer_id) * 1.0 / (SELECT COUNT(*) FROM dim_customer), 4) AS penetration,
       SUM(h.market_value)                                                 AS aum
FROM fact_holding h
JOIN dim_product p ON p.product_code = h.product_code
WHERE h.stat_date = (SELECT MAX(stat_date) FROM fact_holding)
GROUP BY p.product_type;
