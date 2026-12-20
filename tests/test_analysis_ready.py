"""Semantic checks for usability rules, complete chunks and grouped data splits."""

from pathlib import Path
import tempfile
import unittest

import pyarrow as pa
import pyarrow.parquet as pq

import test_preprocessing as fixtures
from src.preprocessing.common import file_hash, load_json, save_json
from src.preprocessing.preprocess_course import preprocess
from src.preprocessing.prepare_analysis import prepare, validate_ready
from src.preprocessing.text_quality import Groups, canonical_url, chunks, inspect_text, model_text, split_for


class AnalysisReadyTests(unittest.TestCase):
    def fixture(self, expand=True):
        case = fixtures.PreprocessingTests()
        case.setUp()
        self.addCleanup(case.doCleanups)
        case.course()
        if expand:
            manifest_path = case.root / "data/course/raw/reddit_ideology_v1/manifest.json"
            manifest = load_json(manifest_path)
            for item in manifest["files"][:2]:
                path = case.root / item["path"]
                data = load_json(path)
                for index, row in enumerate(data):
                    if row["articles"] not in {"", "[removed]"}:
                        row["articles"] += " Public policy and economic conditions need careful discussion." * 15
                    row["urls"] = f"https://news.example/{path.stem}/{index}"
                if path.stem == "Conservative":
                    data[0]["urls"] = "https://www.news.example/shared?id=5&utm_source=reddit"
                    data[4]["urls"] = "http://news.example/shared?id=5#fragment"
                save_json(path, data)
                item.update(bytes=path.stat().st_size, sha256=file_hash(path))
            save_json(manifest_path, manifest)
        preprocess(case.args())
        return case

    def test_confirmed_templates_and_errors_are_excluded(self):
        for text in ["Results for {phrase} ({results_count} of {results_count_total}) Displaying {results_count} results of {results_count_total} More results...",
                     "403 Forbidden", "https://example.com/page"]:
            _, result = inspect_text(text, "serialized_message")
            self.assertFalse(result["eligibility"]["recommended"])
        _, result = inspect_text("Access denied to citizens is an issue discussed in this article. " * 10, "external_news_article")
        self.assertTrue(result["eligibility"]["recommended"])

    def test_short_comments_and_negation_are_preserved(self):
        text, result = inspect_text("No!", "comment_body")
        self.assertEqual(text, "No!")
        self.assertTrue(result["eligibility"]["recommended"])
        self.assertFalse(result["eligibility"]["strict"])

    def test_remaining_inline_html_and_table_boundaries(self):
        self.assertEqual(model_text("<span>Do NOT agree!</span><script>bad()</script>")[0], "Do NOT agree!")
        self.assertEqual(model_text("<table><tr><td>One</td><td>Two</td></tr></table>")[0], "One Two")
        self.assertEqual(model_text("2 < 3 and 4 > 1"), ("2 < 3 and 4 > 1", False))

    def test_severe_corruption_is_isolated_without_discarding_minor_damage(self):
        _, bad = inspect_text(("\ufffd\ufffdx 7\ufffd! " * 100), "external_news_article")
        self.assertIn("severe_encoding_corruption", bad["quality_flags"])
        self.assertFalse(bad["eligibility"]["recommended"])
        _, minor = inspect_text("Readable political reporting continues with one damaged \ufffd character. " * 10, "external_news_article")
        self.assertNotIn("severe_encoding_corruption", minor["quality_flags"])
        self.assertTrue(minor["eligibility"]["recommended"])

    def test_encoding_repairs_and_footer_removal_preserve_body(self):
        body = "This is readable reporting about cafÃ© prices and citizens who do NOT agree. " * 5
        text, audit = inspect_text(body + "By signing up you agree to our Terms of Use and Privacy Policy", "external_news_article")
        self.assertIn("café", text)
        self.assertIn("NOT", text)
        self.assertIn("mojibake_repaired", audit["quality_flags"])
        self.assertIn("known_footer_removed", audit["quality_flags"])
        self.assertNotIn("Privacy Policy", text)

    def test_extreme_repetition_is_quarantined_but_lenient_view_preserves_it(self):
        text = "Public policy deserves careful evidence and discussion. " * 400
        _, audit = inspect_text(text, "external_news_article")
        self.assertIn("high_sampled_repetition", audit["quality_flags"])
        self.assertFalse(audit["eligibility"]["recommended"])
        self.assertTrue(audit["eligibility"]["lenient"])

    def test_comment_widgets_require_multiple_specific_confirmations(self):
        body = "Political reporting should retain its evidence and its negation, not generic site controls. " * 6
        widget = "Fill in your details below or click an icon to log in: You are commenting using your Google account. You are commenting using your Twitter account. Notify me of new comments via email."
        text, result = inspect_text(body + widget, "external_news_article")
        self.assertEqual(text, body.strip())
        self.assertIn("known_comment_widget_removed", result["quality_flags"])
        text, _ = inspect_text(body + "New Commenting System is a phrase discussed in this article.", "external_news_article")
        self.assertIn("phrase discussed", text)
        text, _ = inspect_text(body + widget, "comment_body")
        self.assertIn("Google account", text)

    def test_complete_chunk_coverage_and_overlap_accounting(self):
        text = " ".join(f"word{i}" for i in range(19))
        result = list(chunks(text, size=7, overlap=2))
        rebuilt = result[0]["text"].split()
        for row in result[1:]:
            rebuilt.extend(row["text"].split()[2:])
        self.assertEqual(" ".join(rebuilt), text)
        self.assertEqual(sum(row["new_words"] for row in result), 19)
        self.assertEqual(result[-1]["end_word"], 19)
        with self.assertRaises(ValueError):
            list(chunks(text, size=7, overlap=7))

    def test_url_normalization_keeps_article_keys(self):
        domain, first = canonical_url("https://www.EXAMPLE.com/CaseSensitive?id=7&utm_source=x#section")
        self.assertEqual(domain, "example.com")
        self.assertEqual(first, canonical_url("http://example.com/CaseSensitive?id=7")[1])
        self.assertNotEqual(first, canonical_url("http://example.com/CaseSensitive?id=8")[1])
        self.assertEqual(canonical_url("not a URL"), (None, None))

    def test_group_roots_do_not_depend_on_input_order(self):
        first, second = Groups(), Groups()
        for a, b in [("z", "m"), ("m", "a")]:
            first.union(a, b)
        for a, b in [("a", "m"), ("m", "z")]:
            second.union(a, b)
        self.assertEqual(first.find("z"), second.find("z"))
        self.assertEqual(split_for(first.find("z")), split_for(first.find("a")))

    def test_ready_package_preserves_records_and_groups_shared_urls(self):
        case = self.fixture()
        summary = prepare(case.root, "course", size=32, overlap=4)
        folder = case.root / "data/processed/analysis_ready/course"
        self.assertEqual(summary["canonical_records"], 9)
        self.assertEqual(summary["record_profiles"]["recommended"], 7)
        records = pq.read_table(folder / "record_index.parquet").to_pylist()
        same_url = [row for row in records if row["canonical_url"] == "news.example/shared?id=5"]
        self.assertEqual(len(same_url), 2)
        self.assertEqual(len({row["split_group"] for row in same_url}), 1)
        self.assertEqual(len({row["split"] for row in same_url}), 1)
        before = load_json(folder / "manifest.json")
        prepare(case.root, "course", overwrite=True, size=32, overlap=4)
        self.assertEqual(before, load_json(folder / "manifest.json"))

    def test_all_excluded_package_is_valid_and_not_deleted(self):
        case = self.fixture(expand=False)
        result = prepare(case.root, "course")
        self.assertEqual(result["canonical_records"], 9)
        self.assertEqual(result["model_chunks"], 0)
        self.assertEqual(result["record_profiles"]["recommended"], 0)

    def test_semantic_chunk_corruption_is_detected_even_with_updated_checksum(self):
        case = self.fixture()
        prepare(case.root, "course", size=32, overlap=4)
        folder = case.root / "data/processed/analysis_ready/course"
        path = folder / "model_chunks.parquet"
        table = pq.read_table(path)
        data = table.to_pylist()
        words = data[1]["text"].split()
        words[0] = "tampered"
        data[1]["text"] = " ".join(words)
        pq.write_table(pa.Table.from_pylist(data, schema=table.schema), path)
        manifest = load_json(folder / "manifest.json")
        for item in manifest["artifacts"]:
            if item["path"] == path.name:
                item.update(bytes=path.stat().st_size, sha256=file_hash(path))
        save_json(folder / "manifest.json", manifest)
        with self.assertRaisesRegex(ValueError, "overlap"):
            validate_ready(folder)

    def test_changed_raw_input_does_not_replace_ready_package(self):
        case = self.fixture()
        prepare(case.root, "course")
        folder = case.root / "data/processed/analysis_ready/course"
        before = file_hash(folder / "manifest.json")
        raw = case.root / "data/course/raw/reddit_ideology_v1/all_articles/Liberal.json"
        raw.write_text("[]")
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            prepare(case.root, "course", overwrite=True)
        self.assertEqual(before, file_hash(folder / "manifest.json"))


if __name__ == "__main__":
    unittest.main()
