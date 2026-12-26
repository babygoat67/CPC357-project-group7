import glob
from collections import defaultdict

import cv2
import numpy as np

from detect import find_larvae


def overlap(a, b):
    w = max(0, min(a[2], b[2]) - max(a[0], b[0]))
    h = max(0, min(a[3], b[3]) - max(a[1], b[1]))
    both = w * h
    return both / ((a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - both + 1e-9)


results = defaultdict(lambda: np.zeros(5, int))
for path in glob.glob("data/larvae/images/test/*.jpg"):
    kind = path.replace("\\", "/").split("/")[-1].split("_")[0]
    truth = []
    for row in open(path.replace("images", "labels")[:-3] + "txt"):
        x, y, w, h = map(float, row.split()[1:])
        truth.append([x - w / 2, y - h / 2, x + w / 2, y + h / 2])
    boxes = [f["box"] for f in find_larvae(open(path, "rb").read())]
    wrong, total = list(boxes), len(truth)
    for t in truth:
        best = max(wrong, key=lambda b: overlap(t, b), default=None)
        if best and overlap(t, best) >= .5:
            wrong.remove(best)
            total -= 1
    results[kind] += [1, len(truth), len(truth) - total, len(wrong), bool(boxes) == bool(truth)]

print("kind    pictures  larvae  found  false-alarms  right-yes/no")
for kind, r in results.items():
    print(f"{kind:8}{r[0]:8}{r[1]:8}{r[2]:7}{r[3]:14}{r[4] / r[0]:14.1%}")
