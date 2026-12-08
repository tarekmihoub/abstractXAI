"""Multi-level abstraction explanation tree.

The tree weaves together three artefacts into a single traceable structure:
  - Prolog derivation graph (`why_*` predicates asserted by add_explanation/3)
  - Detection provenance (which detection produced each base fact)
  - User-supplied intention

Each node carries an abstraction level. Walking from root to leaf moves from
the most abstract concept (the top-level recommendation) through
intermediate derived predicates (wait_for_forward, risk_ahead, …) down to
base facts (pedestrian_ahead(yes)) and finally to concrete visual evidence
(the YOLO detection: image + bbox + confidence + ODAM heatmap).

This mirrors the "different levels of abstraction in the generated
explanations" requirement from traffic_light.pl's redesign.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from .explanations import DetectionExplanation
from .fact_mapping import FactSet


# Which predicate names correspond to raw base facts emitted by Python.
BASE_FACT_PREDICATES = {
    "traffic_light",
    "intention",
    "pedestrian_ahead",
    "pedestrian_to_the_left",
    "pedestrian_to_the_right",
    "bicycle_ahead",
    "bicycle_to_the_left",
    "bicycle_to_the_right",
    "oncoming_vehicle",
}

# Human-readable names per abstraction level (depth in the tree).
LEVEL_NAMES = {
    0: "Recommendation",
    1: "Rule conditions",
    2: "Derived predicates",
    3: "Base facts",
    4: "Detection evidence",
    5: "Visual evidence",
}


@dataclass
class TraceNode:
    level: int
    kind: str           # recommendation | derived | base_fact | intention | negation | unresolved
    predicate: str
    value: str
    text: str           # Original Prolog term like "pedestrian_ahead(yes)"
    rule_body: list[str] = field(default_factory=list)
    children: list["TraceNode"] = field(default_factory=list)
    detections: list[dict] = field(default_factory=list)
    note: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "level": self.level,
            "level_name": LEVEL_NAMES.get(self.level, f"Level {self.level}"),
            "kind": self.kind,
            "predicate": self.predicate,
            "value": self.value,
            "text": self.text,
            "rule_body": list(self.rule_body),
            "detections": list(self.detections),
            "note": self.note,
            "children": [c.to_dict() for c in self.children],
        }


@dataclass
class ExplanationTree:
    recommendation: str
    root: TraceNode
    facts: str = ""
    raw_prolog_stdout: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "recommendation": self.recommendation,
            "facts": self.facts,
            "raw_prolog_stdout": self.raw_prolog_stdout,
            "root": self.root.to_dict(),
        }

    def to_markdown(self) -> str:
        out: list[str] = []
        out.append(f"**Recommendation:** `{self.recommendation.upper()}`")
        out.append("")
        _render_md(self.root, indent=0, out=out)
        return "\n".join(out)


_PRED_RE = re.compile(r"^([a-z_][\w]*)\((.+)\)$", re.S)


def _parse_predicate_text(text: str) -> tuple[str, str]:
    """"pedestrian_ahead(yes)" -> ("pedestrian_ahead", "yes")."""
    m = _PRED_RE.match(text.strip())
    if m:
        return m.group(1), m.group(2).strip()
    return text.strip(), ""


def build_tree(
    recommendation: str,
    why_graph: dict[str, list[list[str]]],
    fact_set: FactSet,
    raw_stdout: str = "",
) -> ExplanationTree:
    """Build the hierarchical ExplanationTree from the Prolog why_* graph."""

    if recommendation == "none":
        root = TraceNode(
            level=0,
            kind="recommendation",
            predicate="recommendation",
            value="none",
            text="recommendation(none)",
            note="No Prolog rule fired. Check that detections produced the "
                 "expected base facts and that traffic_light was set.",
        )
        return ExplanationTree(
            recommendation=recommendation,
            root=root,
            facts=fact_set.text,
            raw_prolog_stdout=raw_stdout,
        )

    top_key = f"why_recommendation_{recommendation}"
    top_bodies = why_graph.get(top_key, [])
    top_body = top_bodies[0] if top_bodies else []

    root = TraceNode(
        level=0,
        kind="recommendation",
        predicate="recommendation",
        value=recommendation,
        text=f"recommendation({recommendation})",
        rule_body=list(top_body),
    )
    for cond in top_body:
        root.children.append(
            _build_node(cond, level=1, why_graph=why_graph, provenance=fact_set.provenance)
        )

    return ExplanationTree(
        recommendation=recommendation,
        root=root,
        facts=fact_set.text,
        raw_prolog_stdout=raw_stdout,
    )


def _build_node(
    cond: str,
    level: int,
    why_graph: dict[str, list[list[str]]],
    provenance: dict[str, list[DetectionExplanation]],
    visited: tuple[str, ...] = (),
) -> TraceNode:
    cond = cond.strip()

    # Negation-as-failure wrapper: `not(risk_ahead(yes))`.
    if cond.startswith("not(") and cond.endswith(")"):
        inner = cond[4:-1].strip()
        inner_pred, inner_val = _parse_predicate_text(inner)
        # Only add a child to explain WHY the inner failed when we have a
        # positive derivation path to show would-be alternatives.
        node = TraceNode(
            level=level,
            kind="negation",
            predicate="not",
            value=inner,
            text=cond,
            rule_body=[inner],
            note=(
                f"True by negation-as-failure: `{inner}` could not be proved "
                "from the current facts."
            ),
        )
        # Show the underlying facts we checked, so the negation isn't a black box.
        if inner_pred == "risk_ahead":
            # Point at the base facts the risk_ahead rules examine.
            for base in ("pedestrian_ahead", "bicycle_ahead"):
                node.children.append(
                    _build_node(f"{base}(no)", level + 1, why_graph, provenance, visited)
                )
        elif inner_pred == "risk_turn_left":
            for base in ("pedestrian_to_the_left", "bicycle_to_the_left", "oncoming_vehicle"):
                node.children.append(
                    _build_node(f"{base}(no)", level + 1, why_graph, provenance, visited)
                )
        elif inner_pred == "risk_turn_right":
            for base in ("pedestrian_to_the_right", "bicycle_to_the_right"):
                node.children.append(
                    _build_node(f"{base}(no)", level + 1, why_graph, provenance, visited)
                )
        return node

    pred, val = _parse_predicate_text(cond)

    # Protect against cycles (shouldn't happen for this KB but be safe).
    key = f"{pred}({val})"
    if key in visited:
        return TraceNode(
            level=level, kind="unresolved", predicate=pred, value=val, text=cond,
            note="cycle detected; stopping descent",
        )

    # Intention is special: not a Prolog derivation, not a detection.
    if pred == "intention":
        return TraceNode(
            level=level,
            kind="intention",
            predicate=pred,
            value=val,
            text=cond,
            note=f"User-supplied driver intention: {val}",
        )

    # Try the Prolog why_* graph first — if this condition was itself
    # derived from a rule, descend into the rule's body.
    why_key = f"why_{pred}_{val}"
    bodies = why_graph.get(why_key, [])
    if bodies:
        body = bodies[0]
        node = TraceNode(
            level=level,
            kind="derived",
            predicate=pred,
            value=val,
            text=cond,
            rule_body=list(body),
        )
        new_visited = visited + (key,)
        for sub in body:
            node.children.append(
                _build_node(sub, level + 1, why_graph, provenance, new_visited)
            )
        return node

    # Otherwise this is a base fact. Attach detection evidence if any.
    prov = provenance.get(pred, [])
    if pred in BASE_FACT_PREDICATES or prov:
        kind = "base_fact"
        node = TraceNode(
            level=level,
            kind=kind,
            predicate=pred,
            value=val,
            text=cond,
            detections=[d.to_dict() for d in prov],
        )
        if val == "no" and not prov:
            node.note = (
                "Default negative — no positive detection was made in the "
                "relevant folder, so Prolog receives this as `no`."
            )
        elif val in ("yes", "red", "amber", "green") and not prov:
            node.note = "No provenance recorded (base fact asserted directly)."
        return node

    # Unknown predicate — flag but keep going.
    return TraceNode(
        level=level,
        kind="unresolved",
        predicate=pred,
        value=val,
        text=cond,
        note="no rule derivation and no detection provenance found",
    )


# --- markdown renderer -----------------------------------------------------

_KIND_MARK = {
    "recommendation": "RECOMMENDATION",
    "derived": "RULE",
    "base_fact": "FACT",
    "intention": "INPUT",
    "negation": "NEGATION",
    "unresolved": "UNRESOLVED",
}


def _render_md(node: TraceNode, indent: int, out: list[str]) -> None:
    pad = "  " * indent
    marker = _KIND_MARK.get(node.kind, node.kind.upper())
    out.append(f"{pad}- [{marker}] `{node.text}`")
    if node.rule_body and node.kind != "negation":
        body_str = ", ".join(f"`{c}`" for c in node.rule_body)
        out.append(f"{pad}  _rule body:_ {body_str}")
    if node.note:
        out.append(f"{pad}  _{node.note}_")
    for d in node.detections:
        conf = d.get("confidence", 0.0)
        img = d.get("image", "?")
        out.append(f"{pad}  - DETECTION: **{d.get('object')}** conf=`{conf:.2f}` img=`{img}`")
        ex = d.get("explanation", {})
        bbox = ex.get("bbox")
        if bbox:
            out.append(f"{pad}    bbox: `{bbox}`")
        if ex.get("visual"):
            out.append(f"{pad}    visual: `{ex['visual']}`")
    for ch in node.children:
        _render_md(ch, indent + 1, out)
