"""Validate the preparation receipt before entering the protected publisher."""

import json
import re
import sys

from automatic_subdomain_inventory import CANDIDATES, REVISION, digest


def verify_receipt(log, expected):
    if not re.fullmatch(r"[a-f0-9]{64}", expected):
        raise ValueError("invalid_fingerprint")
    receipts = []
    for line in log:
        start = line.find('{"candidate_images":')
        if start < 0:
            continue
        try:
            receipt = json.loads(line[start:])
        except json.JSONDecodeError:
            continue
        if receipt.get("status") == "preparation_verified":
            receipts.append(receipt)
    if len(receipts) != 1:
        raise ValueError("preparation_receipt_count")
    receipt = receipts[0]
    inventory = {key: value for key, value in receipt.items() if key not in {"status", "fingerprint"}}
    if (receipt.get("fingerprint") != expected or digest(inventory) != expected
            or inventory.get("source_sha") != REVISION or inventory.get("candidate_images") != CANDIDATES):
        raise ValueError("preparation_receipt_changed")


if __name__ == "__main__":
    try:
        if len(sys.argv) != 2:
            raise ValueError("arguments")
        verify_receipt(sys.stdin, sys.argv[1])
    except ValueError:
        sys.exit("Recibo de preparação recusado.")
    print("Recibo de preparação verificado.")
