from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
from pathlib import Path
from typing import Any, Sequence

ROOT = Path(__file__).resolve().parents[1]
RAW_BASE = "https://raw.githubusercontent.com/canxer314/Qwen3-ASR-B390"
ARCHIVE_PROFILE = "qwen3-asr-deterministic-zip-v1"


def canonical_json(value: object) -> bytes:
    return (json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode()


def file_record(path: Path) -> tuple[int, str]:
    content = path.read_bytes()
    return len(content), hashlib.sha256(content).hexdigest()


def repository_file_record(commit: str, path: str) -> tuple[int, str]:
    completed = subprocess.run(
        ["git", "show", f"{commit}:{path}"],
        cwd=ROOT,
        capture_output=True,
        check=True,
    )
    content = completed.stdout
    return len(content), hashlib.sha256(content).hexdigest()


def raw_uri(commit: str, path: str) -> str:
    return f"{RAW_BASE}/{commit}/{path}"


def file_supply(
    *,
    supply_id: str,
    identity: str,
    kind: str,
    source: str,
    size: int,
    sha256: str,
    target: str,
    license_paths: list[str],
) -> dict[str, Any]:
    return {
        "id": supply_id,
        "identity": identity,
        "kind": kind,
        "source": source,
        "size": size,
        "sha256": sha256,
        "license_paths": license_paths,
        "install": {"mode": "file", "target": target},
    }


def zip_member_supply(
    artifact: dict[str, Any], *, member: str, target: str, evidence: str
) -> dict[str, Any]:
    identity = f"{artifact['name']}=={artifact['version']}:{evidence}:{member}"
    return {
        "id": f"python-license:{artifact['name']}:{hashlib.sha256(member.encode()).hexdigest()[:12]}",
        "identity": identity,
        "kind": "license",
        "source": artifact["url"],
        "size": artifact["size"],
        "sha256": artifact["sha256"],
        "license_paths": [target],
        "install": {"mode": "zip-member", "target": target, "member": member},
    }


def build_lock(commit: str) -> dict[str, Any]:
    wheels = json.loads((ROOT / "supply/python-wheel-artifacts.json").read_text(encoding="utf-8"))
    members = json.loads(
        (ROOT / "supply/python-wheel-member-inventory.json").read_text(encoding="utf-8")
    )
    models = json.loads((ROOT / "supply/model-artifacts.json").read_text(encoding="utf-8"))
    if wheels["package_count"] != 115 or len(wheels["artifacts"]) != 115:
        raise ValueError("wheel artifact inventory must contain exactly 115 entries")
    by_name = {artifact["name"]: artifact for artifact in wheels["artifacts"]}
    member_by_name = {artifact["name"]: artifact for artifact in members["artifacts"]}
    if len(by_name) != 115 or set(by_name) != set(member_by_name):
        raise ValueError("wheel artifact and member inventories must match exactly")

    app_notice = "licenses/application-local-research-notice.txt"
    app_notice_size, app_notice_hash = repository_file_record(commit, app_notice)
    supplies: list[dict[str, Any]] = [
        file_supply(
            supply_id="application-local-research-notice",
            identity="personal-local-research-notice-v1",
            kind="license",
            source=raw_uri(commit, app_notice),
            size=app_notice_size,
            sha256=app_notice_hash,
            target=app_notice,
            license_paths=[app_notice],
        )
    ]

    repository_files = [
        ("candidate-source-spec", "source-spec", "supply/candidate-source-spec.json"),
        (
            "python-wheel-member-inventory",
            "native-inventory",
            "supply/python-wheel-member-inventory.json",
        ),
        ("application-entry", "application", "app/qwen3-asr.py"),
        ("host-qualification-policy", "policy", "policies/host-qualification.json"),
        ("qualified-driver-policy", "policy", "policies/qualified-drivers.json"),
    ]
    for supply_id, kind, target in repository_files:
        size, digest = repository_file_record(commit, target)
        supplies.append(
            file_supply(
                supply_id=supply_id,
                identity=f"sha256:{digest}",
                kind=kind,
                source=raw_uri(commit, target),
                size=size,
                sha256=digest,
                target=target,
                license_paths=[app_notice],
            )
        )

    cpython_url = (
        "https://www.python.org/ftp/python/3.12.10/"
        "python-3.12.10-embed-amd64.zip"
    )
    cpython_license = "licenses/python/cpython-3.12.10/LICENSE.txt"
    cpython_common = {
        "identity": "CPython-3.12.10-embed-amd64",
        "source": cpython_url,
        "size": 11133606,
        "sha256": "4acbed6dd1c744b0376e3b1cf57ce906f9dc9e95e68824584c8099a63025a3c3",
        "license_paths": [cpython_license],
    }
    supplies.extend(
        [
            {
                "id": "cpython-3.12.10",
                "kind": "cpython-embed",
                **cpython_common,
                "install": {"mode": "zip-tree", "target": "python"},
            },
            {
                "id": "cpython-3.12.10-license",
                "kind": "license",
                **cpython_common,
                "install": {
                    "mode": "zip-member",
                    "target": cpython_license,
                    "member": "LICENSE.txt",
                },
            },
        ]
    )

    exclusions_by_package: dict[str, list[str]] = {}
    for exclusion in members["selection_rules"]["excluded_members"]:
        exclusions_by_package.setdefault(exclusion["package"], []).append(
            exclusion["source_member"]
        )
    for name in sorted(by_name, key=str.casefold):
        artifact = by_name[name]
        audit = member_by_name[name]
        if (
            artifact["size"] != audit["artifact_size"]
            or artifact["sha256"] != audit["artifact_sha256"]
            or artifact["filename"] != audit["filename"]
        ):
            raise ValueError(f"wheel member inventory mismatch for {name}")
        evidence_members = audit["license_candidates"] or [audit["metadata"]]
        evidence_kind = audit["license_evidence"]
        license_paths: list[str] = []
        for index, evidence_record in enumerate(evidence_members):
            basename = Path(evidence_record["path"]).name
            target = (
                f"licenses/python/{name}-{artifact['version']}/"
                f"{index:02d}-{basename}"
            )
            license_paths.append(target)
            supplies.append(
                zip_member_supply(
                    artifact,
                    member=evidence_record["path"],
                    target=target,
                    evidence=evidence_kind,
                )
            )
        install: dict[str, Any] = {"mode": "wheel", "target": "python"}
        excluded = sorted(exclusions_by_package.get(name, []))
        if excluded:
            install["exclude_members"] = excluded
        supplies.append(
            {
                "id": f"python-wheel:{name}",
                "identity": f"{name}=={artifact['version']}",
                "kind": "python-wheel",
                "source": artifact["url"],
                "size": artifact["size"],
                "sha256": artifact["sha256"],
                "license_paths": license_paths,
                "install": install,
            }
        )

    model_runtime_paths: list[str] = []
    for model in models["models"]:
        readme = next(item for item in model["files"] if item["path"] == "README.md")
        license_target = model["license_target"]
        readme_url = (
            f"https://huggingface.co/{model['repository']}/resolve/"
            f"{model['revision']}/README.md"
        )
        supplies.append(
            file_supply(
                supply_id=f"model-license:{model['runtime_target']}",
                identity=f"{model['identity']}:README.md",
                kind="license",
                source=readme_url,
                size=readme["size"],
                sha256=readme["sha256"],
                target=license_target,
                license_paths=[license_target],
            )
        )
        for artifact in model["files"]:
            if artifact["disposition"] != "runtime":
                continue
            target = f"{model['runtime_target']}/{artifact['path']}"
            model_runtime_paths.append(target)
            supplies.append(
                file_supply(
                    supply_id=f"model:{model['runtime_target']}:{artifact['path']}",
                    identity=model["identity"],
                    kind="model-file",
                    source=(
                        f"https://huggingface.co/{model['repository']}/resolve/"
                        f"{model['revision']}/{artifact['path']}"
                    ),
                    size=artifact["size"],
                    sha256=artifact["sha256"],
                    target=target,
                    license_paths=[license_target],
                )
            )

    source_spec_size, source_spec_hash = repository_file_record(
        commit, "supply/candidate-source-spec.json"
    )
    host_size, host_hash = repository_file_record(commit, "policies/host-qualification.json")
    driver_size, driver_hash = repository_file_record(commit, "policies/qualified-drivers.json")
    del source_spec_size, host_size, driver_size
    required_paths = sorted(
        {
            "python/python.exe",
            "python/python312._pth",
            "app/qwen3-asr.py",
            "supply/candidate-source-spec.json",
            "supply/python-wheel-member-inventory.json",
            "policies/host-qualification.json",
            "policies/qualified-drivers.json",
            *model_runtime_paths,
        }
    )
    return {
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
                "identity": f"sha256:{host_hash}",
                "path": "policies/host-qualification.json",
            },
            "qualified_driver_allowlist": {
                "identity": f"sha256:{driver_hash}",
                "path": "policies/qualified-drivers.json",
                "versions": ["32.0.101.8356"],
            },
        },
        "archive_plan": {
            "format": "zip",
            "profile": ARCHIVE_PROFILE,
            "root_prefix": "",
        },
        "closure": {
            "required_paths": required_paths,
            "forbidden_remote_references": [
                "Qwen/Qwen3-ASR-0.6B",
                "Qwen/Qwen3-ForcedAligner-0.6B",
                "huggingface.co",
            ],
        },
        "supplies": supplies,
    }


def resolve_commit(value: str) -> str:
    commit = subprocess.run(
        ["git", "rev-parse", f"{value}^{{commit}}"],
        cwd=ROOT,
        text=True,
        encoding="utf-8",
        capture_output=True,
        check=True,
    ).stdout.strip()
    if len(commit) != 40:
        raise ValueError("source commit must resolve to a full Git object ID")
    return commit


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source-commit", required=True)
    parser.add_argument("--output", type=Path, default=ROOT / "supply/supply.lock.json")
    parser.add_argument("--check", action="store_true")
    arguments = parser.parse_args(argv)
    content = canonical_json(build_lock(resolve_commit(arguments.source_commit)))
    if arguments.check:
        if not arguments.output.is_file() or arguments.output.read_bytes() != content:
            raise SystemExit("generated supply lock is not current")
        return 0
    arguments.output.write_bytes(content)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
