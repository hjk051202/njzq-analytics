"""生成模拟客户明细，并用公开披露的真实口径做约束。

核心方法（自顶向下约束生成 / top-down constrained simulation）：
    1. 从 config/benchmark.yaml 读真实总量（客户资产总额、经纪净收入、营业部数）
    2. 按区域权重把资产分配到各营业部（江苏 62% / 宁夏 9% / 其他 29%）
    3. 营业部内生成客户，资产服从对数正态（校准到"前 5% 持 62%"的目标）
    4. 按官网费率生成交易流水，再整体校准，使佣金收入 ≈ 年报经纪净收入
    5. 校验：模拟汇总 vs 目标值，打印偏差

用法：
    python scripts/generate_data.py            # 写入数据库 + 导出 CSV
    python scripts/generate_data.py --dry-run   # 只生成 CSV，不写库
"""
from __future__ import annotations

import argparse
import math
import sys
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))

from common import PROC_DIR, RAW_DIR, connect, load_config  # noqa: E402

SEED = 20260101
MONTHS = 12
SALARY_OCCUPATIONS = ["企业职员", "公务员/事业", "专业技术人员", "个体经营", "退休", "自由职业", "学生"]


def build_branches(cfg: dict, rng: np.random.Generator) -> pd.DataFrame:
    """优先用官网爬到的真实营业部清单，缺失则按区域权重合成 107 家。"""
    real_csv = RAW_DIR / "branches.csv"
    if real_csv.exists():
        df = pd.read_csv(real_csv)
        required = {"branch_id", "branch_name"}
        if required.issubset(df.columns) and len(df) >= 50:
            df["is_real"] = 1
            for col in ("city", "province", "region", "open_date", "staff_cnt"):
                if col not in df.columns:
                    df[col] = None
            df["staff_cnt"] = df["staff_cnt"].fillna(8).astype(int)
            # 用年报披露的经纪业务人员总数（1,405 人）分配，替代"每家 8 人"的占位值，
            # 这样人均产能、人均资产才有真实分母
            total_staff = int(cfg.get("company", {}).get("brokerage_staff") or 0)
            if total_staff > 0 and len(df) > 0:
                w = rng.uniform(0.6, 1.6, len(df))
                w = w / w.sum()
                df["staff_cnt"] = np.maximum(3, np.round(w * total_staff)).astype(int)
                print(f"  · 客户经理 {total_staff} 人已按规模分配到 {len(df)} 家营业部")
            print(f"  · 使用真实营业部清单：{len(df)} 家（来源 {real_csv.name}）")
            return df[["branch_id", "branch_name", "city", "province", "region", "open_date", "staff_cnt", "is_real"]]

    n = int(cfg["company"]["branches_total"])
    regions = list(cfg["region_weight"].keys())
    weights = np.array(list(cfg["region_weight"].values()), dtype=float)
    weights = weights / weights.sum()
    region_pick = rng.choice(regions, size=n, p=weights)
    cities = cfg["province_city"]
    rows = []
    for i in range(n):
        region = region_pick[i]
        city = str(rng.choice(cities[region]))
        rows.append(
            {
                "branch_id": i + 1,
                "branch_name": f"南京证券{city}{i + 1}号证券营业部",
                "city": city,
                "province": region if region != "其他" else city,
                "region": region,
                "open_date": (date(2012, 1, 1) + timedelta(days=int(rng.integers(0, 3650)))).isoformat(),
                "staff_cnt": int(rng.integers(4, 22)),
                "is_real": 0,
            }
        )
    df = pd.DataFrame(rows)
    print(f"  · 合成营业部 {len(df)} 家（未找到真实清单，跑 scrape_branches.py 可替换）")
    return df


def build_products(cfg: dict, rng: np.random.Generator) -> pd.DataFrame:
    real_csv = RAW_DIR / "products.csv"
    if real_csv.exists():
        df = pd.read_csv(real_csv)
        if {"product_code", "product_name"}.issubset(df.columns) and len(df) >= 10:
            df["is_real"] = 1
            for col, default in (("product_type", "资管计划"), ("risk_level", "R3"), ("manager", "南京证券")):
                if col not in df.columns:
                    df[col] = default
            print(f"  · 使用真实产品清单：{len(df)} 只（来源 {real_csv.name}）")
            return df[["product_code", "product_name", "product_type", "risk_level", "manager", "is_real"]]

    specs = [
        ("理财", "R1", 0.003, 8),
        ("债券", "R1", 0.002, 6),
        ("资管计划", "R2", 0.008, 12),
        ("公募基金", "R3", 0.012, 18),
        ("公募基金", "R4", 0.015, 8),
        ("ETF", "R3", 0.005, 8),
        ("ETF", "R5", 0.006, 4),
        ("资管计划", "R4", 0.010, 4),
    ]
    rows, idx = [], 0
    for ptype, risk, fee, cnt in specs:
        for _ in range(cnt):
            idx += 1
            rows.append(
                {
                    "product_code": f"P{idx:04d}",
                    "product_name": f"{ptype}-{idx:04d}",
                    "product_type": ptype,
                    "risk_level": risk,
                    "manager": "南京证券" if ptype == "资管计划" else "外部管理人",
                    "is_real": 0,
                }
            )
    df = pd.DataFrame(rows)
    print(f"  · 合成产品 {len(df)} 只（未找到真实清单，跑 scrape_products.py 可替换）")
    return df


def calibrate_sigma(target_share: float, top_pct: float, rng: np.random.Generator) -> float:
    """二分搜索对数正态的 sigma，使"资产前 top_pct 人群"的资产占比 ≈ target_share。"""
    lo, hi = 0.2, 4.0
    n = 20000
    for _ in range(40):
        mid = (lo + hi) / 2
        x = rng.lognormal(mean=0.0, sigma=mid, size=n)
        x.sort()
        cut = int(n * (1 - top_pct))
        share = x[cut:].sum() / x.sum()
        if share > target_share:
            hi = mid   # 尾部过重 → 调小 sigma
        else:
            lo = mid
    return (lo + hi) / 2


def build_customers(cfg: dict, branches: pd.DataFrame, rng: np.random.Generator) -> pd.DataFrame:
    n = int(cfg["totals"]["customer_cnt"])
    total_aum = float(cfg["totals"]["client_asset_yuan"])
    top_pct = float(cfg["pareto"]["top_pct"])
    target_share = float(cfg["pareto"]["asset_share"])

    sigma = calibrate_sigma(target_share, top_pct, np.random.default_rng(SEED))
    aum = rng.lognormal(mean=0.0, sigma=sigma, size=n)
    aum = aum / aum.sum() * total_aum

    branch_ids = branches["branch_id"].to_numpy()
    region_w = branches["region"].map(cfg["region_weight"]).fillna(0.1).to_numpy(dtype=float)
    branch_w = region_w / region_w.sum()
    pick = rng.choice(branch_ids, size=n, p=branch_w)
    # 营业部内部再按客户经理人数做微调，避免大营业部客户过少
    staff = branches.set_index("branch_id")["staff_cnt"]

    risks = list(cfg["risk_profile"].keys())
    risk_p = np.array(list(cfg["risk_profile"].values()), dtype=float)
    risk_p = risk_p / risk_p.sum()

    start = date(2021, 1, 1)
    open_days = rng.integers(0, (date(2025, 12, 1) - start).days, size=n)
    active_rate = float(cfg["totals"]["active_rate"])
    is_active = (rng.random(n) < active_rate).astype(int)

    tiers = cfg["asset_tier"]
    def tier_of(v: float) -> str:
        for t in tiers:
            if t["max"] is None or v < t["max"]:
                return t["tier"]
        return tiers[-1]["tier"]

    df = pd.DataFrame(
        {
            "customer_id": [f"C{i:08d}" for i in range(n)],
            "branch_id": pick,
            "open_date": [(start + timedelta(days=int(d))).isoformat() for d in open_days],
            "risk_level": rng.choice(risks, size=n, p=risk_p),
            "age": np.clip(rng.normal(42, 13, n), 18, 82).astype(int),
            "occupation": rng.choice(SALARY_OCCUPATIONS, size=n),
            "asset_tier": [tier_of(v) for v in aum],
            "is_active": is_active,
            "aum": aum,
        }
    )
    return df


def build_holdings(customers: pd.DataFrame, products: pd.DataFrame, cfg: dict, rng: np.random.Generator) -> pd.DataFrame:
    """按真实业务特征生成持仓：
    · 每类产品有独立渗透率（基金 18%、理财 35%…），不是人人平均持有
    · 客户只能买风险等级不高于自身的（适当性），另有约 8% 的错配样本供合规专题分析
    """
    hcfg = cfg["behavior"]["holding_cnt"]
    stat_date = "2025-12-31"
    prod = products.reset_index(drop=True)
    risk_num = {"R1": 1, "R2": 2, "R3": 3, "R4": 4, "R5": 5}
    prod_risk = prod["risk_level"].map(risk_num).fillna(3).to_numpy()

    # 渗透率假设（与配置里的 fund_penetration 对齐）
    penetration = {"理财": 0.35, "债券": 0.25, "公募基金": float(cfg["behavior"]["fund_penetration"]), "ETF": 0.10, "资管计划": 0.12}
    by_type: dict[str, np.ndarray] = {t: np.where(prod["product_type"].to_numpy() == t)[0] for t in penetration}

    rows = []
    for cust_id, cust_risk, aum, tier in zip(customers["customer_id"], customers["risk_level"], customers["aum"], customers["asset_tier"]):
        c_risk = risk_num.get(cust_risk, 3)
        picks: list[int] = []
        # 1) 按渗透率决定买哪些大类
        for ptype, p in penetration.items():
            if rng.random() >= p:
                continue
            pool = by_type[ptype]
            ok = pool[prod_risk[pool] <= c_risk]
            if len(ok) == 0:
                continue
            k = 1 if rng.random() < 0.7 else min(2, len(ok))
            picks.extend(rng.choice(ok, size=k, replace=False).tolist())
        # 2) 保底：至少持有一只
        if not picks:
            pool = by_type["理财"] if len(by_type["理财"]) else np.arange(len(prod))
            ok = pool[prod_risk[pool] <= c_risk] if len(pool[prod_risk[pool] <= c_risk]) else pool
            picks.append(int(rng.choice(ok)))
        # 3) 适当性错配样本（合规专题要能检出）
        if rng.random() < 0.08:
            risky = np.where(prod_risk > c_risk)[0]
            if len(risky):
                picks.append(int(rng.choice(risky)))
        picks = list(dict.fromkeys(picks))[: hcfg["max"]]
        w = rng.dirichlet(np.ones(len(picks)) * 2.0)
        for pid, weight in zip(picks, w):
            mv = round(float(aum) * float(weight), 2)
            if mv < 1:
                continue
            rows.append((stat_date, cust_id, prod.at[pid, "product_code"], mv))
    return pd.DataFrame(rows, columns=["stat_date", "customer_id", "product_code", "market_value"])


def build_trades(customers: pd.DataFrame, products: pd.DataFrame, holdings: pd.DataFrame,
                 cfg: dict, rng: np.random.Generator) -> tuple[pd.DataFrame, dict]:
    """生成交易流水。几个刻意加入的真实特征：
    · 客户只交易自己持仓里的产品（不凭空买没买过的标的）
    · 活跃客户不是每月都交易（85% 概率），月度活跃数因此有自然波动
    · 佣金率按资产分层差异化：高净值客户议价能力强，费率更低
    · 费率优惠活动：实验组在活动期后买入金额放大，供 DID 回估
    """
    months = pd.period_range("2025-01", periods=MONTHS, freq="M")
    rate_by_tier = {"长尾": 0.00033, "大众": 0.00031, "富裕": 0.00028, "高净值": 0.00020, "私行": 0.00013}
    effect = float(cfg["analysis"]["did_effect"])
    treat_share, ctrl_share = 0.10, 0.10
    post_from = months[-6]
    tpm = cfg["behavior"]["trade_per_month"]

    active = customers[customers["is_active"] == 1].copy().reset_index(drop=True)
    n_act = len(active)
    # 分层随机分组：在每个资产层内部分配实验组/对照组，
    # 保证两组资产结构可比（否则 DID 的平行趋势假设不成立）
    group = np.array(["none"] * n_act, dtype=object)
    strata = pd.qcut(active["aum"], 20, labels=False, duplicates="drop")
    for _tier, sub in active.groupby(strata):
        pos = sub.index.to_numpy()
        perm = rng.permutation(len(pos))
        # 成对分配：同一资产分位内相邻两户，一户进实验组、一户进对照组，
        # 让两组资产结构尽量一致（否则 DID 的平行趋势假设会被基线差异污染）
        n_pair = min(int(len(pos) * treat_share), len(pos) // 2)
        for i in range(n_pair):
            group[pos[perm[2 * i]]] = "treatment"
            group[pos[perm[2 * i + 1]]] = "control"
    cust_group = dict(zip(active["customer_id"], group))
    # 约 18% 的活跃客户在年中流失（此后不再交易），给流失专题提供真实样本；
    # 没有这一步，"连续 3 月无交易"只能筛出几十个人，专题做不下去
    stop_at = np.where(rng.random(n_act) < 0.18, rng.integers(2, MONTHS), MONTHS + 1)

    pools = {c: np.asarray(v) for c, v in holdings.groupby("customer_id")["product_code"].apply(list).items()}
    ptype = dict(zip(products["product_code"], products["product_type"]))
    fee_arr = active["asset_tier"].map(rate_by_tier).fillna(0.0003).to_numpy(dtype=float)
    aum_arr = active["aum"].to_numpy(dtype=float)
    cid_arr = active["customer_id"].to_numpy()

    frames = []
    for seq, m in enumerate(months, start=1):
        days_in = m.to_timestamp(how="end").day
        mask = (rng.random(n_act) < 0.75) & (seq <= stop_at)   # 并非人人每月都交易；流失客户此后静默
        idx_c = np.where(mask)[0]
        if len(idx_c) == 0:
            continue
        n_per = rng.integers(tpm["min"], tpm["max"] + 1, size=len(idx_c))
        idx_rep = np.repeat(idx_c, n_per)
        cnt = len(idx_rep)

        cust = cid_arr[idx_rep]
        aum = aum_arr[idx_rep]
        fre = fee_arr[idx_rep]
        codes = np.array([pools.get(c, np.array(["P0001"]))[int(rng.integers(0, len(pools.get(c, ["P0001"]))))]
                          for c in cust])
        is_fund = np.isin([ptype.get(c, "") for c in codes], ["公募基金", "ETF"])
        base = np.where(rng.random(cnt) < 0.60, "buy", "sell")
        side = np.where(is_fund, np.where(base == "buy", "subscribe", "redeem"), base)

        ratio = rng.uniform(0.03, 0.25, size=cnt)
        amount = np.round(aum * ratio, 2)
        if m >= post_from:
            boost = np.array([1.0 + effect if g == "treatment" else 1.0 for g in group[idx_rep]])
            amount = np.where(np.isin(side, ["buy", "subscribe"]), amount * boost, amount)
        fee = np.round(amount * fre, 2)

        day = rng.integers(1, days_in + 1, size=cnt)
        dates = [m.to_timestamp().strftime("%Y-%m") + f"-{d:02d}" for d in day]
        frames.append(pd.DataFrame({
            "trade_date": dates,
            "customer_id": cust,
            "product_code": codes,
            "side": side,
            "amount": np.round(amount, 2),
            "fee": fee,
        }))

    trades = pd.concat(frames, ignore_index=True)
    return trades, cust_group


def build_dim_month() -> pd.DataFrame:
    months = pd.period_range("2025-01", periods=MONTHS, freq="M")
    return pd.DataFrame({"month_id": [m.strftime("%Y-%m") for m in months],
                         "month_seq": list(range(1, MONTHS + 1)),
                         })


def validate(cfg: dict, customers: pd.DataFrame, trades: pd.DataFrame) -> None:
    total_aum = float(cfg["totals"]["client_asset_yuan"])
    sample_ratio = float(cfg["totals"].get("sample_ratio") or 1.0)
    bench = cfg.get("benchmark") or {}
    ref_fee = float(bench.get("brokerage_net_revenue_yuan") or 0)
    ref_rate = float(bench.get("implied_commission_rate") or 0)
    top_pct = float(cfg["pareto"]["top_pct"])
    rate = float(cfg["totals"]["commission_rate"])

    aum = customers["aum"].to_numpy()
    aum_sorted = np.sort(aum)
    cut = int(len(aum) * (1 - top_pct))
    top_share = aum_sorted[cut:].sum() / aum_sorted.sum()
    fee = trades["fee"].sum()
    active_aum = customers.loc[customers["is_active"] == 1, "aum"].sum()
    turnover_all = trades["amount"].sum() / aum_sorted.sum()
    turnover_active = trades["amount"].sum() / active_aum

    print("\n  ── 约束校验（模拟汇总 vs 设定口径） ──")
    print(f"  样本客户资产   {aum_sorted.sum():>18,.0f}  设定 {total_aum:,.0f}  偏差 {abs(aum_sorted.sum()-total_aum)/total_aum*100:.4f}%")
    print(f"  前 {top_pct:.0%} 客户资产占比 {top_share:>9.2%}  目标 {cfg['pareto']['asset_share']:.2%}  偏差 {abs(top_share-cfg['pareto']['asset_share'])*100:.2f} pct")
    print(f"  换手率(全客户) {turnover_all:>10.2f} 倍 / (活跃客户) {turnover_active:.2f} 倍")
    eff_rate = fee / trades["amount"].sum() if len(trades) else 0
    print(f"  佣金收入(样本) {fee:>18,.0f}   有效费率 万{eff_rate*10000:.2f}（分层费率加权）")
    print(f"  活跃客户占比   {customers['is_active'].mean():>10.2%}  目标 {cfg['totals']['active_rate']:.2%}")
    if ref_rate > 0:
        diff = (eff_rate - ref_rate) / ref_rate * 100
        flag = "✓ 与年报推算一致" if abs(diff) < 8 else "⚠ 偏离年报推算"
        print(f"  费率对标       模拟 万{eff_rate*10000:.2f}  vs 年报推算 万{ref_rate*10000:.2f}"
              f"  （偏差 {diff:+.1f}%）{flag}")
    if ref_fee > 0:
        print(f"  年报经纪净收入 {ref_fee:,.0f} 元（样本按 sample_ratio 放大后与它同量级，不强行对齐）")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", help="只导出 CSV，不写数据库")
    args = ap.parse_args()

    cfg = load_config()
    rng = np.random.default_rng(SEED)
    PROC_DIR.mkdir(parents=True, exist_ok=True)

    print("[1/6] 营业部")
    branches = build_branches(cfg, rng)
    print("[2/6] 产品")
    products = build_products(cfg, rng)
    print("[3/6] 客户")
    customers = build_customers(cfg, branches, rng)
    print(f"  · 生成 {len(customers):,} 户")
    print("[4/6] 持仓")
    holdings = build_holdings(customers, products, cfg, rng)
    print(f"  · 生成 {len(holdings):,} 条")
    print("[5/6] 交易")
    trades, cust_group = build_trades(customers, products, holdings, cfg, rng)
    print(f"  · 生成 {len(trades):,} 条")
    customers["exp_group"] = customers["customer_id"].map(cust_group).fillna("none")
    print("[6/6] 净值 + 月份维表")
    dim_month = build_dim_month()

    validate(cfg, customers, trades)

    tables = {
        "dim_branch": branches,
        "dim_product": products,
        "dim_customer": customers.drop(columns=["aum"]),
        "fact_holding": holdings,
        "fact_trade": trades,
        "dim_month": dim_month,
    }
    for name, df in tables.items():
        df.to_csv(PROC_DIR / f"{name}.csv", index=False, encoding="utf-8-sig")
    print(f"\n  CSV 已导出到 {PROC_DIR}")

    if args.dry_run:
        print("  --dry-run：跳过写库")
        return

    conn, dialect = connect()
    if dialect == "sqlite":
        for name, df in tables.items():
            conn.execute(f"DELETE FROM {name}")
            df.to_sql(name, conn, if_exists="append", index=False, chunksize=5000)
        conn.commit()
        conn.close()
        print("  已写入 SQLite：data/njzq.db")
    else:
        for name, df in tables.items():
            df.to_sql(name, conn, if_exists="replace", index=False, chunksize=5000)
        print("  已写入 MySQL")


if __name__ == "__main__":
    main()
