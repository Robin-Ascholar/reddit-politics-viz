"""Validate the A4 (V1/V2) and A6 evidence/index frontend static exports."""

from __future__ import annotations

import csv
import gzip
import hashlib
import importlib.util
import json
import sys
import unittest
from collections import Counter
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
EXPORTER_PATH = ROOT / "scripts" / "export_a4_a6_frontend_data.py"
PUBLIC_DATA = ROOT / "src" / "frontend" / "public" / "data"

spec = importlib.util.spec_from_file_location("export_a4_a6_frontend_data", EXPORTER_PATH)
assert spec and spec.loader
exporter = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = exporter
spec.loader.exec_module(exporter)


def read_json(name: str) -> dict:
    return json.loads((PUBLIC_DATA / name).read_text(encoding="utf-8"))


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class A4A6FrontendExportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.activity = read_json("a4_activity.json")
        cls.topics = read_json("a4_topic_series.json")
        cls.events = read_json("a4_event_stats.json")
        cls.evidence = read_json("a6_evidence.json")
        cls.manifest = read_json("a6_share_index_manifest.json")

    # ------------------------------------------------------------------
    # V1: A4 activity
    # ------------------------------------------------------------------

    def test_a4_activity_is_the_complete_nontest_table_with_original_fields(self) -> None:
        exported = self.activity
        original = exporter.convert_rows(
            read_csv(exporter.A4_DIR / "A4_时间序列_活动量.csv"),
            exporter.ACTIVITY_SCHEMA,
            "A4 activity",
        )
        self.assertEqual(exported["records"], original)
        self.assertEqual(len(exported["records"]), 10418)
        self.assertEqual(exported["meta"]["scope"], "A4_time_series_nontest")
        self.assertEqual(exported["meta"]["contract_version"], "A6-export-1.0")
        self.assertEqual(
            exported["meta"]["source_sha256"],
            sha256(exporter.A4_DIR / "A4_时间序列_活动量.csv"),
        )
        self.assertEqual(
            Counter(row["status"] for row in exported["records"]),
            {"insufficient": 6705, "exploratory": 2483, "event_ok": 474, "primary": 756},
        )
        self.assertEqual(
            {row["grain"] for row in exported["records"]},
            {"day", "week", "month", "quarter"},
        )
        self.assertFalse(exported["meta"]["a1_e6_baseline"]["included_in_this_file"])
        self.assertEqual(exported["meta"]["test_isolation"]["test_rows_included"], 0)

    def test_activity_relative_change_keeps_the_denominator_guard(self) -> None:
        records = self.activity["records"]
        self.assertEqual(sum(row["n_shares"] == 0 for row in records), 768)
        for row in records:
            if row["rel_change_allowed"]:
                self.assertIsNotNone(row["rel_change_prev_pct"])
                self.assertGreater(row["n_shares"], 0)
            else:
                self.assertIsNone(row["rel_change_prev_pct"])
        self.assertEqual(self.activity["meta"]["relative_change"]["unit"], "percent")
        self.assertEqual(
            self.activity["meta"]["relative_change"]["display_when_not_allowed"],
            "不可计算",
        )

    # ------------------------------------------------------------------
    # V2: A4 topic time series
    # ------------------------------------------------------------------

    def test_a4_topic_series_is_complete_and_retains_null_zero_denominators(self) -> None:
        exported = self.topics
        original = exporter.convert_rows(
            read_csv(exporter.A4_DIR / "A4_时间序列_主题.csv"),
            exporter.TOPIC_SERIES_SCHEMA,
            "A4 topic series",
        )
        self.assertEqual(exported["records"], original)
        self.assertEqual(len(exported["records"]), 5486)
        self.assertEqual(
            Counter(row["status"] for row in exported["records"]),
            {"primary": 3185, "event_ok": 832, "insufficient": 780, "exploratory": 689},
        )
        null_shares = [row for row in exported["records"] if row["share"] is None]
        self.assertEqual(len(null_shares), 234)
        self.assertTrue(all(row["n_shares"] == 0 for row in null_shares))
        self.assertEqual(sum(row["ci_low"] is None for row in exported["records"]), 780)
        self.assertTrue(
            all(row["share"] is not None for row in exported["records"] if row["n_shares"] > 0)
        )

    def test_topic_low_support_is_not_rewritten_into_a_false_zero_or_missing(self) -> None:
        records = self.topics["records"]
        low_hit_zero = [
            row
            for row in records
            if row["topic_support"] == "low_topic_hits" and row["share"] == 0
        ]
        self.assertEqual(len(low_hit_zero), 73)
        self.assertTrue(all(row["n_topic_hits"] == 0 for row in low_hit_zero))
        rules = self.topics["meta"]["topic_support_rules"]
        self.assertEqual(rules["low_topic_hits"], "n_topic_hits < 30")
        self.assertEqual(rules["raw_zero_share_rows_retained"], 73)
        self.assertEqual(rules["raw_null_share_rows_zero_denominator"], 234)
        self.assertIn("do not draw a 0% share", rules["display_rule"])
        self.assertFalse(self.topics["meta"]["a1_e6_baseline"]["included_in_this_file"])

    def test_topic_series_keeps_a4_interval_only_for_supported_cells(self) -> None:
        for row in self.topics["records"]:
            self.assertEqual(row["ci_low"] is None, row["ci_high"] is None)
            if row["status"] == "insufficient":
                self.assertIsNone(row["ci_low"])
            else:
                self.assertLessEqual(row["ci_low"], row["ci_high"])
        self.assertEqual(self.topics["meta"]["uncertainty"]["bootstrap_replicates"], 500)

    # ------------------------------------------------------------------
    # V1/V2: A4 event registry, windows and topic changes
    # ------------------------------------------------------------------

    def test_event_stats_have_all_three_source_tables_and_status_fields(self) -> None:
        exported = self.events
        source_rows = {
            "events": exporter.convert_rows(
                read_csv(exporter.A4_DIR / "A4_事件清单.csv"),
                exporter.EVENT_LIST_SCHEMA,
                "A4 event list",
            ),
            "windows": exporter.convert_rows(
                read_csv(exporter.A4_DIR / "A4_事件窗口_汇总.csv"),
                exporter.EVENT_WINDOW_SCHEMA,
                "A4 event windows",
            ),
            "topic_changes": exporter.convert_rows(
                read_csv(exporter.A4_DIR / "A4_事件变化_主题.csv"),
                exporter.EVENT_CHANGE_SCHEMA,
                "A4 event topic changes",
            ),
        }
        for name, rows in source_rows.items():
            self.assertEqual(exported[name], rows)
            self.assertEqual(exported["meta"]["counts"][name], len(rows))
        self.assertEqual(
            exported["meta"]["counts"],
            {"events": 13, "windows": 56, "topic_changes": 182},
        )
        self.assertEqual(exported["meta"]["primary_events"][0], "2016-11-08")
        self.assertEqual(len(exported["meta"]["primary_events"]), 6)
        self.assertEqual(exported["meta"]["background_events"], ["2020-03-13"])
        self.assertTrue(all(row["content_time_valid"] is False for row in exported["events"]))
        self.assertEqual(
            Counter(row["tier"] for row in exported["topic_changes"]),
            {"A": 50, "B": 42, "C": 90},
        )
        self.assertTrue(all(row["status"] for row in exported["windows"] + exported["topic_changes"]))

    def test_event_relative_changes_null_when_guard_fails_but_keep_raw_diagnostic(self) -> None:
        changes = self.events["topic_changes"]
        self.assertEqual(sum(not row["rel_allowed"] for row in changes), 21)
        for row in changes:
            if row["rel_allowed"]:
                for key in ("rel_pct", "rel_ci_low", "rel_ci_high"):
                    self.assertIsNotNone(row[key])
            else:
                for key in ("rel_pct", "rel_ci_low", "rel_ci_high"):
                    self.assertIsNone(row[key])
                self.assertIsNotNone(row["rel_pct_raw"])
        self.assertEqual(self.events["meta"]["relative_change"]["guard"]["min_baseline_n"], 100)
        self.assertEqual(
            self.events["meta"]["relative_change"]["guard"]["min_baseline_share_pp"],
            2.0,
        )

    def test_event_windows_are_half_open_and_reuse_only_registered_events(self) -> None:
        event_ids = {row["event_id"] for row in self.events["events"]}
        for row in self.events["windows"]:
            self.assertIn(row["event_id"], event_ids)
            self.assertLess(row["window_start_utc"], row["window_end_utc"])
            self.assertIn(row["width_days"], {7, 14, 28, 56})
            self.assertIn(row["period"], {"pre", "post"})
        for row in self.events["topic_changes"]:
            self.assertIn(row["event_id"], event_ids)
            self.assertEqual(row["width_days"], 28)
        self.assertIn("half-open", self.events["meta"]["window_semantics"])
        self.assertIn("not causal", self.events["meta"]["limitations"][0].lower())

    # ------------------------------------------------------------------
    # V6: A6 representative evidence
    # ------------------------------------------------------------------

    def test_a6_evidence_preserves_all_1222_typed_rows(self) -> None:
        exported = self.evidence
        original = exporter.convert_rows(
            read_csv(exporter.A6_EVIDENCE_CSV),
            exporter.EVIDENCE_SCHEMA,
            "A6 representative evidence",
        )
        self.assertEqual(exported["records"], original)
        self.assertEqual(len(exported["records"]), 1222)
        self.assertEqual(len({row["evidence_id"] for row in exported["records"]}), 1222)
        self.assertEqual(
            exported["meta"]["counts"]["by_type"],
            {
                "event_window_example": 216,
                "term_occurrence_example": 460,
                "topic_highweight_example": 78,
                "topic_pair_highweight_example": 468,
            },
        )
        self.assertEqual(exported["meta"]["counts"]["by_group"], {"C": 611, "L": 611})
        self.assertEqual(exported["meta"]["counts"]["unique_share_ids"], 991)
        self.assertTrue(exported["meta"]["not_probability_sample"])
        self.assertTrue(exported["meta"]["all_rows_nontest"])
        self.assertEqual(exported["meta"]["test_isolation"]["test_rows_included"], 0)
        self.assertEqual(exported["meta"]["contract_version"], "A6-export-1.0")
        self.assertEqual(list(exported["records"][0]), list(exporter.EVIDENCE_SCHEMA))
        self.assertTrue(all(len(row["excerpt"]) <= 420 for row in exported["records"]))

    def test_a6_evidence_stays_in_its_own_layer_and_explains_query_semantics(self) -> None:
        meta = self.evidence["meta"]
        self.assertFalse(meta["a5_layer"]["included_in_this_file"])
        self.assertEqual(meta["a5_layer"]["source_role"], "supplementary_reference")
        self.assertTrue(
            all(
                row["evidence_type"] in meta["evidence_types"]
                and "A5" not in row["evidence_type"]
                and not row["scope_ref"].startswith("A5")
                for row in self.evidence["records"]
            )
        )
        self.assertIn("not_precomputed", meta["empty_result_policy"])
        self.assertIn("test_isolated", meta["empty_result_policy"])
        self.assertIn("topic_id", meta["query_fields"])
        self.assertIn("split on whitespace", meta["view_refs_semantics"].lower())
        self.assertEqual(len(meta["field_dictionary"]), 31)

    # ------------------------------------------------------------------
    # V6: static gzip shards of the complete non-test index
    # ------------------------------------------------------------------

    def test_index_manifest_publishes_only_complete_nontest_partitions(self) -> None:
        meta = self.manifest["meta"]
        self.assertEqual(meta["schema"], "reddit-politics-viz.a6-share-index-manifest.v1")
        self.assertEqual(meta["row_count"], 220162)
        self.assertEqual(meta["source_rows"], 220832)
        self.assertEqual(meta["source_rows"] - meta["row_count"], 670)
        self.assertEqual(meta["test_isolation"]["excluded_test_shares"], 670)
        self.assertEqual(meta["test_isolation"]["test_rows_included"], 0)
        self.assertEqual(meta["column_count"], 49)
        self.assertEqual(meta["shard_count"], 104)
        self.assertEqual(len(meta["columns"]), 49)
        self.assertEqual(set(meta["field_types"]), set(meta["columns"]))
        self.assertEqual(sum(shard["row_count"] for shard in self.manifest["shards"]), 220162)
        self.assertEqual(meta["group_row_counts"], {"C": 198690, "L": 21472})
        self.assertIn("empty_result_semantics", meta["test_isolation"])

    def test_every_gzip_shard_matches_its_manifest_and_evidence_joins(self) -> None:
        meta = self.manifest["meta"]
        evidence_by_share: dict[str, list[dict]] = {}
        for row in self.evidence["records"]:
            evidence_by_share.setdefault(row["share_id"], []).append(row)
        matched_evidence_shares: set[str] = set()
        seen_share_ids: set[str] = set()
        total_rows = 0

        for shard in self.manifest["shards"]:
            path = PUBLIC_DATA / shard["path"]
            self.assertTrue(path.is_file(), shard["path"])
            self.assertFalse(Path(shard["path"]).is_absolute())
            self.assertEqual(path.parent.name, "a6_index")
            compressed = path.read_bytes()
            self.assertEqual(len(compressed), shard["bytes"])
            self.assertEqual(hashlib.sha256(compressed).hexdigest(), shard["sha256"])
            payload = json.loads(gzip.decompress(compressed).decode("utf-8"))
            self.assertEqual(payload["meta"]["schema"], "reddit-politics-viz.a6-share-index-shard.v1")
            self.assertEqual(payload["meta"]["row_count"], shard["row_count"])
            self.assertEqual(payload["columns"], meta["columns"])
            self.assertEqual(len(payload["records"]), shard["row_count"])
            self.assertEqual(shard["g"], payload["meta"]["g"])
            self.assertEqual(shard["quarter"], payload["meta"]["quarter"])

            for row in payload["records"]:
                self.assertFalse(row["is_test"])
                self.assertTrue(row["default_visible"])
                self.assertNotEqual(row["split"], "test")
                self.assertEqual(row["g"], shard["g"])
                self.assertEqual(row["quarter"], shard["quarter"])
                self.assertEqual(row["share_id"], f"{row['g']}:{row['idx']}")
                self.assertNotIn(row["share_id"], seen_share_ids)
                seen_share_ids.add(row["share_id"])
                total_rows += 1
                if row["share_id"] in evidence_by_share:
                    for evidence in evidence_by_share[row["share_id"]]:
                        self.assertEqual(row["g"], evidence["g"])
                        self.assertEqual(row["body_hash"], evidence["body_hash"])
                        self.assertEqual(row["body_id"], evidence["body_id"])
                        self.assertEqual(row["date_utc"], evidence["date_utc"])
                        self.assertEqual(row["sentiment"], evidence["sentiment"])
                        self.assertEqual(row["source"], evidence["source"])
                    matched_evidence_shares.add(row["share_id"])

        self.assertEqual(total_rows, 220162)
        self.assertEqual(len(seen_share_ids), 220162)
        self.assertEqual(matched_evidence_shares, set(evidence_by_share))
        self.assertEqual(len(matched_evidence_shares), 991)

    def test_canonical_builders_match_the_checked_in_static_files(self) -> None:
        self.assertEqual(self.activity, exporter.build_a4_activity())
        self.assertEqual(self.topics, exporter.build_a4_topic_series())
        self.assertEqual(self.events, exporter.build_a4_event_stats())
        self.assertEqual(self.evidence, exporter.build_a6_evidence())

    def test_index_shards_are_deterministically_reproducible_when_full_index_is_local(self) -> None:
        source = exporter.index_source_path()
        if not source.is_file():
            self.skipTest("full local A6 index csv.gz is unavailable; checked-in shards are still verified")
        self.assertEqual(self.manifest, exporter.build_a6_index_bundle(write_shards=False))


if __name__ == "__main__":
    unittest.main()
