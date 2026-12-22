"""A6 E2: deterministic representative-text extraction and evidence rows.

Evidence is illustrative only, never a probability sample for estimating
population proportions.  All rows link to non-test course_primary shares.
A5 supplementary evidence stays in its own layer and is not merged here.
"""
from __future__ import annotations

import os
from collections import OrderedDict

import joblib
import numpy as np
import pandas as pd
from scipy import sparse

from a6lib import (
    A1_E7, A3_CACHE, A3_E5, A4_E6, A5_E6, E1, E2, GROUPS, TOPIC_IDS,
    ensure_dirs, excerpt, json_dump, save_csv, term_pattern,
)

ensure_dirs()
sh = pd.read_pickle(E1 / "A6_分享实体索引.pkl")
sh_idx = sh.set_index("share_id", drop=False)
b = pd.read_pickle(A3_CACHE / "bodies_primary.pkl")
texts = joblib.load(A3_CACHE / "texts.joblib")
assert len(texts) == sh["body_hash"].nunique() == int(sh["body_id"].max()) + 1

COLS = [
    "evidence_id", "evidence_type", "origin_module", "view_refs", "scope_ref", "origin_ref",
    "g", "topic_id", "pair_a", "pair_b", "term", "event_id", "phase", "rank", "origin_rank",
    "score_name", "score_value", "share_id", "body_hash", "body_id", "date_utc", "source",
    "url", "topics", "sentiment", "term_count_in_body", "excerpt", "excerpt_chars",
    "excerpt_rule", "selection_rule", "caveat",
]
rows: list[dict] = []


def base_row(**kw):
    d = {c: None for c in COLS}
    d.update(kw)
    return d


def pick_diverse(df: pd.DataFrame, sort_cols: list[str], ascending: list[bool], k: int):
    """Deterministic top-k distinct bodies, preferring distinct sources."""
    ordered = df.sort_values(sort_cols + ["body_hash", "share_id"], ascending=ascending + [True, True])
    picked, used_hash, used_src = [], set(), set()
    for allow_same_source in (False, True):
        for r in ordered.to_dict("records"):
            if len(picked) >= k:
                break
            if r["body_hash"] in used_hash:
                continue
            src = r.get("source") or ""
            if not allow_same_source and src in used_src:
                continue
            picked.append(r)
            used_hash.add(r["body_hash"])
            used_src.add(src)
        if len(picked) >= k:
            break
    return picked


# ============================================================ 1 topic exemplars
dev = sh[~sh["is_test"]].copy()
topic_lists = dev["topics"].fillna("").str.split()
topic_rule = ("非test；该组且M6标签含该主题；按A1聚合主题权重降序（并列按body_hash/share_id稳定排序）；"
              "最多3篇不同正文并优先不同来源；模型高分示例，不是随机代表性样本")
topic_caveat = "最高模型权重示例只用于回查原文；不能把这几篇当成该主题的普遍样貌，也不能据其估计主题比例。"
topic_counts = {}
for topic in TOPIC_IDS:
    contains = topic_lists.map(lambda xs, t=topic: t in xs)
    for g in GROUPS:
        cand = dev[contains & dev["g"].eq(g)].copy()
        cand["score"] = cand[topic].astype(float)
        cand["share_id"] = cand["share_id"]
        picked = pick_diverse(cand, ["score"], [False], 3)
        topic_counts[f"{topic}|{g}"] = {"candidates": int(len(cand)), "selected": len(picked)}
        for k, r in enumerate(picked, start=1):
            sid = r["share_id"]
            s = sh_idx.loc[sid]
            ex, _ = excerpt(texts[int(r["body_id"])], term=None, lead=420)
            rows.append(base_row(
                evidence_id=f"EV-TOPIC-{topic}-{g}-{k:02d}", evidence_type="topic_highweight_example",
                origin_module="A1", view_refs="V2", scope_ref="A6_E2_topic_highweight_non_test",
                origin_ref="A1 E4 frozen_v1 权重.csv + 标签.csv；A6 抽取原文片段",
                g=g, topic_id=topic, rank=k,
                score_name="A1_aggregated_topic_weight", score_value=float(r[topic]),
                share_id=sid, body_hash=s["body_hash"], body_id=int(s["body_id"]),
                date_utc=s["date_utc"], source=s["source"], url=s["url"], topics=s["topics"],
                sentiment=None if pd.isna(s["sentiment"]) else s["sentiment"],
                excerpt=ex, excerpt_chars=len(ex), excerpt_rule="lead_420_chars",
                selection_rule=topic_rule, caveat=topic_caveat,
            ))

# ============================================================ 2 term evidence
# Official A3 top-30 lists in two scopes and two directions define a finite
# precomputed evidence frame for V3.  Other eligible terms are available via
# lookup_evidence.py using the same matrix/excerpt rules.
refs = OrderedDict()
top_specs = [
    ("A3_overall_dev_natural", "overall_dev_natural", "C", A3_E5 / "E5_总体Top30_保守派C_原始自然构成.csv"),
    ("A3_overall_dev_natural", "overall_dev_natural", "L", A3_E5 / "E5_总体Top30_自由派L_原始自然构成.csv"),
    ("A3_R3_source_balanced_common_sources", "R3_source_balanced_common_sources", "C", A3_E5 / "E5_源平衡Top30_保守派C.csv"),
    ("A3_R3_source_balanced_common_sources", "R3_source_balanced_common_sources", "L", A3_E5 / "E5_源平衡Top30_自由派L.csv"),
]
for scope_id, short, side, path in top_specs:
    top = pd.read_csv(path)
    for i, rr in enumerate(top.itertuples(index=False), start=1):
        rank = int(getattr(rr, "rank", i))
        refs.setdefault(str(rr.term), []).append({
            "scope": scope_id, "short": short, "side": side, "rank": rank,
            "delta": float(getattr(rr, "delta", np.nan)), "z": float(getattr(rr, "z_boot", np.nan)),
        })
term_refs = refs
print("official top terms union", len(term_refs))

X = sparse.load_npz(A3_CACHE / "t1_counts.npz").tocsc()
vocab = joblib.load(A3_CACHE / "t1_vocab.joblib")
vj = {str(w): j for j, w in enumerate(vocab)}
bdev = b[b["split"].ne("test")].copy()
term_rule = ("非test；A3 T1a矩阵中该词在该组正文出现（count>0）；按正文哈希升序固定取最多2篇、优先不同来源；"
             "仅用于核对词形与语境，不是随机样本")
term_caveat = ("词项证据只说明该词出现在这篇正文中，不代表整篇立场或因果；同一正文可被多次分享，"
               "A3 n_C/n_L是正文数，V6展开后分享数可更大。")
term_missing = []
term_counts = {}
for term in sorted(term_refs):
    j = vj.get(term)
    if j is None:
        term_missing.append({"term": term, "g": "*", "reason": "not_in_T1a_vocab"})
        continue
    col = X.getcol(j)
    nz = col.indices
    tf = dict(zip(col.indices.tolist(), col.data.tolist()))
    nzset = nz  # sorted int32
    for g in GROUPS:
        cand = bdev[(bdev["g"] == g) & (bdev["body_id"].isin(nzset))].copy()
        cand["body_hash"] = cand["hash"]
        cand["share_id"] = cand["docId"]
        cand["score"] = 0.0
        picked = pick_diverse(cand, ["body_hash"], [True], 2)
        term_counts[f"{term}|{g}"] = {"bodies_in_A3_matrix": int(len(cand)), "selected": len(picked)}
        if not picked:
            term_missing.append({"term": term, "g": g, "reason": "no_nontest_body_in_group"})
            continue
        rs = term_refs[term]
        origin_rank = "|".join(f"{r['short']}:{r['side']}#{r['rank']}" for r in rs)
        origin_ref = "A3 E5 Top30：" + ";".join(sorted({r["scope"] for r in rs}))
        for k, r in enumerate(picked, start=1):
            bid = int(r["body_id"])
            ex, pos = excerpt(texts[bid], term=term, radius=170)
            assert pos is not None, (term, r["docId"])
            s = sh_idx.loc[r["docId"]]
            rows.append(base_row(
                evidence_id=f"EV-TERM-{term}-{g}-{k:02d}", evidence_type="term_occurrence_example",
                origin_module="A3", view_refs="V3", scope_ref="A3_term_occurrence_non_test",
                origin_ref=origin_ref, g=g, term=term, rank=k, origin_rank=origin_rank,
                score_name="term_count_in_body", score_value=float(tf[bid]),
                share_id=r["docId"], body_hash=s["body_hash"], body_id=bid,
                date_utc=s["date_utc"], source=s["source"], url=s["url"], topics=s["topics"],
                sentiment=None if pd.isna(s["sentiment"]) else s["sentiment"],
                term_count_in_body=int(tf[bid]), excerpt=ex, excerpt_chars=len(ex),
                excerpt_rule="term_window_±170_chars", selection_rule=term_rule, caveat=term_caveat,
            ))

# ============================================================ 3 event evidence
evt = pd.read_csv(A4_E6 / "A4_事件证据样本.csv")
evt["share_id"] = evt["docId"]
assert evt["share_id"].isin(sh_idx.index).all()
# rank within event × group × topic × phase by A4 topic_weight descending
evt = evt.sort_values(["event_id", "g", "topic_id", "phase", "topic_weight", "docId"],
                      ascending=[True, True, True, True, False, True], kind="stable").reset_index(drop=True)
evt["rank"] = evt.groupby(["event_id", "g", "topic_id", "phase"]).cumcount() + 1
event_rule = ("A4 E6固定样例：每个主事件按|Δpp|取前三个显著主题，再按主题权重取前后窗各3篇；"
              "A6不改选样，只补原文首段并统一回连键；不是随机样本")
event_caveat = ("事件窗口是描述性上下文，不是因果证据；正文时间有效性审计未通过，原文日期仅供探索，"
                "不代表文章实际写作/发生时间。")
for i, r in evt.iterrows():
    s = sh_idx.loc[r["share_id"]]
    ex, _ = excerpt(texts[int(s["body_id"])], term=None, lead=420)
    rows.append(base_row(
        evidence_id=f"EV-EVENT-{r['event_id']}-{r['g']}-{r['topic_id']}-{r['phase']}-{int(r['rank']):02d}",
        evidence_type="event_window_example", origin_module="A4", view_refs="V1 V2",
        scope_ref="A4_event_window_nontest", origin_ref="A4_E6_正式分析与交付/A4_事件证据样本.csv",
        g=r["g"], topic_id=r["topic_id"], event_id=r["event_id"], phase=r["phase"], rank=int(r["rank"]),
        score_name="A4_topic_weight", score_value=float(r["topic_weight"]),
        share_id=r["share_id"], body_hash=s["body_hash"], body_id=int(s["body_id"]),
        date_utc=s["date_utc"], source=s["source"], url=s["url"], topics=s["topics"],
        sentiment=None if pd.isna(s["sentiment"]) else s["sentiment"],
        excerpt=ex, excerpt_chars=len(ex), excerpt_rule="lead_420_chars",
        selection_rule=event_rule, caveat=event_caveat,
    ))

# ============================================================ 4 topic-pair exemplars
pair = pd.read_csv(A1_E7 / "代表报道.csv")
pair["share_id"] = pair["g"] + ":" + pair["idx"].astype(str)
assert pair["share_id"].isin(sh_idx.index).all()
pair = pair.loc[~sh_idx.loc[pair["share_id"], "is_test"].to_numpy()].copy()
pair["pair_a"] = "T" + pair["A"].astype(int).astype(str).str.zfill(2)
pair["pair_b"] = "T" + pair["B"].astype(int).astype(str).str.zfill(2)
pair["rank"] = pair.groupby(["pair_a", "pair_b", "g"]).cumcount() + 1
pair_rule = ("A1 E7冻结代表报道，按两主题权重乘积降序（同分/缺失按M6标签可用性）；"
             "原表逐对每侧最多3篇；A6剔除test后保持原顺序并补摘录，不是随机样本")
pair_caveat = ("代表报道只说明这两个主题在该文同时有较高权重；正文共现可能受模板、来源和M6召回率影响，"
               "不能据此认定叙事框架或因果。")
for i, r in pair.iterrows():
    s = sh_idx.loc[r["share_id"]]
    ex, _ = excerpt(texts[int(s["body_id"])], term=None, lead=420)
    score = float(s[r["pair_a"]]) * float(s[r["pair_b"]])
    rows.append(base_row(
        evidence_id=f"EV-PAIR-{r['pair_a']}-{r['pair_b']}-{r['g']}-{int(r['rank']):02d}",
        evidence_type="topic_pair_highweight_example", origin_module="A1", view_refs="V2 V6",
        scope_ref="A1_E7_pair_example_non_test", origin_ref="A1_E7 代表报道.csv；A6补摘录",
        g=r["g"], pair_a=r["pair_a"], pair_b=r["pair_b"], rank=int(r["rank"]),
        score_name="topic_weight_product", score_value=score,
        share_id=r["share_id"], body_hash=s["body_hash"], body_id=int(s["body_id"]),
        date_utc=s["date_utc"], source=s["source"], url=s["url"], topics=s["topics"],
        sentiment=None if pd.isna(s["sentiment"]) else s["sentiment"],
        excerpt=ex, excerpt_chars=len(ex), excerpt_rule="lead_420_chars",
        selection_rule=pair_rule, caveat=pair_caveat,
    ))

ev = pd.DataFrame(rows, columns=COLS)
ev["term_count_in_body"] = pd.array(ev["term_count_in_body"], dtype="Int64")
assert ev["evidence_id"].is_unique
assert ev["excerpt_chars"].between(1, 500).all(), ev["excerpt_chars"].describe()
save_csv(ev, E2 / "A6_代表性文本.csv")

# ============================================================ coverage & protocol summary
coverage = {
    "evidence_rows": int(len(ev)),
    "by_type": ev["evidence_type"].value_counts().to_dict(),
    "by_group": ev["g"].value_counts().to_dict(),
    "by_origin_module": ev["origin_module"].value_counts().to_dict(),
    "unique_share_ids": int(ev["share_id"].nunique()),
    "topic_examples": {
        "expected_cells": 26, "covered_cells": int((ev[ev.evidence_type == "topic_highweight_example"].groupby(["topic_id", "g"]).size() >= 1).sum()),
        "min_per_cell": int(ev[ev.evidence_type == "topic_highweight_example"].groupby(["topic_id", "g"]).size().min()),
        "max_per_cell": int(ev[ev.evidence_type == "topic_highweight_example"].groupby(["topic_id", "g"]).size().max()),
    },
    "term_examples": {
        "official_top_terms_union": len(term_refs),
        "term_group_cells_expected": len(term_refs) * 2,
        "term_group_cells_covered": len(term_counts) - len([x for x in term_missing if x["g"] in ("C", "L")]),
        "missing": term_missing,
        "rows": int((ev.evidence_type == "term_occurrence_example").sum()),
        "terms_covered": int(ev.loc[ev.evidence_type == "term_occurrence_example", "term"].nunique()),
    },
    "event_examples": {"rows": int((ev.evidence_type == "event_window_example").sum()),
                       "events": sorted(ev.loc[ev.evidence_type == "event_window_example", "event_id"].unique().tolist())},
    "pair_examples": {"rows": int((ev.evidence_type == "topic_pair_highweight_example").sum()),
                      "pairs": int(ev.loc[ev.evidence_type == "topic_pair_highweight_example", ["pair_a", "pair_b"]].drop_duplicates().shape[0])},
    "topic_cells_candidate_counts": topic_counts,
    "term_group_candidate_counts": term_counts,
    "a5_supplementary_evidence": {
        "kept_separate": True,
        "file": "数据分析/社区关系分析/E6_正式分析与交付/A5_内容证据样本.csv",
        "rows": 110, "note": "A5 evidence is message/comments layer for V5 only, never merged into course news evidence.",
    },
    "excerpt_policy": "term: ±170 chars around first boundary match; other: lead 420 chars; whitespace normalised; only excerpts exported; full texts stay in A3 cache",
}
json_dump(coverage, E2 / "A6_E2_证据覆盖.json")
print("E2 done", len(ev), ev["evidence_type"].value_counts().to_dict())
print("term cells expected/covered", coverage["term_examples"]["term_group_cells_expected"], coverage["term_examples"]["term_group_cells_covered"], "missing", len(term_missing))
