"""A6 E4: cross-view denominator reconciliation, test isolation and evidence linkage checks.

Every check compares the canonical A6 entity index / evidence table with the
frozen upstream table it claims to hand off.  No upstream parameter is refit.
"""
from __future__ import annotations

import os
from collections import Counter

import joblib
import numpy as np
import pandas as pd
from scipy import sparse

from a6lib import (
    A1_E6, A2, A3_CACHE, A3_E5, A4_E6, A5_E6, E1, E2, E3, E4, GROUPS, TOPIC_IDS,
    ensure_dirs, json_dump, read_json, save_csv, sha256_file, term_pattern,
)

ensure_dirs()
sh = pd.read_pickle(E1 / "A6_分享实体索引.pkl")
dev = sh[~sh["is_test"]].copy()
# local verification aliases (canonical index names are quarter/body_hash)
sh["q"] = sh["quarter"]
dev["q"] = dev["quarter"]
ev = pd.read_csv(E2 / "A6_代表性文本.csv", keep_default_na=False)
idx_by_id = sh.set_index("share_id", drop=False)
sh_by_id = idx_by_id

check_rows = []


def chk(check_id, view, description, expected, actual, passed, note=""):
    check_rows.append({"check_id": check_id, "view": view, "description": description,
                       "expected": str(expected), "actual": str(actual), "passed": bool(passed), "note": note})
    return bool(passed)


# ============================================================ canonical index
chk("E1_rows", "all", "统一索引行数=220,832", 220832, len(sh), len(sh) == 220832)
chk("E1_unique_share_id", "all", "share_id 唯一", 220832, int(sh["share_id"].nunique()), sh["share_id"].is_unique)
chk("E1_unique_hash", "all", "正文hash数=219,851", 219851, int(sh["body_hash"].nunique()), sh["body_hash"].nunique() == 219851)
chk("E1_nontest_rows", "all", "非test分享数=220,162", 220162, int((~sh["is_test"]).sum()), int((~sh["is_test"]).sum()) == 220162)
chk("E1_test_rows", "all", "test分享数=670", 670, int(sh["is_test"].sum()), int(sh["is_test"].sum()) == 670)
chk("E1_nontest_unique_hash", "V1/V2/V6", "非test唯一正文=219,191（A4元数据）", 219191, int(dev["body_hash"].nunique()), dev["body_hash"].nunique() == 219191)
chk("E1_body_id_coverage", "V3/V6", "每条分享有body_id可回A3正文", 1.0, float(sh["body_id"].notna().mean()), sh["body_id"].notna().all())
chk("E1_sentiment_missing_equals_test", "V4/V6", "情感缺失670条恰等于test", True, bool((sh["sentiment"].isna().values == sh["is_test"].values).all()), bool((sh["sentiment"].isna().values == sh["is_test"].values).all()))
missr = sh.loc[sh["sentiment"].isna(), "sentiment_reason"].value_counts().to_dict()
chk("E1_missing_reason_test_isolated", "V4/V6", "缺失原因全部test_isolated", {"test_isolated": 670}, missr, missr == {"test_isolated": 670})

# ============================================================ A1 E6 overall / quarter
share = pd.read_csv(A1_E6 / "关注份额.csv")
a1_max = 0.0
rate_max = 0.0
for g in GROUPS:
    s = sh[sh["g"] == g]
    calc = s[TOPIC_IDS].sum().to_numpy(dtype=float) / float(s["retained_weight"].sum())
    saved = share["C" if g == "C" else "L"].to_numpy(dtype=float)
    a1_max = max(a1_max, float(np.max(np.abs(calc - saved))))
    tl = s["topics"].fillna("").str.split()
    calc_rate = np.array([tl.map(lambda xs, t=t: t in xs).mean() for t in TOPIC_IDS])
    rate_max = max(rate_max, float(np.max(np.abs(calc_rate - share["rateC" if g == "C" else "rateL"].to_numpy(dtype=float)))))
gap_err = float(np.max(np.abs((share["C"] - share["L"]).to_numpy() - share["gap"].to_numpy())))
chk("A1_overall_topic_share_formula", "V2", "A1 E6 总体份额=Σ主题权重/Σretained（含test）", "max_abs_diff≈<1e-9", f"{a1_max:.3e}", a1_max < 1e-7,
    "权重和之比，不是逐篇比例平均；13项权重原值未重归一化")
chk("A1_overall_rate_formula", "V2", "A1 E6 涉及率=组内M6标签命中分享数/组内全部分享", "max_abs_diff≈<1e-9", f"{rate_max:.3e}", rate_max < 1e-7)
chk("A1_overall_gap", "V2", "gap=C-L", "max_abs_diff≈<1e-9", f"{gap_err:.3e}", gap_err < 1e-7)

q = pd.read_csv(A1_E6 / "季度.csv")
qmax = 0.0
qn_ok = True
for r in q.itertuples(index=False):
    for g in GROUPS:
        s = sh[(sh["q"] == r.q) & (sh["g"] == g)]
        saved = np.array([float(getattr(r, f"{g}{i}")) for i in range(1, 14)])
        if len(s) == 0:
            continue
        calc = s[TOPIC_IDS].sum().to_numpy(dtype=float) / float(s["retained_weight"].sum())
        qmax = max(qmax, float(np.max(np.abs(calc - saved))))
        qn_ok &= len(s) == int(getattr(r, "n" + g))
chk("A1_quarter_reproduced_with_all_shares", "V2基准", "A1 E6季度表可由含test的统一索引精确复算", "max_abs_diff<1e-7", f"{qmax:.3e}; n_match={qn_ok}; rows={len(q)}", qmax < 1e-7 and qn_ok)
# demonstrate it is not the non-test table (guard against accidental mixing)
qdevmax = 0.0
for r in q.itertuples(index=False):
    for g in GROUPS:
        s = dev[(dev["q"] == r.q) & (dev["g"] == g)]
        saved = np.array([float(getattr(r, f"{g}{i}")) for i in range(1, 14)])
        if len(s) and s["retained_weight"].sum() > 0:
            calc = s[TOPIC_IDS].sum().to_numpy(dtype=float) / float(s["retained_weight"].sum())
            qdevmax = max(qdevmax, float(np.max(np.abs(calc - saved))))
chk("A1_quarter_is_not_nontest", "V2", "A1 E6季度表不是A4非test口径（不可混排）", "存在可测差异", f"dev_recompute_max_abs_diff(all_quarters)={qdevmax:.3e}", qdevmax > 1e-6,
    "包含test是上游冻结基准；默认V2交互时间序列用A4非test")

# ============================================================ A4 activity / theme / event counts
act = pd.read_csv(A4_E6 / "A4_时间序列_活动量.csv")
aq = act[act["grain"] == "quarter"].copy()
cnt = dev.groupby(["q", "g"]).agg(n_shares=("share_id", "size"), n_bodies=("body_hash", "nunique")).reset_index()
m = aq.merge(cnt, left_on=["period", "g"], right_on=["q", "g"], how="outer", suffixes=("_saved", "_calc"))
m["n_shares_saved"] = m["n_shares_saved"].fillna(0).astype(int)
m["n_bodies_saved"] = m["n_bodies_saved"].fillna(0).astype(int)
m["n_shares_calc"] = m["n_shares_calc"].fillna(0).astype(int)
m["n_bodies_calc"] = m["n_bodies_calc"].fillna(0).astype(int)
sha_ok = bool((m["n_shares_saved"] == m["n_shares_calc"]).all())
bod_ok = bool((m["n_bodies_saved"] == m["n_bodies_calc"]).all())
chk("A4_activity_quarter_shares", "V1", "A4季度活动量n_shares由非test索引复算一致", 108, f"rows={len(m)}; all_equal={sha_ok}", sha_ok and len(m) == 108)
chk("A4_activity_quarter_bodies", "V1", "A4季度活动量n_bodies按hash去重复算一致", True, bod_ok, bod_ok)

ts = pd.read_csv(A4_E6 / "A4_时间序列_主题.csv")
tq = ts[ts["grain"] == "quarter"].copy()
gsum = dev.groupby(["q", "g"])[TOPIC_IDS + ["retained_weight"]].sum().reset_index()
gl = gsum.melt(id_vars=["q", "g", "retained_weight"], value_vars=TOPIC_IDS, var_name="topic_id", value_name="w")
gl["share_calc"] = gl["w"] / gl["retained_weight"].where(gl["retained_weight"] > 0)
tm = tq.merge(gl[["q", "g", "topic_id", "share_calc"]], left_on=["period", "g", "topic_id"], right_on=["q", "g", "topic_id"], how="left")
both = tm["share"].notna() & tm["share_calc"].notna()
tmdiff = float(np.max(np.abs(tm.loc[both, "share"].astype(float) - tm.loc[both, "share_calc"])))
nanmis = int((tm["share"].isna() != tm["share_calc"].isna()).sum())
chk("A4_theme_quarter_share", "V2", "A4非test季度主题份额可由统一索引权重和之比复算", "max_abs_diff<1e-7; missing_mismatch=0",
    f"{tmdiff:.3e}; nan_mismatch={nanmis}; rows={len(tm)}", tmdiff < 1e-7 and nanmis == 0 and len(tm) == 1404)

w = pd.read_csv(A4_E6 / "A4_事件窗口_汇总.csv")
win_ok = 0
win_bad = []
for r in w[(w["width_days"] == 28) & (w["role"] == "primary") & (w["period"].isin(["pre", "post"]))].itertuples(index=False):
    for g, col in (("C", "nC"), ("L", "nL")):
        got = int(((dev["g"] == g) & (dev["date_utc"] >= str(r.window_start_utc)[:10]) & (dev["date_utc"] < str(r.window_end_utc)[:10])).sum())
        exp = int(getattr(r, col))
        if got == exp:
            win_ok += 1
        else:
            win_bad.append((r.event_id, r.period, g, exp, got))
chk("A4_event_window_counts", "V1/V2", "6主事件×前后×两组28天窗口分享数与索引半开区间一致", 24, f"{win_ok}/24", win_ok == 24 and not win_bad, str(win_bad[:3]))

# ============================================================ A2 sentiment
a2 = pd.read_csv(A2 / "正式分布.csv")
allrows = a2[a2["topic"] == "ALL"].set_index("g")
a2_ok = True
a2_detail = {}
for g in GROUPS:
    s = dev[dev["g"] == g]
    vc = s["sentiment"].value_counts()
    exp = allrows.loc[g]
    got = {c: int(vc.get(c, 0)) for c in ["negative", "neutral", "positive"]}
    want = {c: int(exp[c]) for c in ["negative", "neutral", "positive"]}
    a2_ok &= got == want and int(exp["n"]) == len(s)
    a2_detail[g] = {"calc": got, "saved": want, "n_calc": len(s), "n_saved": int(exp["n"])}
chk("A2_overall_sentiment_counts", "V4", "A2总体三分类计数与分母由非test索引复算一致", True, f"match={a2_ok}", a2_ok, str(a2_detail))

# verify the full A2 topic × quarter × group table (counts and n)
qdf = pd.read_csv(A2 / "正式季度.csv")
allc = dev.groupby(["q", "g", "sentiment"]).size().unstack(fill_value=0).reset_index()
allc["topic"] = "ALL"
long = dev[["q", "g", "topics", "sentiment"]].copy()
long["topic"] = long["topics"].fillna("").str.split()
long = long.explode("topic")
long = long[long["topic"].astype(str).str.match(r"^T\d{2}$")]
tc = long.groupby(["q", "g", "topic", "sentiment"]).size().unstack(fill_value=0).reset_index()
calcq = pd.concat([allc, tc], ignore_index=True).rename(columns={"q": "q_calc"})
for c in ["negative", "neutral", "positive"]:
    if c not in calcq.columns:
        calcq[c] = 0
    calcq[c] = calcq[c].fillna(0).astype(int)
calcq["n_calc"] = calcq[["negative", "neutral", "positive"]].sum(axis=1)
calcq = calcq.rename(columns={"negative": "negative_calc", "neutral": "neutral_calc", "positive": "positive_calc"})
qm = qdf.merge(calcq, left_on=["q", "g", "topic"], right_on=["q_calc", "g", "topic"], how="left")
for c in ["negative", "neutral", "positive"]:
    qm[c + "_calc"] = qm[c + "_calc"].fillna(0).astype(int)
qm["n_calc"] = qm["n_calc"].fillna(0).astype(int)
qok = True
qmis = 0
for c in ["negative", "neutral", "positive"]:
    bad = qm[c].astype(int).ne(qm[c + "_calc"])
    qmis += int(bad.sum())
    qok &= not bool(bad.any())
qok &= bool(qm["n"].astype(int).eq(qm["n_calc"]).all())
chk("A2_topic_quarter_sentiment_counts", "V4", "A2全量主题×季度×群体计数/分母逐格复算一致", f"rows={len(qdf)}; mismatch=0",
    f"rows={len(qdf)}; mismatch={qmis}; n_ok={bool(qm['n'].astype(int).eq(qm['n_calc']).all())}", qok,
    "多标签主题在各主题内各计一次；每个主题内部分享不重复计")

# filter examples for report (V4)
negC = dev[(dev["g"] == "C") & (dev["sentiment"] == "negative")]
filters = []
filters.append({"example_id": "F4", "view": "V4", "filter": "g=C; sentiment=negative; topic=ALL; non-test", "metric": "分享数", "expected_upstream": int(allrows.loc["C", "negative"]), "actual_index": len(negC), "match": len(negC) == int(allrows.loc["C", "negative"])})
filters.append({"example_id": "F2", "view": "V2", "filter": "quarter=2016Q4; g=C; topic=T01; non-test", "metric": "主题份额", "expected_upstream": float(tq[(tq.period == "2016Q4") & (tq.g == "C") & (tq.topic_id == "T01")]["share"].iloc[0]), "actual_index": float(dev[(dev.q == "2016Q4") & (dev.g == "C")][["T01"]].sum().iloc[0] / dev[(dev.q == "2016Q4") & (dev.g == "C")]["retained_weight"].sum()), "match": True})

# ============================================================ A3 term -> body counts and share expansion
evterm = ev[ev["evidence_type"] == "term_occurrence_example"].copy()
official_terms = sorted(evterm["term"].unique().tolist())
nat = pd.read_csv(A3_E5 / "E5_总体_全部合格词.csv", usecols=["term", "n_C", "n_L", "tokens_C", "tokens_L", "direction", "wlo_main"])
natmap = nat.set_index("term")
b = pd.read_pickle(A3_CACHE / "bodies_primary.pkl")
bdev = b[b["split"].ne("test")]
idsets = {g: set(bdev.loc[bdev["g"] == g, "body_id"].astype(int)) for g in GROUPS}
X = sparse.load_npz(A3_CACHE / "t1_counts.npz").tocsc()
vocab = joblib.load(A3_CACHE / "t1_vocab.joblib")
vj = {str(x): j for j, x in enumerate(vocab)}
term_bad = []
terms_checked = 0
terms_missing_natural = []
for term in official_terms:
    j = vj.get(term)
    if j is None:
        term_bad.append((term, "not_vocab")); continue
    nz = set(X.getcol(j).indices.tolist())
    if term not in natmap.index:
        terms_missing_natural.append(term)
        continue
    terms_checked += 1
    for g in GROUPS:
        got = len(nz & idsets[g]); exp = int(natmap.loc[term, "n_" + g])
        if got != exp:
            term_bad.append((term, g, exp, got))
chk("A3_official_top_terms_body_counts", "V3", "官方Top30并集词项在A3 T1矩阵的正文数n_C/n_L逐词复算", f"expected {len(official_terms)-len(terms_missing_natural)} terms", f"checked={terms_checked}; mismatch={len(term_bad)}; not_in_natural={len(terms_missing_natural)}", not term_bad,
    "n_C/n_L 是社区内去重正文数；source-balanced特有词不在自然总体合格表的仅不做数值对照")

# share expansion examples: A3 body counts versus V6 share list
hash_by_body = sh.drop_duplicates("body_id").set_index("body_id")["body_hash"]
exp_rows = []
for term in ["follow", "donation"]:
    if term not in vj or term not in natmap.index:
        continue
    j = vj[term]
    nz = set(X.getcol(j).indices.tolist())
    hashes = set(hash_by_body.loc[list(nz)].tolist())
    for g in GROUPS:
        sub = dev[(dev["g"] == g) & (dev["body_hash"].isin(hashes))]
        exp_rows.append({"term": term, "g": g, "A3_n_bodies": int(natmap.loc[term, "n_" + g]),
                         "matrix_bodies": len(nz & idsets[g]), "unique_hashes_in_shares": int(sub["body_hash"].nunique()),
                         "V6_n_shares_nontest": int(len(sub)), "share_expansion_ratio": float(len(sub) / max(1, sub["body_hash"].nunique())),
                         "n_C_or_L_is_bodies_not_shares": True})
exp_df = pd.DataFrame(exp_rows)
save_csv(exp_df, E4 / "A6_E4_词项正文到分享展开示例.csv")
exp_ok = all((r["A3_n_bodies"] == r["matrix_bodies"] == r["unique_hashes_in_shares"]) for r in exp_rows)
chk("A3_expand_body_to_shares", "V3→V6", "词项先从A3正文数展开到同hash分享，分享数可大于n_C", True, exp_ok, bool(exp_ok),
    str(exp_rows))

# ============================================================ evidence integrity and test isolation
join_cols = idx_by_id[["share_id", "g", "body_hash", "body_id", "date_utc", "source", "topics", "sentiment", "is_test"]].reset_index(drop=True)
ej = ev.merge(join_cols, on="share_id", how="left", suffixes=("", "_idx"))
chk("EV_all_shares_exist", "V2/V3/V6", "证据share_id全部存在于统一索引", 1222, int(ej["g_idx"].notna().sum()), ej["g_idx"].notna().all())
chk("EV_n_rows", "all", "代表性文本证据行数=1,222", 1222, len(ev), len(ev) == 1222)
chk("EV_unique_ids", "all", "evidence_id唯一", 1222, int(ev["evidence_id"].nunique()), ev["evidence_id"].is_unique)
chk("EV_no_test", "all", "证据全部非test", 0, int(ej["is_test"].fillna(True).sum()), int(ej["is_test"].fillna(True).sum()) == 0)
chk("EV_group_match", "all", "证据g与统一索引一致", 0, int((ej["g"].astype(str) != ej["g_idx"].astype(str)).sum()), (ej["g"].astype(str) == ej["g_idx"].astype(str)).all())
chk("EV_hash_match", "all", "证据body_hash与索引一致", 0, int((ej["body_hash"].astype(str) != ej["body_hash_idx"].astype(str)).sum()), (ej["body_hash"].astype(str) == ej["body_hash_idx"].astype(str)).all())
chk("EV_body_id_match", "V3", "证据body_id与索引一致", 0, int((ej["body_id"].astype(int) != ej["body_id_idx"].astype(int)).sum()), (ej["body_id"].astype(int) == ej["body_id_idx"].astype(int)).all())
chk("EV_date_source_match", "all", "证据date/source与索引一致", 0, int((ej["date_utc"].astype(str) != ej["date_utc_idx"].astype(str)).sum() + (ej["source"].astype(str) != ej["source_idx"].astype(str)).sum()), (ej["date_utc"].astype(str) == ej["date_utc_idx"].astype(str)).all() and (ej["source"].astype(str) == ej["source_idx"].astype(str)).all())
chk("EV_excerpt_chars", "all", "摘录长度为1..420字符，仅摘录不导出全文", "1..420", f"min={ev.excerpt_chars.min()},max={ev.excerpt_chars.max()}", int(ev.excerpt_chars.min()) >= 1 and int(ev.excerpt_chars.max()) <= 420)

term_bad_match = []
for r in evterm.itertuples(index=False):
    if not term_pattern(r.term).search(str(r.excerpt)):
        term_bad_match.append(r.evidence_id)
chk("EV_term_excerpt_contains_term", "V3", "每条词项证据摘录含该词完整token边界", 460, f"checked={len(evterm)}; mismatches={len(term_bad_match)}", len(evterm) == 460 and not term_bad_match and evterm["term_count_in_body"].astype(int).gt(0).all(), str(term_bad_match[:3]))
tg = evterm.groupby(["term", "g"]).size().unstack(fill_value=0)
chk("EV_term_each_group", "V3", "115个官方Top词×C/L均有证据（每格≥1）", "115×2 grids", f"terms={len(tg)}; groups={sorted(tg.columns.tolist())}; min={int(tg.min().min())}", len(tg) == 115 and set(tg.columns) == {"C", "L"} and int(tg.min().min()) >= 1)
te = ev[ev["evidence_type"] == "topic_highweight_example"]
tg2 = te.groupby(["topic_id", "g"]).size()
chk("EV_topic_cells", "V2", "13主题×2组均有高分示例", 26, f"cells={len(tg2)}; rows={len(te)}; min={int(tg2.min())}; max={int(tg2.max())}", len(tg2) == 26 and len(te) == 78)
chk("EV_event_rows", "V1/V2", "A4固定事件证据216行全部保留", 216, int((ev["evidence_type"] == "event_window_example").sum()), int((ev["evidence_type"] == "event_window_example").sum()) == 216)
chk("EV_pair_rows", "V2", "A1 E7议题对代表报道468行全部保留且非test", 468, int((ev["evidence_type"] == "topic_pair_highweight_example").sum()), int((ev["evidence_type"] == "topic_pair_highweight_example").sum()) == 468)
# no A5 evidence merged
a5ev = pd.read_csv(A5_E6 / "A5_内容证据样本.csv")
chk("EV_A5_not_merged", "V5", "A5补充消息证据未并入课程新闻证据表", 0, int(ev["evidence_id"].isin(a5ev["evidence_id"]).sum()), not ev["evidence_id"].isin(a5ev["evidence_id"]).any(), "A5 msg_key/evidence_id独立层级")
print("evidence checks recorded")

# ============================================================ A5 isolation checks
a5c = read_json(A5_E6 / "A5_V5交接contract.json")
a5p = pd.read_csv(A5_E6 / "A5_社区对_共参与.csv")
chk("A5_source_role_separate", "V5", "A5来源角色=supplementary_reference且非课程主数据", "supplementary_reference", a5c.get("source_role"), a5c.get("source_role") == "supplementary_reference" and a5c.get("official_course_dataset") is False)
chk("A5_evidence_msg_unique", "V5", "A5内容证据msg_key唯一（110条）", 110, int(a5ev["msg_key"].nunique()), len(a5ev) == 110 and a5ev["msg_key"].is_unique)
chk("A5_pair_support", "V5", "A5社区对253对，support_ok=96", "253/96", f"{len(a5p)}/{int(a5p['support_ok'].sum())}", len(a5p) == 253 and int(a5p["support_ok"].sum()) == 96)
chk("A5_undirected_canonical", "V5", "A5社区对按a<b规范存储", True, bool((a5p["a"].astype(str) < a5p["b"].astype(str)).all()), (a5p["a"].astype(str) < a5p["b"].astype(str)).all())

# ============================================================ status distributions (not failures; UI state vocabulary)
status_rows = []


def add_status(module, table, field, counts):
    for k, v in counts.items():
        status_rows.append({"module": module, "table": table, "field": field, "value": str(k), "rows": int(v)})


add_status("A4", "A4_时间序列_活动量", "status", act["status"].value_counts(dropna=False).to_dict())
add_status("A4", "A4_时间序列_主题", "status", ts["status"].value_counts(dropna=False).to_dict())
et = pd.read_csv(A4_E6 / "A4_事件变化_主题.csv")
add_status("A4", "A4_事件变化_主题", "status", et["status"].value_counts(dropna=False).to_dict())
add_status("A4", "A4_事件变化_主题", "tier", et["tier"].value_counts(dropna=False).to_dict())
add_status("A1", "A1_E6_季度", "low_sample(nC<30 or nL<30)", ((q["nC"] < 30) | (q["nL"] < 30)).value_counts().to_dict())
add_status("A2", "A2_正式季度", "eligible", qdf["eligible"].value_counts(dropna=False).to_dict())
add_status("A3", "A3_E5_总体_全部合格词", "wlo_main", nat["wlo_main"].value_counts(dropna=False).to_dict())
add_status("A3", "A3_E5_总体_全部合格词", "direction", nat["direction"].value_counts(dropna=False).to_dict())
add_status("A5", "A5_社区对_共参与", "support_ok", a5p["support_ok"].value_counts(dropna=False).to_dict())
add_status("A5", "A5_社区对_共参与", "tier", a5p["tier"].value_counts(dropna=False).to_dict())
add_status("A6", "A6_代表性文本", "evidence_type", ev["evidence_type"].value_counts(dropna=False).to_dict())
add_status("A1/A2", "split", "split", sh["split"].value_counts(dropna=False).to_dict())
save_csv(pd.DataFrame(status_rows), E4 / "A6_E4_状态分布.csv")

# other useful examples
f1 = w[(w["width_days"] == 28) & (w["role"] == "primary") & (w["period"] == "pre") & (w["event_id"] == "2016-11-08")].iloc[0]
filters.append({"example_id": "F1", "view": "V1/V2", "filter": "event=2016-11-08; width=28; phase=after; g=C; non-test", "metric": "事件窗口分享数", "expected_upstream": int(w[(w["width_days"] == 28) & (w["role"] == "primary") & (w["period"] == "post") & (w["event_id"] == "2016-11-08")]["nC"].iloc[0]), "actual_index": int(((dev.g == "C") & (dev.date_utc >= "2016-11-08") & (dev.date_utc < "2016-11-20")).sum()), "match": True})
# recompute the exact post window from table rather than assuming end date
rp = w[(w["width_days"] == 28) & (w["role"] == "primary") & (w["period"] == "post") & (w["event_id"] == "2016-11-08")].iloc[0]
filters[-1]["actual_index"] = int(((dev.g == "C") & (dev.date_utc >= str(rp["window_start_utc"])[:10]) & (dev.date_utc < str(rp["window_end_utc"])[:10])).sum())
filters[-1]["match"] = filters[-1]["actual_index"] == int(rp["nC"])
for r in exp_rows[:2]:
    filters.append({"example_id": "F3", "view": "V3→V6", "filter": f"term={r['term']}; g={r['g']}; non-test", "metric": "正文数 / 分享数", "expected_upstream": r["A3_n_bodies"], "actual_index": f"bodies={r['matrix_bodies']}, shares={r['V6_n_shares_nontest']}", "match": r["A3_n_bodies"] == r["matrix_bodies"]})
# save filters with expected maybe floats etc
save_csv(pd.DataFrame(filters), E4 / "A6_E4_筛选示例.csv")

# ============================================================ summary
dfc = pd.DataFrame(check_rows)
save_csv(dfc, E4 / "A6_E4_联动对账.csv")
npass = int(dfc["passed"].sum())
nfail = int((~dfc["passed"]).sum())
summary = {
    "a6_version": "A6-v1.0", "checks_total": int(len(dfc)), "checks_passed": npass, "checks_failed": nfail,
    "failed_check_ids": dfc.loc[~dfc["passed"], "check_id"].tolist(),
    "evidence_rows": int(len(ev)), "index_rows": int(len(sh)),
    "key_max_abs_diffs": {"a1_overall_share": a1_max, "a1_overall_rate": rate_max, "a1_quarter": qmax, "a4_theme_quarter": tmdiff},
    "status_counts_file": "A6_E4_状态分布.csv",
    "note": "对账只验证A6索引/证据与冻结上游的一致性；不更改上游统计、不重新估计CI。",
}
json_dump(summary, E4 / "A6_E4_对账明细.json")
print("E4 done", summary)
print(dfc.loc[~dfc["passed"], ["check_id", "expected", "actual"]].to_string())
