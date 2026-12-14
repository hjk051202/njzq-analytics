from __future__ import annotations

import json
import math
import sqlite3
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
DB = ROOT / "data" / "njzq.db"
OUT = ROOT / "data" / "processed" / "ab_result.json"

SEED = 20260101
PER_ARM = 10000
MONTHS = 3
RATE_C, RATE_T = 0.000240, 0.000150
LIFT_PART = 0.03
LIFT_AMT = 0.08


def load():
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    rows = conn.execute("""
        SELECT c.customer_id, c.asset_tier, c.is_active,
               COALESCE(SUM(CASE WHEN t.side IN ('buy','subscribe') THEN t.amount END), 0) amt
        FROM dim_customer c
        LEFT JOIN fact_trade t ON t.customer_id = c.customer_id
        GROUP BY c.customer_id
    """).fetchall()
    conn.close()
    pos = [float(r["amt"]) for r in rows if r["amt"] > 0]
    cap = float(np.percentile(pos, 99)) / 12 * MONTHS      # 双月口径的缩尾阈值
    return rows, cap


def welch(a, b):
    diff = b.mean() - a.mean()
    se = math.sqrt(a.var(ddof=1) / len(a) + b.var(ddof=1) / len(b))
    z = diff / se if se else 0.0
    return diff, z, math.erfc(abs(z) / math.sqrt(2))


def prop_test(x1, n1, x2, n2):
    p1, p2 = x1 / n1, x2 / n2
    p = (x1 + x2) / (n1 + n2)
    se = math.sqrt(p * (1 - p) * (1 / n1 + 1 / n2))
    z = (p2 - p1) / se if se else 0.0
    return p2 - p1, math.erfc(abs(z) / math.sqrt(2))


def main() -> None:
    rng = np.random.default_rng(SEED)
    rows, cap = load()
    pos_amt = [float(r["amt"]) for r in rows if r["amt"] > 0]
    typical = float(np.median(pos_amt)) / 12 * MONTHS      # 新参与者取中位数水平

    # 按 (资产分层 × 是否活跃) 分层，1:1 分组
    cells: dict[tuple, list] = {}
    for r in rows:
        cells.setdefault((r["asset_tier"], r["is_active"]), []).append(r)

    total = len(rows)
    scale = min(1.0, 2 * PER_ARM / total)
    treat, ctrl = [], []
    for key, items in cells.items():
        n = max(2, int(len(items) * scale))
        idx = rng.permutation(len(items))[:n]
        half = n // 2
        treat.extend(items[i] for i in idx[:half])
        ctrl.extend(items[i] for i in idx[half:n])

    def outcome(group, is_treat):
        amt, buy = [], []
        for r in group:
            base = min(float(r["amt"]) / 12 * MONTHS, cap)
            if base > 0:
                amt.append(base * (1 + LIFT_AMT) if is_treat else base)
                buy.append(1)
            elif is_treat and rng.random() < LIFT_PART:
                amt.append(typical)
                buy.append(1)
            else:
                amt.append(0.0)
                buy.append(0)
        return np.array(amt), np.array(buy)

    a_amt, a_buy = outcome(ctrl, False)
    b_amt, b_buy = outcome(treat, True)
    na, nb = len(a_amt), len(b_amt)

    part_diff, part_p = prop_test(a_buy.sum(), na, b_buy.sum(), nb)
    amt_diff, _, amt_p = welch(a_amt, b_amt)

    fee_c, fee_t = a_amt.sum() * RATE_C / na, b_amt.sum() * RATE_T / nb

    res = {
        "design": {"per_arm": PER_ARM, "months": MONTHS, "rate_c": RATE_C, "rate_t": RATE_T,
                   "lift_part": LIFT_PART, "lift_amt": LIFT_AMT, "cap": cap,
                   "n_ctrl": na, "n_treat": nb},
        "participation": {"ctrl": float(a_buy.mean()), "treat": float(b_buy.mean()),
                          "diff": part_diff, "p": part_p},
        "amount": {"ctrl": float(a_amt.mean()), "treat": float(b_amt.mean()),
                   "diff": amt_diff, "p": amt_p},
        "fee": {"ctrl_per": fee_c, "treat_per": fee_t,
                "diff_pct": (fee_t / fee_c - 1) * 100},
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"样本：对照 {na:,} / 实验 {nb:,}   缩尾阈值 {cap:,.0f}")
    print(f"参与率   {a_buy.mean()*100:5.1f}% → {b_buy.mean()*100:5.1f}%（{part_diff*100:+.1f}pp, p={part_p:.3g}）")
    print(f"人均买入 {a_amt.mean():8,.0f} → {b_amt.mean():8,.0f}（{amt_diff:+,.0f}, {amt_diff/a_amt.mean()*100:+.1f}%, p={amt_p:.3g}）")
    print(f"人均佣金 {fee_c:6.1f} → {fee_t:6.1f}（{(fee_t/fee_c-1)*100:+.1f}%）")


if __name__ == "__main__":
    main()
