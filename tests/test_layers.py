import ast
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "src" / "trustcampaign"
FORBIDDEN = ("trustcampaign.infra", "trustcampaign.interfaces")


def _imports(path: Path) -> list[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    names: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.append(node.module)
    return names


class LayerTests(unittest.TestCase):
    def test_core_does_not_import_infra_or_interfaces(self) -> None:
        for path in (ROOT / "core").glob("*.py"):
            for name in _imports(path):
                self.assertFalse(
                    any(name == banned or name.startswith(banned + ".") for banned in FORBIDDEN),
                    f"{path.name} importe {name}",
                )

    def test_agentforce_does_not_call_salesforce_directly(self) -> None:
        names = _imports(ROOT / "interfaces" / "agentforce.py")
        for name in names:
            self.assertNotIn("salesforce", name)
            self.assertFalse(
                any(name == item or name.startswith(item + ".") for item in ("urllib", "urllib.request")),
                f"agentforce.py importe {name}",
            )

    def test_pipeline_does_not_import_an_llm_sdk(self) -> None:
        names = _imports(ROOT / "core" / "pipeline.py")
        banned = ("openai", "anthropic", "urllib", "urllib.request", "http.client")
        for name in names:
            self.assertFalse(
                any(name == item or name.startswith(item + ".") for item in banned),
                f"pipeline.py importe {name}",
            )
