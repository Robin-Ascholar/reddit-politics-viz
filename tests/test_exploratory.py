"""Tests target statistical units and leakage, not rendered chart pixels."""

from collections import Counter
import unittest

from src.analysis.exploratory import balanced_sample, contrast, event_counts, terms
from src.analysis.handoff import iter_model_chunks, iter_records_with_predictions
from src.preprocessing.prepare_analysis import prepare
import test_analysis_ready as ready_fixtures


class ExploratoryTests(unittest.TestCase):
    def records(self):
        rows = []
        for month in ["2020-01", "2020-02"]:
            for community in ["conservative", "liberal"]:
                for i in range(8 if community == "conservative" else 3):
                    rows.append(dict(record_id=f"{month}-{community}-{i}", model_document_id=f"m-{month}-{community}-{i}",
                                     date_utc=month + "-10", subreddit=community, is_recommended=True,
                                     domain="shared.example" if i < 2 else community + ".example"))
        rows.append({**rows[0], "record_id": "duplicate-observation"})
        rows.append({**rows[0], "record_id": "unpaired-month", "date_utc": "2019-01-01"})
        return rows

    def test_same_month_sampling_is_balanced_and_order_independent(self):
        rows = self.records()
        sample, balance = balanced_sample(rows, cap=2)
        reversed_sample, _ = balanced_sample(list(reversed(rows)), cap=2)
        self.assertEqual([row["record_id"] for row in sample], [row["record_id"] for row in reversed_sample])
        self.assertEqual(len(balance), 2)
        self.assertEqual(Counter((row["date_utc"][:7], row["subreddit"]) for row in sample),
                         {("2020-01", "conservative"): 2, ("2020-01", "liberal"): 2, ("2020-02", "conservative"): 2, ("2020-02", "liberal"): 2})

    def test_domain_matching_never_uses_unshared_hosts(self):
        sample, _ = balanced_sample(self.records(), cap=5, match_domain=True)
        self.assertEqual({row["domain"] for row in sample}, {"shared.example"})
        self.assertEqual(len(sample), 8)

    def test_strict_sampling_respects_separate_quality_profile(self):
        records = self.records()
        for row in records:
            row["is_strict"] = row["model_document_id"].endswith("-0")
        sample, _ = balanced_sample(records, profile="strict")
        self.assertEqual(len(sample), 4)
        self.assertTrue(all(row["is_strict"] for row in sample))

    def test_source_control_reference_has_identical_month_counts(self):
        records = self.records()
        controlled, _ = balanced_sample(records, cap=2, match_domain=True, month_cap=1)
        quotas = Counter(row["date_utc"][:7] for row in controlled if row["subreddit"] == "conservative")
        reference, _ = balanced_sample(records, month_quotas=quotas)
        self.assertEqual(Counter((row["date_utc"][:7], row["subreddit"]) for row in controlled),
                         Counter((row["date_utc"][:7], row["subreddit"]) for row in reference))
        duplicate = {**records[0], "record_id": "syndicated-copy", "domain": "another.example"}
        result, _ = balanced_sample(records + [duplicate], match_domain=True, cap=5, month_cap=20)
        identities = [(row["date_utc"][:7], row["subreddit"], row["model_document_id"]) for row in result]
        self.assertEqual(len(identities), len(set(identities)))

    def test_tokens_preserve_negation_and_document_presence(self):
        self.assertEqual(terms("No, NOT, never! economy economy https://example.com/tracker"), {"no", "not", "never", "economy"})
        self.assertIn("isn't", terms("It isn't clear."))

    def test_contrast_uses_document_denominators(self):
        rows = contrast({"conservative": Counter(economy=5), "liberal": Counter(economy=5)},
                        {"conservative": 10, "liberal": 20})
        self.assertEqual(rows[0]["delta_liberal_minus_conservative_per_1000"], -250)

    def test_event_day_and_window_bounds_are_separate(self):
        data = [dict(subreddit="liberal", date_utc=date, is_recommended=eligible, model_document_id="x")
                for date, eligible in [("2020-10-03", True), ("2020-10-04", True), ("2020-11-03", True), ("2020-11-04", False), ("2020-12-03", True), ("2020-12-04", True)]]
        result = event_counts(data, [dict(id="election", date="2020-11-03")], {"x": {"election"}})
        row = next(row for row in result if row["window_days"] == 30 and row["community"] == "liberal")
        self.assertEqual((row["before"], row["day"], row["after"]), (1, 1, 2))
        self.assertEqual(row["after_recommended"], 1)
        self.assertEqual(row["after_keyword_screened"], 1)

    def test_predictions_broadcast_to_observations_and_reject_bad_joins(self):
        case = ready_fixtures.AnalysisReadyTests()
        fixture = case.fixture()
        self.addCleanup(case.doCleanups)
        prepare(fixture.root, "course", size=32, overlap=4)
        folder = fixture.root / "data/processed/analysis_ready/course"
        chunks = list(iter_model_chunks(folder))
        model = chunks[0]["model_document_id"]
        output = list(iter_records_with_predictions(folder, [{"model_document_id": model, "topic_id": "T-demo"}]))
        self.assertEqual(len(output), 9)
        self.assertTrue(any(row["prediction_status"] == "available" for row in output))
        self.assertEqual(sum(row["prediction_status"] == "available" for row in output), 3)
        self.assertTrue(any(row["prediction_status"] == "excluded" for row in output))
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            list(iter_records_with_predictions(folder, [{"model_document_id": model}, {"model_document_id": model}]))
        with self.assertRaisesRegex(ValueError, "unknown"):
            list(iter_records_with_predictions(folder, [{"model_document_id": "model_wrong_source"}]))
        with self.assertRaisesRegex(ValueError, "aggregated"):
            list(iter_records_with_predictions(folder, [{"model_document_id": model, "chunk_id": "c1"}]))


if __name__ == "__main__":
    unittest.main()
