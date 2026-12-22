"""E5: single-analyst context audit of the top 30 natural-composition WLO terms per side.

This is a lightweight qualitative scrutiny, not a human double-coded gold set.
"""

from __future__ import annotations

import json

import pandas as pd

from a3lib import E5, save_csv


POLICY = "议题/政策/政治主体"
MEDIA = "媒体/平台/来源身份"
AUTHOR = "作者署名/栏目"
CHROME = "站点模板/募捐/重复标题"
GENERIC = "通用词/其他"

# term: (category, short evidence note)
AUDIT = {
    # C natural top 30 by bootstrap z
    "follow": (CHROME, "follow us/Call-to-action; also ordinary verb"),
    "continues": (GENERIC, "generic narrative connective; also template fragment"),
    "pundit": (MEDIA, "Gateway Pundit / media brand"),
    "twitter": (MEDIA, "social platform / embedded post footer"),
    "illiteracy": (CHROME, "repeated Gateway Pundit related-headline block in sampled docs"),
    "gateway": (MEDIA, "The Gateway Pundit brand"),
    "fails": (CHROME, "headline/related-post template"),
    "commentary": (CHROME, "newsletter/opinion label and boilerplate"),
    "wire": (MEDIA, "The Daily Wire brand/self-description"),
    "biden": (POLICY, "political actor"),
    "covid": (POLICY, "public-health issue"),
    "media": (GENERIC, "broad institution noun; also site references"),
    "loop": (CHROME, "newsletter promo: keep you in the loop"),
    "gala": (GENERIC, "event/entertainment term; related-headline or general use"),
    "joe": (POLICY, "political actor given name"),
    "story": (GENERIC, "generic news noun/template"),
    "having": (GENERIC, "grammar word"),
    "aliens": (POLICY, "immigration lexicon"),
    "illegal": (POLICY, "immigration/legal lexicon"),
    "china": (POLICY, "country/foreign policy issue"),
    "protect": (GENERIC, "broad verb used in many contexts"),
    "comply": (POLICY, "policy-compliance lexicon (e.g. mandates)"),
    "biology": (CHROME, "repeated related-headline block in sampled docs"),
    "tech": (POLICY, "technology-sector issue"),
    "charge": (GENERIC, "police/legal verb or noun; context-dependent"),
    "vaccine": (POLICY, "public-health issue"),
    "woke": (POLICY, "political/cultural term"),
    "licensing": (CHROME, "Daily Caller content-licensing footer in sampled docs"),
    "caller": (MEDIA, "The Daily Caller brand/self-description"),
    "contacting": (CHROME, "Thanks for contacting us auto-reply in sampled docs"),
    # L natural top 30 by bootstrap z
    "donation": (CHROME, "Mother Jones fundraising prompt dominates sampled docs"),
    "nonprofit": (CHROME, "newsroom business-model/footer; could be substantive elsewhere"),
    "agree": (GENERIC, "generic verb / privacy-consent boilerplate"),
    "dig": (CHROME, "Mother Jones 'dig deep' donation prompt"),
    "jones": (MEDIA, "Mother Jones / byline list; also a surname"),
    "journalism": (CHROME, "newsroom promo/support-journalism footer"),
    "mother": (MEDIA, "Mother Jones brand"),
    "sanders": (POLICY, "political actor"),
    "privacy": (POLICY, "civil-liberties/policy issue or consent template"),
    "thirds": (GENERIC, "two-thirds; numeric/general language"),
    "billionaire": (POLICY, "political-economy lexicon"),
    "corporations": (POLICY, "political-economy lexicon"),
    "lets": (GENERIC, "let's contraction split / generic"),
    "policy": (POLICY, "policy/politics lexicon"),
    "partners": (GENERIC, "general noun / consent template"),
    "caroline": (AUTHOR, "Mother Jones byline list"),
    "hitting": (GENERIC, "generic verb / related headline"),
    "samantha": (AUTHOR, "Mother Jones byline list"),
    "michaels": (AUTHOR, "Mother Jones byline list"),
    "stories": (GENERIC, "generic news noun/newsletter template"),
    "terms": (GENERIC, "terms of use / general noun"),
    "clinton": (POLICY, "political actor"),
    "type": (GENERIC, "generic noun"),
    "deep": (GENERIC, "generic adjective / donation phrase"),
    "grapple": (GENERIC, "generic verb; consent/fundraising copy"),
    "directly": (GENERIC, "adverb"),
    "bernie": (POLICY, "political actor"),
    "democratic": (POLICY, "party/political adjective"),
    "huffpost": (MEDIA, "media brand/contributor footer"),
    "spinelli": (AUTHOR, "Mother Jones byline list"),
}


def main():
    rows = []
    for side, label in (("C", "保守派C"), ("L", "自由派L")):
        f = E5 / f"E5_总体Top30_{label}_原始自然构成.csv"
        t = pd.read_csv(f, keep_default_na=False)
        for r in t.itertuples():
            cat, note = AUDIT[r.term]
            rows.append({
                "direction": side, "rank_boot_z": int(r.rank), "term": r.term,
                "z_boot": r.z_boot, "delta": r.delta, "prev_C": r.prev_C, "prev_L": r.prev_L,
                "audit_category": cat, "interpretive_substantive": cat == POLICY, "note": note,
                "coding": "single-analyst desk audit using >=2 English contexts per side; not double annotated",
            })
    out = pd.DataFrame(rows)
    save_csv(out, E5 / "E5_人工审查_Top60.csv")
    summary = []
    for (side, cat), x in out.groupby(["direction", "audit_category"]):
        summary.append({"direction": side, "category": cat, "terms": len(x), "share_of_top30": len(x) / 30})
    s = pd.DataFrame(summary)
    save_csv(s, E5 / "E5_人工审查_分类汇总.csv")
    print(s.to_string(index=False))
    rec = {
        "top_n_each_side": 30,
        "substantive_terms": int(out.interpretive_substantive.sum()),
        "substantive_C": int((out.interpretive_substantive & out.direction.eq("C")).sum()),
        "substantive_L": int((out.interpretive_substantive & out.direction.eq("L")).sum()),
        "limitations": [
            "One analyst, not two independent annotators; categories are provisional and context-dependent.",
            "The audit diagnoses artifacts; it is not classification accuracy or inter-rater reliability.",
            "Some words (e.g. donation, privacy, nonprofit, journalism) have substantive occurrences elsewhere; whole-token chrome exclusion is a coarse remedy.",
        ],
    }
    (E5 / "E5_人工审查_摘要.json").write_text(json.dumps(rec, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(rec, ensure_ascii=False))


if __name__ == "__main__":
    main()
