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
ARCHIVE_PROFILE = "qwen3-asr-deterministic-zip-v1"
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
ASR_MODEL_IDENTITY_SHA256 = "4d492d809b4f231e6f83e8fc85bba341f3fc4fc505606bc5cadf85f7032ea3a0"
ALIGNER_MODEL_IDENTITY_SHA256 = "35364b9eecf41ded2fc4216a93d49edaef994aae772f9c017b9b39122f6eb7d0"
REQUIRED_REMOTE_REFERENCE_SHA256 = {
    "5fdf5a3c45c8a45ad8b749c04ff17578208e891ea7be40672bd3c10bc3cbde8d",
    "167afd807b963ae9914f0f60264fc70297123f00ceb96079c9efa0695448cfc5",
    "ae1f45a5b387e18db0a15c185f48960f5ed9ab8b7f74b9236eed1dfac1f46564",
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
MODEL_URI_SHA256 = {
    "assets/models/asr/chat_template.json": "a6c36dc1cc2a9a3cbee300998fedf6f64d7c7971716a96a9651dd454b855ebdb",
    "assets/models/asr/config.json": "aec1d3c6e9e4f1932aa55f08ba310717f0476b47be5dcf6fbcd4ddd512d4daeb",
    "assets/models/asr/generation_config.json": "6e6a63536d7e16de5926b54ee147f5f83e04985e7e4bd8bcd3d529fdc601ac30",
    "assets/models/asr/merges.txt": "d5746d6a6d6772b3dfdf0fd5fd2f57332238d1cc9bd75d12837457439199f43f",
    "assets/models/asr/model.safetensors": "0adbcf5a39105917907e2aa416a81b980874658ae5fa94c2218a1fc4bb46f91b",
    "assets/models/asr/preprocessor_config.json": "723e0418af9b5b5a96f20a1286b31eb4e459b638f64ae2143c81ea378af59f02",
    "assets/models/asr/tokenizer_config.json": "04e998f2f49b55f9898f4c808cb0e9762afafde3df6809e88b62f1f9bdcafb21",
    "assets/models/asr/vocab.json": "3ea9029aa381291f56c9207a35dd2849c65596548972fc46f58de6d58552afd7",
    "assets/models/aligner/chat_template.json": "38d69d17b608a09836c2c2abfe67b309ad1b6cb857fff77a37e2f5fdd8efbe0d",
    "assets/models/aligner/config.json": "1e9e6150beb5451d7530b789dffca68ed1f6b4c95a4e45e3ebb6a2896d950121",
    "assets/models/aligner/generation_config.json": "1f9664467dac52720b652e7fa5b90b20b46644d25bc1958d975022d75e25732b",
    "assets/models/aligner/merges.txt": "d59b44430fedfb5ed3c6aa017899ffd1fceb4df8ed3eedf422da5d7847af5714",
    "assets/models/aligner/model.safetensors": "2f3d28303a66b5392c68ab3a2a3ea7c73511230293af00b22e070c32a7a0dea0",
    "assets/models/aligner/preprocessor_config.json": "e5c033245dfdf97ff5e53c00cc715375334b4e7f0bd3e22192c3e323482bcc3a",
    "assets/models/aligner/tokenizer_config.json": "5fec2afabd9189db4ac035b3ace8e7a727f32be4b50987b9dbe126040f5f92fe",
    "assets/models/aligner/vocab.json": "363f76779b292116671ff64822c6a5ebfaee56fb87fbbf6cbd2b9c3ef333db3f",
}
FORBIDDEN_RUNTIME_PARTS = {
    "__pycache__", ".cache", "downloads", "hub", "wheelhouse", "ensurepip", "pip", "updater", "self-update"
}
FORBIDDEN_RUNTIME_NAMES = {
    "pip.exe", "pip3.exe", "pip3.12.exe", "get-pip.py", "easy_install.exe", "update.exe", "updater.exe"
}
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


def _manifest_sources(manifest: dict[str, Any]) -> dict[str, dict[str, Any]]:
    raw_files = manifest.get("files")
    if not isinstance(raw_files, list):
        raise AssetError("runtime manifest files must be a list")
    result: dict[str, dict[str, Any]] = {}
    for value in raw_files:
        item = _require_object(value, "runtime manifest file")
        path = _safe_relative_path(item.get("path"), "runtime manifest path")
        result[path] = _require_object(item.get("source"), f"runtime path {path} source")
    return result


def _verify_profile(bundle: Path, manifest: dict[str, Any]) -> None:
    runtime = _require_object(manifest.get("runtime"), "runtime")
    if runtime.get("cpython_version") != "3.12.10":
        raise AssetError("runtime cpython_version must be 3.12.10")
    profile = _require_string(runtime.get("bundle_profile"), "runtime bundle profile")
    if profile not in ("formal", "test"):
        raise AssetError("runtime bundle profile must be formal or test")
    sources = _manifest_sources(manifest)
    spec_source = sources.get("supply/candidate-source-spec.json")
    if spec_source is None or spec_source.get("kind") != "source-spec":
        raise AssetError("runtime manifest lacks Candidate source specification")
    spec_hash = _require_sha256(
        spec_source.get("artifact_sha256"), "Candidate source specification artifact hash"
    )
    if runtime.get("candidate_source_spec_identity") != f"sha256:{spec_hash}":
        raise AssetError("runtime Candidate source specification identity mismatch")
    source_spec, _ = _load_json(
        bundle / "supply/candidate-source-spec.json", "Candidate source specification"
    )
    expected_status = "ready" if profile == "formal" else "test"
    if source_spec.get("status") != expected_status:
        raise AssetError(f"Candidate source specification status must be {expected_status}")
    if profile == "test":
        return
    if spec_hash != CANDIDATE_SOURCE_SPEC_SHA256:
        raise AssetError("formal Candidate source specification does not match reviewed identity")
    if source_spec.get("intended_use") != "personal-local-research":
        raise AssetError("formal Candidate source specification is not ready for local research")

    policy_expectations = {
        "policies/host-qualification.json": (
            manifest.get("host_qualification_policy_identity"), HOST_POLICY_SHA256
        ),
        "policies/qualified-drivers.json": (
            _require_object(
                manifest.get("qualified_driver_allowlist"), "qualified driver allowlist"
            ).get("identity"),
            DRIVER_POLICY_SHA256,
        ),
    }
    for path, (identity_value, expected_hash) in policy_expectations.items():
        source = sources.get(path)
        if source is None or source.get("artifact_sha256") != expected_hash:
            raise AssetError(f"{path} does not match reviewed policy identity")
        if identity_value != f"sha256:{expected_hash}":
            raise AssetError(f"{path} identity does not match delivered artifact")
    drivers = _require_object(manifest.get("qualified_driver_allowlist"), "driver allowlist")
    if drivers.get("versions") != ["32.0.101.8356"]:
        raise AssetError("qualified driver allowlist versions mismatch")

    for path in ("python/python.exe", "python/python312._pth"):
        source = sources.get(path)
        if source is None or source.get("kind") != "cpython-embed" or source.get("identity") != CPYTHON_IDENTITY:
            raise AssetError("runtime Python entry paths do not share the fixed CPython source")
        if (
            source.get("uri") != CPYTHON_ARTIFACT[0]
            or source.get("artifact_size") != CPYTHON_ARTIFACT[1]
            or source.get("artifact_sha256") != CPYTHON_ARTIFACT[2]
        ):
            raise AssetError("runtime CPython source does not match fixed artifact profile")

    for target_root, identity_hash in (
        ("assets/models/asr", ASR_MODEL_IDENTITY_SHA256),
        ("assets/models/aligner", ALIGNER_MODEL_IDENTITY_SHA256),
    ):
        for filename in MODEL_RUNTIME_FILES:
            path = f"{target_root}/{filename}"
            source = sources.get(path)
            expected_size, expected_hash = MODEL_ARTIFACT_PROFILE[path]
            if (
                source is None
                or source.get("kind") != "model-file"
                or hashlib.sha256(str(source.get("identity", "")).encode()).hexdigest() != identity_hash
                or hashlib.sha256(str(source.get("uri", "")).encode()).hexdigest() != MODEL_URI_SHA256[path]
                or source.get("artifact_size") != expected_size
                or source.get("artifact_sha256") != expected_hash
            ):
                raise AssetError(f"runtime {path} does not match fixed model artifact profile")


def _contains_pattern(path: Path, patterns: list[bytes]) -> bool:
    carry_size = max((len(pattern) for pattern in patterns), default=1) - 1
    carry = b""
    with path.open("rb") as stream:
        while chunk := stream.read(1024 * 1024):
            haystack = carry + chunk.lower()
            if any(pattern in haystack for pattern in patterns):
                return True
            carry = haystack[-carry_size:] if carry_size else b""
    return False


def _verify_runtime_closure(bundle: Path, manifest: dict[str, Any]) -> None:
    closure = _require_object(manifest.get("runtime_closure"), "runtime closure")
    if closure.get("policy_version") != "1":
        raise AssetError("unsupported runtime closure policy_version")
    required = closure.get("required_paths")
    references = closure.get("forbidden_remote_references")
    if not isinstance(required, list) or not all(isinstance(item, str) for item in required):
        raise AssetError("runtime closure required_paths must be a string list")
    if not isinstance(references, list) or not all(isinstance(item, str) for item in references):
        raise AssetError("runtime closure forbidden_remote_references must be a string list")
    if not FORMAL_REQUIRED_PATHS.issubset(set(required)):
        raise AssetError("runtime closure lacks formal required path")
    required_reference_hashes = {
        hashlib.sha256(reference.encode()).hexdigest() for reference in references
    }
    if not REQUIRED_REMOTE_REFERENCE_SHA256.issubset(required_reference_hashes):
        raise AssetError("runtime closure lacks required remote reference")
    for required_path in required:
        if not (bundle / Path(_safe_relative_path(required_path, "runtime required path"))).is_file():
            raise AssetError(f"runtime closure required path missing: {required_path}")
    patterns = [
        reference.casefold().encode(encoding)
        for reference in references
        for encoding in ("utf-8", "utf-16-le", "utf-16-be")
    ]
    for root, _, names in os.walk(bundle):
        for name in names:
            path = Path(root) / name
            relative = path.relative_to(bundle).as_posix()
            parts = tuple(part.casefold() for part in PurePosixPath(relative).parts)
            folded_name = parts[-1]
            if any(part in FORBIDDEN_RUNTIME_PARTS for part in parts):
                raise AssetError(f"runtime closure forbids cache or installer path: {relative}")
            if folded_name in FORBIDDEN_RUNTIME_NAMES or (
                folded_name.startswith("pip-") and folded_name.endswith(".dist-info")
            ):
                raise AssetError(f"runtime closure forbids enabled package installer: {relative}")
            scan_content = parts[0] in {"app", "assets", "policies"} or folded_name.endswith("._pth")
            if scan_content and parts[0] != "licenses" and _contains_pattern(path, patterns):
                raise AssetError(f"runtime closure forbids remote reference in {relative}")
            if folded_name.endswith("._pth"):
                text = path.read_text(encoding="utf-8")
                for line in text.splitlines():
                    value = line.strip()
                    normalized = value.replace("\\", "/")
                    if not value or value.startswith("#"):
                        continue
                    if value.casefold() == "import site" or ":" in value or normalized.startswith(("/", "//")) or ".." in PurePosixPath(normalized).parts:
                        raise AssetError(f"runtime closure forbids non-isolated Python path in {relative}: {value}")


def _verify_pending_archive(manifest: dict[str, Any], seal: dict[str, Any]) -> None:
    archive = _require_object(manifest.get("pending_release_archive"), "pending release archive")
    if archive.get("format") != "zip" or archive.get("profile") != ARCHIVE_PROFILE or archive.get("root_prefix") != "":
        raise AssetError("pending release archive plan mismatch")
    inputs = {
        "schema_version": "1",
        "format": "zip",
        "profile": ARCHIVE_PROFILE,
        "root_prefix": "",
    }
    expected = "sha256:" + hashlib.sha256(_canonical_json(inputs)).hexdigest()
    if archive.get("pending_archive_identity") != expected or seal.get("pending_archive_identity") != expected:
        raise AssetError("pending archive identity mismatch")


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
    actual_directories: set[str] = set()
    for root, directories, names in os.walk(bundle):
        root_path = Path(root)
        for name in directories:
            directory = root_path / name
            relative_directory = directory.relative_to(bundle).as_posix()
            if _is_link_or_reparse(directory):
                raise AssetError(
                    f"bundle forbids link or reparse point: {relative_directory}"
                )
            actual_directories.add(relative_directory.casefold())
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
    expected_directories = {
        ancestor.as_posix().casefold()
        for path in listed
        for ancestor in PurePosixPath(path).parents
        if ancestor.as_posix() not in (".", "")
    }
    extra_directories = sorted(actual_directories - expected_directories)
    if extra_directories:
        raise AssetError(f"unlisted delivered directory: {extra_directories[0]}")
    for item in files:
        for license_path in item["license_paths"]:
            if license_path.casefold() not in license_paths:
                raise AssetError(
                    f"runtime path {item['path']} references missing license material {license_path}"
                )

    _verify_runtime_closure(bundle, manifest)
    _verify_profile(bundle, manifest)
    _verify_pending_archive(manifest, seal)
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
