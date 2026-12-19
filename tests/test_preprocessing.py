"""Offline integration tests use tiny, synthetic source packages, never live APIs."""

import argparse
import copy
from pathlib import Path
import tempfile
import unittest

import pyarrow as pa
import pyarrow.parquet as pq

from src.preprocessing.common import (author_name, clean_text, file_hash, iter_records,
                                      load_json, nullable_integer, save_json)
from src.preprocessing.preprocess_course import SOURCE, preprocess
from src.preprocessing.preprocess_supplementary import ARCTIC, HF, QUALIFIED, arctic, binghamton, native_key
from src.preprocessing.validate_processed import validate_package
from src.preprocessing.report_quality import summarize_records


class PreprocessingTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.registry = {"sources": []}

    def write(self, relative, value):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        save_json(path, value)
        return path

    def artifact(self, relative):
        path = self.root / relative
        return {"path": relative, "bytes": path.stat().st_size, "sha256": file_hash(path)}

    def register(self, source_id, manifest_path, role, **kwargs):
        self.registry["sources"].append(dict(source_id=source_id, manifest=manifest_path, source_role=role, **kwargs))
        self.write("data/registry.json", self.registry)

    def args(self, **kwargs):
        return argparse.Namespace(**dict(root=self.root, overwrite=False, min_words=1, max_words=100000,
                                       exclude_long_text=False, sample_per_community=2, seed=42, **kwargs))

    def course(self):
        folder = "data/course/raw/reddit_ideology_v1"
        shared = dict(articles="I do NOT agree! &amp; café.", urls="https://news.example/a?x=1", created_utc=1604361600,
                      num_upvotes=3, num_comments=0, flair=[])
        conservative = [shared, copy.deepcopy(shared), {**shared, "articles": ""},
                        {**shared, "articles": "[removed]"},
                        {**shared, "articles": "A separate article.", "num_upvotes": [1, 2]},
                        {**shared, "articles": "Missing date still has text", "created_utc": None}]
        liberal = [shared, {**shared, "articles": "Another article.", "num_upvotes": "0"},
                   {**shared, "articles": "<p>Good</p><p>news!</p><script>bad()</script>"}]
        files = []
        for name, rows in [("Conservative", conservative), ("Liberal", liberal)]:
            relative = folder + "/all_articles/" + name + ".json"
            self.write(relative, rows)
            files.append(self.artifact(relative))
        # Non-primary files are deliberately not present and must not be read.
        files.append({"path": folder + "/class_balanced/Conservative.json", "bytes": 999, "sha256": "0" * 64})
        self.write(folder + "/manifest.json", dict(source_id=SOURCE, source_role="course_primary", files=files))
        self.register(SOURCE, folder + "/manifest.json", "course_primary", primary_record_count=9)
        return self.root / "data/processed/course/reddit_ideology_v1"

    def hf(self):
        folder = "data/supplementary/binghamton_2024_election"
        meta = dict(subreddit={"name": "Conservative"}, post={"author": "Poster", "created_utc": 1720000000, "title": "News"})

        def message(text, author, role):
            return {"content": text, "metadata": {"author": author, "created_utc": 1720000010, "score": 1}, "role": role}

        a = message("I disagree!", "Alice", "user")
        b = message("Why not?", "Bob", "assistant")
        c = message("[removed]", "[deleted]", "assistant")
        rows = [{"metadata": meta, "conversations": [a, b]}, {"metadata": meta, "conversations": [a, c]},
                {"metadata": {**meta, "post": {**meta["post"], "created_utc": 1487542381}}, "conversations": [a]},
                {"metadata": meta, "conversations": [{**b, "metadata": {**b["metadata"], "created_utc": 1733011200}}]}]
        relative = folder + "/raw/train.parquet"
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        pq.write_table(pa.Table.from_pylist(rows), path)
        self.write(folder + "/manifest.json", dict(source_id=HF, source_role="supplementary_reference", files=[self.artifact(relative)]))
        self.write(folder + "/qualified/manifest.json", dict(source_id=QUALIFIED, source_role="supplementary_reference",
                   path=folder + "/qualified/2024_07_to_11.parquet", bytes=0, sha256="0" * 64,
                   conversation_rows=2, message_occurrences=4))
        self.register(HF, folder + "/manifest.json", "supplementary_reference")
        self.register(QUALIFIED, folder + "/qualified/manifest.json", "supplementary_reference")
        return self.root / "data/processed/supplementary/binghamton_2024_election"

    def arctic(self):
        folder = "data/supplementary/arctic_shift_probes"
        timestamp = 1735689601
        post = dict(id="p1", subreddit="Liberal", author="Poster", created_utc=timestamp, title="A title", selftext="")
        c1 = dict(id="c1", subreddit="Liberal", author="Alice", created_utc=timestamp + 1,
                  parent_id="t3_p1", link_id="t3_p1", body="Not good!", score=-1)
        comments = [c1, {**c1, "id": "c2", "author": "Bob", "parent_id": "t1_c1"},
                    {**c1, "id": "c3", "author": "[deleted]", "parent_id": "t1_missing", "body": "[deleted]"},
                    {**c1, "id": "c4", "parent_id": "p1"}]
        queries = []
        for number, (kind, rows) in enumerate([("posts", [post]), ("comments", comments), ("comments", [c1]), ("posts", [])]):
            relative = folder + f"/raw/query{number}.json"
            self.write(relative, {"data": rows})
            queries.append(dict(kind=kind, query={"subreddit": "Liberal", "after": "2025-01-01", "before": "2025-02-01"},
                                status="downloaded", records=len(rows), sampling="Synthetic bounded probe", **self.artifact(relative)))
        queries.append(dict(kind="comments", query={"subreddit": "Conservative"}, status="failed", sampling="Synthetic timeout"))
        self.write(folder + "/manifest.json", dict(source_id=ARCTIC, source_role="supplementary_reference", queries=queries))
        self.register(ARCTIC, folder + "/manifest.json", "supplementary_reference")
        return self.root / "data/processed/supplementary/arctic_shift_probes"

    def rows(self, directory, name):
        return pq.read_table(directory / name).to_pylist()

    def test_course_preserves_observations_and_shared_content(self):
        output = self.course()
        q = preprocess(self.args())
        rows = self.rows(output, "records.parquet")
        self.assertEqual(len(rows), 9)
        self.assertEqual(q["counts"], {"records": 9, "text_eligible": 7, "time_eligible": 8})
        shared = [r for r in rows if r["text"] == "I do NOT agree! & café."]
        self.assertEqual(len(shared), 3)
        self.assertEqual(len({r["document_id"] for r in shared}), 1)
        self.assertEqual(len({r["record_id"] for r in shared}), 3)
        self.assertEqual({r["subreddit"] for r in shared}, {"liberal", "conservative"})
        abnormal = next(r for r in rows if "invalid_num_upvotes" in r["quality_flags"])
        self.assertIsNone(abnormal["num_upvotes"])
        self.assertEqual(abnormal["num_comments"], 0)
        self.assertIn('"num_upvotes":[1,2]', abnormal["metadata_json"])
        validate_package(output, self.root, verify_inputs=True)

    def test_repeated_run_ids_artifacts_and_sampling_are_stable(self):
        output = self.course()
        preprocess(self.args())
        before = load_json(output / "manifest.json")
        args = self.args()
        args.overwrite = True
        preprocess(args)
        self.assertEqual(before, load_json(output / "manifest.json"))
        self.assertEqual(len(self.rows(output, "text_sample.parquet")), 4)

    def test_quality_summary_counts_observations_and_cross_community_content(self):
        output = self.course()
        preprocess(self.args())
        summary = summarize_records(output, "records.parquet")
        self.assertEqual(summary["content_links"], {
            "distinct_documents": 5, "records_with_document": 7,
            "repeat_content_observations": 2, "cross_community_documents": 1,
            "records_linked_to_cross_community_documents": 3})
        self.assertEqual(summary["eligible_word_counts"]["records"], 7)
        self.assertEqual(summary["eligible_word_counts"]["max"], 6)
        self.assertEqual(summary["nullable_fields"]["num_upvotes"]["null"], 1)
        self.assertEqual(summary["nullable_fields"]["num_upvotes"]["zero"], 1)
        self.assertEqual(summary["nullable_fields"]["author"]["null"], 9)
        self.assertEqual(summary["record_types"], {"article": 9})

    def test_empty_quality_summary_does_not_invent_quantiles(self):
        output = self.arctic()
        path = self.root / "data/supplementary/arctic_shift_probes/manifest.json"
        manifest = load_json(path)
        manifest["queries"] = [manifest["queries"][3]]
        save_json(path, manifest)
        arctic(self.args())
        summary = summarize_records(output, "records.parquet")
        self.assertIsNone(summary["eligible_word_counts"]["p50"])
        self.assertEqual(summary["content_links"]["distinct_documents"], 0)
        self.assertEqual(summary["record_types"], {})

    def test_missing_or_changed_input_never_replaces_valid_output(self):
        output = self.course()
        preprocess(self.args())
        before = file_hash(output / "manifest.json")
        raw = self.root / "data/course/raw/reddit_ideology_v1/all_articles/Liberal.json"
        raw.write_text("[]")
        args = self.args()
        args.overwrite = True
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            preprocess(args)
        self.assertEqual(before, file_hash(output / "manifest.json"))
        raw.unlink()
        with self.assertRaisesRegex(FileNotFoundError, "Missing input"):
            preprocess(args)

    def test_overwrite_is_explicit(self):
        self.course()
        preprocess(self.args())
        with self.assertRaises(FileExistsError):
            preprocess(self.args())

    def test_hf_time_filter_dedup_and_occurrence_links(self):
        output = self.hf()
        q = binghamton(self.args())
        self.assertEqual((q["input_paths"], q["retained_paths"], q["rejected_paths"]), (4, 2, 2))
        self.assertEqual((q["message_occurrences"], q["unique_message_proxies"]), (4, 3))
        self.assertEqual(len(self.rows(output, "posts.parquet")), 1)
        self.assertEqual(len(self.rows(output, "path_messages.parquet")), 4)
        rows = self.rows(output, "messages.parquet")
        self.assertTrue(all(r["native_id"] is None and r["record_type"] == "message" for r in rows))
        self.assertIsNone(next(r for r in rows if r["text"] == "[removed]")["author"])
        validate_package(output, self.root, verify_inputs=True)

    def test_hf_rejects_registered_count_disagreement(self):
        output = self.hf()
        path = self.root / "data/supplementary/binghamton_2024_election/qualified/manifest.json"
        manifest = load_json(path)
        manifest["conversation_rows"] = 3
        save_json(path, manifest)
        with self.assertRaisesRegex(ValueError, "counts disagree"):
            binghamton(self.args())
        self.assertFalse(output.exists())

    def test_arctic_native_types_parent_resolution_and_missing_authors(self):
        output = self.arctic()
        q = arctic(self.args())
        self.assertEqual((q["input_occurrences"], q["unique_records"], q["duplicate_occurrences"]), (6, 5, 1))
        self.assertEqual(q["parent_resolution_rate"], 0.5)
        rows = self.rows(output, "records.parquet")
        self.assertEqual(next(r for r in rows if r["native_id"] == "t3_p1")["text"], "A title")
        self.assertEqual(next(r for r in rows if r["native_id"] == "t1_c1")["score"], -1)
        self.assertIsNone(next(r for r in rows if r["native_id"] == "t1_c3")["author"])
        relations = {r["native_id"]: r for r in self.rows(output, "comment_relations.parquet")}
        self.assertFalse(relations["t1_c4"]["parent_resolved"])
        self.assertIsNone(relations["t1_c4"]["parent_key"])
        validate_package(output, self.root, verify_inputs=True)

    def test_artifact_corruption_is_detected(self):
        output = self.course()
        preprocess(self.args())
        path = output / "daily_counts.csv"
        path.write_text(path.read_text() + "corrupt\n")
        with self.assertRaisesRegex(ValueError, "hash/size mismatch"):
            validate_package(output, self.root)

    def test_semantically_broken_document_join_is_detected(self):
        output = self.course()
        preprocess(self.args())
        path = output / "records.parquet"
        table = pq.read_table(path)
        rows = table.to_pylist()
        rows[0]["document_id"] = "doc_missing"
        pq.write_table(pa.Table.from_pylist(rows, schema=table.schema), path)
        manifest = load_json(output / "manifest.json")
        for item in manifest["artifacts"]:
            if item["path"] == path.name:
                item.update(bytes=path.stat().st_size, sha256=file_hash(path))
        save_json(output / "manifest.json", manifest)
        with self.assertRaisesRegex(ValueError, "linked document"):
            validate_package(output, self.root)

    def test_cleaning_preserves_sentiment_and_handles_html(self):
        self.assertEqual(clean_text("<p>Do NOT agree!</p><script>noise()</script><p>Café &amp; tea.</p>")[0], "Do NOT agree! Café & tea.")
        self.assertEqual(clean_text("2 < 3 and 4 > 1")[0], "2 < 3 and 4 > 1")
        self.assertEqual(clean_text("a\u200bb\x00c")[0], "a b c")
        self.assertIsNone(author_name("[deleted]"))

    def test_length_filters_change_text_eligibility_not_observation_counts(self):
        output = self.course()
        args = self.args()
        args.max_words = 2
        q = preprocess(args)
        self.assertGreater(q["flags_overlap_do_not_sum"]["long_text"], 0)
        self.assertEqual(q["counts"]["text_eligible"], 7)
        args.exclude_long_text = True
        args.overwrite = True
        filtered = preprocess(args)
        self.assertLess(filtered["counts"]["text_eligible"], q["counts"]["text_eligible"])
        self.assertEqual(filtered["counts"]["records"], 9)
        self.assertEqual(filtered["counts"]["time_eligible"], 8)
        validate_package(output, self.root)

    def test_hf_reads_preexisting_qualified_subset(self):
        output = self.hf()
        folder = self.root / "data/supplementary/binghamton_2024_election"
        raw = pq.read_table(folder / "raw/train.parquet").slice(0, 2)
        qualified = folder / "qualified/2024_07_to_11.parquet"
        pq.write_table(raw, qualified)
        manifest = load_json(folder / "qualified/manifest.json")
        manifest.update(self.artifact(str(qualified.relative_to(self.root))))
        save_json(folder / "qualified/manifest.json", manifest)
        q = binghamton(self.args())
        self.assertEqual((q["input_paths"], q["rejected_paths"]), (2, 0))
        self.assertEqual(load_json(output / "manifest.json")["config"]["input_kind"], "qualified")

    def test_hf_metadata_conflicts_preserve_every_occurrence(self):
        output = self.hf()
        folder = self.root / "data/supplementary/binghamton_2024_election"
        path = folder / "raw/train.parquet"
        table = pq.read_table(path)
        rows = table.to_pylist()
        rows[1]["conversations"][0]["metadata"]["score"] = 9
        pq.write_table(pa.Table.from_pylist(rows, schema=table.schema), path)
        manifest = load_json(folder / "manifest.json")
        manifest["files"] = [self.artifact(str(path.relative_to(self.root)))]
        save_json(folder / "manifest.json", manifest)
        q = binghamton(self.args())
        self.assertEqual(q["metadata_conflicts"], 1)
        self.assertEqual(q["unique_message_proxies"], 3)
        occurrences = self.rows(output, "path_messages.parquet")
        self.assertTrue(any('"score":9' in r["metadata_json"] for r in occurrences))

    def test_empty_bounded_query_is_a_valid_empty_package(self):
        output = self.arctic()
        path = self.root / "data/supplementary/arctic_shift_probes/manifest.json"
        manifest = load_json(path)
        manifest["queries"] = [q for q in manifest["queries"] if q.get("records") == 0 or q["status"] == "failed"]
        save_json(path, manifest)
        q = arctic(self.args())
        self.assertEqual(q["counts"], {"records": 0, "text_eligible": 0, "time_eligible": 0})
        self.assertIsNone(q["parent_resolution_rate"])
        validate_package(output, self.root, verify_inputs=True)

    def test_empty_time_qualified_subset_is_supported(self):
        output = self.hf()
        folder = self.root / "data/supplementary/binghamton_2024_election"
        path = folder / "raw/train.parquet"
        table = pq.read_table(path)
        pq.write_table(table.slice(2, 2), path)
        manifest = load_json(folder / "manifest.json")
        manifest["files"] = [self.artifact(str(path.relative_to(self.root)))]
        save_json(folder / "manifest.json", manifest)
        qualified = load_json(folder / "qualified/manifest.json")
        qualified.update(conversation_rows=0, message_occurrences=0)
        save_json(folder / "qualified/manifest.json", qualified)
        q = binghamton(self.args())
        self.assertEqual(q["unique_message_proxies"], 0)
        self.assertEqual(q["rejected_paths"], 2)
        validate_package(output, self.root)

    def test_arctic_query_scope_violation_does_not_publish(self):
        output = self.arctic()
        path = self.root / "data/supplementary/arctic_shift_probes/manifest.json"
        manifest = load_json(path)
        manifest["queries"][0]["query"]["subreddit"] = "Conservative"
        save_json(path, manifest)
        with self.assertRaisesRegex(ValueError, "query scope"):
            arctic(self.args())
        self.assertFalse(output.exists())

    def test_nullable_numbers_and_typed_ids(self):
        for value in [[], [1], True, "1.5", 1.5, float("nan"), 2**63]:
            with self.subTest(value=value):
                self.assertIsNone(nullable_integer(value))
        self.assertEqual(nullable_integer("0"), 0)
        self.assertEqual(nullable_integer(-5), -5)
        self.assertEqual(native_key("t1_ab"), "t1_ab")
        self.assertIsNone(native_key("ab"))
        self.assertIsNone(native_key("t1_ab", "t3"))

    def test_streaming_array_handles_chunks_and_rejects_broken_input(self):
        path = self.write("array.json", [{"text": "x" * 10000}, {"text": "中文"}])
        self.assertEqual(len(list(iter_records(path, chunk_size=7))), 2)
        for value in ['[{"x":1},]', '[{"x":1}', '[{"x":1}] extra', '[1]', '[] []', '[{"x":NaN}]']:
            with self.subTest(value=value):
                path.write_text(value)
                with self.assertRaises(ValueError):
                    list(iter_records(path, chunk_size=3))
        path.write_text("[]")
        self.assertEqual(list(iter_records(path)), [])


if __name__ == "__main__":
    unittest.main()
