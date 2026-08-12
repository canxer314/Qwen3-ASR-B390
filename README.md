# Qwen3-ASR B390 Preparation Kit

This kit assembles an immutable Windows runtime from an exact JSON supply lock. It does not resolve package versions, select alternate artifacts, invoke pip, or repair missing assets while sealing or verifying.

## Commands

```powershell
python prepare.py prepare `
  --lock supply.lock.json `
  --workspace D:\bundle-workspace `
  --output D:\sealed\qwen3-asr-b390

python prepare.py prepare `
  --offline `
  --lock supply.lock.json `
  --workspace D:\bundle-workspace `
  --output D:\sealed\qwen3-asr-b390

python prepare.py verify D:\copied\qwen3-asr-b390

python prepare.py package `
  --bundle D:\sealed\qwen3-asr-b390 `
  --output D:\releases\candidate

python prepare.py verify-release D:\copied\candidate
```

`prepare` can use `file:`, HTTP, or HTTPS supplies. It stores artifacts in `WORKSPACE/cache/sha256`, resumes interrupted HTTP transfers with `Range`, verifies size and SHA-256 before installation, assembles only under `WORKSPACE/assemblies`, performs full verification, and atomically renames the staging directory to `--output`. Failure retains verified cache and JSON diagnostics but removes assembly state. With `--offline`, every supply must already exist and verify in the content-addressed cache; a miss returns `ASSET_ERROR` before any network request is constructed.

`verify` performs a network-free, full byte verification after directory copy. It rejects an invalid manifest or seal, missing, unlisted, colliding, symlinked, or tampered paths, invalid license references, and Runtime closure violations with exit code 5 and `ERROR ASSET_ERROR:`.

`package` first verifies the Sealed bundle, creates a deterministic ZIP, hashes the closed ZIP, writes an external `CANDIDATE.json` receipt, verifies both, and atomically publishes the two-file release directory. `verify-release` streams every archived payload through SHA-256 without extraction or transcription.

## Identity model

A final archive cannot contain its own SHA-256 without circular self-reference. The kit therefore records two identities:

- `sealed_bundle_identity` binds the Runtime manifest SHA-256, payload-tree identity, and deterministic pending archive profile. It is stored in `SEALED.json` and remains independently verifiable after directory copy.
- `candidate_bundle_identity` is created only after the ZIP is closed. It binds the Sealed identity, Runtime manifest identity, pending archive identity, and actual release archive SHA-256. It is stored outside the ZIP in `CANDIDATE.json`.

Changing any delivered byte, supply artifact hash, policy identity, archive profile, or final archive byte changes the corresponding identity.

## Supply lock schema 2

A sealing lock is a JSON object with this shape:

```json
{
  "schema_version": "2",
  "bundle": {
    "runtime_version": "3.12.10",
    "profile": "formal",
    "candidate_source_spec": {
      "path": "supply/candidate-source-spec.json",
      "identity": "sha256:<64 hex>"
    }
  },
  "policies": {
    "host_qualification": {
      "identity": "sha256:<64 hex>",
      "path": "policies/host-qualification.json"
    },
    "qualified_driver_allowlist": {
      "identity": "sha256:<64 hex>",
      "path": "policies/qualified-drivers.json",
      "versions": ["32.0.101.8356"]
    }
  },
  "archive_plan": {
    "format": "zip",
    "profile": "qwen3-asr-deterministic-zip-v1",
    "root_prefix": ""
  },
  "closure": {
    "required_paths": ["python/python.exe", "python/python312._pth", "app/qwen3-asr.py"],
    "forbidden_remote_references": [
      "Qwen/Qwen3-ASR-0.6B",
      "Qwen/Qwen3-ForcedAligner-0.6B",
      "huggingface.co"
    ]
  },
  "supplies": [
    {
      "id": "cpython-3.12.10",
      "identity": "CPython-3.12.10-embed-amd64",
      "kind": "cpython-embed",
      "source": "https://www.python.org/...zip",
      "size": 11133606,
      "sha256": "4acb...a3c3",
      "license_paths": ["licenses/python.txt"],
      "install": {"mode": "zip-tree", "target": "python"}
    }
  ]
}
```

A schema 2 lock is a formal-candidate contract, not a generic assembly recipe. [`supply/supply-lock.schema.json`](supply/supply-lock.schema.json) is the structural authoring schema; `prepare` is the authoritative validator for cross-record uniqueness, delivered-license references, and the complete formal artifact profiles that JSON Schema cannot express without duplicating the locked inventory. Production locks use `bundle.profile=formal`; the `test` profile is reserved for synthetic subprocess fixtures, requires `test:`-prefixed CPython/model identities, and remains visibly bound into the Runtime manifest and Candidate receipt. Every lock binds a delivered `supply/candidate-source-spec.json` by SHA-256. The kit acquires and checks that small spec before any other supply; a formal build proceeds only when the reviewed spec says `status: ready`, while a test build requires `status: test`. A formal lock must select the exact official CPython 3.12.10 artifact, include the private Python executable and isolated `python312._pth`, the formal app entry, both fixed model revisions' critical files, and both delivered policy files in `closure.required_paths`. It must include the two fixed remote model IDs and `huggingface.co` endpoint domain in `forbidden_remote_references`. The policy identities must equal the SHA-256 of their delivered policy supplies and match the reviewed repository policies. All eight normalized runtime files for each model must exactly match the pinned size, SHA-256, immutable revision URL and commit identity recorded in `supply/model-artifacts.json`; `.gitattributes` is source-only and each pinned README is license material.

Every supply requires a stable version/revision identity, immutable source URI, exact byte size, exact lowercase SHA-256, installation rule, and at least one delivered `kind=license` path. The lock must contain exactly one `CPython-3.12.10-embed-amd64` supply with `kind=cpython-embed`, and the ASR/aligner weights must use the fixed identities recorded in `supply/model-artifacts.json`. Unknown properties are rejected rather than ignored. Supported installation modes are:

- `file`: copy one verified artifact to one bundle-relative target.
- `zip-tree`: safely expand an archive beneath one target, optionally using `strip_prefix`.
- `zip-member`: extract one exact regular member from a verified ZIP/Wheel artifact to one target. This is intended for license/notice capture while retaining provenance to the complete source artifact; `member` is required and `strip_prefix` is forbidden.
- `wheel`: install normal, `purelib`, and `platlib` files under the private site-packages target; install Wheel `.data/scripts` beneath `python/Scripts` and `.data/data` beneath `python`.

All archive and bundle paths are checked with Windows semantics. Traversal, drive paths, reserved device names, trailing dots/spaces, case collisions, special files, and symbolic links fail closed.

## Runtime closure

The final runtime may not contain pip/ensurepip, wheelhouses, updater or download-cache layouts, Hugging Face cache structures, or a non-isolated `._pth`. Every non-license payload is stream-scanned for the lock's remote model/endpoint references in UTF-8 and UTF-16 representations; declared text configuration must be valid UTF-8. License documents may contain ordinary informational URLs; references are forbidden only when explicitly listed by the lock.

The Runtime manifest inventories every payload path with its size, SHA-256, source artifact ID, source version/revision identity, artifact SHA-256, URI, and license-material paths. It also binds Host qualification policy, driver allowlist, CPython version, Runtime closure policy, and deterministic archive plan.

The delivered `app/qwen3-asr.py` is the issue #15 application-entry tracer bullet. It uses only the standard library, locates the adjacent bundle root, verifies every manifested byte and the Sealed identity, and returns `ASSET_ERROR`/5 before any later application dispatch if verification fails. It contains no acquisition, repair, model-loading, or transcription behavior; issue #16 replaces or extends that seam and therefore produces a new Candidate identity. Invoke it only with the delivered private interpreter: `python\python.exe -I app\qwen3-asr.py`.

## Model tree locking

`lock-tree` deterministically emits one exact file supply per file in a verified local ordinary directory:

```powershell
python -m qwen3_asr_b390.prepare lock-tree `
  --source D:\verified-model `
  --target assets/models/asr `
  --id-prefix qwen3-asr `
  --identity Qwen/Qwen3-ASR-0.6B@5eb144179a02acc5e5ba31e748d22b0cf3e303b0 `
  --kind model-file `
  --source-base https://huggingface.co/Qwen/Qwen3-ASR-0.6B/resolve/5eb144179a02acc5e5ba31e748d22b0cf3e303b0 `
  --license-path licenses/models/qwen3-asr-0.6b-readme.md
```

It rejects symbolic links and Windows path collisions. It does not resolve revisions or copy Hugging Face cache structures; maintainers must first establish that the local tree is the fixed revision.

## Formal Candidate status

[`supply/candidate-source-spec.json`](supply/candidate-source-spec.json) records exact artifacts verified for the fixed personal-local-research Candidate. [`supply/model-artifacts.json`](supply/model-artifacts.json) records every model tree file and disposition at both pinned revisions, and [`supply/python-wheel-member-inventory.json`](supply/python-wheel-member-inventory.json) records exact license evidence and all Wheel-bundled native members. The schema 1 source spec is now `status: ready`: its concrete engineering inputs are complete enough to attempt a formal build. `ready` is not a Candidate identity and does not claim that preparation or verification succeeded; only successful `prepare`, copied `verify`, `package`, and copied `verify-release` operations produce that evidence.

The local Candidate gate consists only of technical closure: exact license/notice material mechanically available from selected Wheels, native-file inventory and bundle-private loader closure, the hash-locked Python application entry, and the generated formal supply lock plus verification evidence. Project distribution terms, Microsoft redistribution eligibility, and legal sufficiency of PyAV/FFmpeg/x264/x265 notices are recorded separately under `future_public_distribution_review`. They must be reviewed before publishing the bundle to third parties, but do not block personal local research or local Candidate sealing.
