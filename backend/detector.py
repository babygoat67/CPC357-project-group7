import threading
from pathlib import Path

import cv2
import numpy as np

MODEL = Path(__file__).parent / "model" / "larvae.onnx"
SIZE = 640
MIN_CONFIDENCE = 0.3
MAX_OVERLAP = 0.5

_net = None
_net_lock = threading.Lock()


def find_larvae(jpeg: bytes) -> list[dict]:
    global _net
    image = cv2.imdecode(np.frombuffer(jpeg, np.uint8), cv2.IMREAD_COLOR)
    if image is None:
        raise ValueError("Not a readable picture")
    height, width = image.shape[:2]

    scale = SIZE / max(height, width)
    w, h = max(1, round(width * scale)), max(1, round(height * scale))
    left, top = (SIZE - w) // 2, (SIZE - h) // 2
    square = np.full((SIZE, SIZE, 3), 114, np.uint8)
    square[top:top + h, left:left + w] = cv2.resize(image, (w, h), interpolation=cv2.INTER_AREA)

    with _net_lock:
        if _net is None:
            if not MODEL.exists():
                raise RuntimeError("The model file backend/model/larvae.onnx is missing.")
            _net = cv2.dnn.readNetFromONNX(str(MODEL))
        _net.setInput(cv2.dnn.blobFromImage(square, 1 / 255, swapRB=True))
        rows = _net.forward()[0].T.copy()

    rows = rows[rows[:, 4] >= MIN_CONFIDENCE]
    corners = np.c_[rows[:, :2] - rows[:, 2:4] / 2, rows[:, 2:4]]
    keep = cv2.dnn.NMSBoxes(corners.tolist(), rows[:, 4].tolist(), MIN_CONFIDENCE, MAX_OVERLAP)

    found = []
    for i in np.array(keep, int).flatten():
        x, y, bw, bh = corners[i]
        box = np.array([x - left, y - top, x + bw - left, y + bh - top]) / [w, h, w, h]
        found.append({"box": [round(float(v), 4) for v in np.clip(box, 0, 1)],
                      "confidence": round(float(rows[i, 4]), 2)})
    return found


def draw_boxes(jpeg: bytes, larvae: list[dict]) -> bytes:
    image = cv2.imdecode(np.frombuffer(jpeg, np.uint8), cv2.IMREAD_COLOR)
    height, width = image.shape[:2]
    line = max(2, width // 300)
    for larva in larvae:
        x1, y1, x2, y2 = larva["box"]
        cv2.rectangle(image, (int(x1 * width), int(y1 * height)),
                      (int(x2 * width), int(y2 * height)), (61, 60, 220), line)
    return cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, 80])[1].tobytes()
