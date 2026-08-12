from __future__ import annotations

import argparse
import codecs
import hashlib
import http.client
import json
import os
import shutil
import stat
import struct
import sys
import urllib.error
import urllib.parse
import urllib.request
import uuid
import zipfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any, BinaryIO, Callable, NoReturn, Sequence

ASSET_ERROR_EXIT = 5
MANIFEST_NAME = "runtime-manifest.json"
SEAL_NAME = "SEALED.json"
CANDIDATE_NAME = "CANDIDATE.json"
ARCHIVE_PROFILE = "qwen3-asr-deterministic-zip-v1"
ARCHIVE_FILENAME = "qwen3-asr-b390.zip"
CPYTHON_IDENTITY = "CPython-3.12.10-embed-amd64"
CPYTHON_ARTIFACT = (
    "https://www.python.org/ftp/python/3.12.10/python-3.12.10-embed-amd64.zip",
    11133606,
    "4acbed6dd1c744b0376e3b1cf57ce906f9dc9e95e68824584c8099a63025a3c3",
)
HOST_POLICY_SHA256 = "5065b8be227685d60128099e38b8f35c4213401aab3e22c68ae5518dde165aaa"
DRIVER_POLICY_SHA256 = "e37c269ebf08c32b2ca0e9f615ed97a0959ca012ae56e499c805b67dfce15dd6"
CANDIDATE_SOURCE_SPEC_SHA256 = (
    "081746e75bccb526da79a6732f90cf76c8e3899a8cab5c35d45e44b24929045a"
)
ASR_MODEL_IDENTITY = "Qwen/Qwen3-ASR-0.6B@5eb144179a02acc5e5ba31e748d22b0cf3e303b0"
ALIGNER_MODEL_IDENTITY = (
    "Qwen/Qwen3-ForcedAligner-0.6B@c7cbfc2048c462b0d63a45797104fc9db3ad62b7"
)
REQUIRED_REMOTE_REFERENCES = {
    "Qwen/Qwen3-ASR-0.6B",
    "Qwen/Qwen3-ForcedAligner-0.6B",
    "huggingface.co",
}
MODEL_RUNTIME_FILES = {
    "chat_template.json",
    "config.json",
    "generation_config.json",
    "merges.txt",
    "model.safetensors",
    "preprocessor_config.json",
    "tokenizer_config.json",
    "vocab.json",
}
MODEL_ARTIFACT_PROFILE = {
    "assets/models/asr/chat_template.json": (1161, "75a8cfca24f00de72d796fbfed6858fc9614ef3dabd8696684cc3bc03a9c58ff"),
    "assets/models/asr/config.json": (6193, "76d3ae4601ce939830b2517f4a6cadb86cc51316c3900af6b020b051c21a478c"),
    "assets/models/asr/generation_config.json": (142, "1da527824d81e07118facff437e03f2e24a23311e3bdeb2368973fe77e5f275c"),
    "assets/models/asr/merges.txt": (1671853, "8831e4f1a044471340f7c0a83d7bd71306a5b867e95fd870f74d0c5308a904d5"),
    "assets/models/asr/model.safetensors": (1876091704, "79d6cbd4c98c7bbffe9db2edac07f56cd6637d0d5944b27f6c2b8353840323ea"),
    "assets/models/asr/preprocessor_config.json": (330, "45e120a4eda2c20c5d7f2ea9354e63536bf35e27aa573fb7cdf78017b378770d"),
    "assets/models/asr/tokenizer_config.json": (12487, "4942d005604266809309cabc9f4e9cb89ce855d59b14681fdc0e1cc62ea26c4c"),
    "assets/models/asr/vocab.json": (2776833, "ca10d7e9fb3ed18575dd1e277a2579c16d108e32f27439684afa0e10b1440910"),
    "assets/models/aligner/chat_template.json": (1161, "75a8cfca24f00de72d796fbfed6858fc9614ef3dabd8696684cc3bc03a9c58ff"),
    "assets/models/aligner/config.json": (5982, "d616c65d46c4b90bdc651b0a0963ea932732241140f337f9bb6b0335a9c8ef09"),
    "assets/models/aligner/generation_config.json": (115, "948d089b23bca1d214e768d59c4438365665f52ec6d33678f4062206b3fbbb8c"),
    "assets/models/aligner/merges.txt": (1671853, "8831e4f1a044471340f7c0a83d7bd71306a5b867e95fd870f74d0c5308a904d5"),
    "assets/models/aligner/model.safetensors": (1835544544, "47831d0e82f96b20e9034dba01a075ee06436654719f6a68289e49f1b65ce0e7"),
    "assets/models/aligner/preprocessor_config.json": (330, "45e120a4eda2c20c5d7f2ea9354e63536bf35e27aa573fb7cdf78017b378770d"),
    "assets/models/aligner/tokenizer_config.json": (12666, "3ab80063f8511deb9566e6ad438d17b7a6277fcffd52d92854112f19d36bd81c"),
    "assets/models/aligner/vocab.json": (2776833, "ca10d7e9fb3ed18575dd1e277a2579c16d108e32f27439684afa0e10b1440910"),
}
CHUNK_SIZE = 1024 * 1024
WINDOWS_RESERVED_NAMES = {
    "CON",
    "PRN",
    "AUX",
    "NUL",
    *(f"COM{index}" for index in range(1, 10)),
    *(f"LPT{index}" for index in range(1, 10)),
}
FORBIDDEN_RUNTIME_PARTS = {
    "__pycache__",
    ".cache",
    "downloads",
    "hub",
    "wheelhouse",
    "ensurepip",
    "pip",
    "updater",
    "self-update",
}
FORBIDDEN_RUNTIME_NAMES = {
    "pip.exe",
    "pip3.exe",
    "pip3.12.exe",
    "get-pip.py",
    "easy_install.exe",
    "update.exe",
    "updater.exe",
}
TEXT_CONFIG_SUFFIXES = {
    ".json",
    ".py",
    ".pth",
    "._pth",
    ".txt",
    ".toml",
    ".yaml",
    ".yml",
    ".ini",
    ".cfg",
}
FORMAL_REQUIRED_PATHS = {
    "python/python.exe",
    "python/python312._pth",
    "app/qwen3-asr.py",
    "supply/candidate-source-spec.json",
    "supply/python-wheel-member-inventory.json",
    "assets/models/asr/config.json",
    "assets/models/asr/model.safetensors",
    "assets/models/aligner/config.json",
    "assets/models/aligner/model.safetensors",
    "policies/host-qualification.json",
    "policies/qualified-drivers.json",
}


class AssetError(Exception):
    """A locked supply or sealed bundle failed validation."""


@dataclass(frozen=True)
class Install:
    mode: str
    target: str
    strip_prefix: str | None
    member: str | None
    exclude_members: tuple[str, ...]


@dataclass(frozen=True)
class Supply:
    supply_id: str
    identity: str
    kind: str
    source: str
    size: int
    sha256: str
    license_paths: tuple[str, ...]
    install: Install


@dataclass(frozen=True)
class DeliveredFile:
    path: str
    supply: Supply


@dataclass(frozen=True)
class Lock:
    runtime_version: str
    bundle_profile: str
    source_spec_path: str
    source_spec_identity: str
    host_policy_identity: str
    driver_allowlist_identity: str
    driver_versions: tuple[str, ...]
    archive_format: str
    archive_profile: str
    archive_root_prefix: str
    pending_archive_identity: str
    required_paths: tuple[str, ...]
    remote_references: tuple[str, ...]
    supplies: tuple[Supply, ...]


def _is_link_or_reparse(path: Path) -> bool:
    try:
        metadata = path.lstat()
    except OSError as error:
        raise AssetError(f"cannot inspect path {path}: {error}") from error
    reparse_flag = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)
    attributes = getattr(metadata, "st_file_attributes", 0)
    is_junction = getattr(path, "is_junction", lambda: False)
    return path.is_symlink() or is_junction() or bool(attributes & reparse_flag)


def _walk_regular_tree(root: Path, context: str) -> list[tuple[Path, bool]]:
    if _is_link_or_reparse(root):
        raise AssetError(f"{context} root is a link or reparse point")
    entries: list[tuple[Path, bool]] = []
    seen_paths: set[str] = set()
    pending = [root]
    while pending:
        directory = pending.pop()
        try:
            children = sorted(directory.iterdir(), key=lambda path: path.name.casefold())
        except OSError as error:
            raise AssetError(f"cannot inspect {context}: {error}") from error
        for path in children:
            relative = path.relative_to(root).as_posix()
            folded = relative.casefold()
            if folded in seen_paths:
                raise AssetError(f"{context} contains colliding Windows path: {relative}")
            seen_paths.add(folded)
            if _is_link_or_reparse(path):
                raise AssetError(f"{context} forbids link or reparse point: {relative}")
            try:
                mode = path.lstat().st_mode
            except OSError as error:
                raise AssetError(f"cannot inspect {context} path {relative}: {error}") from error
            if stat.S_ISDIR(mode):
                entries.append((path, True))
                pending.append(path)
            elif stat.S_ISREG(mode):
                entries.append((path, False))
            else:
                raise AssetError(f"{context} forbids special path: {relative}")
    return entries


def _canonical_json(value: object) -> bytes:
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n").encode()


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _hash_stream(stream: BinaryIO) -> tuple[int, str]:
    digest = hashlib.sha256()
    size = 0
    while chunk := stream.read(CHUNK_SIZE):
        size += len(chunk)
        digest.update(chunk)
    return size, digest.hexdigest()


def _hash_file(path: Path) -> tuple[int, str]:
    with path.open("rb") as stream:
        return _hash_stream(stream)


def _require_object(value: object, context: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise AssetError(f"{context} must be a JSON object")
    return value


def _reject_unknown_keys(value: dict[str, Any], allowed: set[str], context: str) -> None:
    unknown = sorted(set(value) - allowed)
    if unknown:
        raise AssetError(f"{context} contains unknown property {unknown[0]}")


def _require_string(value: object, context: str) -> str:
    if not isinstance(value, str) or not value:
        raise AssetError(f"{context} must be a non-empty string")
    return value


def _require_supply_uri(value: object, context: str) -> str:
    text = _require_string(value, context)
    if not text.startswith(("file://", "http://", "https://")):
        raise AssetError(f"{context} must use file://, http://, or https://")
    parsed = urllib.parse.urlparse(text)
    if parsed.scheme == "file":
        local_path = Path(urllib.request.url2pathname(parsed.path))
        if not local_path.is_absolute():
            raise AssetError(f"{context} file URI must be absolute")
    elif not parsed.netloc:
        raise AssetError(f"{context} must include a network host")
    return text


def _require_sha256(value: object, context: str) -> str:
    text = _require_string(value, context)
    if len(text) != 64 or any(character not in "0123456789abcdef" for character in text):
        raise AssetError(f"{context} must be a lowercase SHA-256")
    return text


def _require_identity(value: object, context: str) -> str:
    text = _require_string(value, context)
    if not text.startswith("sha256:"):
        raise AssetError(f"{context} must use sha256:<digest>")
    _require_sha256(text.removeprefix("sha256:"), context)
    return text


def _pending_archive_identity(value: object, context: str) -> str:
    archive = _require_object(value, context)
    archive_format = _require_string(archive.get("format"), f"{context}.format")
    profile = _require_string(archive.get("profile"), f"{context}.profile")
    root_prefix = archive.get("root_prefix")
    if not isinstance(root_prefix, str):
        raise AssetError(f"{context}.root_prefix must be a string")
    if archive_format != "zip" or profile != ARCHIVE_PROFILE or root_prefix:
        raise AssetError(f"{context} must select zip/{ARCHIVE_PROFILE} with an empty root_prefix")
    expected = "sha256:" + _sha256_bytes(
        _canonical_json(
            {
                "schema_version": "1",
                "format": archive_format,
                "profile": profile,
                "root_prefix": root_prefix,
            }
        )
    )
    recorded = _require_identity(archive.get("pending_archive_identity"), f"{context} identity")
    if recorded != expected:
        raise AssetError(f"{context} identity mismatch: expected {expected}, got {recorded}")
    return expected


def _safe_relative_path(value: object, context: str, *, allow_controls: bool = False) -> str:
    original = _require_string(value, context)
    if "\\" in original:
        raise AssetError(f"{context} must use forward slashes")
    text = original
    path = PurePosixPath(text)
    invalid_windows_part = any(
        part.endswith((".", " "))
        or ":" in part
        or part.split(".", 1)[0].upper() in WINDOWS_RESERVED_NAMES
        for part in path.parts
    )
    if (
        path.is_absolute()
        or text != path.as_posix()
        or any(part in ("", ".", "..") for part in path.parts)
        or invalid_windows_part
    ):
        raise AssetError(f"{context} must be a normalized Windows bundle-relative path")
    if not allow_controls and path.name.casefold() in {
        MANIFEST_NAME.casefold(),
        SEAL_NAME.casefold(),
        CANDIDATE_NAME.casefold(),
    }:
        raise AssetError(f"{context} reserves integrity control path {path.name}")
    return text


def _load_lock(path: Path) -> Lock:
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        raise AssetError(f"cannot read supply lock {path.name}: {error}") from error
    root = _require_object(raw, "supply lock")
    _reject_unknown_keys(
        root,
        {"schema_version", "bundle", "policies", "archive_plan", "closure", "supplies"},
        "supply lock",
    )
    if root.get("schema_version") != "2":
        raise AssetError("unsupported supply lock schema_version")

    bundle = _require_object(root.get("bundle"), "bundle")
    _reject_unknown_keys(
        bundle, {"runtime_version", "profile", "candidate_source_spec"}, "bundle"
    )
    runtime_version = _require_string(bundle.get("runtime_version"), "bundle.runtime_version")
    if runtime_version != "3.12.10":
        raise AssetError("bundle.runtime_version must be 3.12.10")
    bundle_profile = _require_string(bundle.get("profile"), "bundle.profile")
    if bundle_profile not in ("formal", "test"):
        raise AssetError("bundle.profile must be formal or test")
    source_spec = _require_object(
        bundle.get("candidate_source_spec"), "bundle.candidate_source_spec"
    )
    _reject_unknown_keys(
        source_spec, {"path", "identity"}, "bundle.candidate_source_spec"
    )
    source_spec_path = _safe_relative_path(
        source_spec.get("path"), "bundle.candidate_source_spec.path"
    )
    if source_spec_path != "supply/candidate-source-spec.json":
        raise AssetError(
            "bundle.candidate_source_spec.path must be supply/candidate-source-spec.json"
        )
    source_spec_identity = _require_identity(
        source_spec.get("identity"), "bundle.candidate_source_spec.identity"
    )
    policies = _require_object(root.get("policies"), "policies")
    _reject_unknown_keys(
        policies, {"host_qualification", "qualified_driver_allowlist"}, "policies"
    )
    host = _require_object(policies.get("host_qualification"), "host qualification policy")
    _reject_unknown_keys(host, {"identity", "path"}, "host qualification policy")
    drivers = _require_object(policies.get("qualified_driver_allowlist"), "qualified driver allowlist")
    _reject_unknown_keys(drivers, {"identity", "path", "versions"}, "qualified driver allowlist")
    archive = _require_object(root.get("archive_plan"), "archive_plan")
    _reject_unknown_keys(archive, {"format", "profile", "root_prefix"}, "archive_plan")
    archive_format = _require_string(archive.get("format"), "archive_plan.format")
    archive_profile = _require_string(archive.get("profile"), "archive_plan.profile")
    archive_root_prefix_value = archive.get("root_prefix", "")
    if not isinstance(archive_root_prefix_value, str):
        raise AssetError("archive_plan.root_prefix must be a string")
    archive_root_prefix = archive_root_prefix_value
    if archive_format != "zip" or archive_profile != ARCHIVE_PROFILE or archive_root_prefix:
        raise AssetError(
            f"archive_plan must select zip/{ARCHIVE_PROFILE} with an empty root_prefix"
        )
    archive_plan = {
        "schema_version": "1",
        "format": archive_format,
        "profile": archive_profile,
        "root_prefix": archive_root_prefix,
    }
    pending_archive_identity = "sha256:" + _sha256_bytes(_canonical_json(archive_plan))
    closure = _require_object(root.get("closure", {}), "closure")
    _reject_unknown_keys(
        closure, {"required_paths", "forbidden_remote_references"}, "closure"
    )
    raw_required_paths = closure.get("required_paths", [])
    if not isinstance(raw_required_paths, list) or not all(
        isinstance(item, str) for item in raw_required_paths
    ):
        raise AssetError("closure.required_paths must be a string list")
    required_paths = tuple(
        _safe_relative_path(item, "closure required path") for item in raw_required_paths
    )
    missing_formal_paths = sorted(FORMAL_REQUIRED_PATHS - set(required_paths))
    if missing_formal_paths:
        raise AssetError(f"closure.required_paths must include {missing_formal_paths[0]}")
    raw_remote_references = closure.get("forbidden_remote_references", [])
    if not isinstance(raw_remote_references, list) or not all(
        isinstance(item, str) and item for item in raw_remote_references
    ):
        raise AssetError("closure.forbidden_remote_references must be a non-empty string list")
    remote_references = tuple(raw_remote_references)
    missing_remote_references = sorted(
        REQUIRED_REMOTE_REFERENCES - set(remote_references)
    )
    if missing_remote_references:
        raise AssetError(
            f"closure.forbidden_remote_references must include {missing_remote_references[0]}"
        )
    raw_versions = drivers.get("versions")
    if raw_versions != ["32.0.101.8356"]:
        raise AssetError("qualified driver allowlist versions must equal [32.0.101.8356]")

    raw_supplies = root.get("supplies")
    if not isinstance(raw_supplies, list) or not raw_supplies:
        raise AssetError("supplies must be a non-empty list")
    supplies: list[Supply] = []
    seen_ids: set[str] = set()
    seen_targets: set[str] = set()
    for index, value in enumerate(raw_supplies):
        item = _require_object(value, f"supplies[{index}]")
        _reject_unknown_keys(
            item,
            {"id", "identity", "kind", "source", "size", "sha256", "license_paths", "install"},
            f"supplies[{index}]",
        )
        supply_id = _require_string(item.get("id"), f"supplies[{index}].id")
        install_value = _require_object(item.get("install"), f"supply {supply_id} install")
        _reject_unknown_keys(
            install_value,
            {"mode", "target", "strip_prefix", "member", "exclude_members"},
            f"supply {supply_id} install",
        )
        mode = _require_string(install_value.get("mode"), f"supply {supply_id} install mode")
        if mode not in ("file", "zip-tree", "wheel", "zip-member"):
            raise AssetError(
                f"supply {supply_id} install mode must be file, zip-tree, wheel, or zip-member"
            )
        target = _safe_relative_path(
            install_value.get("target"), f"supply {supply_id} install target"
        )
        strip_prefix_value = install_value.get("strip_prefix")
        strip_prefix = None
        if strip_prefix_value is not None:
            if mode not in ("zip-tree", "wheel"):
                raise AssetError(f"supply {supply_id} strip_prefix requires archive install mode")
            strip_prefix = _safe_relative_path(
                strip_prefix_value, f"supply {supply_id} strip_prefix"
            )
        member_value = install_value.get("member")
        member = None
        if mode == "zip-member":
            member = _safe_relative_path(member_value, f"supply {supply_id} member")
        elif member_value is not None:
            raise AssetError(f"supply {supply_id} member requires zip-member install mode")
        raw_exclude_members = install_value.get("exclude_members", [])
        if "exclude_members" in install_value and mode != "wheel":
            raise AssetError(f"supply {supply_id} exclude_members requires wheel install mode")
        if not isinstance(raw_exclude_members, list) or not all(
            isinstance(excluded, str) for excluded in raw_exclude_members
        ):
            raise AssetError(f"supply {supply_id} exclude_members must be a string list")
        exclude_members = tuple(
            _safe_relative_path(excluded, f"supply {supply_id} excluded member")
            for excluded in raw_exclude_members
        )
        if len({excluded.casefold() for excluded in exclude_members}) != len(exclude_members):
            raise AssetError(f"supply {supply_id} repeats excluded member")
        if supply_id in seen_ids:
            raise AssetError(f"duplicate supply id {supply_id}")
        if mode in ("file", "zip-member") and target.casefold() in seen_targets:
            raise AssetError(f"duplicate bundle target {target}")
        seen_ids.add(supply_id)
        if mode in ("file", "zip-member"):
            seen_targets.add(target.casefold())
        size = item.get("size")
        if not isinstance(size, int) or isinstance(size, bool) or size < 0:
            raise AssetError(f"supply {supply_id} size must be a non-negative integer")
        raw_licenses = item.get("license_paths")
        if not isinstance(raw_licenses, list) or not raw_licenses:
            raise AssetError(f"supply {supply_id} must identify license material")
        license_paths = tuple(
            _safe_relative_path(license_path, f"supply {supply_id} license path")
            for license_path in raw_licenses
        )
        supplies.append(
            Supply(
                supply_id=supply_id,
                identity=_require_string(item.get("identity"), f"supply {supply_id} identity"),
                kind=_require_string(item.get("kind"), f"supply {supply_id} kind"),
                source=_require_supply_uri(item.get("source"), f"supply {supply_id} source"),
                size=size,
                sha256=_require_sha256(item.get("sha256"), f"supply {supply_id} sha256"),
                license_paths=license_paths,
                install=Install(
                    mode=mode,
                    target=target,
                    strip_prefix=strip_prefix,
                    member=member,
                    exclude_members=exclude_members,
                ),
            )
        )

    file_targets = {
        supply.install.target: supply
        for supply in supplies
        if supply.install.mode in ("file", "zip-member")
    }
    for item in supplies:
        for license_path in item.license_paths:
            license_supply = file_targets.get(license_path)
            if license_supply is None or license_supply.kind != "license":
                raise AssetError(
                    f"supply {item.supply_id} references missing license material {license_path}"
                )

    host_policy_path = _safe_relative_path(host.get("path"), "host qualification policy path")
    driver_policy_path = _safe_relative_path(drivers.get("path"), "driver allowlist path")
    if host_policy_path != "policies/host-qualification.json":
        raise AssetError("host qualification policy path must be policies/host-qualification.json")
    if driver_policy_path != "policies/qualified-drivers.json":
        raise AssetError("driver allowlist path must be policies/qualified-drivers.json")
    host_policy_identity = _require_identity(
        host.get("identity"), "host qualification policy identity"
    )
    driver_allowlist_identity = _require_identity(
        drivers.get("identity"), "driver allowlist identity"
    )
    supplies_by_target = {
        supply.install.target.casefold(): supply
        for supply in supplies
        if supply.install.mode in ("file", "zip-member")
    }
    source_spec_supply = supplies_by_target.get(source_spec_path.casefold())
    if source_spec_supply is None or source_spec_supply.kind != "source-spec":
        raise AssetError(
            f"bundle.candidate_source_spec path is not a source-spec file supply: {source_spec_path}"
        )
    actual_source_spec_identity = "sha256:" + source_spec_supply.sha256
    if actual_source_spec_identity != source_spec_identity:
        raise AssetError(
            "bundle.candidate_source_spec identity mismatch: "
            f"expected {source_spec_identity}, got {actual_source_spec_identity}"
        )
    if bundle_profile == "formal" and source_spec_supply.sha256 != CANDIDATE_SOURCE_SPEC_SHA256:
        raise AssetError("formal Candidate source specification does not match reviewed identity")
    for policy_path, policy_identity, context in (
        (host_policy_path, host_policy_identity, "host qualification policy"),
        (driver_policy_path, driver_allowlist_identity, "qualified driver allowlist"),
    ):
        policy_supply = supplies_by_target.get(policy_path.casefold())
        if policy_supply is None:
            raise AssetError(f"{context} path is not a delivered file supply: {policy_path}")
        actual_identity = "sha256:" + policy_supply.sha256
        if actual_identity != policy_identity:
            raise AssetError(
                f"{context} identity mismatch: expected {policy_identity}, got {actual_identity}"
            )
        if bundle_profile == "formal":
            expected_policy_hash = (
                HOST_POLICY_SHA256
                if policy_path == "policies/host-qualification.json"
                else DRIVER_POLICY_SHA256
            )
            if policy_supply.sha256 != expected_policy_hash:
                raise AssetError(f"{context} does not match reviewed policy identity")
    required_cpython_identity = (
        CPYTHON_IDENTITY if bundle_profile == "formal" else f"test:{CPYTHON_IDENTITY}"
    )
    cpython_supplies = [
        supply
        for supply in supplies
        if supply.kind == "cpython-embed" and supply.identity == required_cpython_identity
    ]
    if len(cpython_supplies) != 1 or cpython_supplies[0].install.target != "python":
        raise AssetError(
            f"supplies must contain exactly one {required_cpython_identity} archive installed at python"
        )
    cpython_supply = cpython_supplies[0]
    if bundle_profile == "formal":
        expected_source, expected_size, expected_hash = CPYTHON_ARTIFACT
        if (
            cpython_supply.source != expected_source
            or cpython_supply.size != expected_size
            or cpython_supply.sha256 != expected_hash
        ):
            raise AssetError(f"{CPYTHON_IDENTITY} does not match fixed artifact profile")
    for target_root, identity, repository, revision in (
        (
            "assets/models/asr",
            ASR_MODEL_IDENTITY,
            "Qwen/Qwen3-ASR-0.6B",
            "5eb144179a02acc5e5ba31e748d22b0cf3e303b0",
        ),
        (
            "assets/models/aligner",
            ALIGNER_MODEL_IDENTITY,
            "Qwen/Qwen3-ForcedAligner-0.6B",
            "c7cbfc2048c462b0d63a45797104fc9db3ad62b7",
        ),
    ):
        for filename in MODEL_RUNTIME_FILES:
            target = f"{target_root}/{filename}"
            model_supply = supplies_by_target.get(target)
            required_identity = identity if bundle_profile == "formal" else f"test:{identity}"
            if (
                model_supply is None
                or model_supply.identity != required_identity
                or model_supply.kind != "model-file"
            ):
                raise AssetError(f"{target} must come from {required_identity}")
            if bundle_profile == "formal":
                expected_size, expected_hash = MODEL_ARTIFACT_PROFILE[target]
                expected_source = (
                    f"https://huggingface.co/{repository}/resolve/{revision}/{filename}"
                )
                if (
                    model_supply.size != expected_size
                    or model_supply.sha256 != expected_hash
                    or model_supply.source != expected_source
                ):
                    raise AssetError(f"{target} does not match fixed model artifact profile")

    return Lock(
        runtime_version=runtime_version,
        bundle_profile=bundle_profile,
        source_spec_path=source_spec_path,
        source_spec_identity=source_spec_identity,
        host_policy_identity=host_policy_identity,
        driver_allowlist_identity=driver_allowlist_identity,
        driver_versions=tuple(raw_versions),
        archive_format=archive_format,
        archive_profile=archive_profile,
        archive_root_prefix=archive_root_prefix,
        pending_archive_identity=pending_archive_identity,
        required_paths=required_paths,
        remote_references=remote_references,
        supplies=tuple(supplies),
    )


def _copy_stream(source: BinaryIO, destination: BinaryIO) -> None:
    while chunk := source.read(CHUNK_SIZE):
        destination.write(chunk)


def _download_to_partial(source: str, partial: Path) -> None:
    parsed = urllib.parse.urlparse(source)
    existing = partial.stat().st_size if partial.exists() else 0
    if parsed.scheme == "file":
        source_path = Path(urllib.request.url2pathname(parsed.path))
        if os.name == "nt" and parsed.netloc:
            source_path = Path(f"//{parsed.netloc}{urllib.request.url2pathname(parsed.path)}")
        try:
            source_size = source_path.stat().st_size
            if existing > source_size:
                partial.unlink()
                existing = 0
            with source_path.open("rb") as source_stream, partial.open("ab") as destination:
                source_stream.seek(existing)
                _copy_stream(source_stream, destination)
        except OSError as error:
            raise AssetError(f"cannot acquire {source}: {error}") from error
        return
    if parsed.scheme not in ("http", "https"):
        raise AssetError(f"unsupported supply source scheme for {source}")
    request = urllib.request.Request(source, headers={"Range": f"bytes={existing}-"} if existing else {})
    try:
        with urllib.request.urlopen(request) as response:
            append = existing > 0 and response.status == 206
            with partial.open("ab" if append else "wb") as destination:
                try:
                    _copy_stream(response, destination)
                except http.client.IncompleteRead as error:
                    destination.write(error.partial)
                    raise AssetError(f"supply transfer interrupted for {source}") from error
    except AssetError:
        raise
    except (OSError, urllib.error.URLError) as error:
        raise AssetError(f"cannot acquire {source}: {error}") from error


def _acquire(supply: Supply, cache: Path, *, offline: bool = False) -> Path:
    verified = cache / supply.sha256
    if verified.is_file():
        size, digest = _hash_file(verified)
        if (size, digest) == (supply.size, supply.sha256):
            return verified
        verified.unlink()
    partial = cache / f"{supply.sha256}.part"
    if partial.is_file():
        partial_size, partial_digest = _hash_file(partial)
        if (partial_size, partial_digest) == (supply.size, supply.sha256):
            os.replace(partial, verified)
            return verified
        if partial_size >= supply.size:
            partial.unlink()
    if offline:
        raise AssetError(f"offline cache miss for supply {supply.supply_id}")
    _download_to_partial(supply.source, partial)
    size, digest = _hash_file(partial)
    if size != supply.size:
        if size > supply.size:
            partial.unlink(missing_ok=True)
        raise AssetError(f"supply {supply.supply_id} size mismatch: expected {supply.size}, got {size}")
    if digest != supply.sha256:
        partial.unlink(missing_ok=True)
        raise AssetError(
            f"supply {supply.supply_id} SHA-256 mismatch: expected {supply.sha256}, got {digest}"
        )
    os.replace(partial, verified)
    return verified


def _wheel_member_path(member: str, supply: Supply) -> str:
    member_path = PurePosixPath(member)
    data_index = next(
        (index for index, part in enumerate(member_path.parts) if part.endswith(".data")),
        None,
    )
    if data_index is None:
        relative = member_path
        target_root = PurePosixPath(supply.install.target)
    else:
        if data_index + 2 > len(member_path.parts) - 1:
            raise AssetError(f"supply {supply.supply_id} contains invalid wheel data path {member}")
        category = member_path.parts[data_index + 1]
        relative = PurePosixPath(*member_path.parts[data_index + 2 :])
        roots = {
            "purelib": PurePosixPath(supply.install.target),
            "platlib": PurePosixPath(supply.install.target),
            "scripts": PurePosixPath("python/Scripts"),
            "data": PurePosixPath("python"),
        }
        target_root = roots.get(category)
        if target_root is None:
            raise AssetError(
                f"supply {supply.supply_id} contains unsupported wheel data category {category}"
            )
    return _safe_relative_path(
        (target_root / relative).as_posix(), f"supply {supply.supply_id} delivered path"
    )


def _archive_member_path(member: str, supply: Supply) -> str | None:
    if "\\" in member:
        raise AssetError(f"supply {supply.supply_id} contains unsafe archive path {member}")
    normalized = member
    member_path = PurePosixPath(normalized)
    if (
        member_path.is_absolute()
        or normalized != member_path.as_posix()
        or any(part in ("", ".", "..") for part in member_path.parts)
    ):
        raise AssetError(f"supply {supply.supply_id} contains unsafe archive path {member}")
    relative = member_path
    if supply.install.strip_prefix is not None:
        prefix = PurePosixPath(supply.install.strip_prefix)
        try:
            relative = member_path.relative_to(prefix)
        except ValueError:
            return None
        if not relative.parts:
            return None
    target = PurePosixPath(supply.install.target) / relative
    destination = _safe_relative_path(
        target.as_posix(), f"supply {supply.supply_id} delivered path"
    )
    if supply.install.mode == "wheel":
        return _wheel_member_path(relative.as_posix(), supply)
    return destination


def _zip_member_is_regular(info: zipfile.ZipInfo) -> bool:
    if info.is_dir():
        return False
    if info.create_system != 3:
        return True
    file_type = stat.S_IFMT(info.external_attr >> 16)
    return file_type in (0, stat.S_IFREG)


def _install_supply(
    supply: Supply, cached: Path, assembly: Path, occupied: set[str]
) -> list[DeliveredFile]:
    if supply.install.mode == "file":
        destinations = [(supply.install.target, None)]
        archive = None
    else:
        try:
            archive = zipfile.ZipFile(cached)
        except (OSError, zipfile.BadZipFile) as error:
            raise AssetError(f"supply {supply.supply_id} is not a valid ZIP archive: {error}") from error
        destinations = []
        archive_names: set[str] = set()
        if supply.install.mode == "zip-member":
            assert supply.install.member is not None
            matching = [
                info for info in archive.infolist() if info.filename == supply.install.member
            ]
            if not matching:
                archive.close()
                raise AssetError(
                    f"supply {supply.supply_id} lacks ZIP member {supply.install.member}"
                )
            if len(matching) != 1:
                archive.close()
                raise AssetError(
                    f"supply {supply.supply_id} repeats ZIP member {supply.install.member}"
                )
            info = matching[0]
            if not _zip_member_is_regular(info):
                archive.close()
                raise AssetError(
                    f"supply {supply.supply_id} ZIP member is not a regular file: "
                    f"{supply.install.member}"
                )
            destinations.append((supply.install.target, info))
        else:
            excluded_counts = {
                excluded: sum(
                    info.filename.casefold() == excluded.casefold()
                    for info in archive.infolist()
                )
                for excluded in supply.install.exclude_members
            }
            for excluded, count in excluded_counts.items():
                if count == 0:
                    archive.close()
                    raise AssetError(
                        f"supply {supply.supply_id} lacks excluded ZIP member {excluded}"
                    )
                if count != 1:
                    archive.close()
                    raise AssetError(
                        f"supply {supply.supply_id} repeats excluded ZIP member {excluded}"
                    )
            excluded_folded = {
                excluded.casefold() for excluded in supply.install.exclude_members
            }
            for info in archive.infolist():
                if info.filename.casefold() in excluded_folded:
                    continue
                if info.is_dir():
                    continue
                if not _zip_member_is_regular(info):
                    archive.close()
                    raise AssetError(
                        f"supply {supply.supply_id} contains non-regular ZIP member "
                        f"{info.filename}"
                    )
                destination = _archive_member_path(info.filename, supply)
                if destination is None:
                    continue
                folded = destination.casefold()
                if folded in archive_names:
                    archive.close()
                    raise AssetError(
                        f"supply {supply.supply_id} contains colliding Windows path {destination}"
                    )
                archive_names.add(folded)
                destinations.append((destination, info))
        if not destinations:
            archive.close()
            raise AssetError(f"supply {supply.supply_id} archive installs no files")

    delivered: list[DeliveredFile] = []
    try:
        for destination_text, info in destinations:
            folded = destination_text.casefold()
            if folded in occupied:
                raise AssetError(f"bundle target collision at {destination_text}")
            destination = assembly / Path(destination_text)
            destination.parent.mkdir(parents=True, exist_ok=True)
            if archive is None:
                shutil.copyfile(cached, destination)
            else:
                assert info is not None
                with archive.open(info) as source_stream, destination.open("xb") as output_stream:
                    _copy_stream(source_stream, output_stream)
            occupied.add(folded)
            delivered.append(DeliveredFile(path=destination_text, supply=supply))
    except (OSError, zipfile.BadZipFile) as error:
        raise AssetError(f"cannot install supply {supply.supply_id}: {error}") from error
    finally:
        if archive is not None:
            archive.close()
    return delivered


def _validate_pth_content(path_text: str, content: str) -> None:
    for line in content.splitlines():
        value = line.strip()
        if not value or value.startswith("#"):
            continue
        normalized = value.replace("\\", "/")
        if value.casefold() == "import site" or ":" in value or normalized.startswith(("/", "//")):
            raise AssetError(f"runtime closure forbids non-isolated Python path in {path_text}: {value}")
        parts = PurePosixPath(normalized).parts
        if any(part == ".." for part in parts):
            raise AssetError(f"runtime closure forbids non-isolated Python path in {path_text}: {value}")


def _validate_runtime_manifest_item(
    item: dict[str, Any], path_text: str, context: str
) -> tuple[int, str, str, list[object]]:
    expected_size = item.get("size")
    if not isinstance(expected_size, int) or isinstance(expected_size, bool) or expected_size < 0:
        raise AssetError(f"{context} {path_text} size must be a non-negative integer")
    source = _require_object(item.get("source"), f"{context} {path_text} source")
    _require_string(source.get("id"), f"{context} {path_text} source id")
    _require_string(source.get("identity"), f"{context} {path_text} source identity")
    source_kind = _require_string(source.get("kind"), f"{context} {path_text} source kind")
    _require_string(source.get("uri"), f"{context} {path_text} source uri")
    artifact_size = source.get("artifact_size")
    if not isinstance(artifact_size, int) or isinstance(artifact_size, bool) or artifact_size < 0:
        raise AssetError(f"{context} {path_text} source artifact size must be non-negative")
    _require_sha256(source.get("artifact_sha256"), f"{context} {path_text} source artifact sha256")
    expected_digest = _require_sha256(item.get("sha256"), f"{context} {path_text} sha256")
    license_paths = item.get("license_paths")
    if not isinstance(license_paths, list) or not license_paths:
        raise AssetError(f"{context} {path_text} must identify license material")
    for license_path in license_paths:
        _safe_relative_path(license_path, f"{context} {path_text} license path")
    return expected_size, expected_digest, source_kind, license_paths


def _remote_reference_patterns(remote_references: Sequence[str]) -> dict[bytes, str]:
    patterns: dict[bytes, str] = {}
    for reference in remote_references:
        folded = reference.casefold()
        for encoding in ("utf-8", "utf-16-le", "utf-16-be"):
            patterns[folded.encode(encoding)] = folded
    return patterns


def _scan_runtime_content(
    path_text: str,
    stream: BinaryIO,
    remote_references: Sequence[str],
    *,
    require_utf8: bool,
    capture_text: bool,
) -> str | None:
    patterns = _remote_reference_patterns(remote_references)
    carry_size = max((len(pattern) for pattern in patterns), default=1) - 1
    carry = b""
    decoder = codecs.getincrementaldecoder("utf-8")() if require_utf8 else None
    decoded: list[str] = []
    try:
        while chunk := stream.read(CHUNK_SIZE):
            haystack = (carry + chunk).lower()
            matched = next((name for pattern, name in patterns.items() if pattern in haystack), None)
            if matched is not None:
                raise AssetError(f"runtime closure forbids remote reference {matched} in {path_text}")
            if decoder is not None:
                decoded_chunk = decoder.decode(chunk)
                if capture_text:
                    decoded.append(decoded_chunk)
            carry = haystack[-carry_size:] if carry_size else b""
        if decoder is not None:
            final_text = decoder.decode(b"", final=True)
            if capture_text:
                decoded.append(final_text)
    except UnicodeError as error:
        raise AssetError(f"cannot decode runtime configuration {path_text} as UTF-8") from error
    return "".join(decoded) if capture_text else None


def _validate_runtime_closure_entry(
    path_text: str,
    stream: BinaryIO | None,
    forbidden_references: Sequence[str],
) -> None:
    parts = tuple(part.casefold() for part in PurePosixPath(path_text).parts)
    name = parts[-1]
    if any(part in FORBIDDEN_RUNTIME_PARTS for part in parts):
        raise AssetError(f"runtime closure forbids cache or installer path: {path_text}")
    if name in FORBIDDEN_RUNTIME_NAMES or name.startswith("pip-") and name.endswith(".dist-info"):
        raise AssetError(f"runtime closure forbids enabled package installer: {path_text}")
    if stream is None or parts[0] == "licenses":
        return
    suffixes = PurePosixPath(path_text).suffixes
    effective_suffix = "._pth" if name.endswith("._pth") else (suffixes[-1].casefold() if suffixes else "")
    scan_remote_references = parts[0] in {"app", "assets", "policies"} or effective_suffix == "._pth"
    content = _scan_runtime_content(
        path_text,
        stream,
        forbidden_references if scan_remote_references else (),
        require_utf8=scan_remote_references and effective_suffix in TEXT_CONFIG_SUFFIXES,
        capture_text=effective_suffix == "._pth",
    )
    if effective_suffix == "._pth":
        _validate_pth_content(path_text, content or "")


def _enforce_runtime_closure(
    assembly: Path, required_paths: Sequence[str], remote_references: Sequence[str]
) -> None:
    actual_files: dict[str, Path] = {}
    for path, is_directory in _walk_regular_tree(assembly, "runtime closure"):
        if is_directory:
            continue
        relative = path.relative_to(assembly).as_posix()
        if path.name.casefold() in {MANIFEST_NAME.casefold(), SEAL_NAME.casefold()}:
            continue
        actual_files[relative.casefold()] = path

    for required in required_paths:
        if required.casefold() not in actual_files:
            raise AssetError(f"runtime closure required path missing: {required}")

    for _, path in actual_files.items():
        path_text = path.relative_to(assembly).as_posix()
        try:
            with path.open("rb") as stream:
                _validate_runtime_closure_entry(path_text, stream, remote_references)
        except OSError as error:
            raise AssetError(f"cannot scan runtime path {path_text}: {error}") from error


def _runtime_closure_policy(manifest: dict[str, Any]) -> tuple[tuple[str, ...], tuple[str, ...]]:
    runtime_closure = _require_object(manifest.get("runtime_closure", {}), "runtime closure")
    if runtime_closure.get("policy_version") != "1":
        raise AssetError("unsupported runtime closure policy_version")
    required_paths = runtime_closure.get("required_paths", [])
    remote_references = runtime_closure.get("forbidden_remote_references", [])
    if not isinstance(required_paths, list) or not all(isinstance(item, str) for item in required_paths):
        raise AssetError("runtime closure required_paths must be a string list")
    if not isinstance(remote_references, list) or not all(
        isinstance(item, str) and item for item in remote_references
    ):
        raise AssetError("runtime closure forbidden_remote_references must be a string list")
    return (
        tuple(_safe_relative_path(item, "runtime closure required path") for item in required_paths),
        tuple(remote_references),
    )


def _verify_source_spec_status(lock: Lock, assembly: Path) -> None:
    source_spec, _ = _load_json(
        assembly / Path(lock.source_spec_path), "Candidate source specification"
    )
    expected_status = "ready" if lock.bundle_profile == "formal" else "test"
    actual_status = _require_string(
        source_spec.get("status"), "Candidate source specification status"
    )
    if actual_status != expected_status:
        raise AssetError(
            f"Candidate source specification status must be {expected_status}, got {actual_status}"
        )


def _manifest(lock: Lock, assembly: Path, delivered_files: list[DeliveredFile]) -> dict[str, object]:
    files: list[dict[str, object]] = []
    for delivered_file in sorted(delivered_files, key=lambda item: item.path):
        supply = delivered_file.supply
        delivered = assembly / Path(delivered_file.path)
        size, digest = _hash_file(delivered)
        files.append(
            {
                "path": delivered_file.path,
                "size": size,
                "sha256": digest,
                "source": {
                    "id": supply.supply_id,
                    "identity": supply.identity,
                    "kind": supply.kind,
                    "uri": supply.source,
                    "artifact_size": supply.size,
                    "artifact_sha256": supply.sha256,
                    "install": {
                        "mode": supply.install.mode,
                        "target": supply.install.target,
                        "exclude_members": list(supply.install.exclude_members),
                    },
                },
                "license_paths": list(supply.license_paths),
            }
        )
    return {
        "schema_version": "2",
        "runtime": {
            "cpython_version": lock.runtime_version,
            "bundle_profile": lock.bundle_profile,
            "candidate_source_spec_identity": lock.source_spec_identity,
        },
        "host_qualification_policy_identity": lock.host_policy_identity,
        "qualified_driver_allowlist": {
            "identity": lock.driver_allowlist_identity,
            "versions": list(lock.driver_versions),
        },
        "pending_release_archive": {
            "format": lock.archive_format,
            "profile": lock.archive_profile,
            "root_prefix": lock.archive_root_prefix,
            "pending_archive_identity": lock.pending_archive_identity,
        },
        "runtime_closure": {
            "required_paths": list(lock.required_paths),
            "forbidden_remote_references": list(lock.remote_references),
            "policy_version": "1",
        },
        "files": files,
    }


def _tree_identity(files: list[dict[str, object]]) -> str:
    inventory = [
        {"path": item["path"], "size": item["size"], "sha256": item["sha256"]}
        for item in files
    ]
    return "sha256:" + _sha256_bytes(_canonical_json(inventory))


def _seal(manifest_bytes: bytes, manifest: dict[str, object]) -> dict[str, object]:
    files = manifest["files"]
    if not isinstance(files, list):
        raise AssetError("runtime manifest files must be a list")
    manifest_identity = "sha256:" + _sha256_bytes(manifest_bytes)
    tree_identity = _tree_identity(files)
    archive = _require_object(manifest["pending_release_archive"], "pending release archive")
    sealed_inputs = {
        "schema_version": "2",
        "runtime_manifest_identity": manifest_identity,
        "payload_tree_identity": tree_identity,
        "pending_archive_identity": _require_identity(
            archive.get("pending_archive_identity"), "pending archive identity"
        ),
    }
    return {
        **sealed_inputs,
        "sealed_bundle_identity": "sha256:" + _sha256_bytes(_canonical_json(sealed_inputs)),
    }


def _write_diagnostic(workspace: Path, message: str) -> None:
    diagnostics = workspace / "diagnostics"
    diagnostics.mkdir(parents=True, exist_ok=True)
    diagnostic = diagnostics / f"prepare-{uuid.uuid4().hex}.json"
    diagnostic.write_bytes(_canonical_json({"error": "ASSET_ERROR", "message": message}))


def prepare(lock_path: Path, workspace: Path, output: Path, *, offline: bool = False) -> str:
    lock = _load_lock(lock_path)
    if output.exists():
        raise AssetError(f"output already exists: {output}")
    workspace.mkdir(parents=True, exist_ok=True)
    cache = workspace / "cache" / "sha256"
    cache.mkdir(parents=True, exist_ok=True)
    assembly = workspace / "assemblies" / uuid.uuid4().hex
    assembly.mkdir(parents=True)
    published = False
    try:
        delivered_files: list[DeliveredFile] = []
        occupied: set[str] = set()
        source_spec_supply = next(
            supply
            for supply in lock.supplies
            if supply.install.mode in ("file", "zip-member")
            and supply.install.target.casefold() == lock.source_spec_path.casefold()
        )
        cached_source_spec = _acquire(source_spec_supply, cache, offline=offline)
        delivered_files.extend(
            _install_supply(source_spec_supply, cached_source_spec, assembly, occupied)
        )
        _verify_source_spec_status(lock, assembly)
        for supply in lock.supplies:
            if supply is source_spec_supply:
                continue
            cached = _acquire(supply, cache, offline=offline)
            delivered_files.extend(_install_supply(supply, cached, assembly, occupied))
        _enforce_runtime_closure(assembly, lock.required_paths, lock.remote_references)
        manifest = _manifest(lock, assembly, delivered_files)
        manifest_bytes = _canonical_json(manifest)
        (assembly / MANIFEST_NAME).write_bytes(manifest_bytes)
        seal = _seal(manifest_bytes, manifest)
        (assembly / SEAL_NAME).write_bytes(_canonical_json(seal))
        verify(assembly)
        output.parent.mkdir(parents=True, exist_ok=True)
        if assembly.stat().st_dev != output.parent.stat().st_dev:
            raise AssetError("workspace and output must be on the same volume for atomic sealing")
        try:
            os.rename(assembly, output)
        except OSError as error:
            raise AssetError(f"cannot atomically publish sealed bundle: {error}") from error
        published = True
        return _require_string(seal["sealed_bundle_identity"], "sealed bundle identity")
    finally:
        if not published:
            shutil.rmtree(assembly, ignore_errors=True)


def _load_json(path: Path, context: str) -> tuple[dict[str, Any], bytes]:
    if not path.is_file() or path.is_symlink():
        raise AssetError(f"{context} is missing or not a regular file")
    try:
        data = path.read_bytes()
        value = json.loads(data.decode("utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        raise AssetError(f"{context} is missing or invalid: {error}") from error
    return _require_object(value, context), data


def _manifest_sources_by_path(
    manifest: dict[str, Any], context: str
) -> dict[str, dict[str, Any]]:
    files = manifest.get("files")
    if not isinstance(files, list):
        raise AssetError(f"{context} files must be a list")
    result: dict[str, dict[str, Any]] = {}
    for index, value in enumerate(files):
        item = _require_object(value, f"{context} files[{index}]")
        path = _safe_relative_path(item.get("path"), f"{context} files[{index}].path")
        result[path] = _require_object(item.get("source"), f"{context} path {path} source")
    return result


def _verify_manifest_profile(
    manifest: dict[str, Any], read_small_file: Callable[[str], bytes]
) -> None:
    runtime = _require_object(manifest.get("runtime"), "runtime")
    if runtime.get("cpython_version") != "3.12.10":
        raise AssetError("runtime cpython_version must be 3.12.10")
    profile = _require_string(runtime.get("bundle_profile"), "runtime bundle profile")
    if profile not in ("formal", "test"):
        raise AssetError("runtime bundle profile must be formal or test")
    sources = _manifest_sources_by_path(manifest, "runtime manifest")
    spec_source = sources.get("supply/candidate-source-spec.json")
    if spec_source is None or spec_source.get("kind") != "source-spec":
        raise AssetError("runtime manifest lacks Candidate source specification")
    spec_hash = _require_sha256(
        spec_source.get("artifact_sha256"), "Candidate source specification artifact hash"
    )
    recorded_spec_identity = _require_identity(
        runtime.get("candidate_source_spec_identity"), "Candidate source specification identity"
    )
    if recorded_spec_identity != f"sha256:{spec_hash}":
        raise AssetError("runtime Candidate source specification identity mismatch")
    try:
        spec = json.loads(read_small_file("supply/candidate-source-spec.json").decode("utf-8"))
    except (KeyError, UnicodeError, json.JSONDecodeError) as error:
        raise AssetError(f"Candidate source specification is invalid: {error}") from error
    spec_object = _require_object(spec, "Candidate source specification")
    expected_status = "ready" if profile == "formal" else "test"
    if spec_object.get("status") != expected_status:
        raise AssetError(f"Candidate source specification status must be {expected_status}")
    if profile == "formal" and spec_hash != CANDIDATE_SOURCE_SPEC_SHA256:
        raise AssetError("formal Candidate source specification does not match reviewed identity")

    policy_expectations = {
        "policies/host-qualification.json": (
            manifest.get("host_qualification_policy_identity"),
            HOST_POLICY_SHA256,
        ),
        "policies/qualified-drivers.json": (
            _require_object(
                manifest.get("qualified_driver_allowlist"), "qualified driver allowlist"
            ).get("identity"),
            DRIVER_POLICY_SHA256,
        ),
    }
    for path, (identity_value, formal_hash) in policy_expectations.items():
        source = sources.get(path)
        if source is None:
            raise AssetError(f"runtime manifest lacks policy path {path}")
        artifact_hash = _require_sha256(source.get("artifact_sha256"), f"{path} artifact hash")
        identity = _require_identity(identity_value, f"{path} identity")
        if identity != f"sha256:{artifact_hash}":
            raise AssetError(f"{path} identity does not match delivered artifact")
        if profile == "formal" and artifact_hash != formal_hash:
            raise AssetError(f"{path} does not match reviewed policy identity")

    cpython_sources = [
        sources.get("python/python.exe"),
        sources.get("python/python312._pth"),
    ]
    required_cpython_identity = (
        CPYTHON_IDENTITY if profile == "formal" else f"test:{CPYTHON_IDENTITY}"
    )
    if any(
        source is None
        or source.get("kind") != "cpython-embed"
        or source.get("identity") != required_cpython_identity
        for source in cpython_sources
    ):
        raise AssetError("runtime Python entry paths do not share the fixed CPython source")
    if profile == "formal":
        expected_uri, expected_size, expected_hash = CPYTHON_ARTIFACT
        for source in cpython_sources:
            assert source is not None
            if (
                source.get("uri") != expected_uri
                or source.get("artifact_size") != expected_size
                or source.get("artifact_sha256") != expected_hash
            ):
                raise AssetError("runtime CPython source does not match fixed artifact profile")

    for target_root, identity, repository, revision in (
        ("assets/models/asr", ASR_MODEL_IDENTITY, "Qwen/Qwen3-ASR-0.6B", "5eb144179a02acc5e5ba31e748d22b0cf3e303b0"),
        ("assets/models/aligner", ALIGNER_MODEL_IDENTITY, "Qwen/Qwen3-ForcedAligner-0.6B", "c7cbfc2048c462b0d63a45797104fc9db3ad62b7"),
    ):
        for filename in MODEL_RUNTIME_FILES:
            path = f"{target_root}/{filename}"
            source = sources.get(path)
            required_identity = identity if profile == "formal" else f"test:{identity}"
            if source is None or source.get("kind") != "model-file" or source.get("identity") != required_identity:
                raise AssetError(f"runtime {path} must come from {required_identity}")
            if profile == "formal":
                expected_size, expected_hash = MODEL_ARTIFACT_PROFILE[path]
                expected_uri = f"https://huggingface.co/{repository}/resolve/{revision}/{filename}"
                if (
                    source.get("uri") != expected_uri
                    or source.get("artifact_size") != expected_size
                    or source.get("artifact_sha256") != expected_hash
                ):
                    raise AssetError(f"runtime {path} does not match fixed model artifact profile")


def verify(bundle: Path) -> str:
    if not bundle.is_dir():
        raise AssetError(f"bundle is missing: {bundle}")
    if _is_link_or_reparse(bundle):
        raise AssetError("bundle root is a link or reparse point")
    seal, _ = _load_json(bundle / SEAL_NAME, "seal")
    manifest, manifest_bytes = _load_json(bundle / MANIFEST_NAME, "runtime manifest")
    if seal.get("schema_version") != "2" or manifest.get("schema_version") != "2":
        raise AssetError("unsupported bundle integrity schema_version")
    actual_manifest_identity = "sha256:" + _sha256_bytes(manifest_bytes)
    expected_manifest_identity = _require_identity(
        seal.get("runtime_manifest_identity"), "seal runtime manifest identity"
    )
    if actual_manifest_identity != expected_manifest_identity:
        raise AssetError(
            f"runtime manifest SHA-256 mismatch: expected {expected_manifest_identity}, got {actual_manifest_identity}"
        )
    files = manifest.get("files")
    if not isinstance(files, list):
        raise AssetError("runtime manifest files must be a list")
    listed_paths: set[str] = set()
    license_delivery_paths: set[str] = set()
    manifest_items: list[tuple[str, dict[str, Any]]] = []
    for index, value in enumerate(files):
        item = _require_object(value, f"runtime manifest files[{index}]")
        path_text = _safe_relative_path(item.get("path"), f"runtime manifest files[{index}].path")
        if path_text.casefold() in listed_paths:
            raise AssetError(f"runtime manifest repeats delivered path {path_text}")
        listed_paths.add(path_text.casefold())
        manifest_items.append((path_text, item))
        expected_size, expected_digest, source_kind, _ = _validate_runtime_manifest_item(
            item, path_text, "runtime path"
        )
        if source_kind == "license":
            license_delivery_paths.add(path_text.casefold())
        delivered = bundle / Path(path_text)
        if not delivered.is_file() or delivered.is_symlink():
            raise AssetError(f"delivered path missing or not a regular file: {path_text}")
        actual_size, actual_digest = _hash_file(delivered)
        if actual_size != expected_size:
            raise AssetError(
                f"delivered path {path_text} size mismatch: expected {expected_size}, got {actual_size}"
            )
        if actual_digest != expected_digest:
            raise AssetError(
                f"delivered path {path_text} SHA-256 mismatch: expected {expected_digest}, got {actual_digest}"
            )
    actual_paths: set[str] = set()
    actual_directories: set[str] = set()
    for path, is_directory in _walk_regular_tree(bundle, "bundle"):
        relative = path.relative_to(bundle).as_posix()
        folded = relative.casefold()
        if is_directory:
            actual_directories.add(folded)
            continue
        if path.name.casefold() in {MANIFEST_NAME.casefold(), SEAL_NAME.casefold()}:
            continue
        if folded in actual_paths:
            raise AssetError(f"bundle contains colliding Windows path: {relative}")
        actual_paths.add(folded)
    extra = sorted(actual_paths - listed_paths)
    if extra:
        raise AssetError(f"unlisted delivered path: {extra[0]}")
    missing = sorted(listed_paths - actual_paths)
    if missing:
        raise AssetError(f"delivered path missing or not a regular file: {missing[0]}")
    expected_directories = {
        PurePosixPath(path).parent.as_posix().casefold()
        for path in listed_paths
        if PurePosixPath(path).parent.as_posix() != "."
    }
    expected_directories |= {
        ancestor.as_posix().casefold()
        for path in listed_paths
        for ancestor in PurePosixPath(path).parents
        if ancestor.as_posix() not in (".", "")
    }
    extra_directories = sorted(actual_directories - expected_directories)
    if extra_directories:
        raise AssetError(f"unlisted delivered directory: {extra_directories[0]}")
    for path_text, item in manifest_items:
        for license_path in item["license_paths"]:
            if license_path.casefold() not in license_delivery_paths:
                raise AssetError(
                    f"runtime path {path_text} references missing license material {license_path}"
                )
    required_paths, remote_references = _runtime_closure_policy(manifest)
    _enforce_runtime_closure(bundle, required_paths, remote_references)
    _verify_manifest_profile(manifest, lambda path: (bundle / Path(path)).read_bytes())

    expected_tree = _require_identity(seal.get("payload_tree_identity"), "seal payload tree identity")
    actual_tree = _tree_identity(files)
    if actual_tree != expected_tree:
        raise AssetError(f"payload tree identity mismatch: expected {expected_tree}, got {actual_tree}")
    archive = _require_object(manifest.get("pending_release_archive"), "pending release archive")
    pending_archive_identity = _pending_archive_identity(archive, "pending release archive")
    expected_pending = _require_identity(
        seal.get("pending_archive_identity"), "seal pending archive identity"
    )
    if pending_archive_identity != expected_pending:
        raise AssetError(
            f"pending archive identity mismatch: expected {expected_pending}, got {pending_archive_identity}"
        )
    sealed_inputs = {
        "schema_version": "2",
        "runtime_manifest_identity": actual_manifest_identity,
        "payload_tree_identity": actual_tree,
        "pending_archive_identity": pending_archive_identity,
    }
    actual_sealed = "sha256:" + _sha256_bytes(_canonical_json(sealed_inputs))
    expected_sealed = _require_identity(seal.get("sealed_bundle_identity"), "sealed bundle identity")
    if actual_sealed != expected_sealed:
        raise AssetError(
            f"sealed bundle identity mismatch: expected {expected_sealed}, got {actual_sealed}"
        )
    return actual_sealed


def _candidate_inputs(
    sealed_identity: str,
    manifest_identity: str,
    pending_archive_identity: str,
    release_archive_identity: str,
) -> dict[str, str]:
    return {
        "schema_version": "1",
        "sealed_bundle_identity": sealed_identity,
        "runtime_manifest_identity": manifest_identity,
        "pending_archive_identity": pending_archive_identity,
        "release_archive_identity": release_archive_identity,
    }


def _write_deterministic_zip(bundle: Path, destination: Path) -> None:
    files = sorted(
        (path for path, is_directory in _walk_regular_tree(bundle, "bundle") if not is_directory),
        key=lambda path: path.relative_to(bundle).as_posix(),
    )
    try:
        with zipfile.ZipFile(
            destination,
            "x",
            compression=zipfile.ZIP_DEFLATED,
            compresslevel=9,
            strict_timestamps=True,
        ) as archive:
            for path in files:
                relative = path.relative_to(bundle).as_posix()
                info = zipfile.ZipInfo(relative, date_time=(1980, 1, 1, 0, 0, 0))
                info.compress_type = zipfile.ZIP_DEFLATED
                info.create_system = 0
                info.external_attr = 0x20
                with path.open("rb") as source_stream, archive.open(info, "w", force_zip64=True) as output_stream:
                    _copy_stream(source_stream, output_stream)
    except (OSError, zipfile.BadZipFile) as error:
        raise AssetError(f"cannot create release archive: {error}") from error


def package(bundle: Path, output: Path) -> str:
    sealed_identity = verify(bundle)
    if output.exists():
        raise AssetError(f"release output already exists: {output}")
    manifest, manifest_bytes = _load_json(bundle / MANIFEST_NAME, "runtime manifest")
    seal, _ = _load_json(bundle / SEAL_NAME, "seal")
    pending_archive = _require_object(
        manifest.get("pending_release_archive"), "pending release archive"
    )
    if pending_archive.get("profile") != ARCHIVE_PROFILE:
        raise AssetError(f"unsupported pending archive profile: {pending_archive.get('profile')}")
    manifest_identity = "sha256:" + _sha256_bytes(manifest_bytes)
    pending_archive_identity = _require_identity(
        seal.get("pending_archive_identity"), "pending archive identity"
    )
    output.parent.mkdir(parents=True, exist_ok=True)
    staging = output.parent / f".{output.name}.staging-{uuid.uuid4().hex}"
    staging.mkdir()
    published = False
    try:
        archive_path = staging / ARCHIVE_FILENAME
        _write_deterministic_zip(bundle, archive_path)
        _, archive_digest = _hash_file(archive_path)
        archive_identity = "sha256:" + archive_digest
        inputs = _candidate_inputs(
            sealed_identity,
            manifest_identity,
            pending_archive_identity,
            archive_identity,
        )
        runtime = _require_object(manifest.get("runtime"), "runtime")
        bundle_profile = _require_string(runtime.get("bundle_profile"), "runtime bundle profile")
        receipt = {
            **inputs,
            "bundle_profile": bundle_profile,
            "release_archive": {
                "filename": ARCHIVE_FILENAME,
                "format": "zip",
                "profile": ARCHIVE_PROFILE,
                "sha256": archive_digest,
                "identity": archive_identity,
            },
            "candidate_bundle_identity": "sha256:" + _sha256_bytes(_canonical_json(inputs)),
        }
        (staging / CANDIDATE_NAME).write_bytes(_canonical_json(receipt))
        candidate_identity = verify_release(staging)
        try:
            os.rename(staging, output)
        except OSError as error:
            raise AssetError(f"cannot atomically publish Candidate release: {error}") from error
        published = True
        return candidate_identity
    finally:
        if not published:
            shutil.rmtree(staging, ignore_errors=True)


def _read_zip_json(archive: zipfile.ZipFile, name: str, context: str) -> tuple[dict[str, Any], bytes]:
    try:
        data = archive.read(name)
        value = json.loads(data.decode("utf-8"))
    except (KeyError, OSError, UnicodeError, json.JSONDecodeError, zipfile.BadZipFile) as error:
        raise AssetError(f"archived {context} is missing or invalid: {error}") from error
    return _require_object(value, f"archived {context}"), data


def _canonical_zip64_offset_extra(info: zipfile.ZipInfo) -> bytes:
    return struct.pack("<HHQ", 0x0001, 8, info.header_offset)


def _verify_zip_profile(info: zipfile.ZipInfo) -> None:
    if info.is_dir():
        raise AssetError(f"release archive profile forbids directory entry: {info.filename}")
    if info.comment:
        raise AssetError(f"release archive profile forbids member metadata at {info.filename}")
    canonical_zip64_extra = _canonical_zip64_offset_extra(info)
    if info.extra not in (b"", canonical_zip64_extra):
        raise AssetError(f"release archive profile forbids member metadata at {info.filename}")
    if (
        info.date_time != (1980, 1, 1, 0, 0, 0)
        or info.compress_type != zipfile.ZIP_DEFLATED
        or info.create_system != 0
        or info.external_attr != 0x20
        or info.flag_bits != 0
        or info.create_version != 45
        or info.extract_version != 45
        or info.volume != 0
        or info.internal_attr != 0
    ):
        raise AssetError(f"release archive profile mismatch at {info.filename}")


def verify_release(release: Path) -> str:
    if not release.is_dir():
        raise AssetError(f"Candidate release is missing: {release}")
    actual_release_entries = _walk_regular_tree(release, "Candidate release")
    for path, is_directory in actual_release_entries:
        if is_directory:
            raise AssetError(
                f"Candidate release path is not a regular file: {path.relative_to(release).as_posix()}"
            )
    actual_release_files = {path.name.casefold() for path, _ in actual_release_entries}
    expected_release_files = {ARCHIVE_FILENAME.casefold(), CANDIDATE_NAME.casefold()}
    if actual_release_files != expected_release_files:
        unexpected = sorted(actual_release_files - expected_release_files)
        missing = sorted(expected_release_files - actual_release_files)
        if unexpected:
            raise AssetError(f"unlisted Candidate release path: {unexpected[0]}")
        raise AssetError(f"Candidate release path missing: {missing[0]}")
    receipt, _ = _load_json(release / CANDIDATE_NAME, "candidate receipt")
    if receipt.get("schema_version") != "1":
        raise AssetError("unsupported candidate receipt schema_version")
    archive_record = _require_object(receipt.get("release_archive"), "release archive")
    filename = _safe_relative_path(archive_record.get("filename"), "release archive filename")
    if filename != ARCHIVE_FILENAME:
        raise AssetError(f"release archive filename must be {ARCHIVE_FILENAME}")
    archive_path = release / filename
    if not archive_path.is_file() or archive_path.is_symlink():
        raise AssetError(f"release archive missing: {filename}")
    _, archive_digest = _hash_file(archive_path)
    expected_digest = _require_sha256(archive_record.get("sha256"), "release archive sha256")
    if archive_digest != expected_digest:
        raise AssetError(
            f"release archive SHA-256 mismatch: expected {expected_digest}, got {archive_digest}"
        )
    archive_identity = "sha256:" + archive_digest
    expected_archive_identity = _require_identity(
        archive_record.get("identity"), "release archive identity"
    )
    if archive_identity != expected_archive_identity:
        raise AssetError(
            f"release archive identity mismatch: expected {expected_archive_identity}, got {archive_identity}"
        )
    try:
        with zipfile.ZipFile(archive_path) as archive:
            if archive.comment:
                raise AssetError("release archive profile forbids archive comment")
            names = archive.namelist()
            if names != sorted(names):
                raise AssetError("release archive members are not in deterministic order")
            folded: set[str] = set()
            for info in archive.infolist():
                _verify_zip_profile(info)
                safe = _safe_relative_path(
                    info.filename, "release archive member", allow_controls=True
                )
                if safe.casefold() in folded:
                    raise AssetError(f"release archive repeats Windows path {safe}")
                folded.add(safe.casefold())
            archived_manifest, manifest_bytes = _read_zip_json(
                archive, MANIFEST_NAME, "runtime manifest"
            )
            archived_seal, _ = _read_zip_json(archive, SEAL_NAME, "seal")
            if archived_seal.get("schema_version") != "2" or archived_manifest.get("schema_version") != "2":
                raise AssetError("unsupported archived bundle integrity schema_version")
            files = archived_manifest.get("files")
            if not isinstance(files, list):
                raise AssetError("archived runtime manifest files must be a list")
            expected_names = {MANIFEST_NAME.casefold(), SEAL_NAME.casefold()}
            required_paths, remote_references = _runtime_closure_policy(archived_manifest)
            archived_payload_paths: set[str] = set()
            archived_license_paths: set[str] = set()
            archived_manifest_items: list[tuple[str, dict[str, Any]]] = []
            for index, value in enumerate(files):
                item = _require_object(value, f"archived runtime manifest files[{index}]")
                path_text = _safe_relative_path(
                    item.get("path"), f"archived runtime manifest files[{index}].path"
                )
                folded_path = path_text.casefold()
                if folded_path in archived_payload_paths:
                    raise AssetError(f"archived runtime manifest repeats delivered path {path_text}")
                expected_names.add(folded_path)
                archived_payload_paths.add(folded_path)
                archived_manifest_items.append((path_text, item))
                expected_size, expected_hash, source_kind, _ = _validate_runtime_manifest_item(
                    item, path_text, "archived runtime path"
                )
                if source_kind == "license":
                    archived_license_paths.add(folded_path)
                try:
                    info = archive.getinfo(path_text)
                except KeyError as error:
                    raise AssetError(f"archived delivered path missing: {path_text}") from error
                try:
                    with archive.open(info) as stream:
                        actual_size, actual_hash = _hash_stream(stream)
                    with archive.open(info) as stream:
                        _validate_runtime_closure_entry(path_text, stream, remote_references)
                except (OSError, zipfile.BadZipFile) as error:
                    raise AssetError(f"cannot read archived delivered path {path_text}: {error}") from error
                if actual_size != expected_size:
                    raise AssetError(
                        f"archived delivered path {path_text} size mismatch: expected {expected_size}, got {actual_size}"
                    )
                if actual_hash != expected_hash:
                    raise AssetError(
                        f"archived delivered path {path_text} SHA-256 mismatch: expected {expected_hash}, got {actual_hash}"
                    )
            for required in required_paths:
                if required.casefold() not in archived_payload_paths:
                    raise AssetError(f"runtime closure required path missing: {required}")
            for path_text, item in archived_manifest_items:
                for license_path_value in item["license_paths"]:
                    license_path = _safe_relative_path(
                        license_path_value, f"archived runtime path {path_text} license path"
                    )
                    if license_path.casefold() not in archived_license_paths:
                        raise AssetError(
                            f"archived runtime path {path_text} references missing license material {license_path}"
                        )
            unexpected = sorted(folded - expected_names)
            if unexpected:
                raise AssetError(f"unlisted archived path: {unexpected[0]}")
            _verify_manifest_profile(archived_manifest, archive.read)
    except (OSError, zipfile.BadZipFile) as error:
        raise AssetError(f"release archive is invalid: {error}") from error

    manifest_identity = "sha256:" + _sha256_bytes(manifest_bytes)
    expected_manifest_identity = _require_identity(
        archived_seal.get("runtime_manifest_identity"), "archived runtime manifest identity"
    )
    if manifest_identity != expected_manifest_identity:
        raise AssetError(
            f"archived runtime manifest SHA-256 mismatch: expected {expected_manifest_identity}, got {manifest_identity}"
        )
    actual_tree = _tree_identity(files)
    expected_tree = _require_identity(
        archived_seal.get("payload_tree_identity"), "archived payload tree identity"
    )
    if actual_tree != expected_tree:
        raise AssetError(
            f"archived payload tree identity mismatch: expected {expected_tree}, got {actual_tree}"
        )
    pending_archive = _require_object(
        archived_manifest.get("pending_release_archive"), "archived pending release archive"
    )
    archived_runtime = _require_object(archived_manifest.get("runtime"), "archived runtime")
    archived_profile = _require_string(
        archived_runtime.get("bundle_profile"), "archived runtime bundle profile"
    )
    receipt_profile = _require_string(receipt.get("bundle_profile"), "candidate receipt bundle profile")
    if archived_profile != receipt_profile:
        raise AssetError(
            f"candidate receipt bundle profile mismatch: expected {receipt_profile}, got {archived_profile}"
        )
    pending_archive_identity = _pending_archive_identity(
        pending_archive, "archived pending release archive"
    )
    seal_pending = _require_identity(
        archived_seal.get("pending_archive_identity"), "archived seal pending archive identity"
    )
    if pending_archive_identity != seal_pending:
        raise AssetError(
            f"archived pending archive identity mismatch: expected {seal_pending}, got {pending_archive_identity}"
        )
    sealed_inputs = {
        "schema_version": "2",
        "runtime_manifest_identity": manifest_identity,
        "payload_tree_identity": actual_tree,
        "pending_archive_identity": pending_archive_identity,
    }
    sealed_identity = "sha256:" + _sha256_bytes(_canonical_json(sealed_inputs))
    expected_archived_sealed = _require_identity(
        archived_seal.get("sealed_bundle_identity"), "archived sealed bundle identity"
    )
    if sealed_identity != expected_archived_sealed:
        raise AssetError(
            f"archived sealed bundle identity mismatch: expected {expected_archived_sealed}, got {sealed_identity}"
        )
    checks = {
        "sealed_bundle_identity": sealed_identity,
        "runtime_manifest_identity": manifest_identity,
        "pending_archive_identity": pending_archive_identity,
        "release_archive_identity": archive_identity,
    }
    for field, actual in checks.items():
        expected = _require_identity(receipt.get(field), f"candidate receipt {field}")
        if actual != expected:
            raise AssetError(f"candidate receipt {field} mismatch: expected {expected}, got {actual}")
    inputs = _candidate_inputs(
        sealed_identity,
        manifest_identity,
        pending_archive_identity,
        archive_identity,
    )
    actual_candidate = "sha256:" + _sha256_bytes(_canonical_json(inputs))
    expected_candidate = _require_identity(
        receipt.get("candidate_bundle_identity"), "candidate bundle identity"
    )
    if actual_candidate != expected_candidate:
        raise AssetError(
            f"candidate bundle identity mismatch: expected {expected_candidate}, got {actual_candidate}"
        )
    return actual_candidate


def lock_tree(
    source: Path,
    target: str,
    supply_id_prefix: str,
    identity: str,
    kind: str,
    source_base: str,
    license_paths: Sequence[str],
) -> list[dict[str, object]]:
    if not source.is_dir():
        raise AssetError(f"lock-tree source is not a directory: {source}")
    if _is_link_or_reparse(source):
        raise AssetError("lock-tree source root is a link or reparse point")
    target_root = _safe_relative_path(target, "lock-tree target")
    normalized_license_paths = [
        _safe_relative_path(path, "lock-tree license path") for path in license_paths
    ]
    supplies: list[dict[str, object]] = []
    seen: set[str] = set()
    for path, is_directory in sorted(
        _walk_regular_tree(source, "lock-tree source"),
        key=lambda item: item[0].relative_to(source).as_posix(),
    ):
        if is_directory:
            continue
        relative = path.relative_to(source).as_posix()
        delivered = _safe_relative_path(
            (PurePosixPath(target_root) / PurePosixPath(relative)).as_posix(),
            "lock-tree delivered path",
        )
        if delivered.casefold() in seen:
            raise AssetError(f"lock-tree contains colliding Windows path: {delivered}")
        seen.add(delivered.casefold())
        size, digest = _hash_file(path)
        source_uri = source_base.rstrip("/") + "/" + urllib.parse.quote(relative, safe="/")
        supplies.append(
            {
                "id": f"{supply_id_prefix}:{relative}",
                "identity": identity,
                "kind": kind,
                "source": source_uri,
                "size": size,
                "sha256": digest,
                "license_paths": normalized_license_paths,
                "install": {"mode": "file", "target": delivered},
            }
        )
    if not supplies:
        raise AssetError("lock-tree source contains no files")
    return supplies


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="qwen3-asr-prepare")
    commands = parser.add_subparsers(dest="command", required=True)
    prepare_parser = commands.add_parser("prepare", help="assemble and atomically seal a bundle")
    prepare_parser.add_argument("--lock", required=True, type=Path)
    prepare_parser.add_argument("--workspace", required=True, type=Path)
    prepare_parser.add_argument("--output", required=True, type=Path)
    prepare_parser.add_argument(
        "--offline", action="store_true", help="require every supply in verified cache"
    )
    verify_parser = commands.add_parser("verify", help="fully verify a sealed bundle without transcription")
    verify_parser.add_argument("bundle", type=Path)
    package_parser = commands.add_parser("package", help="create an atomic Candidate release")
    package_parser.add_argument("--bundle", required=True, type=Path)
    package_parser.add_argument("--output", required=True, type=Path)
    verify_release_parser = commands.add_parser(
        "verify-release", help="verify a Candidate archive and receipt"
    )
    verify_release_parser.add_argument("release", type=Path)
    lock_tree_parser = commands.add_parser(
        "lock-tree", help="emit exact file supplies for a verified local tree"
    )
    lock_tree_parser.add_argument("--source", required=True, type=Path)
    lock_tree_parser.add_argument("--target", required=True)
    lock_tree_parser.add_argument("--id-prefix", required=True)
    lock_tree_parser.add_argument("--identity", required=True)
    lock_tree_parser.add_argument("--kind", required=True)
    lock_tree_parser.add_argument("--source-base", required=True)
    lock_tree_parser.add_argument("--license-path", action="append", required=True)
    return parser


def _fail(error: AssetError, workspace: Path | None = None) -> NoReturn:
    if workspace is not None:
        try:
            _write_diagnostic(workspace, str(error))
        except OSError:
            pass
    print(f"ERROR ASSET_ERROR: {error}", file=sys.stderr)
    raise SystemExit(ASSET_ERROR_EXIT)


def main(argv: Sequence[str] | None = None) -> int:
    arguments = _parser().parse_args(argv)
    try:
        if arguments.command == "prepare":
            identity_name = "sealed_bundle_identity"
            identity = prepare(
                arguments.lock,
                arguments.workspace,
                arguments.output,
                offline=arguments.offline,
            )
        elif arguments.command == "verify":
            identity_name = "sealed_bundle_identity"
            identity = verify(arguments.bundle)
        elif arguments.command == "package":
            identity_name = "candidate_bundle_identity"
            identity = package(arguments.bundle, arguments.output)
        elif arguments.command == "verify-release":
            identity_name = "candidate_bundle_identity"
            identity = verify_release(arguments.release)
        else:
            supplies = lock_tree(
                arguments.source,
                arguments.target,
                arguments.id_prefix,
                arguments.identity,
                arguments.kind,
                arguments.source_base,
                arguments.license_path,
            )
            print(json.dumps({"supplies": supplies}, ensure_ascii=False, sort_keys=True))
            return 0
    except (AssetError, OSError) as error:
        workspace = arguments.workspace if arguments.command == "prepare" else None
        asset_error = error if isinstance(error, AssetError) else AssetError(f"filesystem operation failed: {error}")
        _fail(asset_error, workspace)
    print(json.dumps({identity_name: identity}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
