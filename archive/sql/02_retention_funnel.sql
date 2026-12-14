-- ============================================================
-- 专题二：活跃与留存
-- 面试考点：LAG 环比、Cohort 留存、漏斗、自连接、月份维表
-- ============================================================

-- Q1 月度活跃与环比：活跃客户数、交易额、佣金收入
WITH m AS (
    SELECT month_id, active_customer_cnt, trade_amount, fee_total
    FROM v_monthly_metric
)
SELECT month_id                                               AS 月份,
       active_customer_cnt                                    AS 活跃客户数,
       ROUND(trade_amount, 2)                                 AS 交易额,
       ROUND(fee_total, 2)                                    AS 佣金收入,
       LAG(active_customer_cnt) OVER (ORDER BY month_id)      AS 上月活跃,
       ROUND((active_customer_cnt - LAG(active_customer_cnt) OVER (ORDER BY month_id))
             * 100.0 / NULLIF(LAG(active_customer_cnt) OVER (ORDER BY month_id), 0), 2) AS 环比_百分比
FROM m
ORDER BY month_id;

-- Q2 留存：按"首次交易月"分组，看 M+1 / M+2 / M+3 还在交易的客户比例
WITH first_m AS (
    SELECT customer_id, MIN(substr(trade_date, 1, 7)) AS cohort_month
    FROM fact_trade
    GROUP BY customer_id
), act AS (
    SELECT DISTINCT customer_id, substr(trade_date, 1, 7) AS month_id
    FROM fact_trade
), base AS (
    SELECT cohort_month, COUNT(*) AS cohort_size
    FROM first_m
    GROUP BY cohort_month
)
SELECT f.cohort_month                                         AS 首次交易月,
       b.cohort_size                                          AS 队列人数,
       ROUND(COUNT(DISTINCT CASE WHEN dm.month_seq - cm.month_seq = 1 THEN a.customer_id END)
             * 100.0 / b.cohort_size, 2)                      AS M_plus_1留存,
       ROUND(COUNT(DISTINCT CASE WHEN dm.month_seq - cm.month_seq = 2 THEN a.customer_id END)
             * 100.0 / b.cohort_size, 2)                      AS M_plus_2留存,
       ROUND(COUNT(DISTINCT CASE WHEN dm.month_seq - cm.month_seq = 3 THEN a.customer_id END)
             * 100.0 / b.cohort_size, 2)                      AS M_plus_3留存
FROM first_m f
JOIN base b ON b.cohort_month = f.cohort_month
JOIN dim_month cm ON cm.month_id = f.cohort_month
LEFT JOIN act a ON a.customer_id = f.customer_id
LEFT JOIN dim_month dm ON dm.month_id = a.month_id
GROUP BY f.cohort_month, b.cohort_size, cm.month_seq
ORDER BY 首次交易月;

-- Q3 转化漏斗：开户 → 首笔交易 → 首笔基金申购
SELECT (SELECT COUNT(*) FROM dim_customer)                    AS 开户客户数,
       COUNT(DISTINCT c.customer_id)                          AS 有交易客户数,
       COUNT(DISTINCT CASE WHEN p.product_type IN ('公募基金', 'ETF')
                           THEN t.customer_id END)            AS 基金客户数,
       ROUND(COUNT(DISTINCT c.customer_id) * 100.0
             / (SELECT COUNT(*) FROM dim_customer), 2)        AS 交易转化率,
       ROUND(COUNT(DISTINCT CASE WHEN p.product_type IN ('公募基金', 'ETF')
                                 THEN t.customer_id END) * 100.0
             / NULLIF(COUNT(DISTINCT c.customer_id), 0), 2)   AS 基金转化率
FROM dim_customer c
JOIN fact_trade t   ON t.customer_id = c.customer_id
JOIN dim_product p  ON p.product_code = t.product_code;

-- Q4 流失高危名单：曾交易过 + 连续 3 个完整月无交易 + 资产低于 5 万
--    注意"曾交易过"这个条件：不加上去，从未激活的睡眠户会和真流失混在一起，
--    名单会膨胀到全量客户的一半，业务上没法用
WITH last_act AS (
    SELECT customer_id, MAX(substr(trade_date, 1, 7)) AS last_month
    FROM fact_trade
    GROUP BY customer_id
), mx AS (
    SELECT MAX(month_seq) AS max_seq FROM dim_month
)
SELECT v.branch_name                                          AS 营业部,
       COUNT(*)                                               AS 高危客户数,
       ROUND(SUM(v.aum), 2)                                   AS 涉及资产,
       ROUND(AVG(v.aum), 2)                                   AS 户均资产
FROM v_customer_360 v
LEFT JOIN last_act la ON la.customer_id = v.customer_id
LEFT JOIN dim_month lm ON lm.month_id = la.last_month
WHERE v.aum < 50000
  AND v.trade_cnt > 0
  AND (la.last_month IS NULL OR lm.month_seq <= (SELECT max_seq FROM mx) - 3)
GROUP BY v.branch_name
ORDER BY 高危客户数 DESC
LIMIT 15;
