# Changelog

All notable user-facing changes to RuntimeTruth are documented here.

RuntimeTruth is pre-release software. Snapshot and report schemas are versioned independently from the package version, and compatibility guarantees may evolve before a stable 1.0 release.

## [Unreleased]

### Fixed

- Reject unavailable instruction fingerprints and MCP catalogs when verification depends on them. Keep missing instruction inventories distinct from empty inventories.
- Include changes to submodules in Git's dirty flag and preserve carriage returns in worktree paths.
- Report Git, systemctl and Codex startup failures, closed Codex pipes and oversized JSON integers without a traceback.
- Require integer schema versions in signed statements.
- Keep existing statement and bundle files intact when signing jobs overlap.

## [0.2.4] - 2026-11-10

### Fixed

- preserve trailing spaces, tabs and newlines in Git working-tree paths when collecting repository identity.
- report non-UTF-8 snapshots and policy files as input errors instead of uncaught decoding exceptions.
- require an integer snapshot schema version and a timezone-aware ISO 8601 capture timestamp.

### Added

- optional `--max-age SECONDS` for plain and signed verification to reject expired or future-dated current snapshots without expiring historical baselines.

## [0.2.3] - 2026-10-20

### Fixed

- show Cosign's keyless login instructions during optional baseline signing, and report executable startup errors without a traceback.
- document Cosign as a separate optional tool and pin its version in the CI attestation test.
- report Git discovery errors as collection failures instead of omitting repository evidence from a service snapshot.
- report boolean-to-integer evidence changes as drift instead of treating `false`/`0` and `true`/`1` as equal.

## [0.2.2] - 2026-10-14

Metadata-only patch. There are no changes to runtime collection, diff, verification or attestation behaviour.

### Changed

- updated the PyPI package summary to describe the supported Codex adapter;
- republished the current README on PyPI, including the narrower product scope and the limitations of a PASS result;
- added an automated release path for version changes on `main`, while keeping PyPI Trusted Publishing.

## [0.2.1] - 2026-10-07

RuntimeTruth v0.2.1 is a release-hygiene patch with no runtime semantics changes.

### Fixed

- README documentation and license links now use portable absolute repository URLs so the package description remains navigable when rendered on PyPI or other external surfaces

### Changed

- package CI and the release workflow now run `twine check --strict` against built distributions before smoke testing or publication
- release metadata tests keep the package version, CLI version, README public-alpha version, release link, changelog entry and release-notes file in sync
- README Markdown targets are regression-tested to prevent repository-relative links from leaking into package-index rendering again


## [0.2.0] - 2026-10-06

RuntimeTruth v0.2.0 adds an explicit trust chain for reviewed baselines, persisted runtime policy selectors, and the first normal PyPI distribution path.

### Added

- RFC 8785 canonical baseline serialization and SHA-256 digest output via `runtimetruth digest`
- identity-backed baseline attestations using canonical in-toto Statement v1 and Sigstore Cosign
- `runtimetruth attest` for canonical statement + keyless Sigstore bundle generation
- `runtimetruth verify-attestation` for exact signer identity, baseline digest and runtime verification
- machine-readable identity/baseline/runtime verification reports via `--json`
- explicit schema-v1 TOML verification policies for persisted runtime selectors
- policy support for both plain and signed-baseline runtime verification
- PyPI release automation through GitHub OIDC Trusted Publishing

### Security

- signed-attestation verification fails closed before current-runtime collection when signer identity or baseline binding cannot be verified
- snapshot and attestation JSON parsing rejects duplicate object keys
- RuntimeTruth validates the exact canonical in-toto statement after Cosign verifies its signature and signer identity
- runtime policy selection is evaluated only after signed-baseline trust verification succeeds
- the PyPI release job uses short-lived OIDC credentials instead of a long-lived package token

## [0.1.0] - 2026-10-06

First public pre-release.

### Added

- versioned schema-v1 runtime snapshots with explicit evidence provenance
- local systemd unit/runtime inspection
- procfs process identity inspection
- Git repository identity inspection
- composed systemd -> process -> repository evidence
- semantic snapshot diff with missing-vs-null preservation
- Codex runtime/version inspection
- Codex canonical resolved workspace configuration through app-server
- optional ephemeral-thread resolution for effective model/provider, approval and sandbox state
- Codex-reported instruction source inventory
- SHA-256 fingerprints of instruction source files without storing plaintext
- opt-in thread-scoped Codex MCP runtime inventory without MCP tool execution
- bounded MCP tool-name snapshots plus deterministic full-catalog fingerprints
- strict baseline verification with stable PASS / DRIFT / ERROR exit codes
- live Codex verification against a baseline without an intermediate current-snapshot file
- repeatable `--protect` selectors for agent-runtime invariants
- versioned machine-readable verification reports via `--json`
- CI integration guidance for pinned source installs and self-hosted runtime verification
- trust model, data-handling, support and security documentation

### Security and privacy

- allowlist-based collection near sensitive runtime data
- no RuntimeTruth telemetry or hosted control plane
- no instruction plaintext, environment values, auth tokens, MCP resource contents or tool schemas serialized by current collectors
- explicit side-effect boundary for MCP runtime status probing

### Known boundaries

- Codex thread resolution observes a newly-created ephemeral thread, not an existing user's active thread
- PASS is not a security or compliance certification
- RuntimeTruth does not classify MCP contract compatibility; MCP server contract testing is intentionally outside the product boundary
