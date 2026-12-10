"""Synthetic equivalence tests for cached exact sufficiency."""
import itertools
import random
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from vcore import mds, sufficient86


class SufficientEquivalence(unittest.TestCase):
    def compare(self, logic, partials, wants=("T", "F")):
        for partial, want in itertools.product(partials, wants):
            with self.subTest(partial=partial, want=want):
                self.assertEqual(sufficient86.sufficient(logic, partial, want),
                                 logic.sufficient(partial, want))

    def test_random_formulas(self):
        rng = random.Random(8602)
        names = ["a", "b", "c", "d"]
        leaves = {name: {"kind": "CODE"} for name in names}

        def formula(depth):
            if depth == 0 or rng.random() < 0.25:
                return ("LEAF", rng.choice(names))
            op = rng.choice(("AND", "OR", "NOT", "ATLEAST"))
            if op == "NOT":
                return (op, formula(depth - 1))
            children = [formula(depth - 1) for _ in range(rng.randint(1, 3))]
            return (op, rng.randint(1, len(children)), children) if op == "ATLEAST" else (op, children)

        for _ in range(100):
            logic = mds.Logic(formula(3), leaves, {n: rng.choice("TFUC") for n in names})
            partials = [{}]
            partials.extend({n: value} for n in logic.unknowns() for value in "TF")
            self.compare(logic, partials, ("T", "F", "U", "invalid"))

    def test_numeric_and_inconsistent(self):
        leaves = {"a": {"kind": "LAB_THRESHOLD", "concept": "lab", "op": ">=", "value": 10},
                  "b": {"kind": "LAB_THRESHOLD", "concept": "lab", "op": ">=", "value": 20}}
        root = ("AND", [("LEAF", "a"), ("LEAF", "b")])
        for status in ({}, {"a": "C"}, {"a": "F", "b": "T"}, {"a": "T", "b": "T"}):
            logic = mds.Logic(root, leaves, status)
            self.compare(logic, [{}] + [{name: value} for name in logic.unknowns() for value in "TF"])

    def test_mutation_invalidation(self):
        leaves = {"a": {"kind": "CODE"}, "b": {"kind": "CODE"}}
        logic = mds.Logic(("LEAF", "a"), leaves, {})
        self.compare(logic, [{}])
        logic.status["a"] = "T"
        self.compare(logic, [{}])
        logic.root = ("LEAF", "b")
        self.compare(logic, [{}, {"b": "F"}])
        logic.leaves["b"]["kind"] = "STATE"
        self.compare(logic, [{}])

    def test_cold_fully_fixed_uses_reference_once(self):
        names = [f"x{i}" for i in range(14)]
        logic = mds.Logic(("AND", [("LEAF", n) for n in names]),
                          {n: {"kind": "CODE"} for n in names}, {})
        calls = []
        original_eval = logic.eval
        def counted_eval(*args, **kwargs):
            if not args and "node" not in kwargs:
                calls.append(1)
            return original_eval(*args, **kwargs)
        logic.eval = counted_eval
        reference_calls = []
        def reference(partial, want):
            reference_calls.append(1)
            return mds.Logic.sufficient(logic, partial, want)
        self.assertTrue(sufficient86.sufficient(logic, dict.fromkeys(names, "T"), "T", reference))
        self.assertEqual(len(reference_calls), 1)
        self.assertEqual(len(calls), 1)

    def test_callback_for_other_fallbacks(self):
        logic = mds.Logic(("LEAF", "x"), {"x": {"kind": "CODE"}}, {})
        calls = []
        def reference(partial, want):
            calls.append((partial, want))
            return mds.Logic.sufficient(logic, partial, want)
        self.assertEqual(sufficient86.sufficient(logic, {"outside": "T"}, "T", reference),
                         mds.Logic.sufficient(logic, {"outside": "T"}, "T"))
        self.assertEqual(len(calls), 1)

    def test_fallback(self):
        names = [f"x{i}" for i in range(15)]
        logic = mds.Logic(("AND", [("LEAF", n) for n in names]),
                          {n: {"kind": "CODE"} for n in names}, {})
        self.compare(logic, [{}])
        self.assertFalse(logic.semantic_exact)
        small = mds.Logic(("LEAF", "x"), {"x": {"kind": "CODE"}}, {})
        self.compare(small, [{"outside": "T"}, {"x": "bad"}, {"x": "T"}])


if __name__ == "__main__":
    unittest.main()
