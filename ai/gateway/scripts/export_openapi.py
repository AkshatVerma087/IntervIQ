"""Write the gateway's OpenAPI spec to contracts/openapi/gateway.yaml.

Run from ai/ after changing an endpoint:
    uv run python gateway/scripts/export_openapi.py
A test fails while the file and the app disagree.
"""

from pathlib import Path

import yaml

from gateway.server import app

SPEC_FILE = Path(__file__).resolve().parents[3] / "contracts/openapi/gateway.yaml"


def render() -> str:
    header = (
        "# Generated from ai/gateway (gateway/scripts/export_openapi.py). Don't edit.\n"
    )
    return header + yaml.safe_dump(app.openapi(), sort_keys=False, allow_unicode=True)


if __name__ == "__main__":
    SPEC_FILE.parent.mkdir(parents=True, exist_ok=True)
    SPEC_FILE.write_text(render(), encoding="utf-8", newline="\n")
    print(f"wrote {SPEC_FILE}")
