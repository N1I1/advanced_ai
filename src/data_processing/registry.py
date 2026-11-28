"""Load and validate the research taxonomy independently of retrieval."""

from pathlib import Path

from .common import read


def registry(path: Path = Path("configs/topics.json")) -> list[dict]:
    topics = read(path)["topics"]
    nodes = [node for topic in topics for node in [topic, *topic["subtopics"]]]
    ids = {node["id"] for node in nodes}
    if len(ids) != len(nodes):
        raise ValueError("Repeated taxon identifier")
    for node in nodes:
        for key in (
            "zh",
            "en",
            "description",
            "question",
            "keywords",
            "aliases",
            "categories",
            "years",
            "inclusion",
            "exclusion",
            "adjacent",
            "hard_negative_sources",
        ):
            if not node.get(key):
                raise ValueError(f"Missing {key} in {node['id']}")
        if set(node["adjacent"] + node["hard_negative_sources"]) - ids:
            raise ValueError(f"Unknown neighbor of {node['id']}")
    return topics
