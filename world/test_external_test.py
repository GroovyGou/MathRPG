import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import external_test as et  # noqa: E402

LEVELS = ["L0", "L1", "L2"]


def mapping(rows):
    return {"levels": LEVELS, "status": "locked", "theorems": rows}


def row(i, level, name, alts=(), confidence="textbook"):
    return {"id": i, "level": level, "mathlib": name, "alternatives": list(alts), "confidence": confidence, "scored": True}


def values(ranks):
    return {k: {"rank": float(v), "closure": float(v * 10), "fun_n": float(v // 5), "n": 1.0} for k, v in ranks.items()}


class ExternalTest(unittest.TestCase):
    def test_closure_size_counts_each_place_once(self):
        down = {0: [1, 2], 1: [2], 2: []}.__getitem__
        self.assertEqual(et.closure_size(down, 0), 2)

    def test_translations_swap_one_theorem_at_a_time(self):
        t = et.translations([row("a", "L0", "x", ["x2"]), row("b", "L1", "y", ["y2", "y3"])])
        self.assertEqual([k for k, _ in t], ["primary", "a->x2", "b->y2", "b->y3"])
        self.assertEqual(t[2][1], {"a": "x", "b": "y2"})

    def test_unchecked_rows_leave_the_registered_run(self):
        m = mapping([row("a", "L0", "x"), row("b", "L1", "y", confidence="to check")])
        self.assertEqual(len(et.scored_rows(m, False)), 1)
        self.assertEqual(len(et.scored_rows(m, True)), 2)

    def test_ordered_levels_hold(self):
        rows = [row(f"t{i}", LEVELS[i % 3], f"p{i}") for i in range(30)]
        vals = values({f"p{i}": (i % 3) * 100 + i for i in range(30)})
        r = et.evaluate(mapping(rows), vals, False)
        self.assertEqual(r["primary"]["P1"]["state"], "holds")
        self.assertEqual(r["verdict"], "holds")

    def test_reversed_levels_fail_and_noise_is_undecided(self):
        rows = [row(f"t{i}", LEVELS[i % 3], f"p{i}") for i in range(30)]
        rev = et.evaluate(mapping(rows), values({f"p{i}": -(i % 3) * 100 + i for i in range(30)}), False)
        self.assertEqual(rev["verdict"], "fails")
        noise = et.evaluate(mapping(rows[:6]), values({f"p{i}": [3, 1, 2, 2, 3, 1][i] for i in range(6)}), False)
        self.assertEqual(noise["verdict"], "undecided")

    def test_missing_values_are_dropped(self):
        rows = [row("a", "L0", "x"), row("b", "L1", "y"), row("c", "L2", "z"), row("d", "L2", "w")]
        vals = values({"x": 1, "y": 2, "z": 3, "w": 4})
        vals["w"]["rank"] = None
        self.assertEqual(et.correlate(rows, {r["id"]: r["mathlib"] for r in rows}, vals, "rank", LEVELS)["n"], 3)

    def test_read_logic_takes_named_rows(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "logic.tsv"
            p.write_text("name\tkind\tn\tquantifiers\thidden\tmixed\tsource\tmodule\tq_fun\tq_type\tfun_kind\tfun_n\n"
                         "a\tthm\t2\tx\t0\t0\ts\tM\t1\t0\tfun\t1\nb\tthm\t\tx\t0\t0\ts\tM\t0\t0\t\t\n", encoding="utf-8")
            got = et.read_logic(p, {"a", "b"})
        self.assertEqual(got["a"], {"n": 2.0, "fun_n": 1.0})
        self.assertEqual(got["b"], {"n": None, "fun_n": None})

    def test_draft_mapping_is_refused(self):
        self.assertTrue(et.MAPPING.exists())


if __name__ == "__main__":
    unittest.main()
