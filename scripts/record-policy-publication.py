#!/usr/bin/env python3
"""Produce the receipt Moonin API accepts after CI verifies the registry signature."""
import base64
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
import tempfile


def write_receipt(reference, manifest_path, approval_path, private_key, output):
    manifest = Path(manifest_path).read_bytes()
    approval = Path(approval_path).read_bytes()
    if len(manifest) > 8192 or len(approval) > 16384:
        raise ValueError("policy receipt exceeds the API byte limits")
    if reference.split("@")[-1] != "sha256:" + sha256(manifest).hexdigest():
        raise ValueError("registry digest does not identify the fetched manifest")
    statement = f"{reference}\nsha256:{sha256(approval).hexdigest()}".encode("ascii")
    with tempfile.TemporaryDirectory(prefix="moonin-policy-receipt-") as directory:
        payload = Path(directory) / "statement"
        payload.write_bytes(b"moonin.runtime.policy.registry-receipt.v1\0" + statement)
        signature = subprocess.check_output(
            ["openssl", "pkeyutl", "-sign", "-rawin", "-inkey", private_key, "-in", str(payload)],
            timeout=5,
        )
    if len(signature) != 64:
        raise ValueError("the receipt signer must be an Ed25519 key")
    Path(output).write_text(json.dumps({
        "reference": reference,
        "manifest": base64.b64encode(manifest).decode("ascii"),
        "approval": base64.b64encode(approval).decode("ascii"),
        "signature": base64.b64encode(signature).decode("ascii"),
    }), encoding="utf-8")


if __name__ == "__main__":
    if len(sys.argv) != 6:
        raise SystemExit("usage: record-policy-publication.py REFERENCE MANIFEST APPROVAL KEY OUTPUT")
    write_receipt(*sys.argv[1:])
