"""CLI entry point for the explainable traffic-scene decision pipeline."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import logging
import sys
from pathlib import Path

from xai import PROJECT_ROOT
from xai.explanations import _asdict_default
from xai.fact_mapping import detections_to_facts
from xai.prolog_bridge import PrologBridge
from xai.scene_analyzer import SceneAnalyzer, load_config
from xai.trace import build_tree


def run_pipeline(intention: str, seed: int | None = None, cfg=None) -> dict:
    cfg = cfg or load_config()

    analyzer = SceneAnalyzer(cfg)
    scene = analyzer.run(intention, seed=seed)

    fact_set = detections_to_facts(
        traffic_light_color=scene.traffic_light_color,
        intention=intention,
        aux_detections=scene.aux_detections,
        aliases=cfg["class_aliases"],
        confidence_threshold=cfg["model"]["confidence_threshold"],
        tl_detection=scene.traffic_light_detection,
    )

    paths = cfg["paths"]
    bridge = PrologBridge(
        swipl_exe=paths["swipl_executable"],
        base_rules=PROJECT_ROOT / paths["prolog_base_rules"],
        expanded_rules=PROJECT_ROOT / paths["prolog_expanded_rules"],
        predicates_file=PROJECT_ROOT / paths["prolog_predicates"],
        runtime_facts=PROJECT_ROOT / paths["prolog_runtime_facts"],
        closures_file=PROJECT_ROOT / paths["prolog_closures"],
    )
    bridge.regenerate_expanded_rules()
    result = bridge.query(fact_set.as_prolog())

    tree = build_tree(
        recommendation=result.recommendation,
        why_graph=result.why_graph,
        fact_set=fact_set,
        raw_stdout=result.raw_stdout,
    )

    return {
        "intention": intention,
        "scene": {
            "main_image": scene.main_image,
            "traffic_light_color": scene.traffic_light_color,
            "folders_analyzed": scene.folders_analyzed,
            "folder_images": scene.folder_images,
        },
        "detections": [d.to_dict() for d in scene.all_detections()],
        "facts": fact_set.text,
        "prolog": {
            "recommendation": result.recommendation,
            "why_atoms": result.why_atoms,
            "why_graph": result.why_graph,
            "raw_stdout": result.raw_stdout,
            "raw_stderr": result.raw_stderr,
        },
        "trace": tree.to_dict(),
        "trace_markdown": tree.to_markdown(),
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="Explainable traffic-scene recommender.")
    ap.add_argument("--intention", choices=["forward", "left", "right"], default="forward")
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args()

    logging.basicConfig(
        level=logging.WARNING if args.quiet else logging.INFO,
        format="%(levelname)s %(name)s: %(message)s",
    )

    report = run_pipeline(args.intention, args.seed)

    out_dir = PROJECT_ROOT / "outputs"
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = dt.datetime.now().strftime("%Y%m%d_%H%M%S")
    json_path = out_dir / f"trace_{args.intention}_{stamp}.json"
    json_path.write_text(
        json.dumps(report, indent=2, default=_asdict_default),
        encoding="utf-8",
    )

    print()
    print("=" * 72)
    print(report["trace_markdown"])
    print("=" * 72)
    print(f"Full trace JSON: {json_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
