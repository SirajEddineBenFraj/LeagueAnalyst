"""Keeps dependencies pointing inwards: interface -> infrastructure -> application -> domain."""

import ast
import sys
from pathlib import Path

import pytest

PACKAGE = Path(__file__).parents[1] / "src" / "league_analyst"
FORBIDDEN = {
    "domain": {"application", "infrastructure", "interface"},
    "application": {"infrastructure", "interface"},
    "infrastructure": {"interface"},
}


def imported_modules(path: Path) -> set[str]:
    modules: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            modules.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            assert node.level == 0, f"{path.name}: use absolute imports"
            modules.add(node.module or "")
    return modules


@pytest.mark.parametrize("layer", FORBIDDEN)
def test_layer_does_not_import_outer_layers(layer: str) -> None:
    for path in (PACKAGE / layer).rglob("*.py"):
        for module in imported_modules(path):
            parts = module.split(".")
            if parts[0] == "league_analyst" and len(parts) > 1:
                assert parts[1] not in FORBIDDEN[layer], f"{path.name} imports {module}"


@pytest.mark.parametrize("layer", ["domain", "application"])
def test_inner_layers_use_only_the_standard_library(layer: str) -> None:
    allowed = sys.stdlib_module_names | {"league_analyst"}
    for path in (PACKAGE / layer).rglob("*.py"):
        third_party = {module.split(".")[0] for module in imported_modules(path)} - allowed
        assert not third_party, f"{path.name} imports {third_party}"
