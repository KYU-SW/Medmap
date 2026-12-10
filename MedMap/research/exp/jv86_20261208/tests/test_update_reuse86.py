"""Deterministic unit checks of update result reuse; no clinical data or core execution."""
import ast
import copy
import pathlib
import sys
import types
import unittest
from unittest.mock import patch


class UpdateReuseTest(unittest.TestCase):
    def setUp(self):
        source = pathlib.Path(__file__).resolve().parents[1] / "jv" / "pipeline.py"
        tree = ast.parse(source.read_text(encoding="utf-8"))
        selected = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in {"update2", "_update_changes", "verify_full", "public_view"}]
        self.calls = []
        def run2(case, **kw):
            self.calls.append(copy.deepcopy(case))
            updated = bool(case.get("review_at"))
            return {"_ledger": {"criteria": []}, "_alts_full": [], "states": ["new" if updated else "old"],
                    "sufficiency": {"criteria_state": "new" if updated else "old", "leaf_states": {"a": updated}},
                    "alternatives": [], "comorbidity": []}
        self.ns = {"__package__": "jv", "copy": copy, "run2": run2}
        exec(compile(ast.Module(body=selected, type_ignores=[]), str(source), "exec"), self.ns)
        self.modules = {"jv": types.ModuleType("jv")}
        for name in ("acquire", "bidir", "contract85", "explain85"):
            mod = types.ModuleType("jv." + name)
            self.modules["jv." + name] = mod
            setattr(self.modules["jv"], name, mod)
        self.modules["jv.acquire"].plan = lambda c, o, policy, an=None: {"tests": []}
        self.modules["jv.contract85"].check_all = lambda *args: []
        explain = self.modules["jv.explain85"]
        explain.axes = lambda o, an: {key: {"status": o["states"][0]} for key in ("FACT", "SUPPORT", "STAGE")}
        explain.claims = lambda *args: []
        explain.check_claims = lambda *args: []
        explain.render = lambda claims: ""
        self.case = {"judgment": {}, "observations": []}
        self.new = [{"name": "synthetic"}]

    def test_reuse_matches_reference_and_avoids_one_run(self):
        with patch.dict(sys.modules, self.modules):
            ref = self.ns["verify_full"](self.case, new_observations=self.new, review_at="synthetic")
            self.assertEqual(len(self.calls), 3)
            self.calls.clear()
            optimized = self.ns["verify_full"](self.case, new_observations=self.new, review_at="synthetic", reuse_updated_run=True)
            self.assertEqual(len(self.calls), 2)
            self.assertEqual(self.ns["public_view"](ref), self.ns["public_view"](optimized))

    def test_direct_update2_still_runs(self):
        previous = self.ns["run2"](self.case)
        self.calls.clear()
        self.ns["update2"](self.case, previous, self.new, "synthetic")
        self.assertEqual(len(self.calls), 1)

    def test_change_states_do_not_alias_runs(self):
        with patch.dict(sys.modules, self.modules):
            result = self.ns["verify_full"](self.case, new_observations=self.new, review_at="synthetic", reuse_updated_run=True)
        result["run"]["states"].append("mutated")
        result["previous"]["run"]["states"].append("mutated")
        self.assertEqual(result["changes"]["states"], {"before": ["old"], "after": ["new"]})

    def test_iterator_uses_reference_path(self):
        with patch.dict(sys.modules, self.modules):
            result = self.ns["verify_full"](self.case, new_observations=iter(self.new), review_at="synthetic", reuse_updated_run=True)
        self.assertEqual(len(self.calls), 3)
        self.assertEqual(result["changes"]["caused_by"], [])

    def test_tuple_uses_reuse_path(self):
        with patch.dict(sys.modules, self.modules):
            self.ns["verify_full"](self.case, new_observations=tuple(self.new), review_at="synthetic", reuse_updated_run=True)
        self.assertEqual(len(self.calls), 2)


if __name__ == "__main__":
    unittest.main()
