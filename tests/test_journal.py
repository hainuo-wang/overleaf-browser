"""Offline CLI tests using temporary, synthetic documents."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


JOURNAL = Path(__file__).resolve().parents[1] / "skills/overleaf-browser/scripts/journal.py"


class JournalTests(unittest.TestCase):
    def setUp(self):
        # Windows sandbox temp mounts may not support atomic file replacement.
        temp = tempfile.TemporaryDirectory(prefix=".journal-test-", dir=Path.cwd())
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.task = self.root / "task"

    def write(self, name, data):
        path = self.root / name
        path.write_bytes(data)
        return path

    def manifest(self, items, name="batch.json"):
        return self.write(name, json.dumps(items, ensure_ascii=False).encode("utf-8"))

    def record(self, step):
        return json.loads((self.task / f"{step:04d}" / "record.json").read_bytes())

    def cli(self, action, *args, ok=True):
        result = subprocess.run(
            [sys.executable, "-X", "utf8", str(JOURNAL), action, str(self.task),
             *map(str, args)],
            cwd=self.root, capture_output=True, timeout=30,
        )
        details = (result.stdout + result.stderr).decode("utf-8", errors="replace")
        if ok:
            self.assertEqual(result.returncode, 0, details)
        else:
            self.assertNotEqual(result.returncode, 0, details)

    def test_successive_edits_preserve_earlier_snapshots_and_patches(self):
        rel = "sections/结论.tex"
        versions = [
            "初稿。\n\n实验结果。\n",
            "修订稿。\n\n实验结果。\n",
            "修订稿。\n\n新增结果。\n",
        ]
        for n in (1, 2):
            step = f"{n:04d}"
            before = self.write("old", versions[n - 1].encode())
            after = self.write("new", versions[n].encode())
            self.cli("stage", rel, "--before", before, "--after", after)
            observed = self.write("observed", versions[n].encode())
            self.cli("verify", step, "--observed", observed)

        aggregate = (self.task / "changes.patch").read_bytes()
        offset = 0
        for n, change in enumerate(("修订稿。", "新增结果。"), start=1):
            folder = self.task / f"{n:04d}"
            self.assertEqual((folder / "before" / rel).read_bytes(), versions[n - 1].encode())
            self.assertEqual((folder / "after" / rel).read_bytes(), versions[n].encode())
            patch = (folder / "change.patch").read_bytes()
            self.assertIn(("+" + change).encode(), patch)
            self.assertIn(patch, aggregate[offset:])
            offset = aggregate.index(patch, offset) + len(patch)

    def test_binary_addition_and_replacement_preserve_exact_bytes(self):
        rel = "figures/chart.png"
        old = self.write("old", b"\x89PNG\r\n\x1a\n\x00\xff")
        new = self.write("new", old.read_bytes() + b"\x00\xfe")
        self.cli("stage", rel, "--after", old)
        self.assertFalse((self.task / "0001/before" / rel).exists())
        self.cli("verify", "0001", "--observed", self.write("obs", old.read_bytes()))
        self.cli("stage", rel, "--before", old, "--after", new)
        self.assertEqual((self.task / "0002/before" / rel).read_bytes(), old.read_bytes())
        self.assertEqual((self.task / "0002/after" / rel).read_bytes(), new.read_bytes())
        self.cli("verify", "0002", "--observed", self.write("obs", new.read_bytes()))

    def test_excerpt_with_different_line_endings_fails_verification(self):
        before = self.write("before", b"Old.\n")
        after = self.write("after", b"New.\n")
        self.cli("stage", "main.tex", "--before", before, "--after", after, "--excerpt")
        self.cli("verify", "0001", "--observed", self.write("obs", b"New.\r\n"), ok=False)
        self.assertEqual((self.task / "0001/after/main.tex").read_bytes(), b"New.\n")

    def test_draft_cannot_be_verified_as_published(self):
        after = self.write("new", b"Draft.\n")
        self.cli("stage", "main.tex", "--after", after, "--draft")
        self.cli("verify", "0001", "--observed", self.write("obs", after.read_bytes()), ok=False)
        self.assertIn(b"+Draft.", (self.task / "changes.patch").read_bytes())

    def test_paths_must_stay_inside_the_snapshot(self):
        after = self.write("input", b"Test.\n")
        for rel in ("../escape.tex", "section/../../escape.tex",
                    r"..\escape.tex", str(self.root / "escape.tex")):
            with self.subTest(path=rel):
                self.cli("stage", rel, "--after", after, ok=False)
                self.assertFalse(list(self.root.rglob("escape.tex")))

    def test_batch_resolves_inputs_beside_manifest_and_rebuilds_in_order(self):
        (self.root / "inputs").mkdir()
        self.write("inputs/old", b"Old.\n")
        self.write("inputs/new", b"New.\n")
        self.write("inputs/chart", b"\x89PNG\x00\xff")
        edits = self.manifest([
            dict(path="sections/结论.tex", before="old", after="new", excerpt=True),
            dict(path="figures/chart.png", after="chart"),
        ], "inputs/edits.json")
        self.cli("stage-many", edits)
        self.assertEqual(self.record(1)["scope"], "excerpt")
        self.assertEqual(self.record(2)["scope"], "file")
        self.assertEqual(self.record(1)["status"], "pending")
        aggregate = self.task / "changes.patch"
        expected = b"".join((self.task / step / "change.patch").read_bytes()
                            for step in ("0001", "0002"))
        self.assertEqual(aggregate.read_bytes(), expected)
        self.write("inputs/obs1", b"New.\n")
        self.write("inputs/obs2", b"\x89PNG\x00\xff")
        checks = self.manifest([
            dict(step=1, observed="obs1"), dict(step=2, observed="obs2"),
        ], "inputs/checks.json")
        self.cli("verify-many", checks)
        aggregate.unlink()
        self.cli("rebuild")
        self.assertEqual(aggregate.read_bytes(), expected)
        self.assertEqual([self.record(i)["status"] for i in (1, 2)], ["matched", "matched"])

    def test_batch_mismatch_does_not_skip_remaining_checks(self):
        self.write("new", b"New.\n")
        self.cli("stage-many", self.manifest([
            dict(path="one.tex", after="new"), dict(path="two.tex", after="new"),
        ]))
        self.write("one", b"New.\r\n")
        self.write("two", b"New.\n")
        self.cli("verify-many", self.manifest([
            dict(step=1, observed="one"), dict(step=2, observed="two"),
        ]), ok=False)
        self.assertEqual([self.record(i)["status"] for i in (1, 2)], ["mismatch", "matched"])

    def test_partial_batch_preserves_committed_steps_and_aggregate(self):
        self.write("new", b"New.\n")
        # The second step has valid input paths but no content change.
        self.write("same", b"New.\n")
        self.cli("stage-many", self.manifest([
            dict(path="one.tex", after="new"),
            dict(path="two.tex", before="same", after="new"),
        ]), ok=False)
        self.assertEqual(self.record(1)["status"], "pending")
        self.assertFalse((self.task / "0002").exists())
        self.assertEqual((self.task / "changes.patch").read_bytes(),
                         (self.task / "0001/change.patch").read_bytes())

    def test_batch_drafts_stay_separate_from_submissions(self):
        self.write("new", b"Draft.\n")
        edits = self.manifest([dict(path="one.tex", after="new")])
        self.cli("stage-many", edits, "--draft")
        self.cli("stage-many", edits, ok=False)
        self.write("obs", b"Draft.\n")
        self.cli("verify-many", self.manifest([dict(step=1, observed="obs")]), ok=False)
        self.assertEqual(self.record(1)["status"], "draft")
        self.assertFalse((self.task / "0002").exists())

    def test_batch_requires_nonempty_array(self):
        for invalid in ([], {}):
            with self.subTest(invalid=invalid):
                self.cli("stage-many", self.manifest(invalid), ok=False)
                self.assertFalse((self.task / "0001").exists())


if __name__ == "__main__":
    unittest.main()
