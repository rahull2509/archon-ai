"""Export the CBM JSON Schemas (contract shared with the TypeScript frontend).

Usage::

    python -m archon_cbm.schema_export --out packages/cbm/schema          # write
    python -m archon_cbm.schema_export --out packages/cbm/schema --check  # CI drift check
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from archon_cbm.changes import ChangeSet
from archon_cbm.model import SCHEMA_VERSION, BuildingModel


def build_schemas() -> dict[str, dict[str, Any]]:
    model_schema = BuildingModel.model_json_schema()
    model_schema["$id"] = f"https://schemas.archon.ai/cbm/{SCHEMA_VERSION}/building-model.json"
    changeset_schema = ChangeSet.model_json_schema()
    changeset_schema["$id"] = f"https://schemas.archon.ai/cbm/{SCHEMA_VERSION}/changeset.json"
    return {
        f"building-model-{SCHEMA_VERSION}.schema.json": model_schema,
        f"changeset-{SCHEMA_VERSION}.schema.json": changeset_schema,
    }


def _render(schema: dict[str, Any]) -> str:
    return json.dumps(schema, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--check", action="store_true", help="fail if files are out of date")
    args = parser.parse_args(argv)
    out: Path = args.out
    stale: list[str] = []
    for filename, schema in build_schemas().items():
        path = out / filename
        rendered = _render(schema)
        if args.check:
            if not path.exists() or path.read_text(encoding="utf-8") != rendered:
                stale.append(str(path))
        else:
            out.mkdir(parents=True, exist_ok=True)
            path.write_text(rendered, encoding="utf-8", newline="\n")
            print(f"wrote {path}")
    if stale:
        print("CBM JSON Schema is out of date; regenerate with schema_export:", *stale, sep="\n  ")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
