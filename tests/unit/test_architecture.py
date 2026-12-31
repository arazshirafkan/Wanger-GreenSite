import ast
import sys
from pathlib import Path

import wanger_greensite

ROOT = Path(wanger_greensite.__file__).parent
INTERNAL = "wanger_greensite"


def imports(package: str) -> set[str]:
    names: set[str] = set()
    for path in (ROOT / package).rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                names |= {alias.name for alias in node.names}
            elif isinstance(node, ast.ImportFrom) and node.module:
                names.add(node.module)
    return names


def third_party(names: set[str]) -> set[str]:
    roots = {name.split(".")[0] for name in names}
    return roots - set(sys.stdlib_module_names) - {INTERNAL}


def internal(names: set[str]) -> set[str]:
    return {name.split(".")[1] for name in names if name.startswith(f"{INTERNAL}.")}


def test_core_packages_use_no_third_party_libraries() -> None:
    for package in ("domain", "ports", "analysis", "application"):
        assert third_party(imports(package)) == set(), package


def test_dependencies_point_inwards() -> None:
    allowed = {
        "domain": {"domain"},
        "ports": {"domain", "ports"},
        "analysis": {"domain", "analysis"},
        "reporting": {"domain", "reporting"},
        "application": {"domain", "ports", "analysis", "reporting", "application"},
        "adapters": {"domain", "ports", "adapters", "analysis"},
    }
    for package, targets in allowed.items():
        assert internal(imports(package)) <= targets, package
    # Adapters of engines and geometry fulfil contracts. They know nothing else of the methods.
    used = {n for n in imports("adapters") if n.startswith(f"{INTERNAL}.analysis")}
    assert used == {f"{INTERNAL}.analysis.contracts"}
