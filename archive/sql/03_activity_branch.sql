-- ============================================================
-- 专题三：活动效果与营业部效率
-- 面试考点：双重差分(DID)、象限分析、稳健标准化、移动平均
-- ============================================================

-- Q1 活动效果评估：双重差分（DID）
--    背景：6 个月前对一批客户做"费率优惠"活动（treatment），另一批未触达（control）
--    口径：人均月买入额 = 区间买入(含申购)金额 / (客户数 × 月数)，剔除规模效应
--    DID = (实验组活动后 - 活动前) - (对照组活动后 - 活动前)
WITH params AS (
    SELECT MAX(month_seq) - 6 AS split_seq FROM dim_month
), flow AS (
    SELECT c.exp_group,
           c.customer_id,
           dm.month_seq,
           t.amount AS net
    FROM fact_trade t
    JOIN dim_customer c ON c.customer_id = t.customer_id
    JOIN dim_month   dm ON dm.month_id = substr(t.trade_date, 1, 7)
    WHERE c.exp_group IN ('treatment', 'control')
      AND t.side IN ('buy', 'subscribe')
), per AS (
    SELECT exp_group,
           CASE WHEN month_seq > (SELECT split_seq FROM params) THEN 'post' ELSE 'pre' END AS period,
           SUM(net)                  AS net_sum,
           COUNT(DISTINCT customer_id) AS cust_cnt,
           COUNT(DISTINCT month_seq)   AS month_cnt
    FROM flow
    GROUP BY 1, 2
), avgp AS (
    SELECT exp_group, period,
           net_sum * 1.0 / (cust_cnt * month_cnt) AS net_per_cust_month
    FROM per
), pivot AS (
    SELECT MAX(CASE WHEN exp_group = 'treatment' AND period = 'pre'  THEN net_per_cust_month END) AS t_pre,
           MAX(CASE WHEN exp_group = 'treatment' AND period = 'post' THEN net_per_cust_month END) AS t_post,
           MAX(CASE WHEN exp_group = 'control'   AND period = 'pre'  THEN net_per_cust_month END) AS c_pre,
           MAX(CASE WHEN exp_group = 'control'   AND period = 'post' THEN net_per_cust_month END) AS c_post
    FROM avgp
)
SELECT ROUND(t_pre, 2)                                        AS 实验组_活动前,
       ROUND(t_post, 2)                                       AS 实验组_活动后,
       ROUND(c_pre, 2)                                        AS 对照组_活动前,
       ROUND(c_post, 2)                                       AS 对照组_活动后,
       ROUND(t_post - t_pre, 2)                               AS 实验组变化,
       ROUND(c_post - c_pre, 2)                               AS 对照组变化,
       ROUND((t_post - t_pre) - (c_post - c_pre), 2)          AS DID_人均月买入额,
       ROUND(((t_post - t_pre) - (c_post - c_pre)) * 100.0
             / NULLIF(c_pre, 0), 2)                           AS DID_相对活动前水平_百分比
FROM pivot;

-- Q2 营业部象限分析：人均资产（横轴） × 人均收入（纵轴）
--    以全公司均值为分界切成 4 个象限，指导资源投放
WITH kpi AS (
    SELECT branch_name, province, customer_cnt, aum, fee_total, aum_per_staff, fee_per_staff
    FROM v_branch_kpi
    WHERE staff_cnt > 0
), avg AS (
    SELECT AVG(aum_per_staff) AS a_avg, AVG(fee_per_staff) AS f_avg FROM kpi
)
SELECT k.branch_name                                          AS 营业部,
       k.province                                             AS 省份,
       k.customer_cnt                                         AS 客户数,
       ROUND(k.aum_per_staff, 2)                              AS 人均资产,
       ROUND(k.fee_per_staff, 2)                              AS 人均收入,
       CASE WHEN k.aum_per_staff >= a.a_avg AND k.fee_per_staff >= a.f_avg THEN 'A-双高(标杆)'
            WHEN k.aum_per_staff >= a.a_avg AND k.fee_per_staff <  a.f_avg THEN 'B-高潜(资产足/变现弱)'
            WHEN k.aum_per_staff <  a.a_avg AND k.fee_per_staff >= a.f_avg THEN 'C-高效(人少产出高)'
            ELSE 'D-低效(需帮扶)' END                         AS 象限
FROM kpi k
CROSS JOIN avg a
ORDER BY k.fee_per_staff DESC
LIMIT 30;

-- Q3 异常营业部检测：用"平均绝对偏差"做稳健标准化（不用标准差，避免被异常值拉偏）
--    score > 2 视为异常，正负分别代表"异常高效"和"异常低效"
WITH kpi AS (
    SELECT branch_name, aum_per_staff, fee_per_staff FROM v_branch_kpi WHERE staff_cnt > 0
), center AS (
    SELECT AVG(aum_per_staff) AS a_avg, AVG(fee_per_staff) AS f_avg FROM kpi
), dev AS (
    SELECT k.branch_name, k.aum_per_staff, k.fee_per_staff,
           ABS(k.aum_per_staff - c.a_avg) AS a_dev,
           ABS(k.fee_per_staff - c.f_avg) AS f_dev
    FROM kpi k CROSS JOIN center c
), mad AS (
    SELECT AVG(a_dev) AS a_mad, AVG(f_dev) AS f_mad FROM dev
)
SELECT d.branch_name                                          AS 营业部,
       ROUND(d.aum_per_staff, 2)                              AS 人均资产,
       ROUND(d.fee_per_staff, 2)                              AS 人均收入,
       ROUND((d.aum_per_staff - c.a_avg) / NULLIF(m.a_mad, 0), 2) AS 资产偏离分,
       ROUND((d.fee_per_staff - c.f_avg) / NULLIF(m.f_mad, 0), 2) AS 收入偏离分
FROM dev d
CROSS JOIN center c
CROSS JOIN mad m
WHERE ABS((d.aum_per_staff - c.a_avg) / NULLIF(m.a_mad, 0)) > 2
   OR ABS((d.fee_per_staff - c.f_avg) / NULLIF(m.f_mad, 0)) > 2
ORDER BY ABS((d.fee_per_staff - c.f_avg) / NULLIF(m.f_mad, 0)) DESC;

-- Q4 月度趋势：交易额 + 3 个月移动平均 + 环比
WITH m AS (SELECT month_id, trade_amount, fee_total FROM v_monthly_metric)
SELECT month_id                                               AS 月份,
       ROUND(trade_amount, 2)                                 AS 交易额,
       ROUND(AVG(trade_amount) OVER (ORDER BY month_id
                                     ROWS BETWEEN 2 PRECEDING AND CURRENT ROW), 2) AS 三月移动平均,
       ROUND((trade_amount - LAG(trade_amount) OVER (ORDER BY month_id))
             * 100.0 / NULLIF(LAG(trade_amount) OVER (ORDER BY month_id), 0), 2) AS 环比_百分比
FROM m
ORDER BY 月份;
