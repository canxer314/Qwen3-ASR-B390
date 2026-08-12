from __future__ import annotations

import hashlib
import json
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).parents[1]


class CandidateSourceSpecTests(unittest.TestCase):
    def test_source_spec_is_ready_for_local_research_only(self) -> None:
        spec = json.loads((ROOT / "supply" / "candidate-source-spec.json").read_text(encoding="utf-8"))

        self.assertEqual(spec["schema_version"], "1")
        self.assertEqual(spec["status"], "ready")
        self.assertEqual(spec["intended_use"], "personal-local-research")
        self.assertNotIn("supplies", spec)
        self.assertEqual(spec["technical_blockers"], [])
        closure = spec["technical_closure"]
        self.assertEqual(closure["application_entry"], "app/qwen3-asr.py")
        self.assertEqual(closure["python_entry"], "python/python.exe")
        review_ids = {item["id"] for item in spec["future_public_distribution_review"]}
        self.assertEqual(
            review_ids,
            {
                "project-delivery-license",
                "vc-runtime-redistribution-eligibility",
                "pyav-ffmpeg-license-provenance",
            },
        )
        for artifact in spec["verified_artifacts"]:
            self.assertGreater(artifact["size"], 0)
            self.assertRegex(artifact["sha256"], r"^[0-9a-f]{64}$")
            self.assertTrue(artifact["url"].startswith("https://"))

    def test_source_spec_records_native_artifact_audit_blockers(self) -> None:
        spec = json.loads((ROOT / "supply" / "candidate-source-spec.json").read_text(encoding="utf-8"))
        artifacts = {artifact["identity"]: artifact for artifact in spec["verified_artifacts"]}

        cpython = artifacts["CPython-3.12.10-embed-amd64"]
        runtime_members = {member["path"]: member for member in cpython["app_local_runtime_members"]}
        self.assertEqual(
            runtime_members,
            {
                "vcruntime140.dll": {
                    "path": "vcruntime140.dll",
                    "size": 120400,
                    "sha256": "052ad6a20d375957e82aa6a3c441ea548d89be0981516ca7eb306e063d5027f4",
                    "file_version": "14.42.34438.0",
                },
                "vcruntime140_1.dll": {
                    "path": "vcruntime140_1.dll",
                    "size": 49776,
                    "sha256": "6a99bc0128e0c7d6cbbf615fcc26909565e17d4ca3451b97f8987f9c6acbc6c8",
                    "file_version": "14.42.34438.0",
                },
            },
        )
        pyav = artifacts["av==18.0.0"]
        self.assertEqual(pyav["embedded_native_library_count"], 25)
        self.assertEqual(pyav["third_party_provenance_status"], "inventory-recorded")
        inventory_path = spec["python_wheel_member_inventory"]["path"]
        inventory_content = subprocess.run(
            ["git", "show", f"HEAD:{inventory_path}"],
            cwd=ROOT,
            capture_output=True,
            check=True,
        ).stdout
        inventory = json.loads(inventory_content)
        self.assertEqual(
            "sha256:" + hashlib.sha256(inventory_content).hexdigest(),
            spec["python_wheel_member_inventory"]["identity"],
        )
        self.assertEqual(inventory["artifact_count"], 115)
        self.assertEqual(inventory["native_member_count"], 502)
        self.assertEqual(inventory["delivered_native_member_count"], 501)
        exclusions = {
            (item["package"], item["source_member"])
            for item in inventory["selection_rules"]["excluded_members"]
        }
        self.assertEqual(
            exclusions,
            {
                ("torchvision", "torchvision/python312.dll"),
                ("setuptools", "setuptools/tests/config/downloads/__init__.py"),
                ("setuptools", "setuptools/tests/config/downloads/preload.py"),
            },
        )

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
            self.assertEqual(
                {item["path"] for item in model["files"] if item["disposition"] == "runtime"},
                {
                    "chat_template.json",
                    "config.json",
                    "generation_config.json",
                    "merges.txt",
                    "model.safetensors",
                    "preprocessor_config.json",
                    "tokenizer_config.json",
                    "vocab.json",
                },
            )
            self.assertEqual(files[".gitattributes"]["disposition"], "source-only")
            self.assertEqual(files["README.md"]["disposition"], "license-material")
            self.assertEqual(files["model.safetensors"]["disposition"], "runtime")
            for item in files.values():
                self.assertGreater(item["size"], 0)
                self.assertRegex(item["sha256"], r"^[0-9a-f]{64}$")


if __name__ == "__main__":
    unittest.main()
