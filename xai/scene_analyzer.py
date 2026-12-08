"""Scene analyzer: orchestrates per-folder detection runs by driver intention.

Four-folder dataset model:
  - `main_traffic_light/` — dedicated close-ups of the controlling signal.
    Analysed by the TrafficLightDetector (COCO YOLOv8 class 9 + vertical-
    thirds HSV color classifier).
  - `forward/` — image used for ALL intentions. Yields pedestrians ahead,
    bicycles ahead, and (for left turns) oncoming vehicles.
  - `left/`    — only analysed when intention is `left`. Pedestrians and
    bicycles on the left side.
  - `right/`   — only analysed when intention is `right`. Pedestrians and
    bicycles on the right side.
"""

from __future__ import annotations

import logging
import random
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from . import PROJECT_ROOT
from .detector import RawDetection, YoloWorldDetector, save_image
from .explanations import DetectionExplanation, build_explanation
from .traffic_light_model import TrafficLightDetector, traffic_light_odam

log = logging.getLogger(__name__)

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}


@dataclass
class SceneAnalysis:
    intention: str
    main_image: str
    traffic_light_color: str
    traffic_light_detection: DetectionExplanation | None
    aux_detections: list[DetectionExplanation] = field(default_factory=list)
    folders_analyzed: list[str] = field(default_factory=list)
    folder_images: dict[str, str] = field(default_factory=dict)

    def all_detections(self) -> list[DetectionExplanation]:
        out: list[DetectionExplanation] = []
        if self.traffic_light_detection is not None:
            out.append(self.traffic_light_detection)
        out.extend(self.aux_detections)
        return out


def load_config(path: Path | None = None) -> dict[str, Any]:
    cfg_path = Path(path) if path else PROJECT_ROOT / "config.yaml"
    return yaml.safe_load(cfg_path.read_text(encoding="utf-8"))


def pick_random_image(folder: Path, rng: random.Random | None = None) -> Path | None:
    rng = rng or random
    candidates = [p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in IMAGE_EXTS]
    if not candidates:
        return None
    return rng.choice(candidates)


class SceneAnalyzer:
    def __init__(
        self,
        cfg: dict[str, Any],
        detector: YoloWorldDetector | None = None,
        tl_detector: TrafficLightDetector | None = None,
    ):
        self.cfg = cfg
        self.dataset_dir = PROJECT_ROOT / cfg["paths"]["dataset_dir"]
        self.output_dir = PROJECT_ROOT / cfg["paths"]["output_dir"]
        self.output_dir.mkdir(parents=True, exist_ok=True)
        mcfg = cfg["model"]
        self.detector = detector or YoloWorldDetector(
            weights=mcfg["weights"],
            device=mcfg["device"],
            imgsz=mcfg.get("image_size", 640),
            conf=mcfg.get("confidence_threshold", 0.1),
            iou=mcfg.get("iou_threshold", 0.45),
        )
        tl_cfg = mcfg.get("traffic_light", {})
        self.tl_detector = tl_detector or TrafficLightDetector(
            weights=tl_cfg.get("weights", "yolov8s.pt"),
            device=tl_cfg.get("device", mcfg["device"]),
            conf=tl_cfg.get("confidence_threshold", 0.10),
            iou=tl_cfg.get("iou_threshold", 0.45),
            imgsz=tl_cfg.get("image_size", mcfg.get("image_size", 640)),
        )

    # ---- main traffic light (signal) ----------------------------------

    def _analyze_main_traffic_light(
        self, rng: random.Random | None = None
    ) -> tuple[str, str, DetectionExplanation | None]:
        folder = self.dataset_dir / "main_traffic_light"
        if not folder.exists():
            raise FileNotFoundError(f"missing folder: {folder}")
        img_path = pick_random_image(folder, rng)
        if img_path is None:
            raise FileNotFoundError(
                f"no images in {folder}. Run tools/download_real_dataset.py "
                "or add your own signal images."
            )
        rel_path = str(img_path.relative_to(PROJECT_ROOT)).replace("\\", "/")

        image, tl_det = self.tl_detector.detect(str(img_path))
        color = "unknown"
        tl_explanation: DetectionExplanation | None = None
        if tl_det is None:
            log.info("main_traffic_light: no signal detected in %s", img_path.name)
            return rel_path, color, None

        color = tl_det.color
        annot_raw = RawDetection(
            label=f"traffic_light_{color}" if color != "unknown" else "traffic_light",
            confidence=tl_det.detection_confidence,
            bbox=tl_det.bbox,
            prompt_index=0,
        )
        annotated = self.detector.annotate(image, [annot_raw], color_override=color)
        odam = traffic_light_odam(image, tl_det)
        ann_path = save_image(self.output_dir / f"{img_path.stem}_tl_ann.png", annotated)
        odam_path = save_image(self.output_dir / f"{img_path.stem}_tl_odam.png", odam)
        hint = (
            f"The {color} signal is illuminated, indicating "
            + {
                "red": "a mandatory stop condition.",
                "amber": "a cautionary slow-down / prepare-to-stop condition.",
                "green": "proceed-if-safe.",
            }.get(color, "an unclear condition.")
        )
        tl_explanation = build_explanation(
            object_name=f"traffic_light_{color}" if color != "unknown" else "traffic_light",
            confidence=tl_det.detection_confidence,
            bbox=tl_det.bbox,
            image=rel_path,
            evidence=tl_det.evidence,
            visual_path=str(Path(odam_path).relative_to(PROJECT_ROOT)).replace("\\", "/"),
            extra={
                "annotated": str(Path(ann_path).relative_to(PROJECT_ROOT)).replace("\\", "/"),
                "color": color,
                "color_confidence": tl_det.color_confidence,
                "third_scores": tl_det.third_scores,
                "source_folder": "main_traffic_light",
                "detector": "coco_yolov8",
                "role": "traffic_light",
            },
            extra_hint=hint,
        )
        log.info("main_traffic_light: color=%s conf=%.2f", color, tl_det.detection_confidence)
        return rel_path, color, tl_explanation

    # ---- risk folders (forward / left / right) ------------------------

    def _analyze_risk_folder(
        self, folder_name: str, rng: random.Random | None = None
    ) -> tuple[str | None, list[DetectionExplanation]]:
        folder = self.dataset_dir / folder_name
        if not folder.exists():
            log.warning("folder missing, skipping: %s", folder)
            return (None, [])
        img_path = pick_random_image(folder, rng)
        if img_path is None:
            log.warning("no images in %s", folder)
            return (None, [])

        prompts = self.cfg["prompts"].get(folder_name, [])
        if not prompts:
            return (str(img_path.relative_to(PROJECT_ROOT)).replace("\\", "/"), [])

        image, raw_detections = self.detector.detect(str(img_path), prompts)
        log.info("%s: %d detections for %s", folder_name, len(raw_detections), img_path.name)
        rel_path = str(img_path.relative_to(PROJECT_ROOT)).replace("\\", "/")

        if raw_detections:
            annotated = self.detector.annotate(image, raw_detections)
            save_image(self.output_dir / f"{img_path.stem}_{folder_name}_ann.png", annotated)

        explanations: list[DetectionExplanation] = []
        for i, det in enumerate(raw_detections):
            odam = self.detector.odam_like_heatmap(image, det)
            odam_path = save_image(
                self.output_dir / f"{img_path.stem}_{folder_name}_det{i}_odam.png", odam
            )
            evidence = [
                f"YOLO-World matched class prompt '{det.label}'",
                f"bbox size: {det.bbox[2]-det.bbox[0]}x{det.bbox[3]-det.bbox[1]} px",
                f"located at ({det.bbox[0]},{det.bbox[1]})-({det.bbox[2]},{det.bbox[3]})",
            ]
            explanations.append(
                build_explanation(
                    object_name=det.label,
                    confidence=det.confidence,
                    bbox=det.bbox,
                    image=rel_path,
                    evidence=evidence,
                    visual_path=str(Path(odam_path).relative_to(PROJECT_ROOT)).replace("\\", "/"),
                    extra={"source_folder": folder_name, "detector": "yolo_world"},
                )
            )
        return (rel_path, explanations)

    # ---- run all --------------------------------------------------------

    def run(self, intention: str, seed: int | None = None) -> SceneAnalysis:
        rng = random.Random(seed) if seed is not None else random

        # Signal from main_traffic_light.
        tl_img, color, tl_exp = self._analyze_main_traffic_light(rng)

        folders_analyzed = ["main_traffic_light"]
        folder_images: dict[str, str] = {"main_traffic_light": tl_img}
        aux_detections: list[DetectionExplanation] = []

        # Auxiliary risk folders per intention policy. `forward` is in every
        # policy because ahead-risks are always relevant.
        policy = self.cfg["intention_policy"].get(intention, [])
        for folder in policy:
            img_rel, dets = self._analyze_risk_folder(folder, rng)
            if img_rel:
                folder_images[folder] = img_rel
                folders_analyzed.append(folder)
            aux_detections.extend(dets)

        return SceneAnalysis(
            intention=intention,
            main_image=tl_img,
            traffic_light_color=color,
            traffic_light_detection=tl_exp,
            aux_detections=aux_detections,
            folders_analyzed=folders_analyzed,
            folder_images=folder_images,
        )
