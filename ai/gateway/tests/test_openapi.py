import importlib.util
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/export_openapi.py"


def test_contract_matches_the_app():
    spec = importlib.util.spec_from_file_location("export_openapi", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    committed = module.SPEC_FILE.read_text(encoding="utf-8")
    assert committed == module.render(), (
        "contracts/openapi/gateway.yaml is out of date: "
        "run `uv run python gateway/scripts/export_openapi.py` from ai/"
    )
