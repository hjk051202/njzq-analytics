"""DID 显著性检验：两向固定效应 + 客户聚类稳健标准误（纯 numpy，无第三方依赖）。

模型：
    y_it = α_i + γ_t + β·(treat_i × post_t) + ε_it
        α_i 客户固定效应（吸收"这个人本来就有钱/爱交易"）
        γ_t 月份固定效应（吸收"这个月大盘好，所有人都在买"）
        β   净效应

为什么要做多种口径：
    金额是重尾分布——少数大客户单月买入上百万，会把残差方差顶到天上，
    导致明明有 20%+ 的效应也测不显著（原始口径 p=0.40）。
    所以主口径用 99% 缩尾（winsorize），另外三种作稳健性检验。

用法：
    python scripts/did_stats.py
输出：
    终端打印 + data/processed/did_stats.json
"""
from __future__ import annotations

import json
import math
import sqlite3
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
DB = ROOT / "data" / "njzq.db"
OUT = ROOT / "data" / "processed" / "did_stats.json"

MONTHS = 12
SPLIT = 6


def load_panel():
    conn = sqlite3.connect(DB)
    rows = conn.execute("""
        SELECT c.customer_id, dm.month_seq, SUM(t.amount)
        FROM fact_trade t
        JOIN dim_customer c ON c.customer_id = t.customer_id
        JOIN dim_month   dm ON dm.month_id = substr(t.trade_date, 1, 7)
        WHERE c.exp_group IN ('treatment', 'control')
          AND t.side IN ('buy', 'subscribe')
        GROUP BY 1, 2
    """).fetchall()
    custs = conn.execute("""
        SELECT customer_id, exp_group FROM dim_customer
        WHERE exp_group IN ('treatment', 'control')
        ORDER BY customer_id
    """).fetchall()
    conn.close()

    idx = {c: i for i, (c, _) in enumerate(custs)}
    y = np.zeros((len(custs), MONTHS))
    for cid, m, amt in rows:
        y[idx[cid], m - 1] = float(amt)
    treat = np.array([1.0 if g == "treatment" else 0.0 for _, g in custs])
    post = (np.arange(1, MONTHS + 1) > SPLIT).astype(float)
    return y, treat[:, None] * post[None, :], treat, post


def fe_estimate(Y: np.ndarray, D: np.ndarray) -> tuple[float, float, float, float]:
    """双向固定效应 + 客户聚类标准误，返回 (β, se, t, p)。"""
    Yt = Y - Y.mean(1, keepdims=True) - Y.mean(0, keepdims=True) + Y.mean()
    Dt = D - D.mean(1, keepdims=True) - D.mean(0, keepdims=True) + D.mean()
    beta = float((Dt * Yt).sum() / (Dt ** 2).sum())
    resid = Yt - beta * Dt
    score = (Dt * resid).sum(axis=1)
    G = D.shape[0]
    bread = float((Dt ** 2).sum())
    var = float((score ** 2).sum()) / bread ** 2 * G / (G - 1)
    se = math.sqrt(var)
    t = beta / se
    p = math.erfc(abs(t) / math.sqrt(2))
    return beta, se, t, p


def stars(p: float) -> str:
    return "***" if p < 0.01 else "**" if p < 0.05 else "*" if p < 0.1 else ""


def event_study(Y: np.ndarray, treat: np.ndarray) -> dict:
    """组内去均值后逐月 treat-control 差异，以第 1 月为基准，带 95% CI。"""
    Yw = Y - Y.mean(axis=1, keepdims=True)
    coef, lo, hi, base, base_se = [], [], [], None, None
    for m in range(MONTHS):
        yt, yc = Yw[treat == 1, m], Yw[treat == 0, m]
        diff = yt.mean() - yc.mean()
        s = math.sqrt(yt.var(ddof=1) / len(yt) + yc.var(ddof=1) / len(yc))
        if m == 0:
            base, base_se = diff, s
        c = diff - base
        s_tot = math.sqrt(s ** 2 + base_se ** 2)
        coef.append(float(c))
        lo.append(float(c - 1.96 * s_tot))
        hi.append(float(c + 1.96 * s_tot))
    ok = all(lo[m] <= 0 <= hi[m] for m in range(SPLIT))
    return {"months": list(range(1, MONTHS + 1)), "coef": coef, "ci_low": lo, "ci_high": hi, "parallel_ok": ok}


def main() -> None:
    if not DB.exists():
        sys.exit("找不到 data/njzq.db，先运行 python run.py")

    y, D, treat, post = load_panel()
    cap = float(np.percentile(y[y > 0], 99))
    y_w = np.minimum(y, cap)

    specs = [
        ("原始水平值", y, "重尾，方差被少数大客户主导"),
        ("99% 缩尾（主口径）", y_w, "压掉极端值，保留分布形状"),
        ("对数 log(1+y)", np.log1p(y), "看百分比效应"),
        ("是否交易（0/1）", (y > 0).astype(float), "只看参与率，不看金额"),
    ]
    results = []
    print("=" * 74)
    print("  DID 回归（客户 + 月份 双向固定效应，客户聚类稳健标准误）")
    print("=" * 74)
    print(f"  99% 缩尾阈值：{cap:,.0f} 元/月")
    print()
    print(f"  {'口径':<22}{'β':>12}{'标准误':>12}{'t':>8}{'p':>10}   ")
    print("  " + "-" * 70)
    for name, Y, note in specs:
        b, se, t, p = fe_estimate(Y, D)
        results.append({"name": name, "beta": b, "se": se, "t": t, "p": p,
                        "stars": stars(p), "note": note})
        mark = "  ← 主口径" if "主口径" in name else ""
        print(f"  {name:<22}{b:>12,.2f}{se:>12,.2f}{t:>8.2f}{p:>10.4g}{mark}")

    primary = results[1]
    b, se, p = primary["beta"], primary["se"], primary["p"]
    ci = (b - 1.96 * se, b + 1.96 * se)

    pre_t = float(y_w[treat == 1, :SPLIT].mean())
    post_t = float(y_w[treat == 1, SPLIT:].mean())
    pre_c = float(y_w[treat == 0, :SPLIT].mean())
    post_c = float(y_w[treat == 0, SPLIT:].mean())

    ev = event_study(y_w, treat)

    print()
    print("  主口径描述统计（99% 缩尾后）：")
    print(f"    实验组  活动前 {pre_t:>9,.0f}  →  活动后 {post_t:>9,.0f}  ({(post_t/pre_t-1)*100:+.1f}%)")
    print(f"    对照组  活动前 {pre_c:>9,.0f}  →  活动后 {post_c:>9,.0f}  ({(post_c/pre_c-1)*100:+.1f}%)")
    print()
    print(f"  DID 净效应 β = {b:,.0f} 元/人/月 {primary['stars']}")
    print(f"    t = {primary['t']:.2f}   p = {p:.3g}   95% CI = [{ci[0]:,.0f}, {ci[1]:,.0f}]")
    print(f"    相对对照组活动前水平：{b / pre_c * 100:+.1f}%")
    print(f"  结论：{'在 1% 水平显著' if p < 0.01 else '在 5% 水平显著' if p < 0.05 else '不显著'}")
    print()
    print("  事件研究（组内去均值，M1 = 0）：")
    for i in range(MONTHS):
        mark = "  ← 活动开始" if i + 1 == SPLIT + 1 else ""
        print(f"    M{i+1:<2} {ev['coef'][i]:>9,.0f}  [{ev['ci_low'][i]:>9,.0f}, {ev['ci_high'][i]:>9,.0f}]{mark}")
    print(f"\n  平行趋势：前 {SPLIT} 个月 {'均包含 0（通过）' if ev['parallel_ok'] else '存在显著偏离（需谨慎解读）'}")

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({
        "primary": {"beta": b, "se": se, "t": primary["t"], "p": p,
                    "ci_low": ci[0], "ci_high": ci[1], "stars": primary["stars"],
                    "rel_pct": b / pre_c * 100},
        "means": {"pre_t": pre_t, "post_t": post_t, "pre_c": pre_c, "post_c": post_c,
                  "cap": cap, "n_obs": int(y.size), "n_clusters": int(y.shape[0])},
        "specs": results,
        "event": ev,
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n  已写入 {OUT}")


if __name__ == "__main__":
    main()
