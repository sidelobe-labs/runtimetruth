"""Canonical baseline hashing and Sigstore-backed attestation support."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from pathlib import Path
from tempfile import TemporaryDirectory

import rfc8785

from runtimetruth.model import Snapshot

STATEMENT_TYPE = "https://in-toto.io/Statement/v1"
PREDICATE_TYPE = "https://sidelobe.dev/runtimetruth/attestation/v1"
ATTESTATION_SCHEMA_VERSION = 1
CANONICALIZATION = "RFC8785"
SUBJECT_NAME = "runtimetruth-baseline"


class AttestationError(RuntimeError):
    """Raised when an attestation cannot be created or verified safely."""


def canonical_snapshot_bytes(snapshot: Snapshot) -> bytes:
    """Serialize one snapshot with RFC 8785 JSON Canonicalization Scheme."""
    try:
        return rfc8785.dumps(snapshot.to_dict())
    except rfc8785.CanonicalizationError as exc:
        raise AttestationError(f"snapshot cannot be canonicalized with RFC 8785: {exc}") from exc


def snapshot_sha256(snapshot: Snapshot) -> str:
    """Return the SHA-256 digest of the RFC 8785 canonical snapshot."""
    return hashlib.sha256(canonical_snapshot_bytes(snapshot)).hexdigest()


def build_statement(snapshot: Snapshot) -> dict[str, object]:
    """Build the minimal in-toto Statement v1 that binds one canonical baseline."""
    return {
        "_type": STATEMENT_TYPE,
        "subject": [
            {
                "name": SUBJECT_NAME,
                "digest": {
                    "sha256": snapshot_sha256(snapshot),
                },
            }
        ],
        "predicateType": PREDICATE_TYPE,
        "predicate": {
            "attestation_schema_version": ATTESTATION_SCHEMA_VERSION,
            "snapshot_schema_version": snapshot.schema_version,
            "canonicalization": CANONICALIZATION,
        },
    }


def statement_bytes(snapshot: Snapshot) -> bytes:
    """Return RFC 8785 canonical bytes for the RuntimeTruth in-toto statement."""
    try:
        return rfc8785.dumps(build_statement(snapshot))
    except rfc8785.CanonicalizationError as exc:
        raise AttestationError(f"statement cannot be canonicalized with RFC 8785: {exc}") from exc


def _write_new(path: Path, payload: bytes) -> None:
    try:
        with path.open("xb") as handle:
            handle.write(payload)
    except FileExistsError as exc:
        raise AttestationError(f"refusing to overwrite existing file: {str(path)!r}") from exc
    except OSError as exc:
        raise AttestationError(f"could not write {str(path)!r}: {exc.strerror}") from exc


def _resolve_cosign(command: str) -> str:
    resolved = shutil.which(command)
    if resolved is None:
        raise AttestationError(
            f"cosign executable not found: {command!r}; install it separately for signing or "
            "signed verification (https://docs.sigstore.dev/cosign/system_config/installation/)"
        )
    return resolved


def _cosign_error(action: str, result: subprocess.CompletedProcess[str]) -> AttestationError:
    detail = (result.stderr or result.stdout or "").strip()
    if detail:
        detail = detail.splitlines()[-1]
        return AttestationError(
            f"cosign {action} failed with exit code {result.returncode}: {detail}"
        )
    return AttestationError(f"cosign {action} failed with exit code {result.returncode}")


def _run_cosign(args: list[str], *, operation: str, interactive: bool = False) -> None:
    """Run Cosign; show interactive signing prompts instead of buffering them."""
    try:
        result = subprocess.run(
            args,
            capture_output=not interactive,
            text=True,
            check=False,
        )
    except OSError as exc:
        raise AttestationError(f"could not start cosign {operation}: {exc}") from exc
    if result.returncode != 0:
        raise _cosign_error(operation, result)


def write_statement(snapshot: Snapshot, statement_path: str) -> str:
    """Write a canonical in-toto statement and return the canonical baseline digest."""
    path = Path(statement_path)
    _write_new(path, statement_bytes(snapshot))
    return snapshot_sha256(snapshot)


def _require_new(path: Path) -> None:
    if path.exists() or path.is_symlink():
        raise AttestationError(f"refusing to overwrite existing file: {str(path)!r}")


@contextmanager
def _stage(destination: Path) -> Iterator[Path]:
    # Keep each file on its destination filesystem for exclusive publication by link.
    try:
        with TemporaryDirectory(dir=destination.parent) as directory:
            yield Path(directory) / destination.name
    except OSError as exc:
        raise AttestationError(f"could not write {str(destination)!r}: {exc.strerror}") from exc


def _publish(staged: Path, destination: Path) -> None:
    try:
        destination.hardlink_to(staged)
    except FileExistsError as exc:
        message = f"refusing to overwrite existing file: {str(destination)!r}"
        raise AttestationError(message) from exc
    except OSError as exc:
        raise AttestationError(f"could not publish {str(destination)!r}: {exc.strerror}") from exc


def _sign(statement: Path, bundle: Path, cosign: str) -> None:
    _run_cosign(
        [
            _resolve_cosign(cosign),
            "sign-blob",
            str(statement),
            "--bundle",
            str(bundle),
            "--yes",
        ],
        operation="sign-blob",
        interactive=True,
    )
    if not bundle.is_file():
        raise AttestationError("cosign did not produce a bundle")
    if bundle.stat().st_size == 0:
        raise AttestationError("cosign produced an empty bundle")


def sign_statement(
    statement_path: str,
    bundle_path: str,
    *,
    cosign: str = "cosign",
) -> None:
    """Keylessly sign a canonical RuntimeTruth statement into a Sigstore bundle."""
    statement = Path(statement_path)
    bundle = Path(bundle_path)
    if not statement.is_file():
        raise AttestationError(f"attestation statement does not exist: {statement_path!r}")
    _require_new(bundle)

    with _stage(bundle) as signed:
        _sign(statement, signed, cosign)
        _publish(signed, bundle)


def create_signed_attestation(
    baseline: Snapshot,
    *,
    statement_path: str,
    bundle_path: str,
    cosign: str = "cosign",
) -> str:
    """Write and keylessly sign one canonical RuntimeTruth in-toto statement."""
    statement = Path(statement_path)
    bundle = Path(bundle_path)
    _require_new(statement)
    _require_new(bundle)
    if statement.resolve() == bundle.resolve():
        raise AttestationError("statement and bundle need distinct paths")

    with _stage(statement) as staged, _stage(bundle) as signed:
        digest = write_statement(baseline, str(staged))
        _sign(staged, signed, cosign)
        _publish(staged, statement)
        try:
            _publish(signed, bundle)
        except AttestationError:
            # A competing writer may have replaced our statement since the first link.
            with suppress(FileNotFoundError):
                if os.path.samestat(staged.stat(), statement.lstat()):
                    statement.unlink()
            raise
        return digest


def verify_statement_signature(
    statement_path: str,
    bundle_path: str,
    *,
    certificate_identity: str,
    certificate_oidc_issuer: str,
    cosign: str = "cosign",
) -> None:
    """Verify statement bytes against an exact expected Sigstore signer identity."""
    statement = Path(statement_path)
    bundle = Path(bundle_path)

    if not statement.is_file():
        raise AttestationError(f"attestation statement does not exist: {statement_path!r}")
    if not bundle.is_file():
        raise AttestationError(f"Sigstore bundle does not exist: {bundle_path!r}")
    if not certificate_identity:
        raise AttestationError("certificate identity must not be empty")
    if not certificate_oidc_issuer:
        raise AttestationError("certificate OIDC issuer must not be empty")

    executable = _resolve_cosign(cosign)
    _run_cosign(
        [
            executable,
            "verify-blob",
            str(statement),
            "--bundle",
            str(bundle),
            "--certificate-identity",
            certificate_identity,
            "--certificate-oidc-issuer",
            certificate_oidc_issuer,
        ],
        operation="verify-blob",
    )


def _reject_duplicate_keys(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise AttestationError(f"duplicate JSON object key in attestation: {key!r}")
        result[key] = value
    return result


def _object(value: object, *, field: str) -> dict[str, object]:
    if not isinstance(value, dict) or not all(isinstance(key, str) for key in value):
        raise AttestationError(f"{field} must be an object")
    return value


def _string(value: object, *, field: str) -> str:
    if not isinstance(value, str):
        raise AttestationError(f"{field} must be a string")
    return value


def load_statement(statement_path: str) -> dict[str, object]:
    """Load one signed statement while rejecting non-canonical or ambiguous JSON."""
    try:
        payload = Path(statement_path).read_bytes()
    except OSError as exc:
        raise AttestationError(
            f"could not read attestation statement {statement_path!r}: {exc.strerror}"
        ) from exc

    try:
        text = payload.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise AttestationError("attestation statement must be UTF-8 JSON") from exc

    try:
        decoded = json.loads(text, object_pairs_hook=_reject_duplicate_keys)
    except json.JSONDecodeError as exc:
        raise AttestationError(f"invalid attestation statement JSON: {exc.msg}") from exc
    except ValueError as exc:
        raise AttestationError(f"invalid attestation statement JSON: {exc}") from exc

    statement = _object(decoded, field="attestation statement")
    try:
        canonical = rfc8785.dumps(statement)
    except rfc8785.CanonicalizationError as exc:
        raise AttestationError(
            f"attestation statement is not RFC 8785 canonicalizable: {exc}"
        ) from exc

    if payload != canonical:
        raise AttestationError("attestation statement is not RFC 8785 canonical JSON")

    return statement


def validate_statement(statement: dict[str, object], baseline: Snapshot) -> str:
    """Validate one signed RuntimeTruth statement against the supplied baseline."""
    expected_root_keys = {"_type", "subject", "predicateType", "predicate"}
    if set(statement) != expected_root_keys:
        raise AttestationError("attestation root fields do not match RuntimeTruth schema v1")

    if statement.get("_type") != STATEMENT_TYPE:
        raise AttestationError(f"unsupported in-toto statement type: {statement.get('_type')!r}")

    if statement.get("predicateType") != PREDICATE_TYPE:
        raise AttestationError(
            f"unsupported RuntimeTruth predicate type: {statement.get('predicateType')!r}"
        )

    subjects = statement.get("subject")
    if not isinstance(subjects, list) or len(subjects) != 1:
        raise AttestationError("attestation subject must contain exactly one baseline")

    subject = _object(subjects[0], field="subject[0]")
    if set(subject) != {"name", "digest"}:
        raise AttestationError("attestation subject fields do not match RuntimeTruth schema v1")
    if subject.get("name") != SUBJECT_NAME:
        raise AttestationError(f"unexpected attestation subject name: {subject.get('name')!r}")

    digest = _object(subject.get("digest"), field="subject[0].digest")
    if set(digest) != {"sha256"}:
        raise AttestationError("attestation subject digest must contain only sha256")
    attested_digest = _string(digest.get("sha256"), field="subject[0].digest.sha256")

    expected_digest = snapshot_sha256(baseline)
    if attested_digest != expected_digest:
        raise AttestationError(
            "attested baseline digest does not match the supplied canonical baseline"
        )

    predicate = _object(statement.get("predicate"), field="predicate")
    expected_predicate_keys = {
        "attestation_schema_version",
        "snapshot_schema_version",
        "canonicalization",
    }
    if set(predicate) != expected_predicate_keys:
        raise AttestationError("attestation predicate fields do not match RuntimeTruth schema v1")
    attestation_version = predicate["attestation_schema_version"]
    if type(attestation_version) is not int or attestation_version != ATTESTATION_SCHEMA_VERSION:
        raise AttestationError(f"unsupported attestation schema version: {attestation_version!r}")
    snapshot_version = predicate["snapshot_schema_version"]
    if type(snapshot_version) is not int or snapshot_version != baseline.schema_version:
        raise AttestationError("attestation snapshot schema version does not match baseline")
    if predicate.get("canonicalization") != CANONICALIZATION:
        raise AttestationError(
            f"unsupported attestation canonicalization: {predicate.get('canonicalization')!r}"
        )

    return expected_digest


def verify_signed_attestation(
    baseline: Snapshot,
    *,
    statement_path: str,
    bundle_path: str,
    certificate_identity: str,
    certificate_oidc_issuer: str,
    cosign: str = "cosign",
) -> str:
    """Verify signer identity, signed statement bytes, and canonical baseline digest."""
    verify_statement_signature(
        statement_path,
        bundle_path,
        certificate_identity=certificate_identity,
        certificate_oidc_issuer=certificate_oidc_issuer,
        cosign=cosign,
    )
    statement = load_statement(statement_path)
    return validate_statement(statement, baseline)
