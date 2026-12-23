"""Check the two V3 A3 formal exports, including sign orientation and weights."""

from __future__ import annotations

import csv
import importlib.util
import json
import math
import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
EXPORTER_PATH = ROOT / "scripts" / "export_targeted_frontend_data.py"
PUBLIC_DATA = ROOT / "src" / "frontend" / "public" / "data"

spec = importlib.util.spec_from_file_location("export_targeted_frontend_data", EXPORTER_PATH)
assert spec and spec.loader
exporter = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = exporter
spec.loader.exec_module(exporter)


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


class V3FrontendExportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.natural = json.loads(
            (PUBLIC_DATA / "term_comparison_natural.json").read_text(encoding="utf-8")
        )
        cls.r3 = json.loads(
            (PUBLIC_DATA / "term_comparison_r3.json").read_text(encoding="utf-8")
        )
        cls.sources = {
            "natural": read_csv(exporter.A3_NATURAL),
            "r3": read_csv(exporter.A3_R3),
        }

    def test_exports_are_separate_main_boards(self) -> None:
        self.assertEqual(self.natural["meta"]["scope"], "overall_dev_natural")
        self.assertEqual(self.r3["meta"]["scope"], "R3_source_balanced_common_sources")
        self.assertFalse(self.natural["meta"]["weighted"])
        self.assertTrue(self.r3["meta"]["weighted"])
        self.assertEqual(len(self.natural["records"]), 8433)
        self.assertEqual(len(self.r3["records"]), 1478)
        self.assertEqual(len({r["term"] for r in self.natural["records"]}), 8433)
        self.assertEqual(len({r["term"] for r in self.r3["records"]}), 1478)
        self.assertNotEqual(
            {r["term"] for r in self.natural["records"]},
            {r["term"] for r in self.r3["records"]},
        )

    def test_required_fields_types_and_static_metadata(self) -> None:
        required = {
            "term",
            "wloMain",
            "qBh",
            "zScore",
            "delta",
            "ciLow",
            "ciHigh",
            "direction",
            "weighted",
            "conservative",
            "liberal",
        }
        for name, exported in (("natural", self.natural), ("r3", self.r3)):
            meta = exported["meta"]
            self.assertEqual(meta["schema"], "reddit-politics-viz.a3-term-comparison.v1")
            self.assertTrue(meta["staticPopulation"])
            self.assertIn("do not recompute", meta["refilterPolicy"].lower())
            self.assertEqual(meta["orientation"]["positive"], "liberal")
            self.assertEqual(meta["orientation"]["negative"], "conservative")
            self.assertEqual(meta["ci"]["replicates"], 500)
            self.assertEqual(meta["ci"]["level"], 0.95)
            self.assertEqual(meta["multipleTesting"]["field"], "qBh")
            for record in exported["records"]:
                self.assertTrue(required <= record.keys(), name)
                self.assertTrue(record["wloMain"])
                self.assertLess(record["qBh"], 0.05)
                self.assertIsInstance(record["zScore"], (int, float))
                for group in ("conservative", "liberal"):
                    self.assertEqual(record[group].keys(), {"count", "docCount", "rate"})
                    self.assertTrue(0 <= record[group]["rate"] <= 1)

    def test_direction_is_liberal_positive_and_ci_bounds_are_flipped(self) -> None:
        for name, exported in (("natural", self.natural), ("r3", self.r3)):
            source = {row["term"]: row for row in self.sources[name]}
            for record in exported["records"]:
                raw = source[record["term"]]
                self.assertEqual(record["delta"], -float(raw["delta"]))
                self.assertEqual(record["zScore"], -float(raw["z_boot"]))
                self.assertEqual(record["ciLow"], -float(raw["delta_ci_high"]))
                self.assertEqual(record["ciHigh"], -float(raw["delta_ci_low"]))
                self.assertEqual(record["qBh"], float(raw["q_boot_BH"]))
                self.assertTrue(record["ciLow"] <= record["delta"] <= record["ciHigh"])
                self.assertEqual(record["direction"], {"C": "conservative", "L": "liberal"}[raw["side"]])
                self.assertEqual(record["zScore"] > 0, record["direction"] == "liberal")
                self.assertEqual(record["delta"] > 0, record["direction"] == "liberal")

    def test_natural_counts_are_raw_integers_and_rate_is_document_prevalence(self) -> None:
        meta = self.natural["meta"]
        self.assertEqual(meta["denominators"]["conservative"], {"docTotal": 198642})
        self.assertEqual(meta["denominators"]["liberal"], {"docTotal": 21471})
        source = {row["term"]: row for row in self.sources["natural"]}
        for record in self.natural["records"]:
            raw = source[record["term"]]
            self.assertFalse(record["weighted"])
            for group, suffix in (("conservative", "C"), ("liberal", "L")):
                stats = record[group]
                self.assertIs(type(stats["count"]), int)
                self.assertIs(type(stats["docCount"]), int)
                self.assertEqual(stats["count"], int(raw[f"y_{suffix}"]))
                self.assertEqual(stats["docCount"], int(raw[f"n_{suffix}"]))
                self.assertEqual(stats["rate"], float(raw[f"prev_{suffix}"]))
                self.assertTrue(
                    math.isclose(
                        stats["rate"],
                        stats["docCount"] / meta["denominators"][group]["docTotal"],
                        rel_tol=1e-7,
                        abs_tol=1e-12,
                    )
                )

    def test_r3_counts_are_weighted_fractional_and_never_raw_counts(self) -> None:
        meta = self.r3["meta"]
        self.assertTrue(meta["denominators"]["conservative"]["weighted"])
        self.assertTrue(meta["denominators"]["liberal"]["weighted"])
        self.assertEqual(meta["denominators"]["conservative"]["docTotal"], 88060)
        self.assertEqual(meta["denominators"]["liberal"]["docTotal"], 15146)
        source = {row["term"]: row for row in self.sources["r3"]}
        fractional_counts = 0
        fractional_docs = 0
        for record in self.r3["records"]:
            raw = source[record["term"]]
            self.assertTrue(record["weighted"])
            for group, suffix in (("conservative", "C"), ("liberal", "L")):
                stats = record[group]
                self.assertIs(type(stats["count"]), float)
                self.assertIs(type(stats["docCount"]), float)
                self.assertEqual(stats["count"], float(raw[f"y_{suffix}_weighted"]))
                self.assertEqual(
                    stats["docCount"], float(raw[f"n_{suffix}_weighted_presence"])
                )
                self.assertEqual(stats["rate"], float(raw[f"prev_{suffix}"]))
                fractional_counts += stats["count"] != int(stats["count"])
                fractional_docs += stats["docCount"] != int(stats["docCount"])
                self.assertTrue(
                    math.isclose(
                        stats["rate"],
                        stats["docCount"] / meta["denominators"][group]["docTotal"],
                        rel_tol=1e-7,
                        abs_tol=1e-12,
                    )
                )
        self.assertGreater(fractional_counts, 0)
        self.assertGreater(fractional_docs, 0)

    def test_checked_in_json_matches_deterministic_builder(self) -> None:
        self.assertEqual(self.natural, exporter.build_term_comparison_natural())
        self.assertEqual(self.r3, exporter.build_term_comparison_r3())


if __name__ == "__main__":
    unittest.main()
