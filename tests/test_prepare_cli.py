from __future__ import annotations

import hashlib
import json
import os
import shutil
import stat
import struct
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.parse
import urllib.request
import warnings
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable

PROJECT_ROOT = Path(__file__).parents[1]
FORMAL_REQUIRED_PATHS = [
    "app/qwen3-asr.py",
    "supply/candidate-source-spec.json",
    "supply/python-wheel-member-inventory.json",
    "assets/models/aligner/config.json",
    "assets/models/aligner/model.safetensors",
    "assets/models/asr/config.json",
    "assets/models/asr/model.safetensors",
    "policies/host-qualification.json",
    "policies/qualified-drivers.json",
    "python/python.exe",
    "python/python312._pth",
]


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def canonical_json(value: object) -> bytes:
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n").encode()


def rewrite_bundle_controls(bundle: Path, transform: Callable[[dict[str, Any]], None]) -> None:
    manifest_path = bundle / "runtime-manifest.json"
    seal_path = bundle / "SEALED.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    transform(manifest)
    manifest_bytes = canonical_json(manifest)
    manifest_path.write_bytes(manifest_bytes)
    inventory = [
        {"path": item["path"], "size": item["size"], "sha256": item["sha256"]}
        for item in manifest["files"]
    ]
    seal = json.loads(seal_path.read_text(encoding="utf-8"))
    seal["runtime_manifest_identity"] = "sha256:" + sha256(manifest_bytes)
    seal["payload_tree_identity"] = "sha256:" + sha256(canonical_json(inventory))
    inputs = {
        "schema_version": "2",
        "runtime_manifest_identity": seal["runtime_manifest_identity"],
        "payload_tree_identity": seal["payload_tree_identity"],
        "pending_archive_identity": seal["pending_archive_identity"],
    }
    seal["sealed_bundle_identity"] = "sha256:" + sha256(canonical_json(inputs))
    seal_path.write_bytes(canonical_json(seal))


def rewrite_candidate_receipt(release: Path) -> None:
    archive = release / "qwen3-asr-b390.zip"
    archive_digest = sha256(archive.read_bytes())
    receipt_path = release / "CANDIDATE.json"
    receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
    archive_identity = "sha256:" + archive_digest
    receipt["release_archive"]["sha256"] = archive_digest
    receipt["release_archive"]["identity"] = archive_identity
    receipt["release_archive_identity"] = archive_identity
    inputs = {
        key: receipt[key]
        for key in (
            "schema_version",
            "sealed_bundle_identity",
            "runtime_manifest_identity",
            "pending_archive_identity",
        )
    }
    inputs["release_archive_identity"] = archive_identity
    receipt["candidate_bundle_identity"] = "sha256:" + sha256(canonical_json(inputs))
    receipt_path.write_bytes(canonical_json(receipt))


def rewrite_archive(release: Path, transform: Callable[[str, bytes], bytes]) -> None:
    archive_path = release / "qwen3-asr-b390.zip"
    rewritten = release / "rewritten.zip"
    with zipfile.ZipFile(archive_path) as source, zipfile.ZipFile(
        rewritten, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9
    ) as destination:
        for source_info in source.infolist():
            data = transform(source_info.filename, source.read(source_info))
            info = zipfile.ZipInfo(source_info.filename, date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.create_system = 0
            info.external_attr = 0x20
            with destination.open(info, "w", force_zip64=True) as output:
                output.write(data)
    rewritten.replace(archive_path)
    rewrite_candidate_receipt(release)


def synthetic_supply(
    source: Path, target: str, *, kind: str = "application", identity: str | None = None
) -> dict[str, Any]:
    content = source.read_bytes()
    return {
        "id": "synthetic-" + target.replace("/", "-"),
        "identity": identity or target,
        "kind": kind,
        "source": source.as_uri(),
        "size": len(content),
        "sha256": sha256(content),
        "license_paths": ["licenses/app.txt"],
        "install": {"mode": "file", "target": target},
    }


def write_lock(
    path: Path,
    supplies: list[dict[str, Any]],
    *,
    required_paths: list[str] | None = None,
    forbidden_remote_references: list[str] | None = None,
) -> None:
    fixture_root = path.parent / ".formal-fixture"
    fixture_root.mkdir(exist_ok=True)
    license_source = fixture_root / "LICENSE.txt"
    license_source.write_bytes(b"synthetic test license")
    model_files = {
        "chat_template.json": b"{}",
        "config.json": b"{}",
        "generation_config.json": b"{}",
        "merges.txt": b"merges",
        "model.safetensors": b"weights",
        "preprocessor_config.json": b"{}",
        "tokenizer_config.json": b"{}",
        "vocab.json": b"{}",
    }
    defaults: dict[str, bytes] = {
        "app/qwen3-asr.py": b"formal app",
        **{f"assets/models/asr/{name}": content for name, content in model_files.items()},
        **{f"assets/models/aligner/{name}": content for name, content in model_files.items()},
        "policies/host-qualification.json": b'{"schema_version":"1"}\n',
        "policies/qualified-drivers.json": b'{"schema_version":"1","versions":["32.0.101.8356"]}\n',
        "supply/python-wheel-member-inventory.json": b'{"schema_version":"test"}\n',
        "supply/candidate-source-spec.json": b'{"schema_version":"1","status":"test"}\n',
    }
    supplied_targets = {
        (item.get("install") or {"target": item.get("target")}).get("target")
        for item in supplies
    }
    complete_supplies = list(supplies)
    if "licenses/app.txt" not in supplied_targets:
        complete_supplies.append(synthetic_supply(license_source, "licenses/app.txt", kind="license"))
    for target, content in defaults.items():
        if target in supplied_targets:
            continue
        source = fixture_root / target.replace("/", "-")
        source.write_bytes(content)
        kind = "policy" if target.startswith("policies/") else "application"
        if target == "supply/candidate-source-spec.json":
            kind = "source-spec"
        identity = None
        if target.startswith("assets/models/asr/"):
            kind = "model-file"
            identity = "Qwen/Qwen3-ASR-0.6B@5eb144179a02acc5e5ba31e748d22b0cf3e303b0"
        elif target.startswith("assets/models/aligner/"):
            kind = "model-file"
            identity = (
                "Qwen/Qwen3-ForcedAligner-0.6B@"
                "c7cbfc2048c462b0d63a45797104fc9db3ad62b7"
            )
        if identity is not None:
            identity = f"test:{identity}"
        complete_supplies.append(synthetic_supply(source, target, kind=kind, identity=identity))
    if "python/python.exe" not in supplied_targets and not any(
        item["kind"] == "cpython-embed" for item in complete_supplies
    ):
        cpython_archive = fixture_root / "python-3.12.10-embed-amd64.zip"
        with zipfile.ZipFile(cpython_archive, "w") as archive:
            archive.writestr("python.exe", b"private python")
            if "python/python312._pth" not in supplied_targets:
                archive.writestr("python312._pth", b"python312.zip\n.\n")
        cpython_supply = synthetic_supply(
            cpython_archive,
            "python",
            kind="cpython-embed",
            identity="test:CPython-3.12.10-embed-amd64",
        )
        cpython_supply["install"] = {"mode": "zip-tree", "target": "python"}
        complete_supplies.append(cpython_supply)
    by_target = {
        item["install"]["target"]: item for item in complete_supplies if "install" in item
    }
    source_spec_identity = "sha256:" + by_target["supply/candidate-source-spec.json"]["sha256"]
    host_identity = "sha256:" + by_target["policies/host-qualification.json"]["sha256"]
    driver_identity = "sha256:" + by_target["policies/qualified-drivers.json"]["sha256"]
    path.write_text(
        json.dumps(
            {
                "schema_version": "2",
                "bundle": {
                    "runtime_version": "3.12.10",
                    "profile": "test",
                    "candidate_source_spec": {
                        "path": "supply/candidate-source-spec.json",
                        "identity": source_spec_identity,
                    },
                },
                "policies": {
                    "host_qualification": {
                        "identity": host_identity,
                        "path": "policies/host-qualification.json",
                    },
                    "qualified_driver_allowlist": {
                        "identity": driver_identity,
                        "path": "policies/qualified-drivers.json",
                        "versions": ["32.0.101.8356"],
                    },
                },
                "archive_plan": {
                    "format": "zip",
                    "profile": "qwen3-asr-deterministic-zip-v1",
                    "root_prefix": "",
                },
                "closure": {
                    "required_paths": sorted(set(FORMAL_REQUIRED_PATHS + (required_paths or []))),
                    "forbidden_remote_references": sorted(
                        {
                            "Qwen/Qwen3-ASR-0.6B",
                            "Qwen/Qwen3-ForcedAligner-0.6B",
                            "huggingface.co",
                            *(forbidden_remote_references or []),
                        }
                    ),
                },
                "supplies": complete_supplies,
            },
            indent=2,
        ),
        encoding="utf-8",
    )


def supply(source: Path, target: str, *, digest: str | None = None) -> dict[str, Any]:
    content = source.read_bytes()
    return {
        "id": target.replace("/", "-"),
        "identity": target,
        "kind": "license" if target.startswith("licenses/") else "application",
        "source": source.as_uri(),
        "size": len(content),
        "sha256": digest or sha256(content),
        "license_paths": ["licenses/app.txt"],
        "install": {"mode": "file", "target": target},
    }


def locked_file_supply(
    *,
    supply_id: str,
    identity: str,
    kind: str,
    source: str,
    target: str,
    size: int,
    digest: str,
) -> dict[str, Any]:
    return {
        "id": supply_id,
        "identity": identity,
        "kind": kind,
        "source": source,
        "size": size,
        "sha256": digest,
        "license_paths": ["licenses/app.txt"],
        "install": {"mode": "file", "target": target},
    }


def write_incomplete_formal_lock(path: Path) -> str:
    source_spec_path = PROJECT_ROOT / "supply" / "candidate-source-spec.json"
    source_spec_bytes = source_spec_path.read_bytes()
    source_spec_hash = sha256(source_spec_bytes)
    license_source = path.parent / "formal-license.txt"
    license_source.write_bytes(b"formal fixture license")
    host_policy = PROJECT_ROOT / "policies" / "host-qualification.json"
    driver_policy = PROJECT_ROOT / "policies" / "qualified-drivers.json"
    supplies = [
        locked_file_supply(
            supply_id="candidate-source-spec",
            identity="candidate-source-spec",
            kind="source-spec",
            source=source_spec_path.as_uri(),
            target="supply/candidate-source-spec.json",
            size=len(source_spec_bytes),
            digest=source_spec_hash,
        ),
        locked_file_supply(
            supply_id="license",
            identity="license",
            kind="license",
            source=license_source.as_uri(),
            target="licenses/app.txt",
            size=license_source.stat().st_size,
            digest=sha256(license_source.read_bytes()),
        ),
        locked_file_supply(
            supply_id="host-policy",
            identity="host-policy",
            kind="policy",
            source=host_policy.as_uri(),
            target="policies/host-qualification.json",
            size=host_policy.stat().st_size,
            digest=sha256(host_policy.read_bytes()),
        ),
        locked_file_supply(
            supply_id="driver-policy",
            identity="driver-policy",
            kind="policy",
            source=driver_policy.as_uri(),
            target="policies/qualified-drivers.json",
            size=driver_policy.stat().st_size,
            digest=sha256(driver_policy.read_bytes()),
        ),
        locked_file_supply(
            supply_id="formal-app",
            identity="formal-app",
            kind="application",
            source=(path.parent / "does-not-exist" / "qwen3-asr.py").as_uri(),
            target="app/qwen3-asr.py",
            size=1,
            digest="0" * 64,
        ),
    ]
    cpython = locked_file_supply(
        supply_id="cpython",
        identity="CPython-3.12.10-embed-amd64",
        kind="cpython-embed",
        source="https://www.python.org/ftp/python/3.12.10/python-3.12.10-embed-amd64.zip",
        target="python",
        size=11133606,
        digest="4acbed6dd1c744b0376e3b1cf57ce906f9dc9e95e68824584c8099a63025a3c3",
    )
    cpython["install"] = {"mode": "zip-tree", "target": "python"}
    supplies.append(cpython)
    model_inventory = json.loads(
        (PROJECT_ROOT / "supply" / "model-artifacts.json").read_text(encoding="utf-8")
    )
    for model in model_inventory["models"]:
        for artifact in model["files"]:
            if artifact["disposition"] != "runtime":
                continue
            filename = artifact["path"]
            supplies.append(
                locked_file_supply(
                    supply_id=f"{model['runtime_target']}:{filename}",
                    identity=model["identity"],
                    kind="model-file",
                    source=(
                        f"https://huggingface.co/{model['repository']}/resolve/"
                        f"{model['revision']}/{filename}"
                    ),
                    target=f"{model['runtime_target']}/{filename}",
                    size=artifact["size"],
                    digest=artifact["sha256"],
                )
            )
    lock = {
        "schema_version": "2",
        "bundle": {
            "runtime_version": "3.12.10",
            "profile": "formal",
            "candidate_source_spec": {
                "path": "supply/candidate-source-spec.json",
                "identity": f"sha256:{source_spec_hash}",
            },
        },
        "policies": {
            "host_qualification": {
                "path": "policies/host-qualification.json",
                "identity": f"sha256:{sha256(host_policy.read_bytes())}",
            },
            "qualified_driver_allowlist": {
                "path": "policies/qualified-drivers.json",
                "identity": f"sha256:{sha256(driver_policy.read_bytes())}",
                "versions": ["32.0.101.8356"],
            },
        },
        "archive_plan": {
            "format": "zip",
            "profile": "qwen3-asr-deterministic-zip-v1",
            "root_prefix": "",
        },
        "closure": {
            "required_paths": FORMAL_REQUIRED_PATHS,
            "forbidden_remote_references": [
                "Qwen/Qwen3-ASR-0.6B",
                "Qwen/Qwen3-ForcedAligner-0.6B",
                "huggingface.co",
            ],
        },
        "supplies": supplies,
    }
    path.write_text(json.dumps(lock), encoding="utf-8")
    return source_spec_hash


def run_cli(
    *arguments: str, env_updates: dict[str, str] | None = None
) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env["PYTHONPATH"] = str(PROJECT_ROOT / "src")
    if env_updates:
        env.update(env_updates)
    return subprocess.run(
        [sys.executable, str(PROJECT_ROOT / "prepare.py"), *arguments],
        text=True,
        encoding="utf-8",
        errors="replace",
        capture_output=True,
        env=env,
        check=False,
    )


def run_prepare(
    lock: Path,
    workspace: Path,
    output: Path,
    *,
    env_updates: dict[str, str] | None = None,
    offline: bool = False,
) -> subprocess.CompletedProcess[str]:
    arguments = [
        "prepare",
        "--lock",
        str(lock),
        "--workspace",
        str(workspace),
        "--output",
        str(output),
    ]
    if offline:
        arguments.append("--offline")
    return run_cli(*arguments, env_updates=env_updates)


def run_verify(bundle: Path) -> subprocess.CompletedProcess[str]:
    return run_cli("verify", str(bundle))


def run_release_command(*arguments: str) -> subprocess.CompletedProcess[str]:
    return run_cli(*arguments)


def run_package(bundle: Path, output: Path) -> subprocess.CompletedProcess[str]:
    return run_release_command("package", "--bundle", str(bundle), "--output", str(output))


def run_verify_release(release: Path) -> subprocess.CompletedProcess[str]:
    return run_release_command("verify-release", str(release))


class PrepareCliTests(unittest.TestCase):
    def test_formal_prepare_passes_ready_gate_then_fails_closed_on_missing_supply(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            tmp_path = Path(temporary_directory)
            lock = tmp_path / "formal-lock.json"
            source_spec_hash = write_incomplete_formal_lock(lock)
            workspace = tmp_path / "workspace"
            output = tmp_path / "candidate"

            result = run_prepare(lock, workspace, output)

            self.assertEqual(result.returncode, 5)
            self.assertEqual(result.stdout, "")
            self.assertIn(
                "ERROR ASSET_ERROR: cannot acquire file:",
                result.stderr.splitlines()[-1],
            )
            self.assertIn("qwen3-asr.py", result.stderr.splitlines()[-1])
            self.assertFalse(output.exists())
            cache_files = {
                path.name for path in (workspace / "cache" / "sha256").iterdir()
                if not path.name.endswith(".part")
            }
            self.assertIn(source_spec_hash, cache_files)
            self.assertFalse(any((workspace / "assemblies").iterdir()))

    def test_prepare_rejects_supply_with_wrong_hash_without_sealing(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            tmp_path = Path(temporary_directory)
            source = tmp_path / "entry.py"
            source.write_bytes(b"trusted application")
            license_source = tmp_path / "LICENSE.txt"
            license_source.write_bytes(b"test license")
            lock = tmp_path / "supply-lock.json"
            locked = supply(source, "app/entry.py", digest="0" * 64)
            license_supply = supply(license_source, "licenses/app.txt")
            write_lock(lock, [locked, license_supply])

            output = tmp_path / "candidate"
            result = run_prepare(lock, tmp_path / "workspace", output)

            self.assertEqual(result.returncode, 5)
            self.assertEqual(result.stdout, "")
            self.assertEqual(
                result.stderr.splitlines()[-1],
                "ERROR ASSET_ERROR: supply app-entry.py SHA-256 mismatch: "
                f"expected {'0' * 64}, got {sha256(source.read_bytes())}",
            )
            self.assertFalse(output.exists())

    def test_prepare_offline_cache_miss_never_requests_network(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            tmp_path = Path(temporary_directory)
            requests = 0

            class CountingHandler(BaseHTTPRequestHandler):
                def do_GET(self) -> None:
                    nonlocal requests
                    requests += 1
                    self.send_response(500)
                    self.end_headers()

                def log_message(self, format: str, *args: object) -> None:
                    pass

            server = ThreadingHTTPServer(("127.0.0.1", 0), CountingHandler)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                source_spec = tmp_path / "source-spec.json"
                source_spec.write_bytes(b'{"schema_version":"1","status":"test"}\n')
                lock = tmp_path / "supply-lock.json"
                source_supply = supply(source_spec, "supply/candidate-source-spec.json")
                source_supply["kind"] = "source-spec"
                write_lock(lock, [source_supply])
                lock_data = json.loads(lock.read_text(encoding="utf-8"))
                locked = next(
                    item
                    for item in lock_data["supplies"]
                    if item["install"]["target"] == "app/qwen3-asr.py"
                )
                locked["source"] = f"http://127.0.0.1:{server.server_port}/entry.py"
                lock.write_text(json.dumps(lock_data), encoding="utf-8")

                result = run_prepare(
                    lock, tmp_path / "workspace", tmp_path / "candidate", offline=True
                )
            finally:
                server.shutdown()
                server.server_close()
                thread.join()

            self.assertEqual(result.returncode, 5)
            self.assertEqual(requests, 0)
            self.assertIn("offline cache miss for supply", result.stderr)
            self.assertFalse((tmp_path / "candidate").exists())

    def test_prepare_offline_seals_from_complete_verified_cache(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            tmp_path = Path(temporary_directory)
            license_source = tmp_path / "LICENSE.txt"
            license_source.write_bytes(b"license")
            lock = tmp_path / "supply-lock.json"
            write_lock(
                lock,
                [
                    supply(PROJECT_ROOT / "app" / "qwen3-asr.py", "app/qwen3-asr.py"),
                    supply(license_source, "licenses/app.txt"),
                ],
            )
            workspace = tmp_path / "workspace"
            cache = workspace / "cache" / "sha256"
            cache.mkdir(parents=True)
            lock_data = json.loads(lock.read_text(encoding="utf-8"))
            for item in lock_data["supplies"]:
                parsed = urllib.parse.urlparse(item["source"])
                source_path = Path(urllib.request.url2pathname(parsed.path))
                shutil.copyfile(source_path, cache / item["sha256"])

            output = tmp_path / "candidate"
            result = run_prepare(lock, workspace, output, offline=True)

            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue((output / "SEALED.json").is_file())

    def test_prepare_translates_filesystem_failure_to_asset_error(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            tmp_path = Path(temporary_directory)
            entry = tmp_path / "entry.exe"
            entry.write_bytes(b"entry")
            license_source = tmp_path / "LICENSE.txt"
            license_source.write_bytes(b"license")
            lock = tmp_path / "supply-lock.json"
            write_lock(lock, [supply(entry, "app/entry.exe"), supply(license_source, "licenses/app.txt")])
            invalid_workspace = tmp_path / "not-a-directory"
            invalid_workspace.write_bytes(b"file")

            result = run_prepare(lock, invalid_workspace, tmp_path / "sealed")

            self.assertEqual(result.returncode, 5)
            self.assertEqual(result.stdout, "")
            self.assertIn("ERROR ASSET_ERROR: filesystem operation failed:", result.stderr)
            self.assertNotIn("Traceback", result.stderr)

    def test_prepare_extracts_embedded_license_with_artifact_provenance(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            tmp_path = Path(temporary_directory)
            entry = tmp_path / "qwen3-asr.py"
            entry.write_bytes(b"portable runtime entry")
            wheel = tmp_path / "dependency.whl"
            with zipfile.ZipFile(wheel, "w") as archive:
                archive.writestr("dependency/__init__.py", b"")
                archive.writestr("dependency-1.0.dist-info/LICENSE.txt", b"dependency terms")
            wheel_bytes = wheel.read_bytes()
            license_target = "licenses/python/dependency.txt"
            entry_supply = supply(entry, "app/qwen3-asr.py")
            entry_supply["license_paths"] = [license_target]
            embedded_license = {
                "id": "dependency-license",
                "identity": "dependency==1.0:LICENSE.txt",
                "kind": "license",
                "source": wheel.as_uri(),
                "size": len(wheel_bytes),
                "sha256": sha256(wheel_bytes),
                "license_paths": [license_target],
                "install": {
                    "mode": "zip-member",
                    "target": license_target,
                    "member": "dependency-1.0.dist-info/LICENSE.txt",
                },
            }
            lock = tmp_path / "supply-lock.json"
            write_lock(lock, [entry_supply, embedded_license])

            output = tmp_path / "candidate"
            result = run_prepare(lock, tmp_path / "workspace", output)

            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual((output / license_target).read_bytes(), b"dependency terms")
            manifest = json.loads((output / "runtime-manifest.json").read_text(encoding="utf-8"))
            by_path = {item["path"]: item for item in manifest["files"]}
            license_item = by_path[license_target]
            self.assertEqual(license_item["source"]["id"], "dependency-license")
            self.assertEqual(license_item["source"]["artifact_size"], len(wheel_bytes))
            self.assertEqual(license_item["source"]["artifact_sha256"], sha256(wheel_bytes))
            self.assertEqual(by_path["app/qwen3-asr.py"]["license_paths"], [license_target])

    def test_prepare_rejects_missing_embedded_license_member(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            tmp_path = Path(temporary_directory)
            wheel = tmp_path / "dependency.whl"
            with zipfile.ZipFile(wheel, "w") as archive:
                archive.writestr("dependency/__init__.py", b"")
            wheel_bytes = wheel.read_bytes()
            embedded_license = {
                "id": "dependency-license",
                "identity": "dependency==1.0:LICENSE.txt",
                "kind": "license",
                "source": wheel.as_uri(),
                "size": len(wheel_bytes),
                "sha256": sha256(wheel_bytes),
                "license_paths": ["licenses/python/dependency.txt"],
                "install": {
                    "mode": "zip-member",
                    "target": "licenses/python/dependency.txt",
                    "member": "dependency-1.0.dist-info/LICENSE.txt",
                },
            }
            lock = tmp_path / "supply-lock.json"
            write_lock(lock, [embedded_license])

            result = run_prepare(lock, tmp_path / "workspace", tmp_path / "candidate")

            self.assertEqual(result.returncode, 5)
            self.assertEqual(result.stdout, "")
            self.assertEqual(
                result.stderr.splitlines()[-1],
                "ERROR ASSET_ERROR: supply dependency-license lacks ZIP member "
                "dependency-1.0.dist-info/LICENSE.txt",
            )

    def test_prepare_rejects_duplicate_embedded_license_member(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            tmp_path = Path(temporary_directory)
            wheel = tmp_path / "dependency.whl"
            with zipfile.ZipFile(wheel, "w") as archive:
                archive.writestr("dependency-1.0.dist-info/LICENSE.txt", b"first terms")
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore", UserWarning)
                    archive.writestr("dependency-1.0.dist-info/LICENSE.txt", b"second terms")
            wheel_bytes = wheel.read_bytes()
            embedded_license = {
                "id": "dependency-license",
                "identity": "dependency==1.0:LICENSE.txt",
                "kind": "license",
                "source": wheel.as_uri(),
                "size": len(wheel_bytes),
                "sha256": sha256(wheel_bytes),
                "license_paths": ["licenses/python/dependency.txt"],
                "install": {
                    "mode": "zip-member",
                    "target": "licenses/python/dependency.txt",
                    "member": "dependency-1.0.dist-info/LICENSE.txt",
                },
            }
            lock = tmp_path / "supply-lock.json"
            write_lock(lock, [embedded_license])

            result = run_prepare(lock, tmp_path / "workspace", tmp_path / "candidate")

            self.assertEqual(result.returncode, 5)
            self.assertEqual(result.stdout, "")
            self.assertEqual(
                result.stderr.splitlines()[-1],
                "ERROR ASSET_ERROR: supply dependency-license repeats ZIP member "
                "dependency-1.0.dist-info/LICENSE.txt",
            )

    def test_prepare_rejects_symlink_typed_embedded_license_member(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            tmp_path = Path(temporary_directory)
            wheel = tmp_path / "dependency.whl"
            member = "dependency-1.0.dist-info/LICENSE.txt"
            with zipfile.ZipFile(wheel, "w") as archive:
                info = zipfile.ZipInfo(member)
                info.create_system = 3
                info.external_attr = (stat.S_IFLNK | 0o777) << 16
                archive.writestr(info, b"../upstream/LICENSE.txt")
            wheel_bytes = wheel.read_bytes()
            embedded_license = {
                "id": "dependency-license",
                "identity": "dependency==1.0:LICENSE.txt",
                "kind": "license",
                "source": wheel.as_uri(),
                "size": len(wheel_bytes),
                "sha256": sha256(wheel_bytes),
                "license_paths": ["licenses/python/dependency.txt"],
                "install": {
                    "mode": "zip-member",
                    "target": "licenses/python/dependency.txt",
                    "member": member,
                },
            }
            lock = tmp_path / "supply-lock.json"
            write_lock(lock, [embedded_license])

            result = run_prepare(lock, tmp_path / "workspace", tmp_path / "candidate")

            self.assertEqual(result.returncode, 5)
            self.assertEqual(result.stdout, "")
            self.assertEqual(
                result.stderr.splitlines()[-1],
                "ERROR ASSET_ERROR: supply dependency-license ZIP member is not a regular file: "
                + member,
            )

    def test_prepare_seals_complete_manifest_and_license_inventory(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            tmp_path = Path(temporary_directory)
            entry = tmp_path / "qwen3-asr.py"
            entry.write_bytes(b"portable runtime entry")
            license_source = tmp_path / "LICENSE.txt"
            license_source.write_bytes(b"redistribution terms")
            lock = tmp_path / "supply-lock.json"
            write_lock(
                lock,
                [
                    supply(entry, "app/qwen3-asr.py"),
                    supply(license_source, "licenses/app.txt"),
                ],
            )

            output = tmp_path / "candidate"
            result = run_prepare(lock, tmp_path / "workspace", output)

            self.assertEqual(result.returncode, 0, result.stderr)
            response = json.loads(result.stdout)
            self.assertRegex(response["sealed_bundle_identity"], r"^sha256:[0-9a-f]{64}$")
            manifest = json.loads((output / "runtime-manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest["runtime"]["cpython_version"], "3.12.10")
            self.assertEqual(manifest["runtime"]["bundle_profile"], "test")
            by_path = {item["path"]: item for item in manifest["files"]}
            self.assertEqual(
                manifest["runtime"]["candidate_source_spec_identity"],
                "sha256:" + by_path["supply/candidate-source-spec.json"]["sha256"],
            )
            self.assertEqual(
                manifest["host_qualification_policy_identity"],
                "sha256:" + by_path["policies/host-qualification.json"]["sha256"],
            )
            self.assertEqual(
                manifest["qualified_driver_allowlist"],
                {
                    "identity": "sha256:"
                    + by_path["policies/qualified-drivers.json"]["sha256"],
                    "versions": ["32.0.101.8356"],
                },
            )
            self.assertEqual(manifest["pending_release_archive"]["profile"], "qwen3-asr-deterministic-zip-v1")
            self.assertRegex(
                manifest["pending_release_archive"]["pending_archive_identity"],
                r"^sha256:[0-9a-f]{64}$",
            )
            self.assertTrue({"app/qwen3-asr.py", "licenses/app.txt"}.issubset(by_path))
            self.assertEqual(by_path["app/qwen3-asr.py"]["license_paths"], ["licenses/app.txt"])
            for path, item in by_path.items():
                delivered = output / path
                self.assertEqual(item["size"], delivered.stat().st_size)
                self.assertEqual(item["sha256"], sha256(delivered.read_bytes()))
                self.assertRegex(item["source"]["artifact_sha256"], r"^[0-9a-f]{64}$")
            seal = json.loads((output / "SEALED.json").read_text(encoding="utf-8"))
            self.assertEqual(seal["sealed_bundle_identity"], response["sealed_bundle_identity"])
            self.assertNotIn("candidate_bundle_identity", seal)
            self.assertFalse(any((tmp_path / "workspace" / "assemblies").iterdir()))

    def test_bundle_application_entry_verifies_before_dispatch(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            tmp_path = Path(temporary_directory)
            license_source = tmp_path / "LICENSE.txt"
            license_source.write_bytes(b"license")
            lock = tmp_path / "supply-lock.json"
            write_lock(
                lock,
                [
                    supply(PROJECT_ROOT / "app" / "qwen3-asr.py", "app/qwen3-asr.py"),
                    supply(license_source, "licenses/app.txt"),
                ],
            )
            bundle = tmp_path / "sealed"
            prepared = run_prepare(lock, tmp_path / "workspace", bundle)
            self.assertEqual(prepared.returncode, 0, prepared.stderr)

            launched = subprocess.run(
                [sys.executable, str(bundle / "app" / "qwen3-asr.py")],
                text=True,
                encoding="utf-8",
                errors="replace",
                capture_output=True,
                check=False,
            )

            self.assertEqual(launched.returncode, 0, launched.stderr)
            self.assertEqual(json.loads(launched.stdout), json.loads(prepared.stdout))

    def test_bundle_application_entry_scans_remote_reference_across_chunk_boundary(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            tmp_path = Path(temporary_directory)
            license_source = tmp_path / "LICENSE.txt"
            license_source.write_bytes(b"license")
            configuration = tmp_path / "runtime.dat"
            configuration.write_bytes(b"x" * (1024 * 1024 + 32))
            lock = tmp_path / "supply-lock.json"
            write_lock(
                lock,
                [
                    supply(PROJECT_ROOT / "app" / "qwen3-asr.py", "app/qwen3-asr.py"),
                    supply(configuration, "app/runtime.dat"),
                    supply(license_source, "licenses/app.txt"),
                ],
            )
            bundle = tmp_path / "sealed"
            self.assertEqual(run_prepare(lock, tmp_path / "workspace", bundle).returncode, 0)

            delivered = bundle / "app" / "runtime.dat"
            pattern = b"huggingface.co"
            forged = b"x" * (1024 * 1024 - 5) + pattern
            forged += b"x" * (delivered.stat().st_size - len(forged))
            delivered.write_bytes(forged)

            def bind_forged_configuration(manifest: dict[str, Any]) -> None:
                item = next(
                    value for value in manifest["files"] if value["path"] == "app/runtime.dat"
                )
                item["sha256"] = sha256(forged)

            rewrite_bundle_controls(bundle, bind_forged_configuration)
            launched = subprocess.run(
                [sys.executable, str(bundle / "app" / "qwen3-asr.py")],
                text=True,
                encoding="utf-8",
                errors="replace",
                capture_output=True,
                check=False,
            )

            self.assertEqual(launched.returncode, 5)
            self.assertIn("runtime closure forbids remote reference in app/runtime.dat", launched.stderr)

    def test_bundle_application_entry_rejects_self_consistent_untrusted_formal_profile(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            tmp_path = Path(temporary_directory)
            license_source = tmp_path / "LICENSE.txt"
            license_source.write_bytes(b"license")
            lock = tmp_path / "supply-lock.json"
            write_lock(
                lock,
                [
                    supply(PROJECT_ROOT / "app" / "qwen3-asr.py", "app/qwen3-asr.py"),
                    supply(license_source, "licenses/app.txt"),
                ],
            )
            bundle = tmp_path / "sealed"
            self.assertEqual(run_prepare(lock, tmp_path / "workspace", bundle).returncode, 0)

            def forge_formal_profile(manifest: dict[str, Any]) -> None:
                manifest["runtime"]["bundle_profile"] = "formal"

            rewrite_bundle_controls(bundle, forge_formal_profile)
            launched = subprocess.run(
                [sys.executable, str(bundle / "app" / "qwen3-asr.py")],
                text=True,
                encoding="utf-8",
                errors="replace",
                capture_output=True,
                check=False,
            )

            self.assertEqual(launched.returncode, 5)
            self.assertIn("ASSET_ERROR", launched.stderr)

    def test_bundle_application_entry_fails_closed_on_tamper(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            tmp_path = Path(temporary_directory)
            license_source = tmp_path / "LICENSE.txt"
            license_source.write_bytes(b"license")
            lock = tmp_path / "supply-lock.json"
            write_lock(
                lock,
                [
                    supply(PROJECT_ROOT / "app" / "qwen3-asr.py", "app/qwen3-asr.py"),
                    supply(license_source, "licenses/app.txt"),
                ],
            )
            bundle = tmp_path / "sealed"
            self.assertEqual(run_prepare(lock, tmp_path / "workspace", bundle).returncode, 0)
            (bundle / "assets" / "models" / "asr" / "config.json").write_bytes(b"tampered")

            launched = subprocess.run(
                [sys.executable, str(bundle / "app" / "qwen3-asr.py")],
                text=True,
                encoding="utf-8",
                errors="replace",
                capture_output=True,
                check=False,
            )

            self.assertEqual(launched.returncode, 5)
            self.assertEqual(launched.stdout, "")
            self.assertEqual(
                launched.stderr.splitlines()[-1],
                "ERROR ASSET_ERROR: delivered path assets/models/asr/config.json "
                "size mismatch: expected 2, got 8",
            )

    def test_prepare_resumes_interrupted_supply_from_retained_partial_cache(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            tmp_path = Path(temporary_directory)
            content = b"resume-me-" * 1024
            requests: list[str | None] = []

            class InterruptedHandler(BaseHTTPRequestHandler):
                def do_GET(self) -> None:
                    range_header = self.headers.get("Range")
                    requests.append(range_header)
                    if range_header is None:
                        self.send_response(200)
                        self.send_header("Content-Length", str(len(content)))
                        self.end_headers()
                        self.wfile.write(content[:4096])
                        self.wfile.flush()
                        self.connection.shutdown(2)
                        return
                    self.send_response(206)
                    self.send_header("Content-Length", str(len(content) - 4096))
                    self.send_header("Content-Range", f"bytes 4096-{len(content) - 1}/{len(content)}")
                    self.end_headers()
                    self.wfile.write(content[4096:])

                def log_message(self, format: str, *args: object) -> None:
                    pass

            server = ThreadingHTTPServer(("127.0.0.1", 0), InterruptedHandler)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                license_source = tmp_path / "LICENSE.txt"
                license_source.write_bytes(b"license")
                lock = tmp_path / "supply-lock.json"
                entry_supply = {
                    "id": "app-entry.exe",
                    "identity": "app-entry.exe",
                    "kind": "application",
                    "source": f"http://127.0.0.1:{server.server_port}/entry.exe",
                    "size": len(content),
                    "sha256": sha256(content),
                    "license_paths": ["licenses/app.txt"],
                    "install": {"mode": "file", "target": "app/entry.exe"},
                }
                write_lock(lock, [entry_supply, supply(license_source, "licenses/app.txt")])
                workspace = tmp_path / "workspace"

                first = run_prepare(lock, workspace, tmp_path / "first-candidate")
                self.assertEqual(first.returncode, 5)
                self.assertFalse((tmp_path / "first-candidate").exists())
                partial = workspace / "cache" / "sha256" / f"{sha256(content)}.part"
                self.assertEqual(partial.stat().st_size, 4096)

                output = tmp_path / "candidate"
                resumed = run_prepare(lock, workspace, output)
            finally:
                server.shutdown()
                server.server_close()
                thread.join()

            self.assertEqual(resumed.returncode, 0, resumed.stderr)
            self.assertEqual((output / "app" / "entry.exe").read_bytes(), content)
            self.assertFalse(partial.exists())
            self.assertEqual(requests, [None, "bytes=4096-"])

    def test_prepare_atomically_refuses_target_created_during_assembly(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            tmp_path = Path(temporary_directory)
            content = b"entry"
            output = tmp_path / "candidate"

            class RacingHandler(BaseHTTPRequestHandler):
                def do_GET(self) -> None:
                    output.mkdir()
                    (output / "sentinel.txt").write_bytes(b"existing")
                    self.send_response(200)
                    self.send_header("Content-Length", str(len(content)))
                    self.end_headers()
                    self.wfile.write(content)

                def log_message(self, format: str, *args: object) -> None:
                    pass

            server = ThreadingHTTPServer(("127.0.0.1", 0), RacingHandler)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                license_source = tmp_path / "LICENSE.txt"
                license_source.write_bytes(b"license")
                entry_supply = {
                    "id": "entry",
                    "identity": "entry",
                    "kind": "application",
                    "source": f"http://127.0.0.1:{server.server_port}/entry.exe",
                    "size": len(content),
                    "sha256": sha256(content),
                    "license_paths": ["licenses/app.txt"],
                    "install": {"mode": "file", "target": "app/entry.exe"},
                }
                lock = tmp_path / "supply-lock.json"
                write_lock(lock, [entry_supply, supply(license_source, "licenses/app.txt")])
                workspace = tmp_path / "workspace"

                result = run_prepare(lock, workspace, output)
            finally:
                server.shutdown()
                server.server_close()
                thread.join()

            self.assertEqual(result.returncode, 5)
            self.assertIn("cannot atomically publish sealed bundle", result.stderr.splitlines()[-1])
            self.assertEqual((output / "sentinel.txt").read_bytes(), b"existing")
            self.assertFalse((output / "SEALED.json").exists())
            self.assertFalse(any((workspace / "assemblies").iterdir()))

    def test_prepare_expands_zip_tree_with_artifact_provenance(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            tmp_path = Path(temporary_directory)
            wheel = tmp_path / "dependency.whl"
            with zipfile.ZipFile(wheel, "w") as archive:
                archive.writestr("package/__init__.py", b"VERSION = '1'")
                archive.writestr("package/native.dll", b"native")
            license_source = tmp_path / "LICENSE.txt"
            license_source.write_bytes(b"license")
            wheel_supply = supply(wheel, "unused")
            wheel_supply["id"] = "dependency-wheel"
            wheel_supply["kind"] = "python-wheel"
            wheel_supply["install"] = {"mode": "zip-tree", "target": "python/site-packages"}
            lock = tmp_path / "supply-lock.json"
            write_lock(lock, [wheel_supply, supply(license_source, "licenses/app.txt")])

            output = tmp_path / "candidate"
            result = run_prepare(lock, tmp_path / "workspace", output)

            self.assertEqual(result.returncode, 0, result.stderr)
            manifest = json.loads((output / "runtime-manifest.json").read_text(encoding="utf-8"))
            by_path = {item["path"]: item for item in manifest["files"]}
            self.assertTrue(
                {
                    "python/site-packages/package/__init__.py",
                    "python/site-packages/package/native.dll",
                    "licenses/app.txt",
                }.issubset(by_path)
            )
            for path in (
                "python/site-packages/package/__init__.py",
                "python/site-packages/package/native.dll",
            ):
                self.assertEqual(by_path[path]["source"]["id"], "dependency-wheel")
                self.assertEqual(by_path[path]["source"]["artifact_sha256"], sha256(wheel.read_bytes()))
                self.assertEqual(by_path[path]["license_paths"], ["licenses/app.txt"])

    def test_prepare_installs_wheel_data_paths_into_private_runtime(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            tmp_path = Path(temporary_directory)
            wheel = tmp_path / "package-1-py3-none-any.whl"
            with zipfile.ZipFile(wheel, "w") as archive:
                archive.writestr("package/__init__.py", b"package")
                archive.writestr("package-1.data/purelib/extra.py", b"purelib")
                archive.writestr("package-1.data/platlib/native.pyd", b"native")
                archive.writestr("package-1.data/scripts/tool.exe", b"tool")
                archive.writestr("package-1.data/data/share/config.json", b"{}")
            license_source = tmp_path / "LICENSE.txt"
            license_source.write_bytes(b"license")
            wheel_supply = supply(wheel, "unused")
            wheel_supply["id"] = "package-wheel"
            wheel_supply["identity"] = "package==1"
            wheel_supply["kind"] = "python-wheel"
            wheel_supply["install"] = {"mode": "wheel", "target": "python/site-packages"}
            lock = tmp_path / "supply-lock.json"
            write_lock(lock, [wheel_supply, supply(license_source, "licenses/app.txt")])

            output = tmp_path / "candidate"
            result = run_prepare(lock, tmp_path / "workspace", output)

            self.assertEqual(result.returncode, 0, result.stderr)
            manifest = json.loads((output / "runtime-manifest.json").read_text(encoding="utf-8"))
            paths = {item["path"] for item in manifest["files"]}
            self.assertTrue(
                {
                    "python/site-packages/package/__init__.py",
                    "python/site-packages/extra.py",
                    "python/site-packages/native.pyd",
                    "python/Scripts/tool.exe",
                    "python/share/config.json",
                }.issubset(paths)
            )

    def test_prepare_excludes_exact_locked_wheel_member(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            tmp_path = Path(temporary_directory)
            wheel = tmp_path / "package-1-py3-none-any.whl"
            excluded = "package/python312.dll"
            with zipfile.ZipFile(wheel, "w") as archive:
                archive.writestr("package/__init__.py", b"package")
                archive.writestr(excluded, b"foreign python runtime")
            license_source = tmp_path / "LICENSE.txt"
            license_source.write_bytes(b"license")
            wheel_supply = supply(wheel, "unused")
            wheel_supply["id"] = "package-wheel"
            wheel_supply["kind"] = "python-wheel"
            wheel_supply["install"] = {
                "mode": "wheel",
                "target": "python",
                "exclude_members": [excluded],
            }
            lock = tmp_path / "supply-lock.json"
            write_lock(lock, [wheel_supply, supply(license_source, "licenses/app.txt")])

            output = tmp_path / "candidate"
            result = run_prepare(lock, tmp_path / "workspace", output)

            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue((output / "python" / "package" / "__init__.py").is_file())
            self.assertFalse((output / "python" / "package" / "python312.dll").exists())
            manifest = json.loads((output / "runtime-manifest.json").read_text(encoding="utf-8"))
            self.assertNotIn(
                "python/package/python312.dll", {item["path"] for item in manifest["files"]}
            )
            delivered = next(
                item for item in manifest["files"] if item["path"] == "python/package/__init__.py"
            )
            self.assertEqual(
                delivered["source"]["install"],
                {
                    "mode": "wheel",
                    "target": "python",
                    "exclude_members": [excluded],
                },
            )

    def test_prepare_rejects_missing_locked_wheel_exclusion(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            tmp_path = Path(temporary_directory)
            wheel = tmp_path / "package-1-py3-none-any.whl"
            with zipfile.ZipFile(wheel, "w") as archive:
                archive.writestr("package/__init__.py", b"package")
            license_source = tmp_path / "LICENSE.txt"
            license_source.write_bytes(b"license")
            wheel_supply = supply(wheel, "unused")
            wheel_supply["id"] = "package-wheel"
            wheel_supply["kind"] = "python-wheel"
            wheel_supply["install"] = {
                "mode": "wheel",
                "target": "python",
                "exclude_members": ["package/python312.dll"],
            }
            lock = tmp_path / "supply-lock.json"
            write_lock(lock, [wheel_supply, supply(license_source, "licenses/app.txt")])

            result = run_prepare(lock, tmp_path / "workspace", tmp_path / "candidate")

            self.assertEqual(result.returncode, 5)
            self.assertEqual(
                result.stderr.splitlines()[-1],
                "ERROR ASSET_ERROR: supply package-wheel lacks excluded ZIP member "
                "package/python312.dll",
            )

    def test_prepare_rejects_case_colliding_zip_paths_before_sealing(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            tmp_path = Path(temporary_directory)
            wheel = tmp_path / "bad.whl"
            with zipfile.ZipFile(wheel, "w") as archive:
                archive.writestr("Package/module.py", b"one")
                archive.writestr("package/module.py", b"two")
            license_source = tmp_path / "LICENSE.txt"
            license_source.write_bytes(b"license")
            wheel_supply = supply(wheel, "unused")
            wheel_supply["id"] = "bad-wheel"
            wheel_supply["install"] = {"mode": "zip-tree", "target": "python/site-packages"}
            lock = tmp_path / "supply-lock.json"
            write_lock(lock, [wheel_supply, supply(license_source, "licenses/app.txt")])
            output = tmp_path / "candidate"

            result = run_prepare(lock, tmp_path / "workspace", output)

            self.assertEqual(result.returncode, 5)
            self.assertEqual(result.stdout, "")
            self.assertIn("contains colliding Windows path", result.stderr.splitlines()[-1])
            self.assertFalse(output.exists())

    def test_prepare_rejects_runtime_with_enabled_pip_or_remote_model_reference(self) -> None:
        cases = [
            ("python/Scripts/pip.exe", b"installer", "forbids enabled package installer"),
            (
                "python/site-packages/pip/__init__.py",
                b"installer package",
                "forbids cache or installer path",
            ),
            (
                "python/python312._pth",
                b"python312.zip\n.\nimport site\n",
                "forbids non-isolated Python path",
            ),
            (
                "app/model.json",
                b'{"model":"Qwen/Qwen3-ASR-0.6B"}',
                "forbids remote reference qwen/qwen3-asr-0.6b",
            ),
            ("python/site-packages/huggingface_hub/.cache/blob", b"cache", "forbids cache"),
        ]
        for target, content, expected in cases:
            with self.subTest(target=target), tempfile.TemporaryDirectory() as temporary_directory:
                tmp_path = Path(temporary_directory)
                forbidden = tmp_path / "forbidden"
                forbidden.write_bytes(content)
                license_source = tmp_path / "LICENSE.txt"
                license_source.write_bytes(b"license")
                lock = tmp_path / "supply-lock.json"
                write_lock(
                    lock,
                    [supply(forbidden, target), supply(license_source, "licenses/app.txt")],
                    forbidden_remote_references=["Qwen/Qwen3-ASR-0.6B"],
                )
                output = tmp_path / "candidate"
                workspace = tmp_path / "workspace"

                result = run_prepare(lock, workspace, output)

                self.assertEqual(result.returncode, 5)
                self.assertEqual(result.stdout, "")
                self.assertIn(expected, result.stderr.splitlines()[-1])
                self.assertFalse(output.exists())
                self.assertFalse(any((workspace / "assemblies").iterdir()))
                self.assertTrue(any((workspace / "diagnostics").iterdir()))

    def test_prepare_allows_provenance_and_dependency_remote_references(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            tmp_path = Path(temporary_directory)
            dependency = tmp_path / "dependency.py"
            dependency.write_bytes(b'DOCUMENTATION = "https://huggingface.co/example"\n')
            provenance = tmp_path / "inventory.json"
            provenance.write_bytes(b'{"source":"Qwen/Qwen3-ASR-0.6B"}\n')
            license_source = tmp_path / "LICENSE.txt"
            license_source.write_bytes(b"license")
            lock = tmp_path / "supply-lock.json"
            write_lock(
                lock,
                [
                    supply(dependency, "python/dependency.py"),
                    supply(provenance, "supply/provenance.json"),
                    supply(license_source, "licenses/app.txt"),
                ],
            )

            result = run_prepare(lock, tmp_path / "workspace", tmp_path / "candidate")

            self.assertEqual(result.returncode, 0, result.stderr)

    def test_prepare_allows_license_urls_while_rejecting_runtime_remote_references(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            tmp_path = Path(temporary_directory)
            entry = tmp_path / "entry.exe"
            entry.write_bytes(b"entry")
            license_source = tmp_path / "LICENSE.txt"
            license_source.write_bytes(
                b"License for Qwen/Qwen3-ASR-0.6B: https://example.invalid/terms"
            )
            lock = tmp_path / "supply-lock.json"
            write_lock(
                lock,
                [supply(entry, "app/entry.exe"), supply(license_source, "licenses/app.txt")],
                forbidden_remote_references=["Qwen/Qwen3-ASR-0.6B"],
            )

            result = run_prepare(lock, tmp_path / "workspace", tmp_path / "candidate")

            self.assertEqual(result.returncode, 0, result.stderr)

    def test_prepare_rejects_relative_file_uri(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            tmp_path = Path(temporary_directory)
            license_source = tmp_path / "LICENSE.txt"
            license_source.write_bytes(b"license")
            lock = tmp_path / "supply-lock.json"
            write_lock(lock, [supply(license_source, "licenses/app.txt")])
            lock_data = json.loads(lock.read_text(encoding="utf-8"))
            lock_data["supplies"][0]["source"] = "file:relative.bin"
            lock.write_text(json.dumps(lock_data), encoding="utf-8")

            result = run_prepare(lock, tmp_path / "workspace", tmp_path / "candidate")

            self.assertEqual(result.returncode, 5)
            self.assertIn("must use file://, http://, or https://", result.stderr.splitlines()[-1])

    def test_prepare_rejects_model_companion_with_wrong_revision_identity(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            tmp_path = Path(temporary_directory)
            license_source = tmp_path / "LICENSE.txt"
            license_source.write_bytes(b"license")
            lock = tmp_path / "supply-lock.json"
            write_lock(lock, [supply(license_source, "licenses/app.txt")])
            lock_data = json.loads(lock.read_text(encoding="utf-8"))
            for item in lock_data["supplies"]:
                if item["install"]["target"] == "assets/models/asr/config.json":
                    item["identity"] = "test:Qwen/Qwen3-ASR-0.6B@wrong"
                    break
            lock.write_text(json.dumps(lock_data), encoding="utf-8")

            result = run_prepare(lock, tmp_path / "workspace", tmp_path / "candidate")

            self.assertEqual(result.returncode, 5)
            self.assertIn(
                "assets/models/asr/config.json must come from test:Qwen/Qwen3-ASR-0.6B@",
                result.stderr.splitlines()[-1],
            )

    def test_prepare_rejects_unknown_schema_property(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            tmp_path = Path(temporary_directory)
            license_source = tmp_path / "LICENSE.txt"
            license_source.write_bytes(b"license")
            lock = tmp_path / "supply-lock.json"
            write_lock(lock, [supply(license_source, "licenses/app.txt")])
            lock_data = json.loads(lock.read_text(encoding="utf-8"))
            lock_data["supplies"][0]["unexpected"] = True
            lock.write_text(json.dumps(lock_data), encoding="utf-8")

            result = run_prepare(lock, tmp_path / "workspace", tmp_path / "candidate")

            self.assertEqual(result.returncode, 5)
            self.assertEqual(
                result.stderr.splitlines()[-1],
                "ERROR ASSET_ERROR: supplies[0] contains unknown property unexpected",
            )

    def test_prepare_requires_declared_bundle_entry_paths(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            tmp_path = Path(temporary_directory)
            license_source = tmp_path / "LICENSE.txt"
            license_source.write_bytes(b"license")
            lock = tmp_path / "supply-lock.json"
            write_lock(lock, [supply(license_source, "licenses/app.txt")])
            lock_data = json.loads(lock.read_text(encoding="utf-8"))
            lock_data["supplies"] = [
                item
                for item in lock_data["supplies"]
                if item["install"]["target"] != "app/qwen3-asr.py"
            ]
            lock.write_text(json.dumps(lock_data), encoding="utf-8")
            output = tmp_path / "candidate"

            result = run_prepare(lock, tmp_path / "workspace", output)

            self.assertEqual(result.returncode, 5)
            self.assertEqual(
                result.stderr.splitlines()[-1],
                "ERROR ASSET_ERROR: runtime closure required path missing: app/qwen3-asr.py",
            )
            self.assertFalse(output.exists())

    def test_package_is_deterministic_and_receipt_binds_actual_archive(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            tmp_path = Path(temporary_directory)
            entry = tmp_path / "entry.exe"
            entry.write_bytes(b"entry")
            license_source = tmp_path / "LICENSE.txt"
            license_source.write_bytes(b"license")
            lock = tmp_path / "supply-lock.json"
            write_lock(lock, [supply(entry, "app/entry.exe"), supply(license_source, "licenses/app.txt")])
            bundle = tmp_path / "sealed"
            prepared = run_prepare(lock, tmp_path / "workspace", bundle)
            self.assertEqual(prepared.returncode, 0, prepared.stderr)

            first = tmp_path / "release-one"
            second = tmp_path / "release-two"
            first_result = run_package(bundle, first)
            second_result = run_package(bundle, second)

            self.assertEqual(first_result.returncode, 0, first_result.stderr)
            self.assertEqual(second_result.returncode, 0, second_result.stderr)
            first_archive = (first / "qwen3-asr-b390.zip").read_bytes()
            second_archive = (second / "qwen3-asr-b390.zip").read_bytes()
            self.assertEqual(first_archive, second_archive)
            first_receipt = json.loads((first / "CANDIDATE.json").read_text(encoding="utf-8"))
            second_receipt = json.loads((second / "CANDIDATE.json").read_text(encoding="utf-8"))
            self.assertEqual(first_receipt, second_receipt)
            self.assertEqual(first_receipt["release_archive"]["sha256"], sha256(first_archive))
            self.assertEqual(
                first_receipt["sealed_bundle_identity"],
                json.loads(prepared.stdout)["sealed_bundle_identity"],
            )
            self.assertEqual(
                json.loads(first_result.stdout)["candidate_bundle_identity"],
                first_receipt["candidate_bundle_identity"],
            )
            verified = run_verify_release(first)
            self.assertEqual(verified.returncode, 0, verified.stderr)
            self.assertEqual(json.loads(verified.stdout), json.loads(first_result.stdout))

    def test_same_version_with_different_artifact_hash_has_different_candidate_identity(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            tmp_path = Path(temporary_directory)
            license_source = tmp_path / "LICENSE.txt"
            license_source.write_bytes(b"license")
            identities: list[tuple[str, str]] = []
            for index, content in enumerate((b"artifact-one", b"artifact-two")):
                source = tmp_path / f"entry-{index}.exe"
                source.write_bytes(content)
                lock = tmp_path / f"lock-{index}.json"
                write_lock(
                    lock,
                    [supply(source, "app/entry.exe"), supply(license_source, "licenses/app.txt")],
                )
                bundle = tmp_path / f"bundle-{index}"
                prepared = run_prepare(lock, tmp_path / f"workspace-{index}", bundle)
                self.assertEqual(prepared.returncode, 0, prepared.stderr)
                release = tmp_path / f"release-{index}"
                packaged = run_package(bundle, release)
                self.assertEqual(packaged.returncode, 0, packaged.stderr)
                identities.append(
                    (
                        json.loads(prepared.stdout)["sealed_bundle_identity"],
                        json.loads(packaged.stdout)["candidate_bundle_identity"],
                    )
                )

            self.assertNotEqual(identities[0][0], identities[1][0])
            self.assertNotEqual(identities[0][1], identities[1][1])

    def test_verify_release_rejects_tampered_archive(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            tmp_path = Path(temporary_directory)
            entry = tmp_path / "entry.exe"
            entry.write_bytes(b"entry")
            license_source = tmp_path / "LICENSE.txt"
            license_source.write_bytes(b"license")
            lock = tmp_path / "supply-lock.json"
            write_lock(lock, [supply(entry, "app/entry.exe"), supply(license_source, "licenses/app.txt")])
            bundle = tmp_path / "sealed"
            prepared = run_prepare(lock, tmp_path / "workspace", bundle)
            self.assertEqual(prepared.returncode, 0, prepared.stderr)
            release = tmp_path / "release"
            packaged = run_package(bundle, release)
            self.assertEqual(packaged.returncode, 0, packaged.stderr)
            archive = release / "qwen3-asr-b390.zip"
            archive.write_bytes(archive.read_bytes() + b"tampered")

            verified = run_verify_release(release)

            self.assertEqual(verified.returncode, 5)
            self.assertEqual(verified.stdout, "")
            self.assertIn("release archive SHA-256 mismatch", verified.stderr.splitlines()[-1])

    def test_verify_release_rejects_duplicate_manifest_path(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            tmp_path = Path(temporary_directory)
            entry = tmp_path / "entry.exe"
            entry.write_bytes(b"entry")
            license_source = tmp_path / "LICENSE.txt"
            license_source.write_bytes(b"license")
            lock = tmp_path / "supply-lock.json"
            write_lock(lock, [supply(entry, "app/entry.exe"), supply(license_source, "licenses/app.txt")])
            bundle = tmp_path / "sealed"
            self.assertEqual(run_prepare(lock, tmp_path / "workspace", bundle).returncode, 0)
            release = tmp_path / "release"
            self.assertEqual(run_package(bundle, release).returncode, 0)

            def duplicate_manifest_path(name: str, data: bytes) -> bytes:
                if name != "runtime-manifest.json":
                    return data
                manifest = json.loads(data)
                manifest["files"].append(manifest["files"][0])
                return canonical_json(manifest)

            rewrite_archive(release, duplicate_manifest_path)
            verified = run_verify_release(release)

            self.assertEqual(verified.returncode, 5)
            self.assertIn("archived runtime manifest repeats delivered path", verified.stderr)

    def test_verify_release_accepts_canonical_zip64_offset_metadata(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            tmp_path = Path(temporary_directory)
            entry = tmp_path / "entry.exe"
            entry.write_bytes(b"entry")
            license_source = tmp_path / "LICENSE.txt"
            license_source.write_bytes(b"license")
            lock = tmp_path / "supply-lock.json"
            write_lock(lock, [supply(entry, "app/entry.exe"), supply(license_source, "licenses/app.txt")])
            bundle = tmp_path / "sealed"
            self.assertEqual(run_prepare(lock, tmp_path / "workspace", bundle).returncode, 0)
            release = tmp_path / "release"
            self.assertEqual(run_package(bundle, release).returncode, 0)
            archive_path = release / "qwen3-asr-b390.zip"
            rewritten = release / "rewritten.zip"
            with zipfile.ZipFile(archive_path) as source, zipfile.ZipFile(
                rewritten, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9
            ) as destination:
                for index, source_info in enumerate(source.infolist()):
                    info = zipfile.ZipInfo(source_info.filename, date_time=(1980, 1, 1, 0, 0, 0))
                    info.compress_type = zipfile.ZIP_DEFLATED
                    info.create_system = 0
                    info.external_attr = 0x20
                    if index == len(source.infolist()) - 1:
                        info.create_version = 45
                        info.extract_version = 45
                        info.extra = struct.pack("<HHQ", 0x0001, 8, destination.fp.tell())
                    with destination.open(info, "w", force_zip64=True) as output:
                        output.write(source.read(source_info))
            rewritten.replace(archive_path)
            rewrite_candidate_receipt(release)

            verified = run_verify_release(release)

            self.assertEqual(verified.returncode, 0, verified.stderr)

    def test_verify_release_rejects_noncanonical_zip_metadata(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            tmp_path = Path(temporary_directory)
            entry = tmp_path / "entry.exe"
            entry.write_bytes(b"entry")
            license_source = tmp_path / "LICENSE.txt"
            license_source.write_bytes(b"license")
            lock = tmp_path / "supply-lock.json"
            write_lock(lock, [supply(entry, "app/entry.exe"), supply(license_source, "licenses/app.txt")])
            bundle = tmp_path / "sealed"
            self.assertEqual(run_prepare(lock, tmp_path / "workspace", bundle).returncode, 0)
            release = tmp_path / "release"
            self.assertEqual(run_package(bundle, release).returncode, 0)
            archive_path = release / "qwen3-asr-b390.zip"
            with zipfile.ZipFile(archive_path, "a") as archive:
                archive.comment = b"noncanonical"
            rewrite_candidate_receipt(release)

            verified = run_verify_release(release)

            self.assertEqual(verified.returncode, 5)
            self.assertIn("release archive profile forbids archive comment", verified.stderr)

    def test_verify_release_rejects_incomplete_source_provenance(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            tmp_path = Path(temporary_directory)
            entry = tmp_path / "entry.exe"
            entry.write_bytes(b"entry")
            license_source = tmp_path / "LICENSE.txt"
            license_source.write_bytes(b"license")
            lock = tmp_path / "supply-lock.json"
            write_lock(lock, [supply(entry, "app/entry.exe"), supply(license_source, "licenses/app.txt")])
            bundle = tmp_path / "sealed"
            self.assertEqual(run_prepare(lock, tmp_path / "workspace", bundle).returncode, 0)
            release = tmp_path / "release"
            self.assertEqual(run_package(bundle, release).returncode, 0)

            def remove_source_id(name: str, data: bytes) -> bytes:
                if name != "runtime-manifest.json":
                    return data
                manifest = json.loads(data)
                manifest["files"][0]["source"].pop("id")
                return canonical_json(manifest)

            rewrite_archive(release, remove_source_id)
            verified = run_verify_release(release)

            self.assertEqual(verified.returncode, 5)
            self.assertIn("archived runtime path", verified.stderr)
            self.assertIn("source id", verified.stderr)

    def test_prepare_allows_non_utf8_dependency_documentation(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            tmp_path = Path(temporary_directory)
            document = tmp_path / "EULA.txt"
            document.write_bytes(b"license bytes: \xff")
            license_source = tmp_path / "LICENSE.txt"
            license_source.write_bytes(b"license")
            lock = tmp_path / "supply-lock.json"
            write_lock(
                lock,
                [
                    supply(document, "python/share/doc/dependency/EULA.txt"),
                    supply(license_source, "licenses/app.txt"),
                ],
            )

            output = tmp_path / "candidate"
            result = run_prepare(lock, tmp_path / "workspace", output)

            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(
                (output / "python/share/doc/dependency/EULA.txt").read_bytes(),
                b"license bytes: \xff",
            )

    def test_prepare_rejects_undecodable_runtime_configuration(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            tmp_path = Path(temporary_directory)
            configuration = tmp_path / "runtime.json"
            configuration.write_bytes(b"\xffnot-valid-utf8")
            license_source = tmp_path / "LICENSE.txt"
            license_source.write_bytes(b"license")
            lock = tmp_path / "supply-lock.json"
            write_lock(
                lock,
                [
                    supply(configuration, "app/runtime.json"),
                    supply(license_source, "licenses/app.txt"),
                ],
            )

            prepared = run_prepare(lock, tmp_path / "workspace", tmp_path / "sealed")

            self.assertEqual(prepared.returncode, 5)
            self.assertIn("cannot decode runtime configuration app/runtime.json as UTF-8", prepared.stderr)

    def test_prepare_scans_large_binary_runtime_configuration_for_utf16_endpoint(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            tmp_path = Path(temporary_directory)
            configuration = tmp_path / "runtime.dat"
            configuration.write_bytes(b"\x00" * (16 * 1024 * 1024 + 1) + "huggingface.co".encode("utf-16-le"))
            license_source = tmp_path / "LICENSE.txt"
            license_source.write_bytes(b"license")
            lock = tmp_path / "supply-lock.json"
            write_lock(
                lock,
                [
                    supply(configuration, "app/runtime.dat"),
                    supply(license_source, "licenses/app.txt"),
                ],
            )

            prepared = run_prepare(lock, tmp_path / "workspace", tmp_path / "sealed")

            self.assertEqual(prepared.returncode, 5)
            self.assertIn("runtime closure forbids remote reference huggingface.co", prepared.stderr)
            self.assertFalse((tmp_path / "sealed").exists())

    def test_lock_tree_emits_deterministic_per_file_model_supplies(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            tmp_path = Path(temporary_directory)
            model = tmp_path / "model"
            (model / "sub dir").mkdir(parents=True)
            (model / "config.json").write_bytes(b"{}")
            (model / "sub dir" / "weights.bin").write_bytes(b"weights")

            result = run_release_command(
                "lock-tree",
                "--source",
                str(model),
                "--target",
                "assets/models/asr",
                "--id-prefix",
                "qwen-asr",
                "--identity",
                "Qwen/Qwen3-ASR-0.6B@revision",
                "--kind",
                "model-file",
                "--source-base",
                "https://huggingface.co/Qwen/model/resolve/revision",
                "--license-path",
                "licenses/qwen-asr.txt",
            )

            self.assertEqual(result.returncode, 0, result.stderr)
            supplies = json.loads(result.stdout)["supplies"]
            self.assertEqual(
                [item["install"]["target"] for item in supplies],
                ["assets/models/asr/config.json", "assets/models/asr/sub dir/weights.bin"],
            )
            self.assertEqual(supplies[1]["sha256"], sha256(b"weights"))
            self.assertEqual(supplies[1]["size"], 7)
            self.assertEqual(supplies[1]["identity"], "Qwen/Qwen3-ASR-0.6B@revision")
            self.assertTrue(supplies[1]["source"].endswith("sub%20dir/weights.bin"))

    def test_verify_copied_bundle_without_preparation_workspace(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            tmp_path = Path(temporary_directory)
            entry = tmp_path / "entry.exe"
            entry.write_bytes(b"entry")
            license_source = tmp_path / "LICENSE.txt"
            license_source.write_bytes(b"license")
            lock = tmp_path / "supply-lock.json"
            write_lock(lock, [supply(entry, "app/entry.exe"), supply(license_source, "licenses/app.txt")])
            workspace = tmp_path / "workspace"
            sealed = tmp_path / "sealed"
            prepared = run_prepare(lock, workspace, sealed)
            self.assertEqual(prepared.returncode, 0, prepared.stderr)
            copied = tmp_path / "copied" / "candidate"
            copied.parent.mkdir()
            shutil.copytree(sealed, copied)
            shutil.rmtree(workspace)
            shutil.rmtree(sealed)

            verified = run_verify(copied)

            self.assertEqual(verified.returncode, 0, verified.stderr)
            self.assertEqual(
                json.loads(verified.stdout)["sealed_bundle_identity"],
                json.loads(prepared.stdout)["sealed_bundle_identity"],
            )

    def test_verify_rejects_unlisted_empty_directory(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            tmp_path = Path(temporary_directory)
            entry = tmp_path / "entry.exe"
            entry.write_bytes(b"entry")
            license_source = tmp_path / "LICENSE.txt"
            license_source.write_bytes(b"license")
            lock = tmp_path / "supply-lock.json"
            write_lock(lock, [supply(entry, "app/entry.exe"), supply(license_source, "licenses/app.txt")])
            output = tmp_path / "candidate"
            prepared = run_prepare(lock, tmp_path / "workspace", output)
            self.assertEqual(prepared.returncode, 0, prepared.stderr)
            (output / "unlisted-empty").mkdir()

            verified = run_verify(output)

            self.assertEqual(verified.returncode, 5)
            self.assertEqual(
                verified.stderr.splitlines()[-1],
                "ERROR ASSET_ERROR: unlisted delivered directory: unlisted-empty",
            )

    @unittest.skipUnless(os.name == "nt" and hasattr(Path, "is_junction"), "Windows junction test")
    def test_verify_rejects_junction_in_bundle(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            tmp_path = Path(temporary_directory)
            entry = tmp_path / "entry.exe"
            entry.write_bytes(b"entry")
            license_source = tmp_path / "LICENSE.txt"
            license_source.write_bytes(b"license")
            lock = tmp_path / "supply-lock.json"
            write_lock(lock, [supply(entry, "app/entry.exe"), supply(license_source, "licenses/app.txt")])
            output = tmp_path / "candidate"
            prepared = run_prepare(lock, tmp_path / "workspace", output)
            self.assertEqual(prepared.returncode, 0, prepared.stderr)
            external = tmp_path / "external"
            external.mkdir()
            junction = output / "junction"
            created = subprocess.run(
                ["cmd", "/c", "mklink", "/J", str(junction), str(external)],
                text=True,
                encoding="utf-8",
                errors="replace",
                capture_output=True,
                check=False,
            )
            if created.returncode != 0:
                self.skipTest(f"cannot create junction: {created.stderr or created.stdout}")

            try:
                verified = run_verify(output)

                self.assertEqual(verified.returncode, 5)
                self.assertIn(
                    "forbids link or reparse point: junction", verified.stderr.splitlines()[-1]
                )
            finally:
                junction.rmdir()

    def test_verify_localizes_tampered_delivered_path(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            tmp_path = Path(temporary_directory)
            entry = tmp_path / "entry.exe"
            entry.write_bytes(b"entry")
            license_source = tmp_path / "LICENSE.txt"
            license_source.write_bytes(b"license")
            lock = tmp_path / "supply-lock.json"
            write_lock(lock, [supply(entry, "app/entry.exe"), supply(license_source, "licenses/app.txt")])
            output = tmp_path / "candidate"
            prepared = run_prepare(lock, tmp_path / "workspace", output)
            self.assertEqual(prepared.returncode, 0, prepared.stderr)
            (output / "app" / "entry.exe").write_bytes(b"tampered")

            verified = run_verify(output)

            self.assertEqual(verified.returncode, 5)
            self.assertEqual(verified.stdout, "")
            self.assertEqual(
                verified.stderr.splitlines()[-1],
                "ERROR ASSET_ERROR: delivered path app/entry.exe size mismatch: expected 5, got 8",
            )


if __name__ == "__main__":
    unittest.main()
