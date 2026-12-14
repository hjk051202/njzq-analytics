# archive —— 裁剪掉的内容（留痕，不参与运行）

2026-12-12 做了一次项目收缩：从 12 个分析查询砍到 6 个，删掉没有业务出口的部分。

## 为什么删

| 内容 | 原因 |
|---|---|
| 02_retention_funnel.sql 的 Q1（月活环比）、Q2（Cohort 留存） | 没有任何交付物消费；12 个月窗口太短，留存曲线不可信 |
| 03_activity_branch.sql 的 Q1（SQL 版 DID） | 与 scripts/did_stats.py 口径冲突（2,243 vs 2,576），双口径是硬伤 |
| 03_activity_branch.sql 的 Q3（MAD 异常检测） | 营业部之间本无真实差异，"异常"是随机波动，追问就塌 |
| 03_activity_branch.sql 的 Q4（三月移动平均） | 装饰性，无人消费 |
| scripts/scrape_products.py | 从未跑通；产品是合成的（"理财-0001"），净值表也没被任何分析读取 |
| fact_nav 表 / fact_holding.cost / dim_product.fee_rate / dim_month.is_full | 只写入、无读取 |

## 保留标准

一条分析只要满足下面任一条件才留：**被报告或看板消费**、**被业务测算引用**、**是差异化能力（数据工程）**。

## 怎么恢复

需要旧版本时，把文件 move 回 `sql/analysis/` 或 `scripts/` 即可；
`02`、`03` 的旧版与当前 `02_funnel_churn.sql`、`03_monthly_trend.sql` 是替代关系。
## 2026-12-12 追加

- 报告里的「附录 A · 活动效果评估方法（DID）」整节撤掉：它不属于四个业务问题，
  且活动效应是生成数据时预设的，作为业务结论站不住。
  `scripts/did_stats.py` 保留（可单独运行 `python scripts/did_stats.py`），
  相关结论只出现在 `README.md` 与 `docs/STAR.md` 的方法叙述里。
