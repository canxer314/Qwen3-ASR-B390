from __future__ import annotations

import importlib.util
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).parents[1]
SPEC = importlib.util.spec_from_file_location(
    "generate_supply_lock", ROOT / "tools" / "generate_supply_lock.py"
)
assert SPEC is not None and SPEC.loader is not None
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class SupplyLockGeneratorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.commit = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=ROOT,
            text=True,
            encoding="utf-8",
            capture_output=True,
            check=True,
        ).stdout.strip()

    def test_generated_lock_covers_exact_formal_inputs(self) -> None:
        lock = MODULE.build_lock(self.commit)
        supplies = lock["supplies"]
        wheel_supplies = [item for item in supplies if item["kind"] == "python-wheel"]
        model_supplies = [item for item in supplies if item["kind"] == "model-file"]
        license_targets = {
            item["install"]["target"]
            for item in supplies
            if item["kind"] == "license"
        }

        self.assertEqual(len(wheel_supplies), 115)
        self.assertEqual(len({item["identity"] for item in wheel_supplies}), 115)
        wheel_inventory = json.loads(
            (ROOT / "supply" / "python-wheel-artifacts.json").read_text(encoding="utf-8")
        )
        expected_wheels = {
            (item["name"], item["version"], item["url"], item["size"], item["sha256"])
            for item in wheel_inventory["artifacts"]
        }
        actual_wheels = {
            (
                item["identity"].split("==", 1)[0],
                item["identity"].split("==", 1)[1],
                item["source"],
                item["size"],
                item["sha256"],
            )
            for item in wheel_supplies
        }
        self.assertEqual(actual_wheels, expected_wheels)
        self.assertEqual(len(model_supplies), 16)
        self.assertTrue(all(item["install"]["target"] == "python" for item in wheel_supplies))
        for item in supplies:
            self.assertTrue(set(item["license_paths"]).issubset(license_targets))
        exclusions = {
            (item["identity"], member)
            for item in wheel_supplies
            for member in item["install"].get("exclude_members", [])
        }
        self.assertEqual(
            exclusions,
            {
                ("setuptools==81.0.0", "setuptools/tests/config/downloads/__init__.py"),
                ("setuptools==81.0.0", "setuptools/tests/config/downloads/preload.py"),
                ("torchvision==0.26.0+xpu", "torchvision/python312.dll"),
            },
        )
        required = set(lock["closure"]["required_paths"])
        self.assertIn("app/qwen3-asr.py", required)
        self.assertIn("supply/python-wheel-member-inventory.json", required)
        self.assertEqual(
            len([path for path in required if path.startswith("assets/models/")]), 16
        )

    def test_committed_formal_lock_is_current(self) -> None:
        output = ROOT / "supply" / "supply.lock.json"
        lock = json.loads(output.read_text(encoding="utf-8"))
        source = next(
            item["source"]
            for item in lock["supplies"]
            if item["id"] == "application-entry"
        )
        commit = source.split("/")[5]

        self.assertEqual(
            MODULE.main(
                ["--source-commit", commit, "--output", str(output), "--check"]
            ),
            0,
        )

    def test_repository_supplies_use_immutable_git_blob_bytes(self) -> None:
        commit = self.commit
        lock = MODULE.build_lock(commit)
        app = next(item for item in lock["supplies"] if item["id"] == "application-entry")
        blob = subprocess.run(
            ["git", "show", f"{commit}:app/qwen3-asr.py"],
            cwd=ROOT,
            capture_output=True,
            check=True,
        ).stdout

        self.assertEqual(app["size"], len(blob))
        self.assertEqual(app["sha256"], MODULE.hashlib.sha256(blob).hexdigest())

    def test_generator_check_compares_canonical_bytes(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            output = Path(temporary_directory) / "supply.lock.json"
            commit = self.commit
            output.write_bytes(MODULE.canonical_json(MODULE.build_lock(commit)))

            with mock.patch.object(MODULE, "resolve_commit", return_value=commit):
                self.assertEqual(
                    MODULE.main(
                        ["--source-commit", "HEAD", "--output", str(output), "--check"]
                    ),
                    0,
                )
                output.write_text(json.dumps({}), encoding="utf-8")
                with self.assertRaisesRegex(SystemExit, "not current"):
                    MODULE.main(
                        ["--source-commit", "HEAD", "--output", str(output), "--check"]
                    )


if __name__ == "__main__":
    unittest.main()
