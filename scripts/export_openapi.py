#!/usr/bin/env python3
"""Export the OpenAPI document or the contract snapshot from the application code.

Run inside the API image so the document is exactly what the service publishes:

    docker compose run --rm -T api python - document > docs/openapi.json < scripts/export_openapi.py
    docker compose run --rm -T api python - snapshot > backend/tests/contract/openapi_contract.json < scripts/export_openapi.py

The snapshot is compared by tests/contract/test_openapi_contract.py. Regenerate it only after a deliberate API change.
"""

from __future__ import annotations

import json
import sys

from app.main import create_app

HTTP = {"get", "post", "put", "patch", "delete"}


def snapshot(spec: dict) -> list[dict]:
    rows = []
    for path, item in spec["paths"].items():
        for method, op in item.items():
            if method in HTTP:
                rows.append({"method": method, "path": path, "operationId": op.get("operationId"),
                             "codes": sorted(op["responses"].keys())})
    return sorted(rows, key=lambda d: (d["path"], d["method"]))


def main() -> None:
    mode = sys.argv[1] if len(sys.argv) > 1 else "document"
    spec = create_app().openapi()
    out = spec if mode == "document" else snapshot(spec)
    json.dump(out, sys.stdout, indent=2, sort_keys=True)
    sys.stdout.write("\n")


if __name__ == "__main__":
    main()
