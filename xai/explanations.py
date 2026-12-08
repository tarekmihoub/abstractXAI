"""Structured explanation objects for detections."""

from __future__ import annotations

from dataclasses import dataclass, field, asdict
from typing import Any


@dataclass
class DetectionExplanation:
    """A single YOLO detection enriched with textual + visual evidence.

    Mirrors the JSON shape required by the project spec.
    """

    object: str
    confidence: float
    image: str
    bbox: list[int]
    evidence: list[str] = field(default_factory=list)
    visual: str | None = None
    text: str = ""
    extra: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "object": self.object,
            "confidence": round(float(self.confidence), 4),
            "image": self.image,
            "explanation": {
                "text": self.text,
                "bbox": self.bbox,
                "evidence": list(self.evidence),
                "visual": self.visual,
            },
            "extra": self.extra,
        }


def compose_text(
    object_name: str,
    confidence: float,
    evidence: list[str],
    image: str,
    extra_hint: str | None = None,
) -> str:
    """Build a human-readable sentence from evidence atoms."""

    hint = f" {extra_hint}" if extra_hint else ""
    evidence_str = ", ".join(evidence) if evidence else "visual match with class prompt"
    return (
        f"{object_name.capitalize()} detected in {image} "
        f"with confidence {confidence:.2f}.{hint} "
        f"Evidence: {evidence_str}."
    )


def build_explanation(
    object_name: str,
    confidence: float,
    bbox: list[int],
    image: str,
    evidence: list[str],
    visual_path: str | None,
    extra: dict[str, Any] | None = None,
    extra_hint: str | None = None,
) -> DetectionExplanation:
    exp = DetectionExplanation(
        object=object_name,
        confidence=float(confidence),
        image=image,
        bbox=[int(v) for v in bbox],
        evidence=list(evidence),
        visual=visual_path,
        text=compose_text(object_name, confidence, evidence, image, extra_hint),
        extra=dict(extra or {}),
    )
    return exp


def _asdict_default(obj: Any) -> Any:
    if hasattr(obj, "to_dict"):
        return obj.to_dict()
    if hasattr(obj, "__dict__"):
        return asdict(obj)
    raise TypeError(f"cannot serialize {type(obj)!r}")
