"""Match local 2024 Reddit comments to the review sample without publishing identifiers."""
import argparse
import json
from collections import defaultdict
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen

from review_messages import extract

API = "https://arctic-shift.photon-reddit.com/api"


def fetch(endpoint, params):
    url = API + "/" + endpoint + "?" + urlencode(params)
    with urlopen(url, timeout=15) as response:
        return json.load(response)["data"]


def collect(rows):
    """Use community/time windows, never send author names or message bodies in queries."""
    windows = {(m["community"], m["timestamp"]) for _, m in rows}
    records = {}
    for community, timestamp in sorted(windows):
        batch = fetch("comments/search", dict(subreddit=community, after=timestamp - 1,
                      before=timestamp + 1, limit=100, fields="id,subreddit,author,created_utc,body,parent_id,link_id"))
        for comment in batch:
            records[comment["id"]] = comment
    parents = {c["parent_id"][3:] for c in records.values() if (c.get("parent_id") or "").startswith("t1_")}
    if parents:
        for parent in fetch("comments/ids", {"ids": ",".join(sorted(parents)),
                            "fields": "id,subreddit,author,created_utc,body,parent_id,link_id"}):
            records[parent["id"]] = parent
    return list(records.values())


def match(rows, records):
    by_id = {}
    index = defaultdict(set)
    for record in records:
        identifier = record["id"].removeprefix("t1_")
        if identifier in by_id and record != by_id[identifier]:
            raise ValueError("Conflicting records for one comment ID")
        by_id[identifier] = record
        key = (record["subreddit"].lower(), record["author"], record["created_utc"], record["body"])
        index[key].add(identifier)
    output = []
    for fingerprint, item in rows:
        key = (item["community"], item["author"], item["timestamp"], item["body"])
        candidates = index.get(key, set())
        if len(candidates) != 1:
            status = "ambiguous" if candidates else "unmatched"
        else:
            child = by_id[next(iter(candidates))]
            parent_id, link = child.get("parent_id") or "", child.get("link_id") or ""
            parent = by_id.get(parent_id[3:]) if parent_id.startswith("t1_") else None
            if link.startswith("t3_") and link == parent_id:
                status = "top_level"
            elif (parent and link.startswith("t3_") and parent.get("link_id") == link
                  and parent["subreddit"].lower() == item["community"]
                  and parent["created_utc"] <= item["timestamp"]
                  and parent["author"] not in (None, "", "[deleted]", "[removed]")):
                status = "verified_comment_parent"
            else:
                status = "unresolved_parent"
        result = dict(fingerprint=fingerprint, status=status, direct_replies=None)
        if status == "verified_comment_parent":
            result["direct_replies"] = {"child_id": child["id"], "parent_id": parent_id, "link_id": link}
        output.append(result)
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--comments", type=Path, help="Local JSONL, one native comment per line including parents")
    source.add_argument("--fetch", action="store_true", help="Request the sample time windows from Arctic Shift")
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    from review_messages import ROOT
    if args.output.resolve().is_relative_to(ROOT) or args.output.exists():
        parser.error("Choose a new output file outside the repository")
    rows, _ = extract()
    if args.fetch:
        records = collect(rows)
    else:
        with args.comments.open(encoding="utf-8") as stream:
            records = [json.loads(line) for line in stream if line.strip()]
    result = match(rows, records)
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump(result, stream, indent=2)
    print(f"Verified {sum(r['direct_replies'] is not None for r in result)} of {len(result)} messages")


if __name__ == "__main__":
    main()
