import unittest

from src.data_processing.relevance import evidence


class EvidenceTest(unittest.TestCase):
    def test_positive_depends_on_instruction(self):
        p = dict(
            title="Iterative retrieval",
            abstract="We introduce iterative retrieval for retrieval augmented generation.",
        )
        r = dict(
            confidence="proposed",
            facet_hits=["iterative retrieval"],
            anchor_hits=["retrieval augmented"],
            topic_id="rag",
        )
        grades = evidence(p, r)
        self.assertEqual(grades["Overview"]["grade"], 3)
        self.assertNotIn("Comparison", grades)
        self.assertFalse(evidence(p, r | {"confidence": "uncertain"}))
