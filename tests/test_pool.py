import unittest

from src.data_processing.pool import apportioned, groups


class PoolTest(unittest.TestCase):
    def test_transitive_groups(self):
        base = dict(title="Original title", doi="doi:10.1/A", abstract=" ".join(f"w{i}" for i in range(150)))
        papers = {
            "a": base,
            "b": base | dict(title="New", doi="https://doi.org/10.1/a", abstract="very different text"),
            "c": base | dict(title="Another", doi=None, abstract=base["abstract"] + " extra"),
        }
        self.assertEqual(set(groups(papers, 0.8).values()), {"a"})
        self.assertEqual(
            apportioned(400, dict(train=0.7, val=0.15, test=0.15)), dict(train=280, val=60, test=60)
        )
