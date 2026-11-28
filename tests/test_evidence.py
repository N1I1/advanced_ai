import unittest

from src.data_processing.registry import registry
from src.data_processing.relevance import FORMATS, evaluation_rubric, evidence, instruction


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

    def test_every_review_design_uses_english_and_a_word_target(self):
        for topic in registry():
            for facet in topic["subtopics"]:
                for kind in FORMATS:
                    with self.subTest(facet=facet["id"], kind=kind):
                        task = instruction(topic, facet, kind)
                        requirements = task["requirements"]
                        self.assertEqual(requirements["language"], "en")
                        self.assertEqual(
                            (requirements["target_length"], requirements["target_length_unit"]),
                            (1500, "words"),
                        )
                        self.assertIn("1,500 words", task["instruction"])
                        self.assertIn(facet["question"], task["instruction"])
                        self.assertIn(facet["en"], task["focus_points"])
                        for value in [
                            task["instruction"],
                            *task["focus_points"],
                            *task["research_questions"],
                            *evaluation_rubric(facet, kind).values(),
                        ]:
                            self.assertNotRegex(value, r"[\u3400-\u9fff]")
