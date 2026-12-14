-- ============================================================
-- 专题一：客户结构（3 个查询）
-- 面试考点：窗口函数、条件聚合、多表关联
-- ============================================================

-- Q1 资产分层 × 收入贡献：哪一层"贡献资产多、贡献收入少"
--    输出"综合费率"= 佣金收入 / 资产，是券商最关心的效率指标
WITH total AS (SELECT SUM(aum) AS t_aum, SUM(fee_total) AS t_fee FROM v_customer_360)
SELECT asset_tier                                             AS 资产分层,
       COUNT(*)                                               AS 客户数,
       ROUND(SUM(aum), 2)                                     AS 资产合计,
       ROUND(SUM(aum) * 100.0 / (SELECT t_aum FROM total), 2) AS 资产占比,
       ROUND(SUM(fee_total), 2)                               AS 收入合计,
       ROUND(SUM(fee_total) * 100.0 / (SELECT t_fee FROM total), 2) AS 收入占比,
       ROUND(SUM(fee_total) / NULLIF(SUM(aum), 0) * 10000, 2) AS 综合费率_万分之
FROM v_customer_360
GROUP BY asset_tier
ORDER BY 资产合计 DESC;

-- Q2 适当性错配：客户持有超过自身风险等级的产品（合规重点）
--    券商这条是监管高压线，错配客户必须能被定位到
SELECT c.risk_level                                           AS 客户风险等级,
       COUNT(DISTINCT c.customer_id)                          AS 客户数,
       COUNT(DISTINCT CASE WHEN p.risk_level > c.risk_level
                           THEN c.customer_id END)            AS 错配客户数,
       ROUND(COUNT(DISTINCT CASE WHEN p.risk_level > c.risk_level
                                 THEN c.customer_id END) * 100.0
             / COUNT(DISTINCT c.customer_id), 2)              AS 错配率
FROM dim_customer c
JOIN fact_holding h ON h.customer_id = c.customer_id
JOIN dim_product  p ON p.product_code = h.product_code
GROUP BY c.risk_level
ORDER BY c.risk_level;

-- Q3 产品渗透率：每类产品有多少客户持有（交叉销售的空间在这）
SELECT product_type                                           AS 产品类型,
       holder_cnt                                             AS 持有客户数,
       ROUND(penetration * 100, 2)                            AS 渗透率,
       ROUND(aum, 2)                                          AS 资产规模
FROM v_product_penetration
ORDER BY 资产规模 DESC;
