from __future__ import annotations

import hashlib
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).parents[1]


class CandidateSourceSpecTests(unittest.TestCase):
    def test_source_spec_is_explicitly_non_sealable_and_artifacts_are_exact(self) -> None:
        spec = json.loads((ROOT / "supply" / "candidate-source-spec.json").read_text(encoding="utf-8"))

        self.assertEqual(spec["schema_version"], "1")
        self.assertEqual(spec["status"], "blocked")
        self.assertNotIn("supplies", spec)
        self.assertTrue(spec["release_blockers"])
        for artifact in spec["verified_artifacts"]:
            self.assertGreater(artifact["size"], 0)
            self.assertRegex(artifact["sha256"], r"^[0-9a-f]{64}$")
            self.assertTrue(artifact["url"].startswith("https://"))

    def test_wheel_lock_selects_one_complete_artifact_per_package(self) -> None:
        path = ROOT / "supply" / "python-wheel-artifacts.json"
        content = path.read_bytes()
        lock = json.loads(content)

        self.assertEqual(
            hashlib.sha256(content).hexdigest(),
            "7d52c4ed5c8630fb7567f9915e5845236c36cec9dcbf3388626b8b3e698cff94",
        )
        self.assertEqual(lock["package_count"], 115)
        self.assertEqual(len(lock["artifacts"]), 115)
        self.assertEqual(lock["incomplete_artifact_fields"], [])
        names = [artifact["name"] for artifact in lock["artifacts"]]
        self.assertEqual(len(names), len(set(names)))
        self.assertNotIn("vllm", names)
        for artifact in lock["artifacts"]:
            self.assertTrue(artifact["url"].startswith("https://"))
            self.assertGreater(artifact["size"], 0)
            self.assertRegex(artifact["sha256"], r"^[0-9a-f]{64}$")

    def test_model_inventory_pins_every_tree_file_and_excludes_git_metadata(self) -> None:
        inventory = json.loads((ROOT / "supply" / "model-artifacts.json").read_text(encoding="utf-8"))

        self.assertEqual(len(inventory["models"]), 2)
        for model in inventory["models"]:
            self.assertRegex(model["revision"], r"^[0-9a-f]{40}$")
            files = {item["path"]: item for item in model["files"]}
            self.assertEqual(len(files), 10)
            self.assertEqual(files[".gitattributes"]["disposition"], "source-only")
            self.assertEqual(files["README.md"]["disposition"], "license-material")
            self.assertEqual(files["model.safetensors"]["disposition"], "runtime")
            for item in files.values():
                self.assertGreater(item["size"], 0)
                self.assertRegex(item["sha256"], r"^[0-9a-f]{64}$")


if __name__ == "__main__":
    unittest.main()
