"""Reconstruct A5 pair samples and prepare a private, blind review worksheet."""
import argparse
import csv
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path

import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parents[3]
INPUT = ROOT / "data/supplementary/binghamton_2024_election/qualified"
A5 = ROOT / "reports/A5/E6_正式分析与交付"
REVIEW = ROOT / "reports/A5/message_review"
PAIRS = (("conservative", "democrats"), ("republican", "democrats"))
TOPICS = dict(E="选举与竞选", P="政策与治理", I="意识形态与身份", M="媒体与社区",
              S="社会与文化", F="外交与国际", J="司法与执法", V="政治暴力与安保", O="其他", U="语境不足")


def read_table(file):
    with file.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def pair_members():
    accounts = defaultdict(dict)
    for row in read_table(A5 / "A5_账号社区_参与长表.csv"):
        accounts[row["account_id"]][row["community"]] = int(row["w_uv"])
    expected = {}
    for a, b in PAIRS:
        for account, counts in accounts.items():
            if a in counts and b in counts:
                for community in (a, b):
                    key = account, community
                    if key in expected:
                        raise ValueError("Overlapping pairs require a separate deduplication rule")
                    expected[key] = (a, counts[community])
    return expected


def extract():
    manifest = json.loads((INPUT / "manifest.json").read_text())
    path = ROOT / manifest["path"]
    with path.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != manifest["sha256"]:
            raise ValueError("Wrong 2024 input file")
    expected = pair_members()
    messages = {}
    evidence = defaultdict(set)
    for batch in pq.ParquetFile(path).iter_batches(batch_size=1024):
        for row in batch.to_pylist():
            meta = row["metadata"]
            community = meta["subreddit"]["name"].lower()
            post = meta["post"]
            evidence[community].add(post["title"])
            if community not in {"conservative", "democrats", "republican"}:
                continue
            path_messages = row["conversations"]
            for index, message in enumerate(path_messages):
                author = message["metadata"]["author"]
                account = "U_" + digest("a5-account-v1|" + str(author))[:16]
                key = account, community
                if key not in expected:
                    continue
                timestamp = message["metadata"]["created_utc"]
                body = message["content"] or ""
                fingerprint = digest(json.dumps([community, author, timestamp, body], ensure_ascii=False))
                item = messages.setdefault(fingerprint, dict(pair=expected[key][0], community=community,
                    account=account, author=author, timestamp=timestamp, body=body, contexts=[]))
                context = [post["title"], *[m["content"] for m in path_messages[:index]]]
                if context not in item["contexts"]:
                    item["contexts"].append(context)
    counts = Counter((m["account"], m["community"]) for m in messages.values())
    if counts != {key: value[1] for key, value in expected.items()}:
        raise ValueError("Message counts do not reconcile with the frozen A5 table")
    rows = sorted(messages.items(), key=lambda x: (x[1]["pair"], x[1]["community"], x[1]["timestamp"], x[0]))
    return rows, evidence


def write_csv(path, fields, rows):
    with path.open("w", newline="", encoding="utf-8-sig") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def blind_sheet(rows, directory):
    # Include every message, in a stable order independent of the first labels.
    sheet = []
    for key, item in sorted(rows, key=lambda r: digest("review-v1|" + r[0])):
        context = item["contexts"][0]
        sheet.append(dict(fingerprint=key, community=item["community"], title=context[0],
                          context=json.dumps(context[1:], ensure_ascii=False),
                          body=item["body"], topics="", reason=""))
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = directory / "blind_review.csv"
    if path.exists():
        raise FileExistsError(f"Preserve the existing review: {path}")
    write_csv(path, list(sheet[0]), sheet)


def labels(path, keys):
    result = {}
    for row in read_table(path):
        key, codes = row["fingerprint"], row["topics"].strip()
        if key in result or key not in keys:
            raise ValueError("Duplicate or unknown message fingerprint")
        if not codes or set(codes) - TOPICS.keys() or len(set(codes)) != len(codes):
            raise ValueError(f"Invalid labels for {key}")
        if len(codes) > 1 and set(codes) & {"O", "U"}:
            raise ValueError("Other and insufficient context are exclusive")
        if not row["reason"].strip():
            raise ValueError(f"Missing evidence for {key}")
        result[key] = codes
    if not result:
        raise ValueError("No reviewed messages")
    return result


def summarize(rows, first):
    output = []
    groups = [("all", "all", rows)]
    for pair, other in PAIRS:
        sample = [(k, m) for k, m in rows if m["pair"] == pair]
        groups.append((pair, "all", sample))
        for community in (pair, other):
            groups.append((pair, community, [(k, m) for k, m in sample if m["community"] == community]))
    for pair, community, sample in groups:
        codes = [first[k] for k, _ in sample]
        output.append(dict(pair=pair, community=community, messages=len(sample),
                           accounts=len({m["account"] for _, m in sample}),
                           title_matches=sum(m["body"].strip() == m["contexts"][0][0].strip() for _, m in sample),
                           multi_label=sum(len(c) > 1 for c in codes),
                           **{code: sum(code in c for c in codes) for code in TOPICS}))
    return output


def compare(first, second):
    diff = [k for k, codes in second.items() if set(codes) != set(first[k])]
    return dict(reviewed=len(second), exact_matches=len(second) - len(diff),
                agreement=(len(second) - len(diff)) / len(second), disagreements=diff)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--blind", type=Path, help="Write a local reviewer sheet outside the repository")
    parser.add_argument("--second", type=Path, help="Compare a completed second review, including partial reviews")
    parser.add_argument("--check", action="store_true", help="Verify published summary instead of rewriting it")
    args = parser.parse_args()
    rows, evidence = extract()
    keys = {key for key, _ in rows}
    if len(keys) != 173 or len(evidence) != 23:
        raise ValueError("Unexpected A5 sample")
    if args.blind:
        if args.blind.resolve().is_relative_to(ROOT):
            raise ValueError("Keep raw messages outside the repository")
        blind_sheet(rows, args.blind)
        return
    first = labels(REVIEW / "annotations.csv", keys)
    if first.keys() != keys:
        raise ValueError("Missing first-pass annotations")
    communities = read_table(REVIEW / "communities.csv")
    if len(communities) != 23 or {c["community"] for c in communities} != evidence.keys():
        raise ValueError("Community coverage mismatch")
    for row in communities:
        titles = evidence[row["community"]]
        counts = [len(titles), *(sum(name in title.lower() for title in titles)
                                 for name in ("trump", "harris"))]
        if counts != [int(row[field]) for field in ("distinct_titles", "trump_titles", "harris_titles")]:
            raise ValueError(f"Incorrect title counts for {row['community']}")
    if args.second:
        print(json.dumps(compare(first, labels(args.second, keys)), indent=2))
        return
    summary = summarize(rows, first)
    path = REVIEW / "summary.csv"
    if args.check:
        if read_table(path) != [{k: str(v) for k, v in row.items()} for row in summary]:
            raise ValueError("Summary differs from current annotations")
    else:
        write_csv(path, list(summary[0]), summary)
    print(f"Validated {len(first)} messages, {len(communities)} communities, {len(summary)} aggregates")


if __name__ == "__main__":
    main()
