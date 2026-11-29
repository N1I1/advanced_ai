import unittest
from collections import Counter
from pathlib import Path

from src.data_processing.common import read
from src.review_system.offline_ablation import pool_indices


class ReplayAblationTests(unittest.TestCase):
    def setUp(self):
        self.rows = [{"data_source": name} for name in ["history"] * 784 + ["v3"] * 198]

    def test_fifo_preserves_archived_order_and_evicts(self):
        sample = pool_indices(self.rows, {"capacity": 256, "retention": "fifo"}, 42)
        self.assertEqual(sample, list(range(726, 982)))
        full = pool_indices(self.rows, {"capacity": 10000, "retention": "fifo"}, 45)
        self.assertEqual(full, list(range(982)))

    def test_source_mix_is_seeded_without_replacement(self):
        group = {"capacity": 256, "retention": "source_stratified"}
        sample = pool_indices(self.rows, group, 42)
        self.assertEqual(sample, sorted(set(sample)))
        self.assertEqual(sample, pool_indices(self.rows, group, 42))
        self.assertNotEqual(sample, pool_indices(self.rows, group, 43))
        counts = Counter(self.rows[i]["data_source"] for i in sample)
        self.assertEqual(counts, {"history": 204, "v3": 52})

    def test_grid_extends_original_fifo_controls_without_repeating_cells(self):
        old = read(Path("configs/offline-ablation-v5.json"))
        grid = read(Path("configs/offline-ablation-grid.json"))
        self.assertEqual(old["seeds"], grid["seeds"])
        fifo = [
            (min(g["capacity"], 982), g["sync"])
            for config in (old, grid)
            for g in config["groups"].values()
            if g["retention"] == "fifo"
        ]
        expected = [(n, s) for n in [128, 256, 512, 768, 982] for s in [1, 10, 25, 50, 100, 250, 500]]
        self.assertCountEqual(fifo, expected)
        mixed = [
            (g["capacity"], g["sync"])
            for g in grid["groups"].values()
            if g["retention"] == "source_stratified"
        ]
        self.assertCountEqual(mixed, [(n, 100) for n in [128, 256, 512, 768]])
