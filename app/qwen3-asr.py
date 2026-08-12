from __future__ import annotations

import hashlib
import json
import os
import stat
import sys
from pathlib import Path, PurePosixPath
from typing import Any, BinaryIO, NoReturn

ASSET_ERROR_EXIT = 5
CHUNK_SIZE = 1024 * 1024
MANIFEST_NAME = "runtime-manifest.json"
SEAL_NAME = "SEALED.json"
WINDOWS_RESERVED_NAMES = {
    "CON",
    "PRN",
    "AUX",
    "NUL",
    *(f"COM{index}" for index in range(1, 10)),
    *(f"LPT{index}" for index in range(1, 10)),
}


class AssetError(Exception):
    """The local Sealed bundle failed offline verification."""


def _canonical_json(value: object) -> bytes:
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n").encode()


def _require_object(value: object, context: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise AssetError(f"{context} must be a JSON object")
    return value


def _require_string(value: object, context: str) -> str:
    if not isinstance(value, str) or not value:
        raise AssetError(f"{context} must be a non-empty string")
    return value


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


def _safe_relative_path(value: object, context: str) -> str:
    original = _require_string(value, context)
    if "\\" in original:
        raise AssetError(f"{context} must use forward slashes")
    path = PurePosixPath(original)
    invalid_windows_part = any(
        part.endswith((".", " "))
        or ":" in part
        or part.split(".", 1)[0].upper() in WINDOWS_RESERVED_NAMES
        for part in path.parts
    )
    if (
        path.is_absolute()
        or original != path.as_posix()
        or any(part in ("", ".", "..") for part in path.parts)
        or invalid_windows_part
    ):
        raise AssetError(f"{context} must be a normalized Windows bundle-relative path")
    return original


def _is_link_or_reparse(path: Path) -> bool:
    metadata = path.lstat()
    reparse_flag = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)
    attributes = getattr(metadata, "st_file_attributes", 0)
    is_junction = getattr(path, "is_junction", lambda: False)
    return path.is_symlink() or is_junction() or bool(attributes & reparse_flag)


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


def _load_json(path: Path, context: str) -> tuple[dict[str, Any], bytes]:
    if not path.is_file() or _is_link_or_reparse(path):
        raise AssetError(f"{context} is missing or not a regular file")
    try:
        data = path.read_bytes()
        value = json.loads(data.decode("utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        raise AssetError(f"{context} is missing or invalid: {error}") from error
    return _require_object(value, context), data


def _tree_identity(files: list[dict[str, Any]]) -> str:
    inventory = [
        {"path": item["path"], "size": item["size"], "sha256": item["sha256"]}
        for item in files
    ]
    return "sha256:" + hashlib.sha256(_canonical_json(inventory)).hexdigest()


def verify(bundle: Path) -> str:
    if not bundle.is_dir() or _is_link_or_reparse(bundle):
        raise AssetError(f"bundle is missing or unsafe: {bundle}")
    seal, _ = _load_json(bundle / SEAL_NAME, "seal")
    manifest, manifest_bytes = _load_json(bundle / MANIFEST_NAME, "runtime manifest")
    if seal.get("schema_version") != "2" or manifest.get("schema_version") != "2":
        raise AssetError("unsupported bundle integrity schema_version")
    actual_manifest_identity = "sha256:" + hashlib.sha256(manifest_bytes).hexdigest()
    expected_manifest_identity = _require_identity(
        seal.get("runtime_manifest_identity"), "seal runtime manifest identity"
    )
    if actual_manifest_identity != expected_manifest_identity:
        raise AssetError(
            f"runtime manifest SHA-256 mismatch: expected {expected_manifest_identity}, "
            f"got {actual_manifest_identity}"
        )

    raw_files = manifest.get("files")
    if not isinstance(raw_files, list):
        raise AssetError("runtime manifest files must be a list")
    files: list[dict[str, Any]] = []
    listed: set[str] = set()
    license_paths: set[str] = set()
    for index, value in enumerate(raw_files):
        item = _require_object(value, f"runtime manifest files[{index}]")
        path_text = _safe_relative_path(item.get("path"), f"runtime manifest files[{index}].path")
        folded = path_text.casefold()
        if folded in listed:
            raise AssetError(f"runtime manifest repeats delivered path {path_text}")
        listed.add(folded)
        expected_size = item.get("size")
        if not isinstance(expected_size, int) or isinstance(expected_size, bool) or expected_size < 0:
            raise AssetError(f"runtime path {path_text} size must be a non-negative integer")
        expected_hash = _require_sha256(item.get("sha256"), f"runtime path {path_text} sha256")
        source = _require_object(item.get("source"), f"runtime path {path_text} source")
        source_kind = _require_string(source.get("kind"), f"runtime path {path_text} source kind")
        _require_string(source.get("id"), f"runtime path {path_text} source id")
        _require_string(source.get("identity"), f"runtime path {path_text} source identity")
        _require_string(source.get("uri"), f"runtime path {path_text} source uri")
        _require_sha256(
            source.get("artifact_sha256"), f"runtime path {path_text} source artifact sha256"
        )
        artifact_size = source.get("artifact_size")
        if not isinstance(artifact_size, int) or isinstance(artifact_size, bool) or artifact_size < 0:
            raise AssetError(f"runtime path {path_text} source artifact size must be non-negative")
        licenses = item.get("license_paths")
        if not isinstance(licenses, list) or not licenses:
            raise AssetError(f"runtime path {path_text} must identify license material")
        for license_path in licenses:
            _safe_relative_path(license_path, f"runtime path {path_text} license path")
        delivered = bundle / Path(path_text)
        if not delivered.is_file() or _is_link_or_reparse(delivered):
            raise AssetError(f"delivered path missing or not a regular file: {path_text}")
        actual_size, actual_hash = _hash_file(delivered)
        if actual_size != expected_size:
            raise AssetError(
                f"delivered path {path_text} size mismatch: expected {expected_size}, got {actual_size}"
            )
        if actual_hash != expected_hash:
            raise AssetError(
                f"delivered path {path_text} SHA-256 mismatch: expected {expected_hash}, got {actual_hash}"
            )
        if source_kind == "license":
            license_paths.add(folded)
        files.append(item)

    actual: set[str] = set()
    for root, directories, names in os.walk(bundle):
        root_path = Path(root)
        for name in directories:
            directory = root_path / name
            if _is_link_or_reparse(directory):
                raise AssetError(
                    f"bundle forbids link or reparse point: {directory.relative_to(bundle).as_posix()}"
                )
        for name in names:
            delivered = root_path / name
            relative = delivered.relative_to(bundle).as_posix()
            if _is_link_or_reparse(delivered):
                raise AssetError(f"bundle forbids link or reparse point: {relative}")
            if name.casefold() not in {MANIFEST_NAME.casefold(), SEAL_NAME.casefold()}:
                actual.add(relative.casefold())
    extra = sorted(actual - listed)
    if extra:
        raise AssetError(f"unlisted delivered path: {extra[0]}")
    missing = sorted(listed - actual)
    if missing:
        raise AssetError(f"delivered path missing or not a regular file: {missing[0]}")
    for item in files:
        for license_path in item["license_paths"]:
            if license_path.casefold() not in license_paths:
                raise AssetError(
                    f"runtime path {item['path']} references missing license material {license_path}"
                )

    actual_tree = _tree_identity(files)
    expected_tree = _require_identity(seal.get("payload_tree_identity"), "seal payload tree identity")
    if actual_tree != expected_tree:
        raise AssetError(f"payload tree identity mismatch: expected {expected_tree}, got {actual_tree}")
    pending = _require_identity(seal.get("pending_archive_identity"), "pending archive identity")
    sealed_inputs = {
        "schema_version": "2",
        "runtime_manifest_identity": actual_manifest_identity,
        "payload_tree_identity": actual_tree,
        "pending_archive_identity": pending,
    }
    actual_sealed = "sha256:" + hashlib.sha256(_canonical_json(sealed_inputs)).hexdigest()
    expected_sealed = _require_identity(seal.get("sealed_bundle_identity"), "sealed bundle identity")
    if actual_sealed != expected_sealed:
        raise AssetError(
            f"sealed bundle identity mismatch: expected {expected_sealed}, got {actual_sealed}"
        )
    return actual_sealed


def _fail(error: Exception) -> NoReturn:
    print(f"ERROR ASSET_ERROR: {error}", file=sys.stderr)
    raise SystemExit(ASSET_ERROR_EXIT)


def main() -> int:
    bundle = Path(__file__).resolve().parents[1]
    try:
        identity = verify(bundle)
    except (AssetError, OSError) as error:
        _fail(error)
    print(json.dumps({"sealed_bundle_identity": identity}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
