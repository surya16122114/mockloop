import json
import random
from dataclasses import dataclass
from pathlib import Path

DATA_PATH = Path(__file__).parent.parent / "data" / "questions.json"
CONCEPTS_PATH = Path(__file__).parent.parent / "data" / "concepts.json"


@dataclass(frozen=True)
class Question:
    id: str
    title: str
    topic: str
    difficulty: str
    spoken_prompt: str
    canonical_approaches: list[str]
    hint_ladder: list[str]
    follow_ups: list[str]


def load_bank() -> list[Question]:
    raw = json.loads(DATA_PATH.read_text())
    return [Question(**q) for q in raw]


def pick_question(seen_ids: set[str] | None = None) -> Question:
    """ID-based no-repeat for v0. M1 replaces this with pgvector semantic
    dedup so paraphrased duplicates are also excluded."""
    bank = load_bank()
    fresh = [q for q in bank if not seen_ids or q.id not in seen_ids]
    return random.choice(fresh or bank)


@dataclass(frozen=True)
class Concept:
    id: str
    topic: str
    question: str
    ideal_points: list[str]


def pick_concepts(n: int = 6) -> list[Concept]:
    bank = [Concept(**c) for c in json.loads(CONCEPTS_PATH.read_text())]
    return random.sample(bank, min(n, len(bank)))


DESIGNS_PATH = Path(__file__).parent.parent / "data" / "designs.json"


@dataclass(frozen=True)
class Design:
    id: str
    title: str
    spoken_prompt: str
    probe_points: list[str]


def pick_design() -> Design:
    bank = [Design(**d) for d in json.loads(DESIGNS_PATH.read_text())]
    return random.choice(bank)
