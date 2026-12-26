import sys
from pathlib import Path

import cv2
import numpy as np

MODEL = Path(__file__).parent / "model" / "larvae.onnx"
SIZE = 640
MIN_CONFIDENCE = 0.3
MAX_OVERLAP = 0.5

_net = None


def find_larvae(jpeg: bytes, min_confidence: float = MIN_CONFIDENCE) -> list[dict]:
    global _net
    if _net is None:
        _net = cv2.dnn.readNetFromONNX(str(MODEL))
    image = cv2.imdecode(np.frombuffer(jpeg, np.uint8), cv2.IMREAD_COLOR)
    if image is None:
        raise ValueError("Not a readable picture")
    height, width = image.shape[:2]

    scale = SIZE / max(height, width)
    w, h = round(width * scale), round(height * scale)
    left, top = (SIZE - w) // 2, (SIZE - h) // 2
    square = np.full((SIZE, SIZE, 3), 114, np.uint8)
    square[top:top + h, left:left + w] = cv2.resize(image, (w, h), interpolation=cv2.INTER_AREA)

    _net.setInput(cv2.dnn.blobFromImage(square, 1 / 255, swapRB=True))
    rows = _net.forward()[0].T
    rows = rows[rows[:, 4] >= min_confidence]
    corners = np.c_[rows[:, :2] - rows[:, 2:4] / 2, rows[:, 2:4]]
    keep = cv2.dnn.NMSBoxes(corners.tolist(), rows[:, 4].tolist(), min_confidence, MAX_OVERLAP)

    found = []
    for i in np.array(keep, int).flatten():
        x, y, bw, bh = corners[i]
        box = np.array([x - left, y - top, x + bw - left, y + bh - top]) / [w, h, w, h]
        found.append({"box": [round(float(v), 4) for v in np.clip(box, 0, 1)],
                      "confidence": round(float(rows[i, 4]), 2)})
    return found


if __name__ == "__main__":
    for name in sys.argv[1:]:
        path = Path(name)
        larvae = find_larvae(path.read_bytes())
        print(f"{path.name}: {len(larvae)} larvae", [x["confidence"] for x in larvae])
        image = cv2.imread(name)
        h, w = image.shape[:2]
        for x in larvae:
            x1, y1, x2, y2 = x["box"]
            cv2.rectangle(image, (int(x1 * w), int(y1 * h)), (int(x2 * w), int(y2 * h)),
                          (60, 60, 220), max(2, w // 300))
        cv2.imwrite(str(path.with_name(path.stem + "_detected.jpg")), image)
