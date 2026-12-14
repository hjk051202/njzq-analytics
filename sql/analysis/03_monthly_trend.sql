-- ============================================================
-- 专题三：月度趋势（1 个查询）
-- 面试考点：窗口函数 LAG 算环比、CTE
-- 说明：活动效果（DID）不在 SQL 里做，见 scripts/did_stats.py——
--       那里有双向固定效应 + 聚类标准误 + 缩尾 + 事件研究，
--       避免同一指标出现两套口径。
-- ============================================================

-- Q1 月度经营：活跃客户、交易额、佣金、净流入、环比
WITH m AS (
    SELECT month_id, active_customer_cnt, trade_amount, fee_total, net_inflow
    FROM v_monthly_metric
)
SELECT month_id                                               AS 月份,
       active_customer_cnt                                    AS 活跃客户数,
       ROUND(trade_amount, 2)                                 AS 交易额,
       ROUND(fee_total, 2)                                    AS 佣金收入,
       ROUND(net_inflow, 2)                                   AS 净流入,
       ROUND((trade_amount - LAG(trade_amount) OVER (ORDER BY month_id))
             * 100.0 / NULLIF(LAG(trade_amount) OVER (ORDER BY month_id), 0), 2) AS 交易额环比
FROM m
ORDER BY month_id;
