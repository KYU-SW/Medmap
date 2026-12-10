"""Deterministic synthetic equivalence tests for the bitmask candidate."""
import random
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from vcore import exhaustive86, mds


class ExhaustiveEquivalence(unittest.TestCase):
    def compare(self, logic, limit=10):
        for want in ("T", "F"):
            expected = mds.brute_force(logic, want, max_unknown=limit)
            actual = exhaustive86.brute_force(logic, want, max_unknown=limit)
            if expected is None:
                self.assertIsNone(actual)
            else:
                self.assertEqual(actual, expected)

    def test_seeded_formulas(self):
        rng = random.Random(8601)
        names = ["a", "b", "c", "d"]
        leaves = {name: {"kind": "CODE"} for name in names}

        def formula(depth):
            if depth == 0 or rng.random() < 0.25:
                return ("LEAF", rng.choice(names))
            op = rng.choice(("AND", "OR", "NOT", "ATLEAST"))
            if op == "NOT":
                return ("NOT", formula(depth - 1))
            children = [formula(depth - 1) for _ in range(rng.randint(1, 3))]
            if op == "ATLEAST":
                return (op, rng.randint(1, len(children)), children)
            return (op, children)

        for index in range(100):
            root = formula(3)
            status = {name: rng.choice(("T", "F", "U", "C")) for name in names}
            with self.subTest(index=index, root=root, status=status):
                self.compare(mds.Logic(root, leaves, status))

    def test_correlated_numerics_and_conflicts(self):
        leaves = {"a": {"kind": "LAB_THRESHOLD", "concept": "lab", "op": ">=", "value": 10},
                  "b": {"kind": "LAB_THRESHOLD", "concept": "lab", "op": ">=", "value": 20},
                  "c": {"kind": "LAB_THRESHOLD", "concept": "lab", "op": "<", "value": 10}}
        root = ("OR", [("LEAF", name) for name in leaves])
        for status in ({}, {"a": "C"}, {"a": "T", "b": "F"},
                       {"a": "F", "b": "T"}, {"a": "T", "c": "T"},
                       {"a": "T", "b": "T", "c": "F"}):
            with self.subTest(status=status):
                self.compare(mds.Logic(root, leaves, status))

    def test_no_unknown_and_limit(self):
        leaves = {"a": {"kind": "CODE"}}
        self.compare(mds.Logic(("LEAF", "a"), leaves, {"a": "T"}))
        self.compare(mds.Logic(("LEAF", "a"), leaves, {"a": "F"}))
        self.compare(mds.Logic(("LEAF", "a"), leaves, {}), limit=0)


if __name__ == "__main__":
    unittest.main()
