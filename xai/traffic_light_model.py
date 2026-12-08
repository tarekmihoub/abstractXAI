"""Dedicated traffic-light detector using COCO-pretrained YOLOv8.

YOLO-World's open-vocabulary prompts ("red traffic light", etc.) are weak
at distinguishing signal color because the prompt text competes with the
visual-concept embedding. A COCO-pretrained YOLOv8 was trained on
thousands of labeled traffic-light instances (class 9) so it localises the
fixture much more reliably; the color is then resolved by a structural
analysis on the cropped bbox.

Color classification uses the physical prior that traffic lights are
always arranged **red on top, amber in the middle, green on the bottom**.
The bbox is split into vertical thirds; for each third we compute the
fraction of pixels whose HSV color + brightness fits the expected band.
The brightest matching third wins.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any

import cv2
import numpy as np

log = logging.getLogger(__name__)

try:
    from ultralytics import YOLO
except Exception as exc:  # pragma: no cover
    YOLO = None
    _IMPORT_ERR = exc
else:
    _IMPORT_ERR = None


COCO_TRAFFIC_LIGHT_CLASS = 9  # "traffic light" in the COCO 80-class vocab

# HSV ranges for the illuminated bulb colors. Saturation / Value thresholds
# are deliberately high so that unlit bulbs (dark red/amber/green housings)
# don't register.
RED_RANGES = [
    ((0, 80, 110), (12, 255, 255)),
    ((165, 80, 110), (180, 255, 255)),
]
AMBER_RANGES = [((12, 80, 130), (35, 255, 255))]
GREEN_RANGES = [((38, 50, 100), (92, 255, 255))]


@dataclass
class TrafficLightDetection:
    bbox: list[int]            # x1, y1, x2, y2
    detection_confidence: float
    color: str                 # red | amber | green | unknown
    color_confidence: float
    evidence: list[str]
    third_scores: dict[str, float]
    orientation: str = "vertical"


class TrafficLightDetector:
    """Wraps a standard COCO-pretrained YOLOv8 model."""

    def __init__(
        self,
        weights: str = "yolov8s.pt",
        device: str = "cpu",
        conf: float = 0.25,
        iou: float = 0.45,
        imgsz: int = 640,
    ):
        if YOLO is None:
            raise RuntimeError(
                f"ultralytics is not importable: {_IMPORT_ERR!r}."
            )
        self.model = YOLO(weights)
        self.device = device
        self.conf = conf
        self.iou = iou
        self.imgsz = imgsz

    def detect(
        self, image_path: str
    ) -> tuple[np.ndarray, TrafficLightDetection | None]:
        image = cv2.imread(image_path)
        if image is None:
            raise FileNotFoundError(f"could not read image: {image_path}")

        results = self.model.predict(
            source=image,
            device=self.device,
            classes=[COCO_TRAFFIC_LIGHT_CLASS],
            conf=self.conf,
            iou=self.iou,
            imgsz=self.imgsz,
            verbose=False,
        )
        if not results:
            return image, None
        r = results[0]
        if r.boxes is None or len(r.boxes) == 0:
            return image, None

        # Largest-area detection above threshold tends to be the "main"
        # traffic light controlling the lane in a cropped controller shot.
        xyxy = r.boxes.xyxy.cpu().numpy().astype(int)
        confs = r.boxes.conf.cpu().numpy()
        areas = (xyxy[:, 2] - xyxy[:, 0]) * (xyxy[:, 3] - xyxy[:, 1])
        # Rank by a combined score: prefer larger and higher-confidence.
        score = confs * np.sqrt(areas)
        best = int(np.argmax(score))
        bbox = xyxy[best].tolist()
        det_conf = float(confs[best])

        color, color_conf, evidence, scores = classify_light_color(image, bbox)
        evidence.insert(
            0,
            f"COCO-YOLOv8 localised traffic light (class 9) at confidence {det_conf:.2f}",
        )
        return image, TrafficLightDetection(
            bbox=bbox,
            detection_confidence=det_conf,
            color=color,
            color_confidence=color_conf,
            evidence=evidence,
            third_scores=scores,
        )


# --- color classifier -------------------------------------------------------

def _mask_pct(region_hsv: np.ndarray, ranges: list[tuple]) -> float:
    if region_hsv.size == 0:
        return 0.0
    mask = np.zeros(region_hsv.shape[:2], dtype=np.uint8)
    for lo, hi in ranges:
        mask = cv2.bitwise_or(mask, cv2.inRange(region_hsv, np.array(lo), np.array(hi)))
    return float(mask.sum()) / 255.0 / mask.size


def _brightness(region_hsv: np.ndarray) -> float:
    if region_hsv.size == 0:
        return 0.0
    v = region_hsv[..., 2]
    return float(v.mean()) / 255.0


def classify_light_color(
    image: np.ndarray, bbox: list[int]
) -> tuple[str, float, list[str], dict[str, float]]:
    """Return (color, confidence, evidence_lines, per_third_scores)."""

    h, w = image.shape[:2]
    x1, y1, x2, y2 = bbox
    x1, y1 = max(0, x1), max(0, y1)
    x2, y2 = min(w, x2), min(h, y2)
    if x2 <= x1 or y2 <= y1:
        return "unknown", 0.0, ["degenerate bbox"], {"red": 0, "amber": 0, "green": 0}

    crop = image[y1:y2, x1:x2]
    hsv = cv2.cvtColor(crop, cv2.COLOR_BGR2HSV)
    ch = hsv.shape[0]
    if ch < 6:
        return "unknown", 0.0, ["bbox too small"], {"red": 0, "amber": 0, "green": 0}

    # Divide into vertical thirds (position prior).
    t1 = ch // 3
    t2 = 2 * ch // 3
    top, mid, bot = hsv[:t1], hsv[t1:t2], hsv[t2:]

    # Position-conditioned score = (fraction of expected-color pixels) *
    # (mean brightness of that third). Both high only when that bulb is lit.
    red_score = _mask_pct(top, RED_RANGES) * _brightness(top)
    amber_score = _mask_pct(mid, AMBER_RANGES) * _brightness(mid)
    green_score = _mask_pct(bot, GREEN_RANGES) * _brightness(bot)

    scores = {"red": red_score, "amber": amber_score, "green": green_score}
    best = max(scores.items(), key=lambda kv: kv[1])
    color_name, color_score = best

    # Degenerate case: no third scored high enough — fall back to whole-bbox hue.
    if color_score < 0.005:
        whole_scores = {
            "red": _mask_pct(hsv, RED_RANGES),
            "amber": _mask_pct(hsv, AMBER_RANGES),
            "green": _mask_pct(hsv, GREEN_RANGES),
        }
        fallback = max(whole_scores.items(), key=lambda kv: kv[1])
        if fallback[1] > 0.0:
            color_name = fallback[0]
            color_score = fallback[1]
            evidence = [
                "no vertical third exceeded the illumination threshold; "
                "fell back to whole-bbox HSV histogram",
                f"whole-bbox fractions: red={whole_scores['red']:.1%} "
                f"amber={whole_scores['amber']:.1%} green={whole_scores['green']:.1%}",
                f"final color: {color_name} (fallback)",
            ]
            return color_name, color_score, evidence, scores
        return "unknown", 0.0, ["no color signal above noise floor"], scores

    # Confidence: normalise against the sum (how dominant the winner is).
    total = sum(scores.values()) + 1e-9
    confidence = color_score / total

    evidence = [
        "vertical-thirds illumination analysis (R=top, A=middle, G=bottom):",
        f"  top (red region):     score {red_score:.4f}",
        f"  middle (amber region): score {amber_score:.4f}",
        f"  bottom (green region): score {green_score:.4f}",
        f"brightest illuminated region: {color_name} "
        f"(dominance {confidence:.0%} of total signal)",
    ]
    return color_name, confidence, evidence, scores


# --- ODAM-style visual with vertical-thirds overlay -----------------------

def traffic_light_odam(
    image: np.ndarray,
    detection: TrafficLightDetection,
) -> np.ndarray:
    """Enhanced ODAM: standard gradient heatmap + explicit vertical-thirds
    partitioning showing which third was identified as illuminated.
    """
    from .detector import YoloWorldDetector, RawDetection

    raw = RawDetection(
        label=f"traffic_light_{detection.color}",
        confidence=detection.detection_confidence,
        bbox=detection.bbox,
        prompt_index=0,
    )
    overlay = YoloWorldDetector.odam_like_heatmap(image, raw)

    x1, y1, x2, y2 = detection.bbox
    third_h = (y2 - y1) // 3
    thirds = [
        ("red",   y1,                y1 + third_h,       (0, 0, 220)),
        ("amber", y1 + third_h,      y1 + 2 * third_h,   (0, 180, 230)),
        ("green", y1 + 2 * third_h,  y2,                 (0, 200, 0)),
    ]
    for label, y_top, y_bot, color in thirds:
        is_lit = (label == detection.color)
        thickness = 3 if is_lit else 1
        box_color = color if is_lit else (200, 200, 200)
        cv2.rectangle(overlay, (x1, y_top), (x2, y_bot), box_color, thickness)
        tag = f"{label.upper()} {detection.third_scores.get(label, 0):.3f}"
        if is_lit:
            tag += "  <= LIT"
        text_x = max(x1 + 2, 2)
        text_y = y_top + 14 if y_top + 14 < y_bot else y_top + 10
        (tw, th), _ = cv2.getTextSize(tag, cv2.FONT_HERSHEY_SIMPLEX, 0.4, 1)
        cv2.rectangle(
            overlay,
            (text_x - 1, text_y - th - 2),
            (text_x + tw + 2, text_y + 2),
            (0, 0, 0),
            -1,
        )
        cv2.putText(
            overlay, tag, (text_x, text_y),
            cv2.FONT_HERSHEY_SIMPLEX, 0.4, (255, 255, 255), 1, cv2.LINE_AA,
        )
    return overlay
