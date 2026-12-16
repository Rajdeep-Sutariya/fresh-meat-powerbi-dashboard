"""Validate every PBIR/PBIP JSON file against Microsoft's published schemas.

Usage:
    python scripts/validate_report.py powerbi --schemas path/to/json-schemas/fabric
Exits with code 1 if any file breaks its schema.
"""

import argparse
import json
import sys
from pathlib import Path

from jsonschema import Draft7Validator
from referencing import Registry, Resource
from referencing.jsonschema import DRAFT7

BASE = "https://developer.microsoft.com/json-schemas/fabric/"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("folder", type=Path)
    ap.add_argument("--schemas", type=Path, required=True, help="local copy of json-schemas/fabric")
    args = ap.parse_args()

    def retrieve(uri: str) -> Resource:
        path = args.schemas / uri.replace(BASE, "")
        return Resource.from_contents(json.loads(path.read_text()), default_specification=DRAFT7)

    registry = Registry(retrieve=retrieve)
    checked, errors, skipped = 0, 0, set()
    for f in sorted(args.folder.rglob("*")):
        if f.suffix not in (".json", ".pbir", ".pbism", ".pbip"):
            continue
        doc = json.loads(f.read_text())
        uri = doc.get("$schema")
        if not uri:
            continue
        if not (args.schemas / uri.replace(BASE, "")).exists():
            skipped.add(uri)
            continue
        validator = Draft7Validator(retrieve(uri).contents, registry=registry)
        for e in validator.iter_errors(doc):
            errors += 1
            print(f"{f}: {'/'.join(map(str, e.absolute_path))}: {e.message[:200]}")
        checked += 1
    print(f"Checked {checked} files against Microsoft schemas: {errors} errors.")
    for uri in sorted(skipped):
        print(f"Not published, skipped: {uri}")
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()
