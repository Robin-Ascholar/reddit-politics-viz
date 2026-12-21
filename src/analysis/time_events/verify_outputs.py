"""A4 独立验收：检查导出对账、边界、份额和清单哈希。"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd

from a4lib import E0, E1, E2, E3, E4, E5, E6, ROOT, json_dump


def sha256(path: Path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def main():
    checks = {}
    failures = []

    def check(name, cond, detail=""):
        checks[name] = {"passed": bool(cond), "detail": detail}
        if not cond:
            failures.append(name + ": " + str(detail))

    required = [
        E0 / "A4_时间索引_分享.csv", E0 / "A4_主题权重_分享.csv", E0 / "E0_覆盖_季度.csv",
        E0 / "E0_覆盖_月.csv", E0 / "E0_覆盖_周.csv", E0 / "E0_覆盖_日.csv",
        E0 / "E0_事件初筛.csv", E0 / "E0_时间异常_年度.csv", E0 / "E0_时间异常_示例.csv",
        E0 / "E0_时间有效性.json", E0 / "E0_核验.json",
        E1 / "E1_季度结构_非test.csv", E1 / "E1_JSD下采样模拟.csv", E1 / "E1_冻结口径.json",
        E2 / "E2_指标对比_事件主题.csv", E2 / "E2_指标排序对比.csv", E2 / "E2_冻结口径.json",
        E3 / "E3_事件窗口_点估计.csv", E3 / "E3_事件变化_主题_bootstrap.csv",
        E3 / "E3_事件变化_结构_bootstrap.csv", E3 / "E3_事件变化_用词倾向差距_bootstrap.csv",
        E3 / "E3_预趋势_主题.csv", E3 / "E3_预趋势_汇总.csv",
        E3 / "E3_安慰剂_明细.csv", E3 / "E3_安慰剂_事件分位.csv", E3 / "E3_事件清单.csv",
        E4 / "E4_三镜头_事件一致性.csv", E4 / "E4_事件探针词_前后变化.csv",
        E5 / "E5_稳健性_主题.csv", E5 / "E5_稳健性_用词倾向.csv", E5 / "E5_稳健性_汇总.csv",
        E6 / "A4_时间序列_活动量.csv", E6 / "A4_时间序列_主题.csv", E6 / "A4_时间序列_结构.csv",
        E6 / "A4_事件清单.csv", E6 / "A4_事件窗口_汇总.csv", E6 / "A4_事件变化_主题.csv",
        E6 / "A4_事件变化_结构.csv", E6 / "A4_事件变化_用词倾向.csv", E6 / "A4_事件变化_用词倾向差距.csv",
        E6 / "A4_事件探针词_前后变化.csv", E6 / "A4_三镜头_事件一致性.csv",
        E6 / "A4_事件证据样本.csv", E6 / "A4_元数据.json", E6 / "A4_验收.json",
        E6 / "图1_时间有效性_covid.png", E6 / "图2_季度结构_Jequal与熵.png",
        E6 / "图3_事件主题变化_热图.png", E6 / "图4_事件结构与用词倾向变化.png",
        E6 / "图5_来源平衡敏感性.png", E6 / "图6_季度主题份额预览.png",
    ]
    missing = [str(p) for p in required if not p.exists()]
    check("required_outputs_exist", len(missing) == 0, missing)

    # ---------- activity counts reconcile to non-test ----------
    act = pd.read_csv(E6 / "A4_时间序列_活动量.csv", encoding="utf-8-sig")
    q = act[act.grain == "quarter"].groupby("g").n_shares.sum().to_dict()
    check("activity_quarter_sums_dev", q == {"C": 198690, "L": 21472}, q)
    check("activity_grains", sorted(act.grain.unique().tolist()) == ["day", "month", "quarter", "week"])
    # quarter sums by grain should all equal dev totals
    for grain in ["month", "week", "day"]:
        x = act[act.grain == grain].groupby("g").n_shares.sum().to_dict()
        check(f"activity_{grain}_sums_dev", x == {"C": 198690, "L": 21472}, x)
    # relative guard
    bad_rel = act[(act.rel_change_prev_pct.notna()) & (~act.rel_change_allowed.astype(bool))]
    check("activity_rel_guard", len(bad_rel) == 0, int(len(bad_rel)))

    # ---------- topic time series ----------
    ts = pd.read_csv(E6 / "A4_时间序列_主题.csv", encoding="utf-8-sig")
    qq = ts[(ts.grain == "quarter") & (ts.n_shares >= 30)]
    sums = qq.groupby(["period", "g"]).share.sum()
    check("quarter_topic_share_sum_one", bool(np.allclose(sums.to_numpy(), 1.0, atol=1e-6)),
          [float(sums.min()), float(sums.max()), int(len(sums))])
    bad_share = ts[(ts.share < 0) | (ts.share > 1)]
    check("topic_share_range", len(bad_share) == 0, int(len(bad_share)))
    with_ci = ts[ts.ci_low.notna() & ts.ci_high.notna()]
    check("topic_ci_contains_point", bool(((with_ci.share >= with_ci.ci_low - 1e-9) & (with_ci.share <= with_ci.ci_high + 1e-9)).all()),
          int(len(with_ci)))
    mainq = ts[(ts.grain == "quarter") & (ts.period >= "2011Q2") & (ts.period <= "2021Q2")]
    check("main_quarter_rows_per_group", mainq.groupby("g")["period"].nunique().to_dict() == {"C": 41, "L": 41},
          mainq.groupby("g")["period"].nunique().to_dict())
    check("quarter_ci_computed_main", int(mainq.ci_low.notna().sum()) == len(mainq), int(mainq.ci_low.notna().sum()))
    check("topic_rows_per_period_group", (ts.groupby(["grain", "period", "g"]).size() == 13).all())

    # ---------- event topic changes ----------
    tt = pd.read_csv(E6 / "A4_事件变化_主题.csv", encoding="utf-8-sig")
    check("event_topic_rows", len(tt) == 7 * 2 * 13, len(tt))
    check("event_topic_26_each", (tt.groupby(["event_id", "g"]).size() == 13).all())
    check("event_topic_rel_guard", int(((tt.rel_pct.notna()) & (~tt.rel_allowed.astype(bool))).sum()) == 0)
    check("event_topic_point_in_ci",
          bool(((tt.delta_pp >= tt.ci_low - 1e-8) & (tt.delta_pp <= tt.ci_high + 1e-8)).all()))
    check("event_topic_q_range", bool(tt.q_BH.between(0, 1).all()))
    check("event_topic_tier_values", set(tt.tier.unique()).issubset({"A", "B", "C"}), tt.tier.value_counts().to_dict())
    # sum of before/after shares equals 1 within each event/g/phase
    for ph, col in [("before", "share_before"), ("after", "share_after")]:
        s = tt.groupby(["event_id", "g"])[col].sum()
        check(f"event_{ph}_shares_sum_one", bool(np.allclose(s.to_numpy(), 1.0, atol=1e-6)),
              [float(s.min()), float(s.max())])

    # ---------- structure ----------
    st = pd.read_csv(E6 / "A4_时间序列_结构.csv", encoding="utf-8-sig")
    check("structure_main_rows", int(st.in_main.sum()) == 41, int(st.in_main.sum()))
    withj = st[st.J_raw_ci_low.notna() & st.J_raw_ci_high.notna()]
    check("structure_Jraw_point_in_ci",
          bool(((withj.J_raw >= withj.J_raw_ci_low - 1e-12) & (withj.J_raw <= withj.J_raw_ci_high + 1e-12)).all()), int(len(withj)))
    sbt = pd.read_csv(E6 / "A4_事件变化_结构.csv", encoding="utf-8-sig")
    check("event_structure_rows", len(sbt) == 7, len(sbt))
    check("event_structure_delta_consistency",
          bool(np.allclose(sbt.delta_J_raw, sbt.J_raw_after - sbt.J_raw_before, atol=1e-12)))
    check("event_structure_ci_order",
          bool(((sbt.delta_J_raw_ci_low <= sbt.delta_J_raw) & (sbt.delta_J_raw <= sbt.delta_J_raw_ci_high)).all()))

    # ---------- event window counts vs E0 ----------
    evc = pd.read_csv(E0 / "E0_事件初筛.csv", encoding="utf-8-sig").rename(columns={"event_date_utc": "event_id"})
    w = pd.read_csv(E6 / "A4_事件窗口_汇总.csv", encoding="utf-8-sig")
    max_diff = 0
    for eid in ["2016-11-08", "2017-01-20", "2018-11-06", "2020-05-25", "2020-11-03", "2021-01-06", "2020-03-13"]:
        r = evc[evc.event_id == eid].iloc[0]
        pre = w[(w.event_id == eid) & (w.width_days == 28) & (w.period == "pre")].iloc[0]
        post = w[(w.event_id == eid) & (w.width_days == 28) & (w.period == "post")].iloc[0]
        max_diff = max(max_diff, abs(pre.nC - r.Cpre_28), abs(pre.nL - r.Lpre_28), abs(post.nC - r.Cpost_28), abs(post.nL - r.Lpost_28))
    check("event_window_counts_match_E0", max_diff == 0, int(max_diff))
    # event day belongs post: boundary check using time index? check n counts via re-read not needed; assert width points windows and labels.
    check("event_window_widths", sorted(w.width_days.unique().tolist()) == [7, 14, 28, 56])

    # ---------- tone / gap ----------
    gap = pd.read_csv(E6 / "A4_事件变化_用词倾向差距.csv", encoding="utf-8-sig")
    check("tone_gap_rows", len(gap) == 7, len(gap))
    check("tone_gap_contains_delta", bool(((gap.ci_low <= gap.delta_gap_neg_pp) & (gap.delta_gap_neg_pp <= gap.ci_high)).all()))
    tone = pd.read_csv(E6 / "A4_事件变化_用词倾向.csv", encoding="utf-8-sig")
    check("tone_rows", len(tone) == 14, len(tone))

    # ---------- E4, E5 ----------
    e4 = pd.read_csv(E6 / "A4_三镜头_事件一致性.csv", encoding="utf-8-sig")
    check("three_lens_rows", len(e4) == 7, len(e4))
    allowed_labels = {"未确认", "议题趋同 + 负面率差绝对值缩小", "议题趋同 + 负面率差绝对值扩大", "议题分化 + 负面率差绝对值缩小", "议题分化 + 负面率差绝对值扩大"}
    check("three_lens_labels", set(e4.joint_label.unique()).issubset(allowed_labels), e4.joint_label.value_counts().to_dict())
    probes = pd.read_csv(E6 / "A4_事件探针词_前后变化.csv", encoding="utf-8-sig")
    check("probe_rows", len(probes) == 7 * 34, len(probes))
    r5 = pd.read_csv(E6 / "A4_稳健性_汇总.csv", encoding="utf-8-sig")
    check("robustness_summary_rows", len(r5) == 7 * 7 and int((r5.variant == "natural").sum()) == 7, len(r5))
    check("robustness_variants", set(r5.variant.unique()) == {"natural", "body_earliest", "window_dedup", "share_count", "common_only", "source_balanced", "leave_top_source"})
    r5long = pd.read_csv(E6 / "A4_稳健性_主题明细.csv", encoding="utf-8-sig")
    check("robustness_long_natural_cells", int(((r5long.variant == "natural")).sum()) == 7 * 26, int((r5long.variant == "natural").sum()))
    evid = pd.read_csv(E6 / "A4_事件证据样本.csv", encoding="utf-8-sig")
    check("evidence_rows", len(evid) > 0, len(evid))
    check("evidence_docids_exist", bool(evid.docId.notna().all() and evid.url.notna().any()))

    # ---------- E0 time validity ----------
    validity = json.loads((E0 / "E0_时间有效性.json").read_text(encoding="utf-8"))
    check("time_validity_flag_false", validity["content_time_valid"] is False, validity["decision"])
    e6acc = json.loads((E6 / "A4_验收.json").read_text(encoding="utf-8"))
    check("E6_internal_acceptance", bool(e6acc.get("all_checks_passed")), e6acc)
    check("zero_failures", len(failures) == 0, failures[:20])

    result = {"passed": len(failures) == 0, "n_checks": len(checks), "failures": failures, "checks": checks}
    json_dump(result, ROOT / "验收汇总.json")

    # ---------- manifest ----------
    out = []
    for p in sorted(ROOT.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(ROOT).as_posix()
        if rel.startswith("cache/") or "__pycache__" in p.parts or p.name == "产物清单_SHA256.csv":
            continue
        out.append({"path": rel, "bytes": p.stat().st_size, "sha256": sha256(p)})
    pd.DataFrame(out).to_csv(ROOT / "产物清单_SHA256.csv", index=False, encoding="utf-8-sig")
    print(json.dumps({"passed": result["passed"], "n_checks": len(checks), "failures": failures}, ensure_ascii=False, indent=2))
    print("manifest files", len(out))
    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
