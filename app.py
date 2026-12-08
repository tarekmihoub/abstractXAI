"""Streamlit UI for the explainable traffic-scene recommender.

Four panels:
  1. Visual — signal image + annotated images per risk folder
  2. Detections — object list with evidence + ODAM-style heatmaps
  3. Prolog Reasoning — facts, fired rule, why_* graph
  4. Multi-level Abstraction Tree — recursive collapsible explanation tree
     from recommendation → derived predicates → base facts → detections
"""

from __future__ import annotations

import json
from pathlib import Path

import streamlit as st

from main import run_pipeline
from xai import PROJECT_ROOT
from xai.explanations import _asdict_default
from xai.scene_analyzer import load_config
from xai.trace import LEVEL_NAMES

st.set_page_config(page_title="Explainable Traffic-Scene Decider", layout="wide")

st.title("Explainable Traffic-Scene Decision System")
st.caption(
    "YOLO-World + dedicated signal detector → Prolog reasoning → "
    "hierarchical multi-level abstraction tree with full image-level "
    "traceability."
)


# --- Sidebar ---------------------------------------------------------------

with st.sidebar:
    st.header("Controls")
    intention = st.selectbox(
        "Driver intention",
        options=["forward", "left", "right"],
        index=0,
    )
    seed_input = st.text_input(
        "Random seed (optional)",
        value="",
        help="Fix for reproducible image selection across runs.",
    )
    run_button = st.button("Run pipeline", type="primary", use_container_width=True)

    st.divider()
    st.subheader("Config")
    cfg = load_config()
    st.json(cfg, expanded=False)


# --- Pipeline runner --------------------------------------------------------

def _resolve_path(rel_or_abs: str) -> Path:
    p = Path(rel_or_abs)
    return p if p.is_absolute() else PROJECT_ROOT / rel_or_abs


def _run(intention: str, seed: str) -> dict:
    seed_val = int(seed) if seed.strip().isdigit() else None
    return run_pipeline(intention, seed=seed_val)


# --- Main area -------------------------------------------------------------

if not run_button and "report" not in st.session_state:
    st.info(
        "Choose an intention in the sidebar and click **Run pipeline** to begin."
    )
    st.stop()

if run_button:
    with st.spinner("Running YOLO-World + Prolog reasoning..."):
        try:
            report = _run(intention, seed_input)
        except Exception as exc:
            st.error(f"Pipeline failed: {exc}")
            st.exception(exc)
            st.stop()
    st.session_state["report"] = report
else:
    report = st.session_state["report"]

rec = report["prolog"]["recommendation"].upper()
COLOR_FOR_REC = {
    "STOP": "red",
    "GO": "green",
    "WAIT_THEN_GO": "orange",
    "WAIT_PROCEED_THEN_GO": "violet",
    "WAIT_PROCEED_WAIT_THEN_GO": "violet",
    "NONE": "gray",
}
color = COLOR_FOR_REC.get(rec, "gray")
st.markdown(
    f"## Recommendation: :{color}[**{rec}**]  "
    f"(intention = `{report['intention']}`, "
    f"traffic light = `{report['scene']['traffic_light_color']}`)"
)

tab_visual, tab_detection, tab_reasoning, tab_trace = st.tabs(
    [
        "1. Visual",
        "2. Detections",
        "3. Prolog Reasoning",
        "4. Abstraction Tree",
    ]
)


# --- Tab 1: Visual ---------------------------------------------------------

with tab_visual:
    scene = report["scene"]
    st.subheader("Signal image (main_traffic_light)")
    main_path = _resolve_path(scene["main_image"])
    c1, c2 = st.columns(2)
    if main_path.exists():
        c1.image(main_path.as_posix(), caption=f"Original: {scene['main_image']}",
                 width="stretch")
    tl_det = next(
        (d for d in report["detections"]
         if d.get("extra", {}).get("source_folder") == "main_traffic_light"),
        None,
    )
    if tl_det:
        v = tl_det["explanation"].get("visual")
        if v and _resolve_path(v).exists():
            c2.image(
                _resolve_path(v).as_posix(),
                caption=(
                    f"ODAM-style + vertical-thirds "
                    f"({tl_det['object']}, conf={tl_det['confidence']:.2f})"
                ),
                width="stretch",
            )
    else:
        c2.warning("No traffic light detected in the selected main image.")

    st.divider()
    st.subheader("Risk folders analysed for this intention")
    for folder, img_rel in scene["folder_images"].items():
        if folder == "main_traffic_light":
            continue
        st.markdown(f"**{folder}** — `{img_rel}`")
        img_path = _resolve_path(img_rel)
        if img_path.exists():
            st.image(img_path.as_posix(), width=560)
        folder_dets = [d for d in report["detections"]
                       if d.get("extra", {}).get("source_folder") == folder]
        if folder_dets:
            with st.expander(f"Detections in {folder} ({len(folder_dets)})"):
                for d in folder_dets:
                    ex = d["explanation"]
                    cols = st.columns([1, 2])
                    v = ex.get("visual")
                    if v and _resolve_path(v).exists():
                        cols[0].image(_resolve_path(v).as_posix(), width="stretch")
                    cols[1].markdown(
                        f"**{d['object']}** (conf `{d['confidence']:.2f}`)\n"
                        f"- bbox: `{ex['bbox']}`\n"
                        f"- evidence: {'; '.join(ex['evidence'])}"
                    )


# --- Tab 2: Detections -----------------------------------------------------

with tab_detection:
    st.subheader("All detections with explanations")
    if not report["detections"]:
        st.warning("No detections were made.")
    for i, d in enumerate(report["detections"]):
        ex = d["explanation"]
        with st.container(border=True):
            cols = st.columns([1, 2])
            v = ex.get("visual")
            if v and _resolve_path(v).exists():
                cols[0].image(_resolve_path(v).as_posix(), width="stretch")
            else:
                cols[0].write("_no visual_")
            cols[1].markdown(f"### {i+1}. {d['object']}")
            cols[1].markdown(
                f"- **Confidence:** `{d['confidence']:.3f}`\n"
                f"- **Image:** `{d['image']}`\n"
                f"- **Bounding box:** `{ex['bbox']}`\n"
                f"- **Source folder:** `{d.get('extra', {}).get('source_folder', 'n/a')}`\n"
                f"- **Detector:** `{d.get('extra', {}).get('detector', 'n/a')}`\n"
            )
            cols[1].markdown("**Textual explanation:**")
            cols[1].write(ex.get("text") or d.get("text", ""))
            cols[1].markdown("**Evidence:**")
            for e in ex.get("evidence", []):
                cols[1].markdown(f"- {e}")


# --- Tab 3: Prolog Reasoning ----------------------------------------------

with tab_reasoning:
    st.subheader("Prolog facts fed to the knowledge base")
    st.code(report["facts"], language="prolog")

    st.subheader("Top-level rule that fired")
    tree_root = report["trace"]["root"]
    st.code(
        f"{tree_root['text']}  :-  " +
        (", ".join(tree_root["rule_body"]) if tree_root["rule_body"] else "(no body)"),
        language="prolog",
    )
    st.caption(
        "The full derivation chain — including every intermediate predicate "
        "`wait_for_forward`, `risk_ahead`, `risk_changing_direction` and the "
        "base facts underpinning them — is visible in **tab 4**."
    )

    st.subheader("All `why_*` predicates asserted during the derivation")
    graph = report["prolog"].get("why_graph", {})
    if not graph:
        st.info("The query did not populate any why_* predicates.")
    for key in sorted(graph.keys()):
        bodies = graph[key]
        with st.expander(f"`{key}` — {len(bodies)} assertion(s)"):
            for body in bodies:
                st.markdown("- " + ", ".join(f"`{c}`" for c in body))

    with st.expander("Raw swipl stdout"):
        st.code(report["prolog"]["raw_stdout"] or "(empty)")
    stderr = report["prolog"].get("raw_stderr", "")
    if stderr.strip():
        with st.expander("swipl stderr (warnings)"):
            st.code(stderr)


# --- Tab 4: Multi-level Abstraction Tree ------------------------------------

def _kind_badge(kind: str) -> str:
    return {
        "recommendation": "RECOMMENDATION",
        "derived": "DERIVED RULE",
        "base_fact": "BASE FACT",
        "intention": "INPUT",
        "negation": "NEGATION-AS-FAILURE",
        "unresolved": "UNRESOLVED",
    }.get(kind, kind.upper())


def _render_node(node: dict, depth: int = 0) -> None:
    level_name = LEVEL_NAMES.get(node["level"], f"Level {node['level']}")
    badge = _kind_badge(node["kind"])
    label = (
        f"{'│  ' * depth}**{badge}** · _{level_name}_ · `{node['text']}`"
    )
    with st.expander(label, expanded=(depth <= 1)):
        if node["rule_body"] and node["kind"] not in ("negation",):
            st.markdown(
                "**Rule body:** " +
                ", ".join(f"`{c}`" for c in node["rule_body"])
            )
        if node.get("note"):
            st.info(node["note"])

        for d in node["detections"]:
            ex = d.get("explanation", {})
            st.markdown(
                f"**Detection:** `{d['object']}` · conf `{d['confidence']:.3f}` · "
                f"image `{d['image']}`"
            )
            c1, c2 = st.columns([1, 2])
            v = ex.get("visual")
            if v and _resolve_path(v).exists():
                c1.image(_resolve_path(v).as_posix(), width="stretch")
            img_path = _resolve_path(d["image"])
            if img_path.exists():
                c2.image(img_path.as_posix(), width="stretch")
            c2.markdown(f"- **bbox:** `{ex.get('bbox')}`")
            c2.markdown("- **evidence:**")
            for e in ex.get("evidence", []):
                c2.markdown(f"    - {e}")

        for child in node.get("children", []):
            _render_node(child, depth + 1)


with tab_trace:
    st.subheader("Multi-level abstraction explanation tree")
    st.caption(
        "Each node shows the **level of abstraction** (left to right: "
        "recommendation → derived rules → base facts → detections → visuals). "
        "Expand to descend further."
    )
    _render_node(report["trace"]["root"])

    st.divider()
    with st.expander("Raw trace JSON"):
        st.json(report["trace"])

    st.download_button(
        "Download full report JSON",
        data=json.dumps(report, indent=2, default=_asdict_default),
        file_name=f"trace_{report['intention']}.json",
        mime="application/json",
    )
