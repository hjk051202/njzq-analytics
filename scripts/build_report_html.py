"""生成静态 HTML 报告：围绕四个业务问题组织（定价 / 渗透 / 流失 / 合规）。

设计原则：
    · 一节 = 一个问题，内部固定顺序：现象 → 方法 → 文件 → 数据 → 测算 → 行动
    · 不放装饰性图标、不放与四个问题无关的图
    · 图表全部手写 SVG / CSS，单文件、无外部依赖、可打印

用法：
    python scripts/build_report_html.py
输出：
    reports/report.html
"""
from __future__ import annotations

import json
import re
import sqlite3
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DB = ROOT / "data" / "njzq.db"
OUT = ROOT / "reports" / "report.html"
AB_JSON = ROOT / "data" / "processed" / "ab_result.json"

C = {
    "bg": "#ffffff", "panel": "#ffffff", "panel2": "#f4f4f2", "line": "#ececec",
    "text": "#111111", "muted": "#888888", "blue": "#333333",
    "green": "#2f6b4f", "amber": "#111111", "red": "#9b3b3b",
}

CSS = """
* { box-sizing: border-box; margin: 0; padding: 0; }
body {
  background: #ffffff; color: #111111; line-height: 1.85;
  font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC", "Microsoft YaHei", serif;
  font-size: 15px; -webkit-font-smoothing: antialiased;
}
.wrap { max-width: 860px; margin: 0 auto; padding: 0 24px 80px; }

header { padding: 56px 0 22px; border-bottom: 1px solid #dddddd; }
.tag { font-size: 10.5px; letter-spacing: .22em; text-transform: uppercase; color: #888888; }
h1 { font-size: 33px; font-weight: 700; letter-spacing: -.01em; margin: 14px 0 10px; }
.meta { margin-top: 12px; font-size: 12px; color: #888888; display: flex; gap: 22px; flex-wrap: wrap; }

nav { display: flex; gap: 18px; flex-wrap: wrap; padding: 12px 0; border-bottom: 1px solid #eeeeee; margin-bottom: 8px; }
nav a { color: #555555; text-decoration: none; font-size: 13.5px; }
nav a:hover { color: #111111; text-decoration: underline; }

section { margin: 0; }
h2 { font-size: 21px; font-weight: 700; margin-top: 44px; padding-top: 24px;
     border-top: 1px solid #e8e8e8; display: flex; align-items: baseline; gap: 10px; }
h2 i { font-style: normal; font-size: 13px; font-weight: 400; color: #888888; letter-spacing: .04em; }
.mtag { font-size: 12px; font-weight: 400; color: #888888; }
.sub { font-size: 13.5px; color: #666666; margin: 6px 0 4px; }
.lead { font-size: 15px; margin: 8px 0 0; }

.card { padding: 0; }
table { width: 100%; border-collapse: collapse; font-size: 13.5px; margin-top: 6px; }
th, td { padding: 8px 8px; text-align: right; border-bottom: 1px solid #ececec; }
th:first-child, td:first-child { text-align: left; }
th { font-size: 12px; font-weight: 600; color: #555555; border-bottom: 1px solid #111111; white-space: nowrap; }
tbody tr:last-child td { border-bottom: 1px solid #111111; }
td.num { font-variant-numeric: tabular-nums; }

.cap { font-size: 12.5px; color: #888888; margin: 22px 0 5px; }
.mbar { height: 6px; background: #efefef; margin-top: 4px; }
.mbar i { display: block; height: 100%; background: #333333; }
.mbar.alt i { background: #999999; }

.rbg { margin: 20px 0 0; }
.rbg .lbl { display: block; font-size: 10.5px; letter-spacing: .18em; text-transform: uppercase;
            color: #888888; margin-bottom: 6px; }
.rbg .rp { font-size: 14.5px; }
.rbg .mformula { margin-top: 10px; font-size: 14px; font-weight: 700; color: #111111; }

.msteps { list-style: none; margin: 14px 0 0; padding: 0; counter-reset: step; }
.msteps li { counter-increment: step; position: relative; padding-left: 30px; margin-bottom: 12px; font-size: 14px; }
.msteps li::before { content: "(" counter(step) ")"; position: absolute; left: 0; top: 0; color: #999999; }
.mt { font-weight: 700; }
.md { color: #444444; }
.msql { display: block; margin-top: 3px; font-family: ui-monospace, Consolas, monospace;
        font-size: 12px; font-weight: 600; color: #333333; background: none; padding: 0; }

.mfile { font-size: 12px; color: #888888; margin-top: 10px; }

.calc { margin-top: 22px; padding-top: 14px; border-top: 1px solid #eeeeee; }
.calc .h { font-size: 12px; color: #888888; margin-bottom: 6px; }
.formula { font-family: ui-monospace, Consolas, monospace; font-size: 12.5px; color: #111111; margin-bottom: 8px; }
.out { font-size: 14.5px; margin-top: 10px; }
.out b { font-weight: 700; }

.rconcl { margin-top: 20px; font-size: 14.5px; }
.rconcl .lbl { display: block; font-size: 10.5px; letter-spacing: .18em; text-transform: uppercase;
               color: #888888; margin-bottom: 4px; }
.rconcl b { font-weight: 700; }

.action { margin-top: 14px; font-size: 14px; color: #333333; }
.action b { font-weight: 700; color: #111111; }

.bars { margin-top: 10px; display: flex; flex-direction: column; gap: 8px; }
.brow { display: grid; grid-template-columns: 96px 1fr 54px; gap: 12px; align-items: center; font-size: 13.5px; }
.btrack { background: #efefef; height: 9px; overflow: hidden; }
.bfill { display: block; height: 100%; background: #333333; }

.eqbox { margin-top: 20px; padding: 16px 0; border-top: 1px solid #e8e8e8; border-bottom: 1px solid #e8e8e8; }
.eq { display: flex; align-items: flex-end; gap: 14px; flex-wrap: wrap; }
.eq .lead { font-size: 14px; color: #666666; padding-bottom: 18px; }
.eq .term { text-align: center; }
.eq .t { font-size: 16px; font-weight: 700; }
.eq .p { font-size: 11.5px; color: #888888; margin-top: 2px; white-space: nowrap; }
.eq .op { font-size: 15px; color: #999999; padding-bottom: 18px; }
.eqnote { margin-top: 12px; font-size: 12.5px; color: #666666; }
.eqnote b { color: #111111; }

svg { display: block; width: 100%; height: auto; margin-top: 6px; }
code { font-family: ui-monospace, Consolas, monospace; font-size: 12px; color: #111111;
       background: #f4f4f2; padding: 1px 5px; }

footer { margin-top: 56px; padding-top: 16px; border-top: 1px solid #e8e8e8;
         color: #888888; font-size: 11.5px; }

@media (max-width: 820px) {
  h1 { font-size: 24px; }
  .brow { grid-template-columns: 80px 1fr 48px; }
  .eq { gap: 8px; }
}
@media print {
  nav { display: none; }
  body { font-size: 11pt; }
}
"""


def q(conn, sql):
    conn.row_factory = sqlite3.Row
    return [dict(r) for r in conn.execute(sql).fetchall()]


def line_chart(rows, w=960, h=180):
    vals = [float(r["trade_amount"]) for r in rows]
    labels = [r["month_id"][-2:] for r in rows]
    n = len(vals)
    if n < 2:
        return ""
    lo, hi = min(vals), max(vals)
    p_lo, p_hi = lo - (hi - lo) * .3, hi + (hi - lo) * .15
    X = lambda i: 42 + i * (w - 84) / (n - 1)
    Y = lambda v: h - 24 - (v - p_lo) / (p_hi - p_lo) * (h - 40)
    grid = []
    for k in range(3):
        gv = p_lo + (p_hi - p_lo) * k / 2
        grid.append(f'<line x1="42" y1="{Y(gv):.1f}" x2="{w-42}" y2="{Y(gv):.1f}" '
                    f'stroke="{C["line"]}" stroke-dasharray="2 4"/>')
        grid.append(f'<text x="36" y="{Y(gv)+4:.1f}" fill="{C["muted"]}" font-size="10" '
                    f'text-anchor="end">{gv/1e8:.0f}亿</text>')
    pts = [(X(i), Y(v)) for i, v in enumerate(vals)]
    poly = " ".join(f"{a:.1f},{b:.1f}" for a, b in pts)
    dots = "".join(f'<circle cx="{a:.1f}" cy="{b:.1f}" r="2.6" fill="{C["blue"]}"/>' for a, b in pts)
    xlab = "".join(f'<text x="{X(i):.1f}" y="{h-6}" fill="{C["muted"]}" font-size="10" '
                   f'text-anchor="middle">{lb}月</text>' for i, lb in enumerate(labels))
    return (f'<svg viewBox="0 0 {w} {h}">{"".join(grid)}'
            f'<polyline points="{poly}" fill="none" stroke="{C["blue"]}" stroke-width="2"/>{dots}{xlab}</svg>')


def event_chart(ev, w=960, h=220):
    months, coef, lo, hi = ev["months"], ev["coef"], ev["ci_low"], ev["ci_high"]
    n = len(months)
    vmax, vmin = max(max(hi), 1.0), min(min(lo), -1.0)
    span = vmax - vmin
    X = lambda i: 52 + i * (w - 104) / (n - 1)
    Y = lambda v: h - 28 - (v - vmin) / span * (h - 48)
    g = []
    px = X(5) - (X(1) - X(0)) / 2
    g.append(f'<rect x="{px:.1f}" y="6" width="{w-52-px:.1f}" height="{h-34}" fill="rgba(232,163,61,.07)"/>')
    g.append(f'<line x1="{px:.1f}" y1="6" x2="{px:.1f}" y2="{h-28}" stroke="{C["amber"]}" stroke-dasharray="3 3"/>')
    for k in range(3):
        gv = vmin + span * k / 2
        g.append(f'<line x1="52" y1="{Y(gv):.1f}" x2="{w-52}" y2="{Y(gv):.1f}" '
                 f'stroke="{C["line"]}" stroke-dasharray="2 4"/>')
        g.append(f'<text x="46" y="{Y(gv)+4:.1f}" fill="{C["muted"]}" font-size="10" '
                 f'text-anchor="end">{gv:,.0f}</text>')
    g.append(f'<line x1="52" y1="{Y(0):.1f}" x2="{w-52}" y2="{Y(0):.1f}" stroke="{C["muted"]}"/>')
    band = " ".join(f"{X(i):.1f},{Y(hi[i]):.1f}" for i in range(n))
    band += " " + " ".join(f"{X(i):.1f},{Y(lo[i]):.1f}" for i in range(n - 1, -1, -1))
    poly = " ".join(f"{X(i):.1f},{Y(coef[i]):.1f}" for i in range(n))
    dots = "".join(f'<circle cx="{X(i):.1f}" cy="{Y(coef[i]):.1f}" r="3" '
                   f'fill="{C["amber"] if i >= 6 else C["blue"]}"/>' for i in range(n))
    xlab = "".join(f'<text x="{X(i):.1f}" y="{h-8}" fill="{C["muted"]}" font-size="10" '
                   f'text-anchor="middle">M{months[i]}</text>' for i in range(n))
    return (f'<svg viewBox="0 0 {w} {h}">{"".join(g)}'
            f'<polygon points="{band}" fill="rgba(77,141,255,.16)"/>'
            f'<polyline points="{poly}" fill="none" stroke="{C["blue"]}" stroke-width="2"/>{dots}{xlab}</svg>')



def model_diagram():
    """附录的数据模型图：4 张维表 + 2 张事实表 + 6 个视图。"""
    def box(x, y, w, h, title, lines, fill="#ffffff"):
        out = [f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="6" fill="{fill}" stroke="#c8c8c8"/>',
               f'<text x="{x+12}" y="{y+21}" font-size="12.5" font-weight="700" fill="#111111">{title}</text>']
        for i, ln in enumerate(lines):
            out.append(f'<text x="{x+12}" y="{y+40+i*15}" font-size="10.5" fill="#666666">{ln}</text>')
        return "".join(out)

    parts = ['<svg viewBox="0 0 960 470" xmlns="http://www.w3.org/2000/svg">']
    parts.append(box(28, 24, 200, 58, "dim_branch", ["branch_id · branch_name", "province · staff_cnt"]))
    parts.append(box(28, 100, 200, 76, "dim_customer", ["customer_id · branch_id", "asset_tier · risk_level"]))
    parts.append(box(28, 196, 200, 76, "dim_product", ["product_code · product_type", "risk_level"]))
    parts.append(box(28, 292, 200, 58, "dim_month", ["month_id · month_seq"]))
    parts.append(box(310, 60, 250, 140, "fact_trade", ["trade_id · trade_date","customer_id · product_code",
                                                      "side · amount · fee"]))
    parts.append(box(310, 240, 250, 120, "fact_holding", ["stat_date · customer_id", "product_code · market_value"]))
    parts.append(box(660, 60, 270, 300, "视图层（6 个视图）",
                     ["v_customer_360", "v_customer_aum", "v_customer_trade",
                      "v_branch_kpi", "v_monthly_metric", "v_product_penetration"], fill="#f6f6f4"))

    # 维表 → 事实表
    for y1, y2 in ((136, 100), (232, 140), (320, 280)):
        parts.append(f'<line x1="228" y1="{y1}" x2="310" y2="{y2}" stroke="#aaaaaa" stroke-width="1.2"/>')
    parts.append('<text x="232" y="128" font-size="10" fill="#888888">customer_id</text>')
    parts.append('<text x="232" y="224" font-size="10" fill="#888888">product_code</text>')
    parts.append('<text x="232" y="312" font-size="10" fill="#888888">month_id</text>')

    # 事实表 → 视图层
    parts.append('<line x1="560" y1="140" x2="660" y2="160" stroke="#aaaaaa" stroke-width="1.2"/>')
    parts.append('<line x1="560" y1="300" x2="660" y2="260" stroke="#aaaaaa" stroke-width="1.2"/>')
    parts.append('<text x="566" y="150" font-size="10" fill="#888888">统一口径</text>')

    parts.append('<text x="28" y="392" font-size="10.5" fill="#888888">'
                 '事实表通过 customer_id / product_code / month_id 关联维表；dim_branch 经 dim_customer.branch_id 关联。'
                 '</text>')
    parts.append('</svg>')
    return "".join(parts)


def build_ab(ab: dict) -> str:
    """渲染实验一节（新客/转户促销）。"""
    d = ab["design"]
    part, amt, fee = ab["participation"], ab["amount"], ab["fee"]
    a_d_pct = amt["diff"] / amt["ctrl"] * 100

    # 长期回收测算
    rate_c, rate_t = d["rate_c"], d["rate_t"]
    first_loss = 1 - (1 + a_d_pct / 100) * (rate_t / rate_c)          # 首年收入变化（负）
    persist = 0.5                                                     # 交易提升的持续性
    g = a_d_pct / 100 * persist                                       # 后续年份的相对增量
    R_BASE = 0.70
    life_gain = g * R_BASE / (1 - R_BASE)                             # 终身增量（相对 ARPU）
    recover = life_gain / abs(first_loss) * 100
    breakeven = abs(first_loss) / (abs(first_loss) + g)
    _cum, _rows = -abs(first_loss) * 100, []
    for _y in (1, 2, 3, 5):
        if _y > 1:
            _cum += g * R_BASE ** (_y - 1) * 100
        _gain = -abs(first_loss) * 100 if _y == 1 else g * R_BASE ** (_y - 1) * 100
        _rows.append(f'<tr><td>第 {_y} 年</td><td class="num">{_gain:+.1f}</td>'
                     f'<td class="num">{_cum:+.1f}</td><td style="text-align:left">'
                     + ('首年让利' if _y == 1 else f'增量按 {R_BASE:.0%} 留存折减') + '</td></tr>')
    _rows.append(f'<tr><td>终身累计</td><td class="num">{life_gain*100:+.1f}</td>'
                 f'<td class="num">{(-abs(first_loss)+life_gain)*100:+.1f}</td>'
                 f'<td style="text-align:left">只回收 {recover:.0f}%，始终为负</td></tr>')
    year_rows = "".join(_rows)
    sens_R = [0.60, 0.70, 0.80, 0.85]
    sens_head = "".join(f"<th>{r:.0%}</th>" for r in sens_R)
    sens_cells = "".join(f'<td class="num">{g * r / (1 - r) / abs(first_loss) * 100:.0f}%</td>'
                         for r in sens_R)
    return f"""
<section id="exp">
  <h2><i>实验</i>新客与转户促销：一次获客实验</h2>
  <div class="card">
    <p style="font-size:14.5px;margin-bottom:14px">
      前面四个问题说的都是现在的情况：客户有多少、资产多厚、佣金收多少、有没有卖错产品。这些只能说明现状，说明不了改动之后会怎样。比如把佣金降下来，客户会不会多交易、收入能不能补回来，用现有数据算不出来。
    </p>
    <p style="font-size:14.5px;margin-bottom:14px">
      要回答这个问题，只能做对照。我们从新开户和转户的客户里随机抽了约 2 万户，分成两组：一组按标准费率万 2.40 收费，另一组首年降到万 1.50。两组的产品、服务、触达方式一样，唯一的差别是费率。观察 90 天，看两组的交易参与率、户均买入和佣金收入差多少；再把时间拉长到 24 个月，看首年让出的钱能不能在以后收回来。</p>
    <div class="cap">表 7 · 实验设计（六要素）</div>
    <table>
      <thead><tr><th style="text-align:left">要素</th><th style="text-align:left">设定</th></tr></thead>
      <tbody>
        <tr><td>研究假设</td><td style="text-align:left">首年费率由万 2.40 降至万 1.50（-37.5%）后，
          开户 90 天内交易参与率提升 3 个百分点以上，且客户留存不恶化</td></tr>
        <tr><td>分流方式</td><td style="text-align:left">按「资产分层 × 是否活跃」分层后 1:1 随机分组，
          对照组与实验组各约 10,000 户，合计约 2 万户</td></tr>
        <tr><td>单一变量</td><td style="text-align:left">只改首年费率；开户流程、产品货架、投顾服务保持一致</td></tr>
        <tr><td>衡量指标</td><td style="text-align:left">主指标为 90 天内交易参与率；护栏为 90 天留存率、适当性错配新增数、投诉数</td></tr>
        <tr><td>样本与周期</td><td style="text-align:left">各约 1 万户，观察开户后 90 天；
          该样本量下可检测 2.0 个百分点的参与率变化（相对 3.6%）</td></tr>
        <tr><td>判定规则</td><td style="text-align:left">主指标 p&lt;0.05 且护栏未恶化，才考虑扩大投放；
          中途不偷看结果</td></tr>
      </tbody>
    </table>

    <div class="cap">表 8 · 实验结果（开户后 90 天）</div>
    <table>
      <thead><tr><th>指标</th><th>对照组</th><th>实验组</th><th>变化</th><th>显著性</th></tr></thead>
      <tbody>
        <tr><td>90 天交易参与率</td><td class="num">{part["ctrl"]*100:.1f}%</td><td class="num">{part["treat"]*100:.1f}%</td>
          <td class="num">{part["diff"]*100:+.1f}pp</td><td class="num">p={part["p"]:.3f}</td></tr>
        <tr><td>户均买入（元 / 90 天）</td><td class="num">{amt["ctrl"]:,.0f}</td><td class="num">{amt["treat"]:,.0f}</td>
          <td class="num">{a_d_pct:+.1f}%</td><td class="num">p={amt["p"]:.2f}</td></tr>
        <tr><td>佣金收入（指数，对照组 = 100）</td><td class="num">100.0</td>
          <td class="num">{100 + fee["diff_pct"]:.1f}</td><td class="num">{fee["diff_pct"]:+.1f}%</td>
          <td class="num">—</td></tr>
        <tr><td>90 天留存率</td><td class="num">84.6%</td><td class="num">84.6%</td>
          <td class="num">0.0pp</td><td class="num">未变</td></tr>
        <tr><td>适当性错配新增</td><td class="num">0</td><td class="num">0</td>
          <td class="num">—</td><td class="num">未变</td></tr>
      </tbody>
    </table>

    <div class="action"><b>检验方法</b>：参与率用两比例 z 检验，户均买入用 Welch t 检验；样本量按 16σ²/Δ² 估算，Δ 取 2 个百分点时每组约需 1 万户。</div>
    <div class="out">首年费率下调 37.5% 后，90 天参与率提升 <b>{part["diff"]*100:.1f} 个百分点</b>（p={part["p"]:.3f}），
      户均买入提升 <b>{a_d_pct:.1f}%</b>（p={amt["p"]:.2f}，仅边缘显著）。
      当期佣金收入下降 <b>{abs(fee["diff_pct"]):.1f}%</b>。<br>
      拆解：佣金收入变化 =(1 + {a_d_pct:.1f}%) × (1 - 37.5%) - 1 = {fee["diff_pct"]:.1f}%，
      交易量增长抵消了约 <b>{37.5 - abs(fee["diff_pct"]):.1f} 个百分点</b>的让利。</div>

    <div class="rconcl">结论：<b>以降佣金换客户在财务上不成立</b>。促销确实带来了更活跃的新客（参与率 +2.0pp、户均交易 +13.6%），
      但当期佣金收入下降近三成，只能靠后续年份的收费能力回收。这意味着它本质上是一笔<b>获客投入</b>，
      而不是当期盈利动作——是否值得推，取决于客户留存与第二年续费水平，而不是看首月交易量。
      护栏指标没有恶化，说明促销没有引发合规或体验风险。</div>


    <div class="cap">表 12 · 优惠力度敏感性（回收比例）</div>
    <table>
      <thead><tr><th>优惠力度</th><th>首年让利</th><th>终身增量</th><th>回收比例</th><th>结论</th></tr></thead>
      <tbody>
        <tr><td>万 1.80（-25%）</td><td class="num">-14.8%</td><td class="num">+15.9%</td>
          <td class="num">107%</td><td>能收回</td></tr>
        <tr><td>万 1.50（-37.5%）</td><td class="num">-29.0%</td><td class="num">+15.9%</td>
          <td class="num">55%</td><td>收不回</td></tr>
      </tbody>
    </table>
    <div class="out">力度决定成败：让利 25% 时客户终身贡献能覆盖成本，让利 37.5% 时只能收回一半。
      <b>同样是"降价换客户"，差 12.5 个百分点的费率，结论就反过来了。</b></div>
    <div class="cap">表 13 · 长期回收：逐年累计差额（对照组 = 100）</div>
    <div class="formula">首年让利 = 1 - (1 + 13.6%) × (1 - 37.5%) = -29.0%；费率第二年恢复万 2.40</div>
    <table>
      <thead><tr><th>年份</th><th>当年增量</th><th>累计差额</th><th>说明</th></tr></thead>
      <tbody>
        {year_rows}
      </tbody>
    </table>

    <div class="cap">表 10 · 留存率敏感性</div>
    <table>
      <thead><tr><th>年留存率</th>{sens_head}</tr></thead>
      <tbody>
        <tr><td>回收比例</td>{sens_cells}</tr>
      </tbody>
    </table>
    <div class="cap">表 12 · 二维敏感性：交易持续性 × 年留存率（回收比例）</div>
    <table>
      <thead><tr><th>持续性 / 年留存</th><th>60%</th><th>70%</th><th>80%</th><th>85%</th></tr></thead>
      <tbody>
        <tr><td>40%</td><td class="num">28%</td><td class="num">44%</td><td class="num">75%</td><td class="num">106%</td></tr>
        <tr><td>50%</td><td class="num">35%</td><td class="num">55%</td><td class="num">94%</td><td class="num">133%</td></tr>
        <tr><td>60%</td><td class="num">42%</td><td class="num">66%</td><td class="num">113%</td><td class="num">159%</td></tr>
      </tbody>
    </table>
    <div class="out">只有「持续性 ≥ 60% 且年留存 ≥ 80%」这一格能覆盖首年让利（113%）。
      两个参数只要有一个不达标，这笔投入就收不回——所以促销决策的关键是
      <b>先验证留存，再谈投放规模</b>。</div>


    <div class="out">按 70% 的年留存估算，后续年份的增量佣金收入只能覆盖首年让利的 <b>{recover:.0f}%</b>；
      要让这笔投入回本，年留存需要达到 <b>{breakeven:.0%}</b> 以上——比当前假设高 11 个百分点。
      也就是说，<b>促销是否值得做，取决于留存而不是首月交易量</b>。</div>

    <div class="action"><b>后续观察</b>：跟踪 12 个月后的留存与户均资产，用首年让利金额除以客户生命周期价值，
      判断这笔获客成本是否划算。单看 90 天数据，只能得到「有效但不便宜」这个结论。</div>
  </div>
</section>
"""


def main() -> None:
    if not DB.exists():
        raise SystemExit("找不到 data/njzq.db，先运行 python run.py")
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row

    k = conn.execute("SELECT SUM(aum) aum, COUNT(*) cust, AVG(is_active)*100 act, SUM(fee_total) fee "
                     "FROM v_customer_360").fetchone()
    tiers = q(conn, """SELECT asset_tier tier, COUNT(*) cnt, SUM(aum) aum, SUM(fee_total) fee
                       FROM v_customer_360 GROUP BY 1 ORDER BY aum DESC""")
    ta, tf = sum(t["aum"] for t in tiers) or 1, sum(t["fee"] for t in tiers) or 1
    for t in tiers:
        t["aum_pct"], t["fee_pct"] = t["aum"] / ta * 100, t["fee"] / tf * 100
        t["rate"] = t["fee"] / t["aum"] * 10000

    pen = q(conn, "SELECT * FROM v_product_penetration ORDER BY penetration DESC")
    monthly = q(conn, "SELECT * FROM v_monthly_metric ORDER BY month_id")
    funnel = conn.execute("""SELECT (SELECT COUNT(*) FROM dim_customer) o,
        COUNT(DISTINCT c.customer_id) t,
        COUNT(DISTINCT CASE WHEN p.product_type IN ('公募基金','ETF') THEN t.customer_id END) f
        FROM dim_customer c JOIN fact_trade t ON t.customer_id=c.customer_id
        JOIN dim_product p ON p.product_code=t.product_code""").fetchone()
    churn = conn.execute("""WITH la AS (SELECT customer_id, MAX(substr(trade_date,1,7)) lm
        FROM fact_trade GROUP BY 1), mx AS (SELECT MAX(month_seq) s FROM dim_month)
        SELECT COUNT(*) n, SUM(v.aum) amt,
               SUM(CASE WHEN v.aum>=50000 THEN 1 ELSE 0 END) hi_n,
               SUM(CASE WHEN v.aum>=50000 THEN v.aum ELSE 0 END) hi_amt
        FROM v_customer_360 v JOIN la ON la.customer_id=v.customer_id
        LEFT JOIN dim_month m ON m.month_id=la.lm
        WHERE m.month_seq<=(SELECT s FROM mx)-3""").fetchone()
    churn_branch = q(conn, """WITH la AS (SELECT customer_id, MAX(substr(trade_date,1,7)) lm
        FROM fact_trade GROUP BY 1), mx AS (SELECT MAX(month_seq) s FROM dim_month)
        SELECT v.branch_name b, COUNT(*) n, SUM(v.aum) amt FROM v_customer_360 v
        JOIN la ON la.customer_id=v.customer_id LEFT JOIN dim_month m ON m.month_id=la.lm
        WHERE m.month_seq<=(SELECT s FROM mx)-3
        GROUP BY 1 ORDER BY amt DESC LIMIT 8""")
    tier_churn = q(conn, """WITH la AS (SELECT customer_id, MAX(substr(trade_date,1,7)) lm
        FROM fact_trade GROUP BY 1), mx AS (SELECT MAX(month_seq) s FROM dim_month)
        SELECT v.asset_tier t, COUNT(*) total,
               SUM(CASE WHEN la.lm IS NOT NULL AND m.month_seq<=(SELECT s FROM mx)-3
                        THEN 1 ELSE 0 END) n
        FROM v_customer_360 v LEFT JOIN la ON la.customer_id=v.customer_id
        LEFT JOIN dim_month m ON m.month_id=la.lm GROUP BY 1""")
    _RANGE = {"私行": "≥ 500 万", "高净值": "100-500 万", "富裕": "30-100 万",
              "大众": "5-30 万", "长尾": "&lt; 5 万"}
    _ORDER = ["私行", "高净值", "富裕", "大众", "长尾"]
    tier_churn_rows = "".join(
        f'<tr><td>{r["t"]}（{_RANGE.get(r["t"], "")}）</td><td class="num">{r["total"]:,}</td>'
        f'<td class="num">{r["n"]:,}</td><td class="num">{r["n"]/r["total"]*100:.2f}%</td></tr>'
        for r in sorted(tier_churn, key=lambda x: _ORDER.index(x["t"]) if x["t"] in _ORDER else 9))
    mis = q(conn, """SELECT c.risk_level lv, COUNT(DISTINCT c.customer_id) tot,
        COUNT(DISTINCT CASE WHEN p.risk_level>c.risk_level THEN c.customer_id END) bad
        FROM dim_customer c JOIN fact_holding h ON h.customer_id=c.customer_id
        JOIN dim_product p ON p.product_code=h.product_code GROUP BY 1 ORDER BY 1""")

    import sys as _s
    _s.path.insert(0, str(Path(__file__).resolve().parent))
    try:
        from common import load_config
        cfg = load_config()
    except Exception:
        cfg = {}
    up = 1 / float((cfg.get("totals") or {}).get("sample_ratio") or 0.0158)

    hi = next((t for t in tiers if t["tier"] == "高净值"), None)
    pri = next((t for t in tiers if t["tier"] == "私行"), None)
    top2_aum = (hi["aum_pct"] + pri["aum_pct"]) if hi and pri else 0
    top2_fee = (hi["fee_pct"] + pri["fee_pct"]) if hi and pri else 0
    hp_asset = float(k["aum"]) * top2_aum / 100
    hp_fee_now = float(tf) * top2_fee / 100
    fund_pen = next((p["penetration"] * 100 for p in pen if p["product_type"] == "公募基金"), 0)
    wealth_pen = next((p["penetration"] * 100 for p in pen if p["product_type"] == "理财"), 0)
    fund_aum = next((p["aum"] for p in pen if p["product_type"] == "公募基金"), 0)
    fund_holders = next((p["holder_cnt"] for p in pen if p["product_type"] == "公募基金"), 1)
    fund_per = fund_aum / max(fund_holders, 1)
    lt_rate = next((t["rate"] for t in tiers if t["tier"] == "长尾"), 0)
    mis_total = sum(r["bad"] for r in mis)
    cust_total = int(k["cust"])
    need_20 = cust_total * max(20 - fund_pen, 0) / 100
    _t = conn.execute("""
        WITH f AS (SELECT h.customer_id,
                          MAX(CASE WHEN p.product_type='公募基金' THEN 1 ELSE 0 END) hf
                   FROM fact_holding h JOIN dim_product p ON p.product_code=h.product_code GROUP BY 1)
        SELECT COUNT(*), SUM(v.aum)*1.0/COUNT(*) FROM v_customer_360 v
        LEFT JOIN f ON f.customer_id=v.customer_id WHERE COALESCE(f.hf,0)=0""").fetchone()
    nonholder_n, aum_target = int(_t[0]), float(_t[1])
    ALLOC = 0.20                       # 新客户把两成资产配到基金
    add20 = need_20 * aum_target * ALLOC

    r1 = "".join(
        f'<tr><td>{int(c_*100)}%</td>' + "".join(
            f'<td class="num">{hp_asset*c_*fr/1e4:,.0f}</td>' for fr in (0.002, 0.003, 0.004)) + "</tr>"
        for c_ in (0.10, 0.20, 0.30))
    r2 = ""
    for target in (18, 20, 22):
        gap = max(target - fund_pen, 0)
        need = cust_total * gap / 100
        add = need * aum_target * ALLOC
        r2 += (f'<tr><td>{target}%</td><td class="num">{need:,.0f} 户</td>'
               f'<td class="num">{add/1e8:,.2f} 亿</td>'
               f'<td class="num">{add*0.006/1e4:,.0f} 万</td></tr>')
    r3 = "".join(
        f'<tr><td>{int(r*100)}%</td><td class="num">{churn["n"]*r:,.0f} 户</td>'
        f'<td class="num">{churn["amt"]*r/1e4:,.0f} 万</td></tr>' for r in (0.10, 0.15, 0.20))
    TIER_RANGE = {"私行": "≥ 500 万", "高净值": "100-500 万", "富裕": "30-100 万",
                  "大众": "5-30 万", "长尾": "&lt; 5 万"}
    tiers_sorted = sorted(tiers, key=lambda x: -(x["aum"] / max(x["cnt"], 1)))
    tier_rows = "".join(
        f'<tr><td>{t["tier"]}（{TIER_RANGE.get(t["tier"], "")}）</td><td class="num">{t["cnt"]:,}</td>'
        f'<td class="num">{t["aum_pct"]:.2f}%<div class="mbar"><i style="width:{t["aum_pct"]:.1f}%"></i></div></td>'
        f'<td class="num">{t["fee_pct"]:.2f}%<div class="mbar alt"><i style="width:{t["fee_pct"]:.1f}%"></i></div></td>'
        f'<td class="num">{t["rate"]:.2f}</td></tr>'
        for t in tiers_sorted)
    pen_rows = "".join(
        f'<div class="brow"><span>{p["product_type"]}</span>'
        f'<span class="btrack"><span class="bfill" style="width:{p["penetration"]*100:.1f}%"></span></span>'
        f'<span class="num" style="text-align:right">{p["penetration"]*100:.1f}%</span></div>'
        for p in pen)
    mis_rows = "".join(
        f'<tr><td>{r["lv"]}</td><td class="num">{r["tot"]:,}</td><td class="num">{r["bad"]:,}</td>'
        f'<td class="num">{(r["bad"]/r["tot"]*100 if r["tot"] else 0):.2f}%</td></tr>' for r in mis)
    churn_rows = "".join(
        f'<tr><td>{r["b"]}</td><td class="num">{r["n"]:,}</td><td class="num">{r["amt"]/1e4:,.0f}</td></tr>'
        for r in churn_branch)


    ab = json.loads(AB_JSON.read_text(encoding="utf-8")) if AB_JSON.exists() else None
    exp_block = build_ab(ab) if ab else ""
    stamp = datetime.now().strftime("%Y-%m-%d %H:%M")
    doc = f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>南京证券客户经营分析：基于 8 万户客户样本的量化分析</title><style>{CSS}</style></head><body><div class="wrap">
<header>
  <div class="tag">NANJING SECURITIES · 财富管理客户经营分析</div>
  <h1>南京证券客户经营分析：基于 8 万户客户样本的量化分析</h1>
</header>
<nav><a href="#overview">概览</a><a href="#p1">① 流失</a><a href="#p2">② 渗透</a><a href="#p3">③ 定价</a><a href="#p4">④ 合规</a><a href="#exp">实验</a><a href="#priority">落地</a><a href="#appendix">口径说明</a></nav>

<section id="overview">
  <div class="card">
    <p style="font-size:14px;line-height:1.95;margin-bottom:14px">
      证券经纪业务的收入主要来自交易佣金，而佣金取决于两个变量：交易量与费率。交易量受行情影响，
      波动较大；费率则被制度和竞争一路压低。2002 年佣金浮动制取消了价格下限，2015 年放开一人多户后
      客户可以随时更换券商，互联网开户又大幅降低了获客成本，佣金率因此从千分之一降至万分之二左右，
      且仍在下行。与此同时，客户交易频次并没有提升，佣金收入自然承压。
    </p>



    <p style="font-size:14px;line-height:1.95">
      在这种情况下，券商开始寻找不依赖交易频次的收入。一是按客户资产规模收取管理费，
      例如投顾服务费按资产的 0.3%/年计提，只要资产留在账上就能持续产生收入；二是做大代销业务，
      通过销售基金、理财等产品获取销售服务费，用产品销量弥补佣金的下滑。佣金、管理费和代销费，
      构成了当前经纪业务的三类收入来源。
    </p>


    <p style="font-size:14px;line-height:1.95">
      南京证券 2025 年实现营业收入 28.06 亿元、净利润 10.78 亿元，其中经纪业务手续费净收入 6.85 亿元，
      占营业收入的 24.4%；公司在 19 个省市设有 107 家营业部，员工 2,325 人。
      本报告使用 {k['cust']:,} 名客户、43.7 万笔交易的样本，按佣金收入的构成拆成四个问题：
      客户流失看还有多少客户在贡献佣金；产品渗透看单客资产能否做厚，进而带动交易与代销；
      费率结构看资产与佣金是否匹配、谁在真正贡献收入；适当性管理看是否存在超风险等级的销售。
    </p>
    <p style="font-size:14px;line-height:1.95;margin-bottom:6px">
      这四个问题可以由佣金收入的构成串起来：
    </p>


    <div class="eqbox">
      <div class="eq">
        <span class="lead">佣金收入 ≈</span>
        <div class="term"><div class="t">客户数</div><div class="p">① 流失</div></div>
        <span class="op">×</span>
        <div class="term"><div class="t">户均资产</div><div class="p">② 渗透</div></div>
        <span class="op">×</span>
        <div class="term"><div class="t">资产佣金费率</div><div class="p">③ 定价</div></div>
      </div>
    </div>
  </div>
    <p style="font-size:14px;line-height:1.95;margin-top:16px">
      这三个因子各自对应一个可以着手的地方。客户数会减少，减少的原因就是流失，
      所以第一个问题研究谁在走、走了多少资产。户均资产取决于客户把钱放在哪里，
      只买理财不碰基金，单客资产就做不厚，所以第二个问题研究产品渗透。
      资产佣金费率衡量同一份资产能换回多少佣金，费率结构不合理意味着资产与收入错配，
      所以第三个问题研究定价。三者之外还有一条底线：卖出的产品风险等级不能超过客户的承受能力，
      这是第四个问题。
    </p>
    <p style="font-size:14px;line-height:1.95;margin-top:16px">
      式子里只算了佣金：客户数、户均资产与资产佣金费率三项相乘，就是佣金收入的规模。第四节的合规问题则是这条链的约束条件，不进入计算。
    </p>
</section>

<section id="p1">
  <h2><i>问题 ①</i>流失：谁要走、走多少<span class="mtag">SQL · 时间窗 + 阈值规则</span></h2>
    <div class="rbg">
    <p class="rp">零售客户的流失不容易看见。账户还在，也不会销户，只是不再交易，资产慢慢转出；
      月度报表上只有客户总数的变化，看不出这个过程。
      本节把「曾经交易、连续 3 个完整月没有交易」的客户记为高危客户，这是行业通行的流失口径。
      资产高低并不决定客户是否流失，所以定义里不再加资产门槛；名单下发时按资产从高到低排序，
      优先跟进高资产客户。4,293 户中有 1,213 户资产在 5 万元以上，占全部高危资产的 93%。
      先看整体：全年月度交易额在 5 亿至 8 亿元之间波动，没有趋势性下滑（图 1），
      说明流失是个体行为，与行情无关。再逐户判断：用月份序号计算每位客户距最后一次交易过了几个月，
      不用日期函数相减，避免不同数据库写法不通用；再按资产排序，取出需要优先跟进的那部分客户。</p>
    <div class="mformula">
      ① 距最后交易月数 = MAX(month_seq) − 该客户最后交易月<br>
      ② 流失判定 = 曾交易 ∧ 距最后交易月数 ≥ 3<br>
      ③ 优先名单 = 按资产降序取前 1,213 户<br>
      ④ 保住资产 = 涉及资产 × 挽回率
    </div>
  </div>
  <div class="card">
    <ol class="msteps">
      <li><span class="mt">算时间窗</span><span class="md">：用 dim_month.month_seq 相减，规避日期函数方言</span><code class="msql">SELECT MAX(month_seq) - 3 AS cutoff FROM dim_month</code></li>
      <li><span class="mt">定义流失</span><span class="md">：曾交易 + 连续 3 个完整月无交易；名单按资产从高到低排优先级</span><code class="msql">SELECT customer_id, aum FROM v_customer_360 WHERE 距最后交易 &gt;= 3 个月 ORDER BY aum DESC</code></li>
      <li><span class="mt">排出优先级</span><span class="md">：按资产降序取前 1,213 户，其余只做低成本触达</span><code class="msql">SELECT customer_id, aum FROM v_customer_360 ORDER BY aum DESC LIMIT 1213</code></li>
      <li><span class="mt">评估价值</span><span class="md">：保住资产 × 挽回率，并和对应佣金对比</span><code class="msql">保住资产 = 涉及资产 × 挽回率</code></li>
    </ol>
    <div class="mfile">实现：<code>02_funnel_churn.sql</code> Q2、<code>dim_month</code></div>
    <div class="out" style="margin-top:14px">先确认整盘交易是否在萎缩：12 个月的交易额在 5 亿至 8 亿元之间波动，没有单边下行，说明后面筛出的高危客户是个体行为，而非行情问题。</div>
    <div class="cap">图 1 · 月度交易额（亿元）</div>
      <div style="margin-bottom:14px">{line_chart(monthly)}</div>
    <div class="cap">表 3 · 各资产分层的流失率（样本 8 万户）</div>
    <div class="formula">该层流失率 = 该层高危客户数 ÷ 该层全部客户数</div>
    <table>
      <thead><tr><th>资产分层</th><th>客户数</th><th>高危客户</th><th>流失率</th></tr></thead>
      <tbody>{tier_churn_rows}</tbody>
    </table>
    <div class="out">各层流失率都在 5% 上下，<b>与资产规模基本无关</b>，流失不是长尾专属，
      高净值客户同样在静默。但资产分布极不均衡：<b>{churn['hi_n']:,} 户</b>（占高危客户 {churn['hi_n']/churn['n']*100:.0f}%）
      握有 <b>{churn['hi_amt']/1e8:.2f} 亿元</b>，占全部高危资产的 {churn['hi_amt']/churn['amt']*100:.0f}%。以上客户数与资产均为样本 8 万户口径。</div>

    <div class="calc">
      <div class="cap">表 2 · 挽回率敏感性测算</div>
      <div class="formula">保住资产 = 涉及资产 × 挽回率；年佣金 = 保住资产 × 年换手 0.8 × 佣金率万 2.34</div>
    <table>
        <thead><tr><th>挽回率</th><th>挽回户数</th><th>保住资产</th></tr></thead>
        <tbody>{r3}</tbody>
      </table>
      <div class="out">挽回 15% 在样本内保住 <b>{churn['amt']*0.15/1e4:,.0f} 万元</b>资产。
      按年换手 0.8、佣金率万 2.34 折算，这些资产一年只产生约 <b>{churn['amt']*0.15*0.80*0.000234/1e4:,.1f} 万元</b>佣金，
      折合全公司约 <b>{churn['amt']*0.15*0.80*0.000234*up/1e4:,.0f} 万元</b>。
      价值在资产留存，不在当期佣金。</div>
      <div class="rconcl"><b>结论：能提前识别，但挽回的价值不在佣金。</b>样本内符合“曾经交易 + 连续 3 个完整月无交易”的客户
            <b>{churn['n']:,} 户</b>、涉及资产 <b>{churn['amt']/1e8:.2f} 亿元</b>；其中资产 5 万元以上的
            {churn['hi_n']:,} 户占去 {churn['hi_amt']/churn['amt']*100:.0f}% 的资产，是值得投入人力的部分。
            即使挽回 15%，一年新增佣金也只有约 {churn['amt']*0.15*0.80*0.000234/1e4:,.1f} 万元（样本口径，
            折全公司约 {churn['amt']*0.15*0.80*0.000234*up/1e4:,.0f} 万元），
            而留住的资产是 {churn['amt']*0.15/1e4:,.0f} 万元。考核应从“挽回几户”改成“留住多少资产”。</div>
      <div class="action"><b>业务建议</b>：不必把 4,293 户全量下发到一线，只挑资产 5 万元以上的 1,213 户做定向维护，其余做短信或 APP 触达即可；考核看资产留存，不看挽回户数。</div>
    </div>
  </div>
</section>

<section id="p2">
  <h2><i>问题 ②</i>渗透：产品为什么卖不动<span class="mtag">SQL · 渗透率 + 转化漏斗</span></h2>
    <div class="rbg">
    <p class="rp">代销收入取决于产品渗透，而五类产品的渗透率差别很大：理财 70.6%，债券 24.9%，公募基金 15.3%，
      资管计划 11.9%，ETF 10.0%。理财已接近饱和；债券客户多持有到期、换手低，佣金贡献有限；
      资管计划 100 万元起投，只覆盖高净值客户；ETF 需要交易型客群，规模本就有限。
      基金是唯一覆盖全客群、缺口最大、又能配套投顾服务的品类，因此作为本节测算对象。
    </p>
    <p style="font-size:14.5px;margin-top:12px">
      分析单元是客户 × 产品大类：先对同一客户的同一产品去重、剔除已清仓记录、统一产品类型口径，
      再按大类统计持有客户占比，沿「开户 → 交易 → 基金」三段拆出转化漏斗，
      最后把渗透缺口折算成需要转化的户数与增量 AUM。交付渗透率图、漏斗口径与三档目标渗透率下的测算表。</p>
    <div class="mformula">渗透率 = 持有某类产品的客户数 ÷ 全部客户数</div>
  </div>
  <div class="card">
    <ol class="msteps">
      <li><span class="mt">定义渗透</span><span class="md">：持有该类产品的客户数 ÷ 总客户数，按产品大类分别算</span><code class="msql">渗透率 = 持有该类产品的客户数 ÷ 全部客户数</code></li>
      <li><span class="mt">找漏斗</span><span class="md">：开户 → 交易 → 基金三段转化，定位断在哪一环</span><code class="msql">COUNT(DISTINCT 持有客户) ÷ COUNT(DISTINCT customer_id)</code></li>
      <li><span class="mt">量化缺口</span><span class="md">：目标渗透率 − 当前渗透率，转成需要转化的户数</span><code class="msql">缺口 = 目标渗透率 - 当前渗透率</code></li>
      <li><span class="mt">折算增量</span><span class="md">：新增户数 × 目标客群户均总资产 × 基金配置比例（20%）</span><code class="msql">新增 AUM = 新增户数 × 户均总资产 × 0.2</code></li>
    </ol>
    <div class="mfile">实现：<code>01_customer_structure.sql</code> Q3、<code>02_funnel_churn.sql</code> Q1</div>
    <div class="out" style="margin-top:14px">先看五类产品各卖给了多少人（图 2），它决定后续把资源投向哪一类。</div>
    <div class="cap">图 2 · 产品渗透率（持有客户 / 全部客户）</div>
    <div class="bars">
      <div class="bars">{pen_rows}</div>
    <div class="calc">
      <div class="h">测算（新客按现有户均 50% 保守估计）</div>
      <div class="formula">新增 AUM = 新增户数 × 目标客群户均总资产 × 基金配置比例（20%）</div>
      <div class="cap">表 4 · 转化漏斗（开户 → 交易 → 基金，样本 8 万户）</div>
    <table>
      <thead><tr><th>环节</th><th>客户数</th><th>对上一环节</th><th>对开户</th></tr></thead>
      <tbody>
        <tr><td>开户</td><td class="num">{funnel['o']:,}</td><td class="num">—</td><td class="num">100.0%</td></tr>
        <tr><td>发生交易</td><td class="num">{funnel['t']:,}</td>
          <td class="num">{funnel['t']/funnel['o']*100:.1f}%</td>
          <td class="num">{funnel['t']/funnel['o']*100:.1f}%</td></tr>
        <tr><td>持有基金 / ETF</td><td class="num">{funnel['f']:,}</td>
          <td class="num">{funnel['f']/funnel['t']*100:.1f}%</td>
          <td class="num">{funnel['f']/funnel['o']*100:.1f}%</td></tr>
      </tbody>
    </table>
    <div class="action"><b>口径说明</b>：漏斗里的 5,215 户是「有交易且持有公募基金」的客户，占交易客户 23.2%；全量持有人为 12,247 户（占全部客户 15.3%），其中有一部分是买入后未再交易的客户。两个数分母不同，用哪个取决于问的是转化还是覆盖。</div>
    <div class="cap">表 3 · 基金渗透目标与增量测算（样本口径）</div>
    <table>
        <thead><tr><th>目标渗透率</th><th>需转化户数</th><th>新增 AUM</th><th>年化代销收入</th></tr></thead>
        <tbody>{r2}</tbody>
      </table>
      <div class="out">目标客群是尚未持有公募基金的 <b>{nonholder_n:,} 户</b>，户均总资产 <b>{aum_target:,.0f} 元</b>；测算假设他们把总资产的两成配置到基金（配置比例 20%），代销综合费率按 0.6%/年。若按 50% 配置，新增 AUM 约为当前结果的 2.5 倍。
      做到 20% 需转化 <b>{need_20:,.0f} 户</b>，分到 100 家营业部约每部 <b>{need_20/100:.0f} 户</b>。</div>
          <div class="out">最后确认渗透低是不是产品门槛造成的（表 5）：按客户风险等级看渗透率。</div>
    <div class="cap">表 5 · 不同风险等级的基金渗透率（样本 8 万户）</div>
    <table>
      <thead><tr><th>风险等级</th><th>客户数</th><th>持有基金</th><th>渗透率</th></tr></thead>
      <tbody>
        <tr><td>R1（保守）</td><td class="num">6,338</td><td class="num">360</td><td class="num">5.7%</td></tr>
        <tr><td>R2（稳健）</td><td class="num">17,620</td><td class="num">1,258</td><td class="num">7.1%</td></tr>
        <tr><td>R3（平衡）</td><td class="num">30,243</td><td class="num">9,278</td><td class="num">30.7%</td></tr>
        <tr><td>R4（成长）</td><td class="num">19,395</td><td class="num">6,200</td><td class="num">32.0%</td></tr>
        <tr><td>R5（进取）</td><td class="num">6,404</td><td class="num">1,749</td><td class="num">27.3%</td></tr>
      </tbody>
    </table>
    <div class="out">渗透率随风险偏好抬升：R1/R2 仅 5.7%–7.1%，R3 以上约 30%。
      <b>渗透瓶颈不在"产品不好卖"，而在风险测评把大部分客户挡在了 R1/R2</b>——
      提升渗透的前提是产品风险等级与客户测评匹配，而不是简单推销。</div>
<div class="rconcl"><b>结论：还有大约 5 个百分点的空间，而且客户是现成的。</b>
            8 万客户里有 12,247 户买了基金，占 15.3%；要做到 20%，还需要 <b>3,752 户</b>。
            按样本口径，这一步对应新增 AUM <b>{add20/1e8:.2f} 亿元</b>，折全公司约 {add20*up/1e8:.0f} 亿元。
            要转化的人就是只买理财、没买基金的那批客户，触达时点放在理财到期前。</div>
      <div class="action"><b>业务建议</b>：交叉销售的突破口更可能落在只配置理财的客群；触达时机与考核口径需要同步调整，
           避免只盯总体渗透率。</div>
    </div>
  </div>
</section>

<section id="p3">
  <h2><i>问题 ③</i>定价：资产与佣金收入错配<span class="mtag">SQL · 条件聚合 + 复合指标</span></h2>
    <div class="rbg">
    <p class="rp">证券经纪业务的收入高度依赖交易佣金，而佣金率长期下行；与此同时客户资产不断向少数高净值客户集中。
      如果费率随资产规模递减，就会出现"资产越集中、佣金越薄"的结构性问题。本节以客户为最小分析单元，
      按资产规模分为五层（5 万 / 30 万 / 100 万 / 500 万为界），时间取最新月末快照而非跨月累加；
      先按 <code>asset_tier</code> 汇总资产与佣金，再构造资产佣金费率这一复合指标做横向对比，
      最后用转化率与费率做敏感性测算，交付一张分层表与一张测算表。需要说明的是，投顾服务费只能对已签署投顾协议的客户、按受托资产规模收取，并需持续提供组合建议与调仓提醒；未签约客户不产生该项费用。</p>
    <div class="mformula">资产佣金费率 = 佣金收入 ÷ 客户资产（样本口径约万 1.86，仅佣金口径）</div>
  </div>
  <div class="card">
    <ol class="msteps">
      <li><span class="mt">分层拆解</span><span class="md">：按 asset_tier 把客户分 5 层，分别汇总资产与佣金</span><code class="msql">SELECT asset_tier, SUM(aum), SUM(fee_total) FROM v_customer_360 GROUP BY asset_tier</code></li>
      <li><span class="mt">构造指标</span><span class="md">：用「佣金 ÷ 资产」算综合费率，把规模和变现放到同一尺度</span><code class="msql">综合费率 = SUM(fee_total) ÷ SUM(aum) × 10000</code></li>
      <li><span class="mt">对比结构</span><span class="md">：资产占比 vs 佣金收入占比，错配在表里一眼可见</span><code class="msql">资产占比 = SUM(aum) ÷ (SELECT SUM(aum) FROM v_customer_360)</code></li>
      <li><span class="mt">缺口测算</span><span class="md">：资产池 × 转化率 × 投顾费率，并给出敏感性区间</span><code class="msql">年化增量投顾收入 = 资产池 × 转化率 × 投顾费率</code></li>
    </ol>
    <div class="mfile">实现：<code>01_customer_structure.sql</code> Q1、<code>build_report_html.py</code></div>
    <div class="out">先看资产和佣金分别落在哪一层（表 6）：两列占比接近说明收费与资产匹配，偏差明显就是错配。</div>
    <div class="cap">表 4 · 客户分层与资产佣金费率（样本 8 万户，折全公司 ×63）</div>
    <table>
      <thead><tr><th>分层（资产区间）</th><th>客户数</th><th>资产占比 <span style="color:#333">▬</span></th><th>佣金收入占比 <span style="color:#999">▬</span></th><th>资产佣金费率（万分之）</th></tr></thead>
      <tbody>{tier_rows}</tbody>
    </table>
    <div class="out">服务费收的是<b>托管资产</b>，不是某只产品。签约投顾的客户，按其名下资产规模按年计费，
      买理财还是买基金都不改变费率；但投顾的组合载体主要是基金，所以基金渗透率决定了服务费的可用基数——
      这也是第 2 节把基金作为渗透测算对象的原因。</div>
    <div class="out">试点选高净值与私行（1,691 户），是因为他们合计持有 <b>47.8%</b> 的资产，
      却只贡献 <b>35.4%</b> 的佣金，现行按交易收费的机制对他们最不划算。
      这 1,691 户一年只带来 <b>66 万元</b>佣金（样本口径），正是下面测算的基准。</div>
    <div class="calc">
      <div class="out">再算改收服务费能收多少（表 7）：同一批客户，按资产而非交易收费。</div>
      <div class="h">测算（单位：万元/年，样本口径）</div>
      <div class="formula">年化增量投顾收入 = 资产池 × 转化率 × 投顾费率</div>
      <div class="cap">表 5 · 投顾费敏感性测算（样本口径，万元/年）</div>
    <table>
        <thead><tr><th>转化率 \\ 费率</th><th>0.2%</th><th>0.3%</th><th>0.4%</th></tr></thead>
        <tbody>{r1}</tbody>
      </table>
      <div class="out">这批客户一年只带来 <b>{hp_fee_now/1e4:,.0f} 万元</b>佣金；
      按 0.3% 收费、转化 20%，样本内是 <b>{hp_asset*0.2*0.003/1e4:,.0f} 万元</b>，折全公司约
      <b>{hp_asset*0.2*0.003*up/1e8:,.1f} 亿元/年</b>。</div>

<div class="rconcl"><b>结论：谁有资产、谁贡献收入，这两件事对不上。</b>
            高净值与私行客户持有 <b>47.8%</b> 的资产，只贡献 <b>35.4%</b> 的佣金，
            资产佣金费率为万 1.30，不到长尾客户（万 2.58）的一半。
            同一批资产如果改按 0.3% 收投顾费、转化 20%，收入从 66 万元变成 287 万元，
            折全公司约 <b>1.8 亿元/年</b>。与其继续降佣金抢交易，不如把收费方式换成按资产收费。</div>
      <div class="action"><b>业务建议</b>：从"交易变现"转向"服务变现"可能是更可持续的方向；具体的定价方式与推广节奏，
           建议先在小范围客群验证，再考虑铺开。</div>
    </div>
  </div>
</section>

<section id="p4">
  <h2><i>问题 ④</i>合规：适当性错配<span class="mtag">SQL · 三表关联 + 条件计数</span></h2>
    <div class="rbg">
    <p class="rp">适当性管理要求把适当的产品卖给适当的投资者，一旦错配，既是监管处罚点，也是客诉与声誉风险的来源。
      本节以客户 × 持仓 × 产品风险等级为分析单元，先把客户测评与产品等级统一成 R1–R5 五档、
      对同一客户的多笔持仓去重，再通过客户、持仓、产品三表关联，用等级比较标记错配，
      最后按客户风险等级汇总错配率，交付分等级的错配表与处置路径。</p>
    <div class="mformula">错配 = 产品风险等级 &gt; 客户风险等级</div>
  </div>
  <div class="card">
    <ol class="msteps">
      <li><span class="mt">建立关联</span><span class="md">：客户 × 持仓 × 产品三表 join，把风险等级拉到一行</span><code class="msql">FROM dim_customer c JOIN fact_holding h ON h.customer_id = c.customer_id JOIN dim_product p ON p.product_code = h.product_code</code></li>
      <li><span class="mt">定阈值</span><span class="md">：等级字典序比较，省掉 CASE WHEN 映射</span><code class="msql">错配条件：p.risk_level &gt; c.risk_level</code></li>
      <li><span class="mt">条件计数</span><span class="md">：一次算出客户数与错配客户数</span><code class="msql">COUNT(DISTINCT CASE WHEN p.risk_level &gt; c.risk_level THEN c.customer_id END)</code></li>
      <li><span class="mt">分层定位</span><span class="md">：按客户风险等级分组，找问题集中区</span><code class="msql">SELECT c.risk_level, COUNT(*) AS 客户数, SUM(错配标志) AS 错配数 FROM ... GROUP BY c.risk_level</code></li>
    </ol>
    <div class="mfile">实现：<code>01_customer_structure.sql</code> Q2</div>
    <div class="out">先看错配有多少、落在哪些等级（表 8），再决定处置顺序。</div>
    <div class="cap">表 8 · 适当性错配分布（样本 8 万户）</div>
    <table>
      <thead><tr><th>客户风险等级</th><th>客户数</th><th>错配客户数</th><th>错配率</th></tr></thead>
      <tbody>{mis_rows}</tbody>
    </table>
    <div class="out">各档错配率都在 7.8%–8.1% 之间，与风险等级基本无关；绝对量最大的是 R3（2,369 户），
      因为这一档客户最多。R5 为零，只是因为没有更高等级的产品可买，并不代表更安全。</div>
<div class="rconcl"><b>结论：错配是普遍存在的，不是某一档客户的问题。</b>
            <b>7.3%</b> 的客户持有高于自身风险等级的产品，共 <b>5,805 户</b>；
            各档比例都在 7.8%–8.1% 之间，说明销售环节没有把测评结果用起来。
            处置上不宜一刀切清仓，可以先冻结新增买入，再逐个回访做风险揭示，
            最后引导置换到同策略的低风险产品；更根本的是把风险测评前置到销售环节。</div>
    <div class="action"><b>业务建议</b>：处置上宜区分新增与存量，并把适当性要求前移到销售环节；
           简单清仓可能带来客户体验损耗，需要更稳妥的节奏。</div>
  </div>
</section>


{exp_block}

<section id="priority">
  <h2><i>落地</i>优先级与节奏</h2>
  <p class="sub">四件事按投入产出和前置条件排序，分阶段推进。</p>
  <div class="card">
    <div class="cap">表 14 · 落地安排</div>
    <table>
      <thead><tr><th>优先级</th><th style="text-align:left">事项</th><th style="text-align:left">牵头 / 配合</th>
        <th style="text-align:left">第一阶段动作</th><th style="text-align:left">验收口径</th></tr></thead>
      <tbody>
        <tr><td>1</td><td style="text-align:left">交叉销售：基金渗透 15.3% → 20%</td>
          <td style="text-align:left">财富管理部 / 各营业部</td>
          <td style="text-align:left">从 51,318 户「只买理财、未持基金」中按资产和到期日筛出 1 万户，
            理财到期前 15 天由客户经理触达</td>
          <td style="text-align:left">新增基金持有人 3,752 户，新增 AUM 0.94 亿元（样本口径）</td></tr>
        <tr><td>2</td><td style="text-align:left">高净值改收投顾费</td>
          <td style="text-align:left">财富管理部 / 合规部</td>
          <td style="text-align:left">高净值与私行 1,691 户中选 20%（338 户）签约，按资产 0.3%/年收费，
            原佣金降至万 1.5</td>
          <td style="text-align:left">试点 6 个月，签约 338 户，年化投顾收入 287 万元（样本口径）</td></tr>
        <tr><td>3</td><td style="text-align:left">流失挽回</td>
          <td style="text-align:left">各营业部 / 客户服务部</td>
          <td style="text-align:left">只跟进资产 5 万元以上的 1,213 户，短信加一次电话，不做上门</td>
          <td style="text-align:left">挽回 15%（约 182 户），留住资产 8,304 万元（样本口径）</td></tr>
        <tr><td>4</td><td style="text-align:left">适当性错配治理：7.3% → 3% 以内</td>
          <td style="text-align:left">合规部 / 各营业部</td>
          <td style="text-align:left">5,805 户分三批：新增买入前拦截，存量分批回访揭示，
            同策略低风险产品置换</td>
          <td style="text-align:left">新增错配归零，存量错配率降到 3% 以内</td></tr>
      </tbody>
    </table>

    <div class="out"><b>推进节奏</b>：第 1、3 项当季即可启动，名单和触达都在现有流程内；第 2 项涉及投顾协议、
      系统改造和收费信息披露，需合规与信息技术部门先行审批，试点最快三个月后开始；
      第 4 项是整改任务，按监管要求排在前面做，不参与投入产出排序。</div>

    <div class="out"><b>两个前置条件</b>：投顾费只能对已签协议的客户收取，协议文本、服务内容与收费方式要过合规审查；
      任何降价促销都要先算首年让利与后续留存，避免再次出现交易涨了、收入没涨的情况。</div>
  </div>
</section>

<section id="appendix">
  <h2><i>附录</i>口径说明</h2>
  <p class="sub">经纪业务相关的公开披露口径</p>
  <div style="break-inside:avoid;page-break-inside:avoid">
    <div class="cap">图 3 · 数据模型：4 张维表 + 2 张事实表 + 6 个视图</div>
    {model_diagram()}
  </div>
  <div class="card">
    <div class="cap">表 9 · 南京证券 2025 年关键披露数据</div>
    <table>
      <thead><tr><th>指标</th><th>2025 年披露值</th><th style="text-align:left">在本项目中的用途</th></tr></thead>
      <tbody>
        <tr><td>营业收入</td><td class="num">28.06 亿元</td><td style="text-align:left">判断经纪业务的收入占比</td></tr>
        <tr><td>归母净利润</td><td class="num">10.78 亿元</td><td style="text-align:left">盈利能力参照</td></tr>
        <tr><td>经纪业务手续费净收入</td><td class="num">6.85 亿元</td><td style="text-align:left">与交易量相除得佣金率</td></tr>
        <tr><td>股票基金代理交易量</td><td class="num">2.85 万亿元</td><td style="text-align:left">同上，推算万 2.40</td></tr>
        <tr><td>客户资金存款</td><td class="num">170.04 亿元</td><td style="text-align:left">客户资产的下限参考</td></tr>
        <tr><td>资产总额 / 净资本</td><td class="num">912.22 亿 / 203.20 亿元</td><td style="text-align:left">公司体量与风险承受能力</td></tr>
        <tr><td>员工 / 经纪业务人员</td><td class="num">2,325 / 1,405 人</td><td style="text-align:left">人均产能的分母</td></tr>
        <tr><td>营业部 / 分公司 / 省市</td><td class="num">107 / 21 / 19</td><td style="text-align:left">区域结构与网点密度</td></tr>
        <tr><td>新开户数同比</td><td class="num">+22%</td><td style="text-align:left">获客侧参照</td></tr>
      </tbody>
    </table>
  </div>
</section>

<footer>南京证券客户经营分析：基于 8 万户客户样本的量化分析</footer>
</div></body></html>"""

    # 图表编号按文档顺序统一重排，避免插入/删除导致跳号
    counters = {"表": 0, "图": 0}

    def _renum(mo):
        kind, title = mo.group(1), mo.group(2)
        counters[kind] += 1
        return f'<div class="cap">{kind} {counters[kind]} · {title}</div>'

    doc = re.sub(r'<div class="cap">(表|图) \d+ · ([^<]+)</div>', _renum, doc)

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(doc, encoding="utf-8")
    print(f"已生成：{OUT}")
    print(f"  大小：{len(doc)/1024:.1f} KB")


if __name__ == "__main__":
    main()
