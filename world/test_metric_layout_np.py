"""The numpy layout gives the pure-Python layout's signatures and pivots, and an equivalent embedding."""
import gzip
import importlib.util
import random
import tempfile
import unittest
from pathlib import Path

try:
    import numpy as np
except ImportError:          # numpy is only needed for the whole-library maps
    np = None

HERE = Path(__file__).parent


def _load(name):
    spec = importlib.util.spec_from_file_location(name, HERE / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _world(n=400, seed=5):
    rnd = random.Random(seed)
    names = [f"P{i:04d}" for i in range(n)]
    ranks, down = {}, {}
    for i, p in enumerate(names):
        sup = set(rnd.sample(names[:i], min(i, rnd.randint(0, 4)))) if i else set()
        down[p] = sup
        ranks[p] = 1 + max((ranks[q] for q in sup), default=-1)
    return names, ranks, down


@unittest.skipIf(np is None, "numpy not installed")
class NumpyLayoutTest(unittest.TestCase):
    def setUp(self):
        self.ml = _load("metric_layout")
        self.mn = _load("metric_layout_np")
        self.names, self.ranks, self.down = _world()
        self.tmp = tempfile.TemporaryDirectory()
        d = Path(self.tmp.name)
        with gzip.open(d / "r.tsv.gz", "wt", encoding="utf-8") as f:
            for p in self.names:
                f.write(f"{p}\t{self.ranks[p]}\t\n")
        with gzip.open(d / "e.tsv.gz", "wt", encoding="utf-8") as f:
            for p in self.names:
                f.write("\t".join([p, *sorted(self.down[p])]) + "\n")
        self.dir = d

    def tearDown(self):
        self.tmp.cleanup()

    def _numpy_sig(self):
        mn = self.mn
        names, ranks = mn.load_ranks(str(self.dir / "r.tsv.gz"))
        order, ranks = mn.canonical(names, ranks)
        pos = {p: i for i, p in enumerate(order)}
        indptr, indices, stats = mn.load_edges(str(self.dir / "e.tsv.gz"), pos, ranks)
        sig = mn.own_hashes(order, workers=1)
        old = mn.BATCH_EDGES
        mn.BATCH_EDGES = 7            # force many small batches
        try:
            mn.propagate(sig, ranks, indptr, indices)
        finally:
            mn.BATCH_EDGES = old
        return order, sig, stats

    def test_signatures_equal_pure_python(self):
        order, sig, stats = self._numpy_sig()
        self.assertEqual(order, self.ml.canonical_order(self.ranks))
        self.assertEqual(stats["skipped_not_lower"], 0)
        ref = self.ml.minhash_signatures(self.down, self.ranks)
        for i, p in enumerate(order):
            self.assertEqual([int(v) for v in sig[i]], ref[p], p)

    def test_pivots_and_embedding_match(self):
        order, sig, _ = self._numpy_sig()
        piv, cols = self.mn.choose_pivots(sig, 20, start=len(order) - 1)
        ref = self.ml.minhash_signatures(self.down, self.ranks)
        n = len(order)
        row = lambda i: [self.ml.minhash_distance(ref[order[i]], ref[order[j]]) for j in range(n)]
        self.assertEqual(piv, self.ml.choose_pivots(row, n, 20, start=n - 1))
        axes, _ = self.mn.pivot_mds(cols)
        ref_axes = self.ml.pivot_mds([row(j) for j in piv])
        for a, b in zip(axes, ref_axes):
            self.assertLess(max(abs(x - y) for x, y in zip(a, b)), 1e-6)

    def test_run_writes_layout(self):
        s = self.mn.run(str(self.dir / "r.tsv.gz"), str(self.dir / "e.tsv.gz"), str(self.dir / "w"), pivots=10,
                        workers=1)
        self.assertEqual(s["places"], len(self.names))
        with gzip.open(self.dir / "w-layout.tsv.gz", "rt", encoding="utf-8") as f:
            self.assertEqual(sum(1 for _ in f), len(self.names))


if __name__ == "__main__":
    unittest.main()
