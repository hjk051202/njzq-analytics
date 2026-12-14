"""Streamlit 看板：南京证券客户经营分析：基于 8 万户客户样本的量化分析（4 页）。

启动：
    streamlit run dashboard/app.py

依赖：streamlit plotly pandas
数据：默认读 data/njzq.db（先跑 scripts/generate_data.py）
"""
from __future__ import annotations

import sqlite3
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

ROOT = Path(__file__).resolve().parent.parent
DB = ROOT / "data" / "njzq.db"

st.set_page_config(page_title="南京证券 · 客户经营分析", page_icon="📊", layout="wide")


@st.cache_data(ttl=600)
def q(sql: str) -> pd.DataFrame:
    with sqlite3.connect(DB) as conn:
        return pd.read_sql_query(sql, conn)


def guard() -> bool:
    if not DB.exists():
        st.error("未找到 data/njzq.db，请先运行：`python scripts/generate_data.py`")
        return False
    return True


@st.cache_data(ttl=600)
def kpis() -> dict:
    df = q("SELECT SUM(aum) AS aum, COUNT(*) AS cust, AVG(is_active)*100 AS active_rate FROM v_customer_360")
    fee = q("SELECT SUM(fee_total) AS fee FROM v_customer_360")
    m = q("SELECT MAX(month_id) AS m, SUM(trade_amount) AS amt FROM v_monthly_metric WHERE month_id = (SELECT MAX(month_id) FROM v_monthly_metric)")
    return {
        "aum_yi": float(df["aum"][0]) / 1e8,
        "cust": int(df["cust"][0]),
        "active_rate": float(df["active_rate"][0]),
        "fee_wan": float(fee["fee"][0]) / 1e4,
        "month": str(m["m"][0]),
        "month_amt_yi": float(m["amt"][0]) / 1e8,
    }


def page_overview() -> None:
    st.title("📊 经营概览")
    k = kpis()
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("客户资产（亿元）", f"{k['aum_yi']:,.0f}")
    c2.metric("客户数", f"{k['cust']:,}")
    c3.metric("月活跃率", f"{k['active_rate']:.1f}%")
    c4.metric("佣金收入（万元）", f"{k['fee_wan']:,.0f}")
    churn = q("""SELECT COUNT(*) n, ROUND(SUM(aum)/1e4,0) amt FROM v_customer_360 v
        JOIN (SELECT customer_id, MAX(substr(trade_date,1,7)) lm FROM fact_trade GROUP BY 1) la
        ON la.customer_id = v.customer_id
        WHERE v.aum < 50000 AND la.lm < (SELECT MAX(month_id) FROM dim_month)
          AND la.lm <= strftime('%Y-%m', date((SELECT MAX(month_id)||'-01') , '-3 month'))""")
    st.caption(f"流失高危：{int(churn['n'][0]):,} 户 / 涉及资产 {churn['amt'][0]:,.0f} 万元")
    st.caption(f"最新月份：{k['month']}，当月交易额 {k['month_amt_yi']:.2f} 亿元")

    m = q("SELECT * FROM v_monthly_metric ORDER BY month_id")
    fig = px.bar(m, x="month_id", y="trade_amount", text_auto=".2s", title="月度交易额")
    fig.update_layout(xaxis_title="月份", yaxis_title="交易额（元）")
    st.plotly_chart(fig, use_container_width=True)

    c1, c2 = st.columns(2)
    with c1:
        p = q("SELECT product_type, aum FROM v_product_penetration ORDER BY aum DESC")
        st.plotly_chart(px.pie(p, names="product_type", values="aum", title="产品结构（资产）"), use_container_width=True)
    with c2:
        r = q("SELECT risk_level, COUNT(*) AS cnt FROM dim_customer GROUP BY risk_level ORDER BY risk_level")
        st.plotly_chart(px.bar(r, x="risk_level", y="cnt", title="客户风险等级分布"), use_container_width=True)


def page_structure() -> None:
    st.title("👥 客户结构")
    t = q("""
        SELECT asset_tier AS 分层, COUNT(*) AS 客户数, SUM(aum) AS 资产, SUM(fee_total) AS 收入
        FROM v_customer_360 GROUP BY asset_tier ORDER BY 资产 DESC
    """)
    t["资产占比%"] = (t["资产"] / t["资产"].sum() * 100).round(2)
    t["收入占比%"] = (t["收入"] / t["收入"].sum() * 100).round(2)
    t["综合费率(万分之)"] = (t["收入"] / t["资产"] * 10000).round(2)

    st.subheader("资产 vs 收入：谁在贡献规模，谁在贡献收入")
    fig = px.scatter(
        t, x="资产占比%", y="收入占比%", size="客户数", color="分层",
        hover_data=["综合费率(万分之)"], title="虚线为 45°（资产占比 = 收入占比）"
    )
    fig.add_shape(type="line", x0=0, y0=0, x1=40, y1=40, line=dict(dash="dash", color="gray"))
    st.plotly_chart(fig, use_container_width=True)

    st.dataframe(t, use_container_width=True, hide_index=True)

    st.subheader("帕累托：按资产十等分")
    p = q("""
        WITH aum AS (SELECT customer_id, SUM(market_value) AS a FROM fact_holding
                     WHERE stat_date=(SELECT MAX(stat_date) FROM fact_holding) GROUP BY customer_id),
             d AS (SELECT a, NTILE(10) OVER (ORDER BY a DESC) AS decile FROM aum)
        SELECT decile AS 分位, SUM(a) AS 资产 FROM d GROUP BY decile ORDER BY decile
    """)
    p["累计占比%"] = (p["资产"].cumsum() / p["资产"].sum() * 100).round(2)
    st.plotly_chart(px.line(p, x="分位", y="累计占比%", markers=True, title="资产累计占比（越陡越集中）"), use_container_width=True)


def page_branch() -> None:
    st.title("🏢 营业部对标")
    b = q("""
        SELECT branch_name AS 营业部, province AS 省份, customer_cnt AS 客户数,
               aum_per_staff AS 人均资产, fee_per_staff AS 人均收入, active_rate AS 活跃率
        FROM v_branch_kpi WHERE staff_cnt > 0
    """)
    fig = px.scatter(
        b, x="人均资产", y="人均收入", color="省份", size="客户数", hover_name="营业部",
        title="象限图：右上为标杆，左上为高产低资产，右下为高资产低变现"
    )
    fig.add_vline(x=b["人均资产"].median(), line_dash="dash", line_color="gray")
    fig.add_hline(y=b["人均收入"].median(), line_dash="dash", line_color="gray")
    st.plotly_chart(fig, use_container_width=True)
    st.dataframe(b.sort_values("人均收入", ascending=False), use_container_width=True, hide_index=True)


def main() -> None:
    if not guard():
        return
    st.sidebar.title("南京证券 · 客户经营分析")
    st.sidebar.caption("数据：公开披露口径 + 模拟客户明细")
    page = st.sidebar.radio("页面", ["经营概览", "客户结构", "营业部对标"])
    {"经营概览": page_overview, "客户结构": page_structure,
     "营业部对标": page_branch}[page]()


if __name__ == "__main__":
    main()
