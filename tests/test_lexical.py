"""Check counting units, independent arithmetic and real package round-trips."""

from collections import Counter
from copy import deepcopy
import math
import unittest

from src.analysis.lexical import (RESOURCES, build, complete_documents, count_documents,
                                 make_cohorts, score_counts, select_export, stopwords,
                                 unique_in_group, validate_config, validate_export)
from src.preprocessing.common import fingerprint, load_json, save_json
from src.preprocessing.derived import verify_inventory
from src.preprocessing.prepare_analysis import prepare
from src.preprocessing.text_quality import chunks
from src.analysis.verify_lexical import verify
from src.analysis.lexical_diagnostics import diagnose
import test_analysis_ready as fixtures


class LexicalTests(unittest.TestCase):
    def setUp(self):
        self.config = load_json(RESOURCES / "v3-config.json")
        self.config["minimum_combined_document_frequency"] = 1

    def toy(self):
        counts = {"liberal": Counter(economy=9, border=1), "conservative": Counter(economy=1, border=9)}
        dfs = {"liberal": Counter(economy=3, border=1), "conservative": Counter(economy=1, border=3)}
        return counts, dfs, Counter(liberal=3, conservative=3)

    def test_independent_two_word_posterior_and_rates(self):
        result, _ = score_counts(*self.toy(), self.config, strength=4)
        row = next(row for row in result if row["term"] == "economy")
        expected_delta = 2 * math.log(11 / 3)
        self.assertAlmostEqual(row["logOdds"], expected_delta)
        self.assertAlmostEqual(row["zScore"], expected_delta / math.sqrt(1 / 11 + 1 / 3))
        self.assertEqual(row["liberal"]["docFreq"], 3)
        self.assertEqual(row["liberal"]["rawCount"], 9)
        self.assertEqual(row["liberal"]["docRate"], 1)
        self.assertEqual(row["liberal"]["per10k"], 9000)
        validate_export(result, self.config)

    def test_swapping_communities_reverses_scores(self):
        counts, dfs, sizes = self.toy()
        a, _ = score_counts(counts, dfs, sizes, self.config)
        swap = lambda obj: {"liberal": obj["conservative"], "conservative": obj["liberal"]}
        b, _ = score_counts(swap(counts), swap(dfs), swap(sizes), self.config)
        for first, second in zip(sorted(a, key=lambda r: r["term"]), sorted(b, key=lambda r: r["term"])):
            self.assertAlmostEqual(first["zScore"], -second["zScore"])
            self.assertAlmostEqual(first["logOdds"], -second["logOdds"])

    def test_display_df_filter_does_not_change_background_or_totals(self):
        counts, dfs, sizes = self.toy()
        dfs["liberal"]["border"] = dfs["conservative"]["border"] = 1
        before, _ = score_counts(counts, dfs, sizes, self.config)
        self.config["minimum_combined_document_frequency"] = 3
        after, _ = score_counts(counts, dfs, sizes, self.config)
        self.assertEqual(after, [next(row for row in before if row["term"] == "economy")])
        self.assertEqual(after[0]["conservative"]["tokenTotal"], 10)

    def test_zero_counts_and_empty_group_are_explicit(self):
        counts, dfs, sizes = self.toy()
        counts["liberal"]["economy"] = 0
        dfs["liberal"]["economy"] = 0
        result, _ = score_counts(counts, dfs, sizes, self.config)
        validate_export(result, self.config)
        sizes["liberal"] = 0
        result, metadata = score_counts(counts, dfs, sizes, self.config)
        self.assertEqual(result, [])
        self.assertEqual(metadata["status"], "insufficient_data")

    def chunk_fixture(self, text="economy economy border election policy climate reform rights justice"):
        model = "model_" + fingerprint("course_reddit_ideology_v1", "external_news_article", text)
        data = [dict(source_id="course_reddit_ideology_v1", text_kind="external_news_article", model_document_id=model, **row)
                for row in chunks(text, size=5, overlap=2)]
        return model, data, text

    def test_overlap_reconstruction_counts_tokens_once(self):
        model, data, text = self.chunk_fixture()
        result = list(complete_documents(data, {model: len(text.split())}))
        self.assertEqual(result, [(model, text)])
        cohorts = {"sample": [dict(model_document_id=model, subreddit=g) for g in ["liberal", "conservative", "conservative"]]}
        counts, dfs, sizes, _, _ = count_documents(result, cohorts)
        self.assertEqual(counts["sample"]["liberal"]["economy"], 2)
        self.assertEqual(dfs["sample"]["liberal"]["economy"], 1)
        self.assertEqual(counts["sample"]["conservative"]["economy"], 4)
        self.assertEqual(dfs["sample"]["conservative"]["economy"], 2)
        self.assertEqual(sizes["sample"]["conservative"], 2)

    def test_corrupted_overlap_truncation_and_missing_documents_fail(self):
        model, data, text = self.chunk_fixture()
        changed = deepcopy(data)
        changed[1]["text"] = "wrong " + " ".join(changed[1]["text"].split()[1:])
        for case in [changed, data[:-1], []]:
            with self.subTest(case=case), self.assertRaises(ValueError):
                list(complete_documents(case, {model: len(text.split())}))
        altered = deepcopy(data)
        altered[-1]["text"] = altered[-1]["text"].replace("justice", "freedom")
        with self.assertRaisesRegex(ValueError, "changed"):
            list(complete_documents(altered, {model: len(text.split())}))

    def test_shared_articles_preserve_both_communities(self):
        data = [dict(record_id=str(i), model_document_id="same", subreddit=group)
                for i, group in enumerate(["conservative", "liberal", "conservative"])]
        selected = unique_in_group(data)
        self.assertEqual(Counter(row["subreddit"] for row in selected), {"conservative": 1, "liberal": 1})
        self.assertEqual(unique_in_group(list(reversed(data))), selected)

    def test_stopwords_match_layers_and_preserve_names_in_s3(self):
        self.assertEqual([len(stopwords(s)) for s in ["S1", "S2", "S3", "S4"]], [318, 354, 377, 397])
        self.assertNotIn("trump", stopwords("S3"))
        self.assertIn("trump", stopwords("S4"))
        self.assertIn("reuters", stopwords("S3"))
        self.assertNotIn("reuters", stopwords("S2"))

    def test_invalid_parameters_and_score_direction_fail(self):
        for strength in [0, -1, float("nan"), float("inf")]:
            config = {**self.config, "prior_strength": strength}
            with self.assertRaises(ValueError):
                validate_config(config)
        records, _ = score_counts(*self.toy(), self.config)
        records[0]["preferredGroup"] = "wrong"
        with self.assertRaisesRegex(ValueError, "direction"):
            validate_export(records, self.config)

    def test_threshold_boundary_export_and_duplicate_validation(self):
        records = [dict(term=str(z), zScore=z) for z in [3, 2, 1.99, 0, -1.99, -2, -3]]
        self.config.update(export_terms_per_direction=1, export_neutral_terms=1)
        self.assertEqual({r["zScore"] for r in select_export(records, self.config)}, {3, -3, -1.99})
        actual, _ = score_counts(*self.toy(), self.config)
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            validate_export(actual + actual, self.config)

    def test_date_bounds_and_one_group_cohorts_fail(self):
        with self.assertRaises(ValueError):
            make_cohorts([], self.config, "2021-02-01", "2021-01-01")
        with self.assertRaisesRegex(ValueError, "both"):
            make_cohorts([], self.config)

    def test_real_parquet_export_round_trip_and_overwrite_protection(self):
        owner = fixtures.AnalysisReadyTests()
        case = owner.fixture()
        self.addCleanup(owner.doCleanups)
        prepare(case.root, "course", size=32, overlap=4)
        config_path = case.root / "trial.json"
        save_json(config_path, self.config)
        metadata, _ = build(case.root, config_path)
        folder = case.root / "data/exports/v3"
        verify_inventory(folder)
        verify_inventory(case.root / "data/processed/lexical/course")
        self.assertEqual(metadata["status"], "exploratory_pending_analysis_confirmation")
        data = load_json(folder / "term_comparison.json")
        self.assertTrue(data)
        validate_export(data, self.config)
        self.assertEqual(verify(case.root)["cohorts"], 6)
        diagnostic, stress = diagnose(case.root)
        self.assertTrue(diagnostic["fresh_primary_counts_match_cache"])
        self.assertEqual(len(stress), 2)
        self.assertEqual(verify(case.root)["cohorts"], 6)
        manifest = (folder / "manifest.json").read_bytes()
        with self.assertRaises(FileExistsError):
            build(case.root, config_path)
        self.assertEqual((folder / "manifest.json").read_bytes(), manifest)


if __name__ == "__main__":
    unittest.main()
