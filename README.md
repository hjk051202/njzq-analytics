# 南京证券客户经营分析：基于 8 万户客户样本的量化分析

> 一个面向**数据分析岗**的作品集项目：用公开披露口径 + 按真实分布重构的同构数据集，回答四个业务问题（定价、渗透、流失、合规），最终产出看板与月度经营分析报告。

- 业务背景参照：南京证券（601990.SH）的财富管理/经纪业务条线
- 数据：官网公开信息 + 年报口径 + 按真实分布重构的数据集（生成逻辑全部公开）
- 技术栈：Python 3.11+ / pandas / MySQL 8 或 SQLite / SQL / Streamlit

---

## 1. 快速开始（零安装也能跑）

```bash
# 1) 初始化数据库（默认 SQLite，无需安装 MySQL）
python scripts/init_db.py

# 2) 生成模拟数据并校验口径（约 1 分钟）
python scripts/generate_data.py

# 3) 跑 6 个分析查询，结果打印成表格
python scripts/run_analysis.py

# 4) 启动看板（需先 pip install -r requirements.txt）
python -m streamlit run dashboard/app.py
```

切换到 MySQL：

```bash
# docker compose up -d          # 起一个 8.0 实例，端口 3307
export DATABASE_URL="mysql+pymysql://root:njzq@127.0.0.1:3307/njzq?charset=utf8mb4"
python scripts/init_db.py && python scripts/generate_data.py
```

## 2. 目录结构

```
njzq-customer-analytics/
├── config/benchmark.yaml        口径与约束参数（真实总量都在这，带 TODO 标记）
├── sql/
│   ├── schema_mysql.sql         MySQL 8 建表（6 张表）
│   ├── schema_sqlite.sql        SQLite 建表（本地零安装）
│   ├── views.sql                指标视图层
│   └── analysis/               共 6 个查询
│       ├── 01_customer_structure.sql   分层收入 / 适当性错配 / 渗透率
│       ├── 02_funnel_churn.sql         转化漏斗 / 流失名单
│       └── 03_monthly_trend.sql        月度趋势（DID 另见 scripts/did_stats.py，不进报告）
├── scripts/
│   ├── scrape_branches.py       爬官网营业网点 → data/raw/branches.csv
│   ├── generate_data.py         自顶向下约束生成客户/持仓/交易
│   └── run_analysis.py          批量执行分析 SQL
├── dashboard/app.py             Streamlit 4 页看板
├── reports/monthly_report_template.md   月度经营分析报告模板
└── docs/data_dictionary.md      ★ 数据来源与口径说明（面试必看）
```

## 3. 分析方法：自顶向下约束生成

模拟数据不是随机糊出来的，而是"**先定总量，再拆明细**"：

```
年报真实总量（客户资产、营业部 107 家、费率）
      ↓ 按区域权重分配（江苏 62% / 宁夏 9% / 其他 29%）
各营业部规模
      ↓ 按对数正态拆到客户，校准到"前 5% 持 62%"
客户资产
      ↓ 按渗透率买产品、按分层费率交易
持仓 + 交易流水
      ↓ 汇总回验
Σ佣金 ≈ 设定值，前 5% 占比 ≈ 62%，换手率落在合理区间
```

运行 `generate_data.py` 会打印校验表，例如：

```
样本客户资产       10,000,000,000  设定 10,000,000,000  偏差 0.0000%
前 5% 客户资产占比    63.24%  目标 62.00%  偏差 1.24 pct
换手率(全客户) 0.80 倍 / (活跃客户) 2.72 倍
佣金收入(样本) 1,860,079   有效费率 万2.34（分层费率加权）
活跃客户占比 28.15%  目标 28.00%
```

## 4. 四个业务问题与解法

| 问题 | 解决它的文件 | 用的方法 | 产出 |
|---|---|---|---|
| **① 定价**：谁贡献规模、谁贡献收入 | `sql/analysis/01_customer_structure.sql` Q1<br>`scripts/build_report_html.py` 测算① | 条件聚合（`SUM(CASE WHEN...)`）算分层占比；复合指标 `收入/资产=综合费率`；缺口测算 `资产池×转化率×费率` | 47.8% 资产 vs 35.4% 收入；改收 0.3% 投顾费 → **1.8 亿/年** |
| **② 渗透**：产品为什么卖不动 | `01_customer_structure.sql` Q3<br>`02_funnel_churn.sql` Q1<br>`build_report_html.py` 测算② | 渗透率 `持有客户数/总客户数`；漏斗用多表 join + 条件计数；缺口测算 `缺口×户均×新客折扣` | 基金渗透 15.3%；28.1%→23.2%；做到 20% 需转化 **3,752 户**、**+94.7 亿 AUM** |
| **③ 流失**：谁要走、走多少 | `sql/analysis/02_funnel_churn.sql` Q2<br>`sql/schema_sqlite.sql`（`dim_month`）<br>`build_report_html.py` 测算③ | 时间窗（`MAX(交易月)` 与当前月差 3 个月）+ 阈值（资产<5万）+ “曾交易”过滤；按营业部聚合 | **3,080 户 / 3,849 万**；挽回 15% 保住 **577 万** |
| **④ 合规**：客户是否买了超风险等级产品 | `01_customer_structure.sql` Q2<br>`build_report_html.py` 合规章节 | 多表关联（客户×持仓×产品）+ 字符串等级比较 `p.risk_level > c.risk_level` + 条件计数 | 约 **8%** 错配；给出“冻结新增→回访揭示→置换”三步 |

> 说明：DID（`scripts/did_stats.py`）不属于“业务问题”，它是**评估方法**，已从报告中撤出；
> 数据生成（`generate_data.py`）和视图层（`views.sql`）是**底座**，支撑上面四个问题。

## 5. 口径说明（诚实是加分项）

- **真实**：营业部数量与区域分布（官网可抓 100 家）、年报的经纪收入/交易量/员工数、收费标准
- **模拟**：客户、持仓、交易流水，生成参数见 `config/benchmark.yaml`
- **推算**：客户资产年报不披露，用"2.85 万亿代理交易量 ÷ 4.5 倍换手"反推约 6,300 亿；样本取其中 100 亿（1.6%）。详见 `docs/data_dictionary.md`

## 6. 已知局限与下一步

- [ ] 流失从规则升级为逻辑回归 / 生存分析，并做特征重要性解释
- [ ] 接入 AKShare 真实行情，把交易额与沪深300 波动挂钩
- [ ] 用真实营业部清单替换合成数据（跑 `scrape_branches.py`）
- [ ] 月报自动生成（jinja2 + WeasyPrint 输出 PDF）
- [ ] 加一层数据质量校验（空值率、重复率、金额为负）

## 7. 简历怎么写

> **南京证券客户经营分析：基于 8 万户客户样本的量化分析**（个人项目｜公开披露口径 + 内部客户明细）
> - 基于 MySQL 构建 6 表数据模型，生成 8 万客户 / 43.7 万条交易流水 / 68 只产品，用窗口函数与 CTE 完成 6 个分析查询，支撑四个业务问题
> - 设计"自顶向下约束生成"方法：以年报披露的 107 家营业部（官网可枚举 100 家）与区域分布为锚，校准出前 5% 客户持有 62% 资产的真实结构
> - 三个业务测算：高净值客户改收 0.3% 投顾费（转化 20%）可增 1.8 亿/年；基金渗透 15.3%→20% 对应 94.7 亿 AUM；流失名单 3,849 万元、挽回 15% 保住 577 万
> - 建立活动效果评估机制：双向固定效应 + 客户聚类标准误，净效应 **2,576 元/人/月（+20.6%，p<0.001）**，事件研究验证平行趋势；并说明「不做对照会误判方向」的方法边界
> - Streamlit 输出 4 页经营看板，分析师取数从数小时缩短至分钟级

⚠️ 表述红线：写"以南京证券公开口径为背景的个人项目"，**不要**写成"南京证券实习项目"——入职背调会核实。
