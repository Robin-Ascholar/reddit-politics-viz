"""A receiver must get all observation attributes and a verifiable source-separated ZIP."""

from pathlib import Path
import tempfile
import unittest
import zipfile

import pyarrow as pa
import pyarrow.parquet as pq

import test_analysis_ready as fixtures
from src.preprocessing.package_handoff import package, verify_archive
from src.preprocessing.prepare_analysis import prepare


class HandoffBundleTests(unittest.TestCase):
    def test_bundle_contains_excluded_observations_and_rejects_extra_members(self):
        case = fixtures.AnalysisReadyTests()
        fixture = case.fixture()
        self.addCleanup(case.doCleanups)
        prepare(fixture.root, "course", size=32, overlap=4)
        with tempfile.TemporaryDirectory() as temporary:
            path = package(fixture.root, "course", Path(temporary))
            manifest_name = "data/processed/analysis_handoff/course/bundle_manifest.json"
            metadata = verify_archive(path, manifest_name)
            self.assertEqual(metadata["source_role"], "course_primary")
            with zipfile.ZipFile(path) as archive:
                payload = archive.read("data/processed/analysis_handoff/course/observation_attributes.parquet")
                table = pq.read_table(pa.BufferReader(payload))
                self.assertEqual(table.num_rows, 9)
                self.assertNotIn("text_raw", table.column_names)
                self.assertIn("num_upvotes", table.column_names)
                self.assertIn("source_sha256", table.column_names)
            with zipfile.ZipFile(path, "a") as archive:
                archive.writestr("unexpected.txt", "not part of the manifest")
            with self.assertRaisesRegex(ValueError, "Unexpected"):
                verify_archive(path, manifest_name)


if __name__ == "__main__":
    unittest.main()
