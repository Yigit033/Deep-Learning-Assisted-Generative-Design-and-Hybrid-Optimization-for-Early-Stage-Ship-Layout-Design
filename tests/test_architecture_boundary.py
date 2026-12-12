"""The shipped product must not depend on research, dataset or training code.

Studio and its CAD workers are the product. This test walks every import they
can reach (module-level and function-level, plus worker modules launched by
name) and checks the result against an explicit allowlist. A new dependency on
an experiment, dataset generator, trainer or third-party source downloader
fails here, before it reaches a customer package.
"""
import ast
import unittest
from pathlib import Path

PACKAGE = Path(__file__).resolve().parents[1] / "ship_layout"

PRODUCT_ENTRY_POINTS = (
    "studio_service",
    "gap_review",  # launched by name as a CAD worker subprocess
    "cad_import",  # launched by name as a CAD worker subprocess
    "cad_convert",
    "concept_project",
    "studio_models",  # model installer CLI, run as python -m ship_layout.studio_models
)

# Everything the product may load. Grow it deliberately, never to silence a failure.
PRODUCT_ALLOWLIST = frozenset({
    # core contract, independent validation and search
    "model", "validator", "search", "metrics", "suite",
    # classical optimisation and engineering constraints
    "advanced", "packing", "decompose", "takeoff", "raster_review", "neighborhood", "engineering", "metric_geometry", "metric_bridge",
    "circulation_network", "adaptive_policy", "hybrid",
    # optional learned guidance at inference time (no training code)
    "tabular_features", "engineering_features", "learning_data", "expert",
    "metric_rankers", "metric_graph_model", "network_rankers", "network_features",
    "network_model", "frozen_models",
    # concept design pipeline and reporting
    "concept_project", "concept_export", "design_intelligence",
    # CAD intake and existing-GA review/revision
    "cad_import", "cad_convert", "cad_linework", "cad_text",
    "gap_review", "gap_evidence", "gap_rules", "gap_locks", "gap_partial",
    "gap_revision", "gap_multi",
    # application service and model installer
    "studio_service", "studio_models", "workspace_lock",
})


def _module_imports(name):
    tree = ast.parse((PACKAGE / f"{name}.py").read_text(encoding="utf-8"))
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            if node.level == 1 and node.module:
                found.add(node.module.split(".")[0])
            elif node.level == 1:
                found.update(alias.name for alias in node.names)
            elif node.module and node.module.startswith("ship_layout."):
                found.add(node.module.split(".")[1])
        elif isinstance(node, ast.Import):
            found.update(a.name.split(".")[1] for a in node.names if a.name.startswith("ship_layout."))
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            if node.value.startswith("ship_layout.") and node.value.count(".") == 1:
                found.add(node.value.split(".")[1])
    return {m for m in found if (PACKAGE / f"{m}.py").exists()}


def product_closure():
    seen, stack = set(), list(PRODUCT_ENTRY_POINTS)
    while stack:
        name = stack.pop()
        if name in seen:
            continue
        seen.add(name)
        stack.extend(_module_imports(name) - seen)
    return seen


class ArchitectureBoundaryTest(unittest.TestCase):
    def test_product_imports_stay_inside_allowlist(self):
        leaked = sorted(product_closure() - PRODUCT_ALLOWLIST)
        self.assertEqual(leaked, [], f"product code reaches non-product modules: {leaked}")

    def test_allowlist_has_no_stale_entries(self):
        stale = sorted(PRODUCT_ALLOWLIST - product_closure())
        self.assertEqual(stale, [], f"allowlisted modules no longer used by the product: {stale}")


if __name__ == "__main__":
    unittest.main()
