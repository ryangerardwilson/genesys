import ast
from pathlib import Path
import unittest


APP_ROOT = Path(__file__).resolve().parents[1]


def local_imports() -> dict[str, set[str]]:
    modules = {path.stem: path for path in APP_ROOT.glob("*.py")}
    graph: dict[str, set[str]] = {}
    for name, path in modules.items():
        targets: set[str] = set()
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.ImportFrom) and node.module in modules:
                targets.add(node.module)
            elif isinstance(node, ast.Import):
                targets.update(alias.name for alias in node.names if alias.name in modules)
        graph[name] = targets
    return graph


class ImportGraphTests(unittest.TestCase):
    def test_module_imports_are_acyclic(self):
        graph = local_imports()
        done: set[str] = set()

        def visit(name: str, path: tuple[str, ...]) -> None:
            if name in path:
                self.fail("import cycle: " + " -> ".join((*path, name)))
            if name in done:
                return
            for target in sorted(graph[name]):
                visit(target, (*path, name))
            done.add(name)

        for name in sorted(graph):
            visit(name, ())


if __name__ == "__main__":
    unittest.main()
