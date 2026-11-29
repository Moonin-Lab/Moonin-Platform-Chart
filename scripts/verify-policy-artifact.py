#!/usr/bin/env python3
"""Verify the approval exported by Moonin API using the pinned public key."""
import base64
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from uuid import UUID

DOMAIN = b"moonin.runtime.policy.publication.v1\0"
CAPABILITIES = {"metadata_observation", "projected_credential_observation", "synthetic_file_guard"}


def validated_tag(artifact_path: Path, public_key: Path) -> str:
    with artifact_path.open("rb") as source:
        raw = source.read(32 * 1024 + 1)
    if len(raw) > 32 * 1024:
        raise ValueError("the policy approval exceeds 32 KiB")
    outer = json.loads(raw)
    if set(outer) != {"record", "signature", "key_id", "algorithm", "version"} or outer["version"] != 1 or outer["algorithm"] != "Ed25519":
        raise ValueError("unsupported policy approval version")

    key_der = subprocess.check_output(
        ["openssl", "pkey", "-pubin", "-in", str(public_key), "-outform", "DER"], timeout=5,
    )
    # SubjectPublicKeyInfo for Ed25519 contains the 32-byte Ed25519 public key.
    if len(key_der) != 44 or key_der[:12] != bytes.fromhex("302a300506032b6570032100"):
        raise ValueError("the configured verification key is not Ed25519")
    if sha256(key_der[12:]).hexdigest() != outer["key_id"]:
        raise ValueError("the approval did not use the configured verification key")
    record_bytes = base64.b64decode(outer["record"], validate=True)
    sig = base64.b64decode(outer["signature"], validate=True)
    if len(sig) != 64:
        raise ValueError("invalid Ed25519 signature length")
    with tempfile.TemporaryDirectory(prefix="moonin-policy-") as temp:
        message = Path(temp) / "record"
        signature = Path(temp) / "signature"
        message.write_bytes(DOMAIN + record_bytes)
        signature.write_bytes(sig)
        subprocess.run(
            ["openssl", "pkeyutl", "-verify", "-pubin", "-inkey", str(public_key),
             "-rawin", "-in", str(message), "-sigfile", str(signature)],
            check=True, timeout=5, stdout=subprocess.DEVNULL,
        )
    record = json.loads(record_bytes)
    if record["version"] != 1 or type(record["revision"]) is not int or record["revision"] < 1:
        raise ValueError("invalid revision")
    ids = {field: UUID(record[field]) for field in ("policy_id", "organization_id", "cluster_id", "author", "reviewer")}
    if any(value.int == 0 for value in ids.values()) or ids["author"] == ids["reviewer"]:
        raise ValueError("incomplete or non-independent approval")
    exported = datetime.fromisoformat(record["exported_at"].replace("Z", "+00:00"))
    now = datetime.now(timezone.utc)
    if exported > now + timedelta(minutes=5):
        raise ValueError("the signed review timestamp is in the future")

    document = record["document"]
    if set(document) != {"capability", "namespace", "workload", "image_digest"} or document["capability"] not in CAPABILITIES:
        raise ValueError("unsupported policy document")
    if not all(re.fullmatch(r"[a-z0-9.-]{1,253}", document[field]) for field in ("namespace", "workload")) or             not re.fullmatch(r"sha256:[a-f0-9]{64}", document["image_digest"]):
        raise ValueError("invalid policy selector")
    if document["capability"] == "synthetic_file_guard" and document["namespace"] != "moonin-security-lab":
        raise ValueError("synthetic protection requires the test namespace")
    canonical = json.dumps(document, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    if record["document_digest"] != "sha256:" + sha256(canonical).hexdigest():
        raise ValueError("the document does not match the approved digest")
    return f'{ids["policy_id"]}-r{record["revision"]}'


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("usage: verify-policy-artifact.py APPROVAL_FILE PUBLIC_KEY")
    try:
        print(validated_tag(Path(sys.argv[1]), Path(sys.argv[2])))
    except (KeyError, TypeError, ValueError, OSError, subprocess.SubprocessError) as exc:
        raise SystemExit(f"policy approval verification failed: {exc}")
