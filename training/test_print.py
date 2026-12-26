import glob
import random
import sys
from collections import Counter

import cv2
import numpy as np

from detect import find_larvae
from prepare import photo_of_print

if __name__ == "__main__":
    backgrounds = sorted(glob.glob("data/larvae/images/test/empty_*.jpg"))
    for name in sys.argv[1:]:
        picture, rng, counts, sheet = cv2.imread(name), random.Random(1), Counter(), []
        for i in range(100):
            photo, _ = photo_of_print(picture, [], cv2.imread(rng.choice(backgrounds)), rng, share=(.6, 1.0))
            larvae = find_larvae(cv2.imencode(".jpg", photo)[1].tobytes())
            counts[len(larvae)] += 1
            if i < 12:
                for x in larvae:
                    a = (np.array(x["box"]) * photo.shape[0]).astype(int)
                    cv2.rectangle(photo, a[:2].tolist(), a[2:].tolist(), (60, 60, 220), 3)
                sheet.append(cv2.resize(photo, (400, 400)))
        print(f"{name}: larvae found in {100 - counts[0]} of 100 photos; counts {sorted(counts.items())}")
        cv2.imwrite(name.rsplit(".", 1)[0] + "_simulated.jpg",
                    np.vstack([np.hstack(sheet[i:i + 4]) for i in (0, 4, 8)]))
