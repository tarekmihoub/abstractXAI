"""Convert enriched detections into Prolog ground facts.

The base knowledge base (traffic_light.pl) expects these facts:
  - traffic_light(red|amber|green)
  - intention(forward|left|right)
  - pedestrian_ahead(yes|no)
  - pedestrian_to_the_left(yes|no)
  - pedestrian_to_the_right(yes|no)
  - bicycle_ahead(yes|no)
  - bicycle_to_the_left(yes|no)
  - bicycle_to_the_right(yes|no)
  - oncoming_vehicle(yes|no)

Each fact's provenance (the detection(s) that produced it) is kept in a
sidecar dict so the explanation tree can trace every base fact back to a
specific image / bbox / confidence.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

from .explanations import DetectionExplanation


# All base fact predicates emitted every query. Each starts at the default
# negative/unknown value; detections flip them to the positive branch.
DEFAULT_FACTS: dict[str, str] = {
    "pedestrian_ahead": "no",
    "pedestrian_to_the_left": "no",
    "pedestrian_to_the_right": "no",
    "bicycle_ahead": "no",
    "bicycle_to_the_left": "no",
    "bicycle_to_the_right": "no",
    "oncoming_vehicle": "no",
}

# How a detection's source_folder + canonical category maps to a fact.
FOLDER_TO_POSITION = {
    "forward": "ahead",
    "left": "to_the_left",
    "right": "to_the_right",
}


@dataclass
class FactSet:
    """Prolog facts plus provenance back to the detection that produced them."""

    text: str
    provenance: dict[str, list[DetectionExplanation]]

    def as_prolog(self) -> str:
        return self.text


def _canonical_category(label: str, aliases: dict[str, list[str]]) -> str | None:
    """Reverse-lookup: which canonical category does this detector label belong to?"""
    label_lower = label.lower()
    for canon, alist in aliases.items():
        if label_lower in {a.lower() for a in alist}:
            return canon
    return None


def _above_threshold(
    detections: Iterable[DetectionExplanation], threshold: float
) -> list[DetectionExplanation]:
    return [d for d in detections if d.confidence >= threshold]


def detections_to_facts(
    traffic_light_color: str | None,
    intention: str,
    aux_detections: list[DetectionExplanation],
    aliases: dict[str, list[str]],
    confidence_threshold: float = 0.10,
    tl_detection: DetectionExplanation | None = None,
) -> FactSet:
    """Reduce detections to the 9 base Prolog facts the knowledge base expects.

    Classification rules:
      - A `pedestrian` detection in folder X → pedestrian_<position(X)>(yes).
      - A `bicycle` detection in folder X   → bicycle_<position(X)>(yes).
      - A `vehicle` detection in the `forward` folder → oncoming_vehicle(yes).
        (In the simplified 3-folder dataset, cars seen looking straight
        ahead represent oncoming traffic for a left-turn risk check.)
    """

    lines: list[str] = []
    provenance: dict[str, list[DetectionExplanation]] = {}
    seen_positive: set[str] = set()

    # Traffic light.
    if traffic_light_color in ("red", "amber", "green"):
        lines.append(f"traffic_light({traffic_light_color}).")
        if tl_detection is not None:
            provenance["traffic_light"] = [tl_detection]

    # Intention — passed straight through (forward/left/right already match
    # the predicate atoms used by the Prolog base file).
    lines.append(f"intention({intention}).")

    # Categorise each detection by (canonical category, source folder).
    for d in _above_threshold(aux_detections, confidence_threshold):
        folder = d.extra.get("source_folder")
        if folder not in FOLDER_TO_POSITION:
            continue
        category = _canonical_category(d.object, aliases)
        if category is None:
            continue

        if category == "pedestrian":
            fact = f"pedestrian_{FOLDER_TO_POSITION[folder]}"
        elif category == "bicycle":
            fact = f"bicycle_{FOLDER_TO_POSITION[folder]}"
        elif category == "vehicle" and folder == "forward":
            fact = "oncoming_vehicle"
        else:
            continue

        provenance.setdefault(fact, []).append(d)
        seen_positive.add(fact)

    # Emit (yes) for every fact with provenance, (no) for the rest.
    for fact, default in DEFAULT_FACTS.items():
        value = "yes" if fact in seen_positive else default
        lines.append(f"{fact}({value}).")

    text = "\n".join(lines) + "\n"
    return FactSet(text=text, provenance=provenance)
