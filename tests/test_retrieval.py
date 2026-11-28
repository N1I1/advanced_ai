import unittest

from src.data_processing.classification import hits
from src.data_processing.registry import registry
from src.data_processing.retrieval import jobs


class RetrievalTest(unittest.TestCase):
    def test_registry_and_phrases(self):
        topics = registry()
        self.assertEqual(sum(len(t["subtopics"]) for t in topics), 80)
        self.assertIn("retrieval augmented", hits("Retrieval-augmented generation", topics[0]))
        self.assertEqual(hits("bragg scattering", dict(keywords=["rag"], aliases=[])), [])
        self.assertEqual(len(jobs(topics[:1])), 9)
