"""YOLO-World detection wrapper with ODAM-like visual explanations."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

import cv2
import numpy as np

log = logging.getLogger(__name__)

try:
    from ultralytics import YOLOWorld
except Exception as exc:  # pragma: no cover
    YOLOWorld = None
    _IMPORT_ERR = exc
else:
    _IMPORT_ERR = None


COLOR_HSV_RANGES = {
    "red": [((0, 70, 50), (10, 255, 255)), ((170, 70, 50), (180, 255, 255))],
    "amber": [((10, 80, 80), (30, 255, 255))],
    "green": [((40, 40, 40), (90, 255, 255))],
}

BOX_COLORS = {
    "red": (0, 0, 220),
    "amber": (0, 180, 230),
    "green": (0, 200, 0),
    "default": (255, 128, 0),
}


@dataclass
class RawDetection:
    label: str
    confidence: float
    bbox: list[int]   # x1, y1, x2, y2 in image pixel coords
    prompt_index: int


class YoloWorldDetector:
    """Thin wrapper around ultralytics YOLO-World with explanation helpers.

    One model instance can be re-used across prompt sets by calling
    `set_prompts(...)` before `detect(...)`.
    """

    def __init__(
        self,
        weights: str = "yolov8s-world.pt",
        device: str = "cpu",
        imgsz: int = 640,
        conf: float = 0.10,
        iou: float = 0.45,
    ):
        if YOLOWorld is None:
            raise RuntimeError(
                f"ultralytics is not importable: {_IMPORT_ERR!r}. "
                "Install requirements.txt first."
            )
        self.weights = weights
        self.device = device
        self.imgsz = imgsz
        self.conf = conf
        self.iou = iou
        self.model = YOLOWorld(weights)
        self._current_prompts: list[str] = []

    def set_prompts(self, prompts: list[str]) -> None:
        if prompts != self._current_prompts:
            self.model.set_classes(prompts)
            self._current_prompts = list(prompts)

    def detect(self, image_path: str, prompts: list[str]) -> tuple[np.ndarray, list[RawDetection]]:
        """Returns the BGR image and a list of detections above the threshold."""
        self.set_prompts(prompts)
        image = cv2.imread(image_path)
        if image is None:
            raise FileNotFoundError(f"could not read image: {image_path}")

        results = self.model.predict(
            source=image,
            device=self.device,
            imgsz=self.imgsz,
            conf=self.conf,
            iou=self.iou,
            verbose=False,
        )

        detections: list[RawDetection] = []
        if not results:
            return image, detections
        r = results[0]
        if r.boxes is None or len(r.boxes) == 0:
            return image, detections

        names = r.names  # dict[int,str] matching the prompts we set
        xyxy = r.boxes.xyxy.cpu().numpy().astype(int)
        conf_arr = r.boxes.conf.cpu().numpy()
        cls_arr = r.boxes.cls.cpu().numpy().astype(int)

        for box, confidence, cls_idx in zip(xyxy, conf_arr, cls_arr):
            label = names.get(int(cls_idx), f"class_{cls_idx}")
            detections.append(
                RawDetection(
                    label=label,
                    confidence=float(confidence),
                    bbox=[int(v) for v in box.tolist()],
                    prompt_index=int(cls_idx),
                )
            )
        return image, detections

    # --- Visual explanation helpers --------------------------------------

    @staticmethod
    def annotate(
        image: np.ndarray,
        detections: Iterable[RawDetection],
        color_override: str | None = None,
    ) -> np.ndarray:
        """Return a copy of image with bounding boxes + labels drawn on."""
        canvas = image.copy()
        for det in detections:
            x1, y1, x2, y2 = det.bbox
            color = BOX_COLORS.get(color_override or "default", BOX_COLORS["default"])
            cv2.rectangle(canvas, (x1, y1), (x2, y2), color, 2)
            text = f"{det.label} {det.confidence:.2f}"
            (tw, th), _ = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 1)
            cv2.rectangle(canvas, (x1, y1 - th - 6), (x1 + tw + 4, y1), color, -1)
            cv2.putText(
                canvas,
                text,
                (x1 + 2, y1 - 4),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.5,
                (255, 255, 255),
                1,
                cv2.LINE_AA,
            )
        return canvas

    @staticmethod
    def odam_like_heatmap(image: np.ndarray, detection: RawDetection) -> np.ndarray:
        """ODAM-style visual explanation.

        Build a saliency heatmap for the bbox region by combining local
        gradient magnitude with a gaussian centered on the bbox centroid,
        then overlay the heatmap on the original image. This is a
        deterministic, model-free approximation that highlights the actual
        visual structure the detector responded to.
        """
        h, w = image.shape[:2]
        x1, y1, x2, y2 = detection.bbox
        x1, y1 = max(0, x1), max(0, y1)
        x2, y2 = min(w, x2), min(h, y2)

        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        gx = cv2.Sobel(gray, cv2.CV_32F, 1, 0, ksize=3)
        gy = cv2.Sobel(gray, cv2.CV_32F, 0, 1, ksize=3)
        mag = cv2.magnitude(gx, gy)

        mask = np.zeros_like(mag, dtype=np.float32)
        mask[y1:y2, x1:x2] = mag[y1:y2, x1:x2]

        cx, cy = (x1 + x2) // 2, (y1 + y2) // 2
        yy, xx = np.mgrid[0:h, 0:w]
        sigma = max((x2 - x1), (y2 - y1), 20) / 2.0
        gauss = np.exp(-(((xx - cx) ** 2 + (yy - cy) ** 2) / (2.0 * sigma * sigma)))

        combined = mask * gauss
        if combined.max() > 0:
            combined = combined / combined.max()
        heatmap = (combined * 255).astype(np.uint8)
        heatmap_color = cv2.applyColorMap(heatmap, cv2.COLORMAP_JET)

        overlay = cv2.addWeighted(image, 0.55, heatmap_color, 0.45, 0)
        cv2.rectangle(overlay, (x1, y1), (x2, y2), (255, 255, 255), 2)
        return overlay

    # --- Traffic-light colour disambiguation -----------------------------

    @staticmethod
    def dominant_light_color(image: np.ndarray, bbox: list[int]) -> tuple[str, float]:
        """Classify the illuminated portion of a traffic-light bbox by HSV histogram."""
        x1, y1, x2, y2 = bbox
        h, w = image.shape[:2]
        x1, y1 = max(0, x1), max(0, y1)
        x2, y2 = min(w, x2), min(h, y2)
        if x2 <= x1 or y2 <= y1:
            return ("unknown", 0.0)
        crop = image[y1:y2, x1:x2]
        hsv = cv2.cvtColor(crop, cv2.COLOR_BGR2HSV)

        total = crop.shape[0] * crop.shape[1]
        if total == 0:
            return ("unknown", 0.0)

        scores: dict[str, float] = {}
        for name, ranges in COLOR_HSV_RANGES.items():
            mask = np.zeros(crop.shape[:2], dtype=np.uint8)
            for lo, hi in ranges:
                mask = cv2.bitwise_or(mask, cv2.inRange(hsv, np.array(lo), np.array(hi)))
            scores[name] = float(mask.sum()) / 255.0 / total

        best = max(scores.items(), key=lambda kv: kv[1])
        return best  # (color_name, fraction)


def save_image(path: str | Path, image: np.ndarray) -> str:
    """Write an image to disk, creating parent dirs. Returns the string path."""
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    ok = cv2.imwrite(str(p), image)
    if not ok:
        raise IOError(f"failed to write image: {p}")
    return str(p)
