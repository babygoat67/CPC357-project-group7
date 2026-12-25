import glob
import os
import random
import re
import shutil
from multiprocessing import Pool

import cv2
import numpy as np

RAW, OUT, SIZE = "data/raw", "data/larvae", 640


def boxes_of(image_path: str) -> np.ndarray:
    boxes = []
    folder, name = os.path.split(image_path)
    with open(os.path.join(os.path.dirname(folder), "labels", os.path.splitext(name)[0] + ".txt")) as f:
        for row in f:
            v = [float(n) for n in row.split()[1:]]
            if len(v) == 4:
                x, y, w, h = v
                boxes.append([x - w / 2, y - h / 2, x + w / 2, y + h / 2])
            elif v:
                boxes.append([min(v[::2]), min(v[1::2]), max(v[::2]), max(v[1::2])])
    return np.clip(np.array(boxes, float).reshape(-1, 4), 0, 1)


def session_of(path: str) -> str:
    name = re.sub(r"\.rf\..*", "", os.path.basename(path))
    for pattern in (r"20\d\d_\d\d_\d\d_\d\d", r"WIN_\d{8}_\d\d", r"IMG_\d{8}", r"PXL_\d{8}",
                    r"ano\d+", r"videoplayback(_\d)?"):
        if m := re.match(pattern, name):
            return m.group()
    if m := re.match(r"IMG_(\d+)_", name):
        return f"IMG{int(m.group(1)) // 25}"
    return name


def fingerprint(path: str) -> np.ndarray:
    g = cv2.resize(cv2.imread(path, 0), (17, 16), interpolation=cv2.INTER_AREA)
    return (g[:, 1:] > g[:, :-1]).ravel().astype(np.int16)


def split_by_group(paths: list[str], exclude: list[str]) -> dict[str, list[str]]:
    prints = np.array([fingerprint(p) for p in paths])
    distance = prints @ (1 - prints.T) + (1 - prints) @ prints.T
    parent = list(range(len(paths)))

    def root(i):
        while parent[i] != i:
            i = parent[i]
        return i

    first = {}
    for i, p in enumerate(paths):
        parent[root(i)] = root(first.setdefault(session_of(p), i))
    for i, k in zip(*np.where(np.triu(distance <= 20, 1))):
        parent[root(i)] = root(k)
    banned = {root(i) for e in exclude for i in np.where(
        (prints != fingerprint(e)).sum(1) <= 40)[0]}

    groups = {}
    for i, p in enumerate(paths):
        if root(i) not in banned:
            groups.setdefault(root(i), []).append(p)
    print(len(paths), "photos in", len(groups), "groups;", len(banned), "groups match a demo picture")
    order = sorted(groups.values())
    random.Random(0).shuffle(order)
    total, split = sum(map(len, order)), {"test": [], "val": [], "train": []}
    for group in order:
        for name, share in (("test", .15), ("val", .12), ("train", 1)):
            if len(split[name]) + len(group) <= share * total:
                split[name] += group
                break
    return split


def draw_twigs(image: np.ndarray, boxes: np.ndarray, rng: random.Random) -> None:
    for _ in range(rng.randint(1, 5)):
        c, length, a = np.array([rng.uniform(40, 600), rng.uniform(40, 600)]), rng.uniform(30, 220), rng.uniform(0, 6.3)
        d, n = np.array([np.cos(a), np.sin(a)]), np.array([-np.sin(a), np.cos(a)])
        t = np.linspace(-.5, .5, 12)[:, None]
        pts = c + t * length * d + (t ** 2) * rng.uniform(-.8, .8) * length * n
        lo, hi = pts.min(0) - 8, pts.max(0) + 8
        if any(lo[0] < b[2] and hi[0] > b[0] and lo[1] < b[3] and hi[1] > b[1] for b in boxes):
            continue
        shade = rng.randint(20, 120)
        colour = (int(shade * .5), int(shade * .8), shade)
        if rng.random() < .75:
            cv2.polylines(image, [pts.astype(np.int32)], False, colour, rng.randint(2, 9), cv2.LINE_AA)
        else:
            cv2.ellipse(image, (int(c[0]), int(c[1])), (int(length / 2), int(length / 6)),
                        np.degrees(a), 0, 360, colour, -1, cv2.LINE_AA)


def photo_of_print(image, boxes, background, rng, share=(.4, .95), twigs=0.0):
    canvas = cv2.resize(background, (SIZE, SIZE))
    h, w = image.shape[:2]
    m = int(rng.uniform(0, .12) * min(h, w))
    paper = cv2.copyMakeBorder(image, m, m, m, m, cv2.BORDER_CONSTANT, value=(245, 245, 245))
    black, gain = rng.uniform(0, 45), [rng.uniform(.88, 1.08) for _ in range(3)]
    paper = np.clip(black + paper * (np.array(gain) * (1 - black / 255)), 0, 255).astype(np.uint8)
    ph, pw = paper.shape[:2]

    scale = rng.uniform(*share) * SIZE / max(ph, pw)
    a, dx, dy = np.radians(rng.uniform(-25, 25) + rng.choice([0, 0, 90, 180, 270])), pw * scale / 2, ph * scale / 2
    corners = np.array([[-dx, -dy], [dx, -dy], [dx, dy], [-dx, dy]]) @ np.array(
        [[np.cos(a), np.sin(a)], [-np.sin(a), np.cos(a)]])
    corners += [[rng.uniform(-.09, .09) * scale * pw, rng.uniform(-.09, .09) * scale * ph] for _ in range(4)]
    slack = max(0, SIZE / 2 - np.abs(corners).max())
    corners += SIZE / 2 + np.array([rng.uniform(-slack, slack), rng.uniform(-slack, slack)])
    warp = cv2.getPerspectiveTransform(np.float32([[0, 0], [pw, 0], [pw, ph], [0, ph]]), np.float32(corners))
    if scale < 1:
        paper = cv2.GaussianBlur(paper, (0, 0), max(.1, .4 / scale))
    mask = cv2.warpPerspective(np.full((ph, pw), 255, np.uint8), warp, (SIZE, SIZE))[..., None] / 255.
    canvas = canvas * (1 - mask) + cv2.warpPerspective(paper, warp, (SIZE, SIZE)) * mask

    out = []
    for x1, y1, x2, y2 in boxes:
        q = np.float32([[x1, y1], [x2, y1], [x2, y2], [x1, y2]]) * [w, h] + m
        q = cv2.perspectiveTransform(np.float32(q)[None], warp)[0]
        out.append(np.r_[q.min(0), q.max(0)])
    out = np.clip(np.array(out).reshape(-1, 4), 0, SIZE)
    if rng.random() < twigs:
        draw_twigs(canvas, out, rng)

    yy, xx = np.mgrid[0:SIZE, 0:SIZE] / SIZE - .5
    a = rng.uniform(0, 6.3)
    canvas = canvas * (rng.uniform(.65, 1.15) * (1 + rng.uniform(0, .5) * (xx * np.cos(a) + yy * np.sin(a))))[..., None]
    if rng.random() < .3:
        gx, gy = rng.uniform(-.5, .5), rng.uniform(-.5, .5)
        canvas += (rng.uniform(30, 120) * np.exp(-((xx - gx) ** 2 + (yy - gy) ** 2) / rng.uniform(.005, .05)))[..., None]
    canvas = cv2.GaussianBlur(canvas, (0, 0), rng.uniform(.1, 1.3))
    canvas += np.random.default_rng(rng.randrange(2 ** 31)).normal(0, rng.uniform(1, 7), canvas.shape)
    jpeg = cv2.imencode(".jpg", np.clip(canvas, 0, 255).astype(np.uint8), [1, rng.randint(55, 92)])[1]
    return cv2.imdecode(jpeg, 1), out / SIZE


def group_of_larvae(paths, background, rng):
    if rng.random() < .5:
        base = rng.randint(90, 245)
        canvas = np.full((SIZE, SIZE, 3), [base + rng.randint(-35, 10) for _ in range(3)], np.float32)
    else:
        canvas = 70 + cv2.resize(background, (SIZE, SIZE)).astype(np.float32) * .7
    boxes, typical = [], rng.uniform(45, 190)
    for path in rng.sample(paths, min(60, len(paths))):
        if len(boxes) >= rng.randint(2, 16):
            break
        image, labels = cv2.imread(path), boxes_of(path)
        if len(labels) != 1:
            continue
        x1, y1, x2, y2 = (labels[0] * SIZE).astype(int)
        crop = image[y1:y2, x1:x2].astype(np.float32)
        if min(crop.shape[:2]) < 30:
            continue
        edge = np.concatenate([crop[0], crop[-1], crop[:, 0], crop[:, -1]])
        around = np.median(edge, 0)
        if around.min() < 90 or np.abs(edge - around).mean() > 22:
            continue
        scale = typical * rng.uniform(.7, 1.4) / max(crop.shape[:2])
        crop = cv2.resize(crop, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
        alpha = np.clip((np.abs(crop - around).max(2) - 18) / 35, 0, 1)
        h, w = alpha.shape
        side = int(np.hypot(h, w)) + 4
        turn = cv2.getRotationMatrix2D((w / 2, h / 2), rng.uniform(0, 360), 1)
        turn[:, 2] += [side / 2 - w / 2, side / 2 - h / 2]
        crop, alpha = (cv2.warpAffine(a, turn, (side, side)) for a in (crop, alpha))
        ys, xs = np.where(cv2.GaussianBlur(alpha, (0, 0), 1.2) > .4)
        if len(xs) < 40 or side >= SIZE:
            continue
        x, y = rng.randint(0, SIZE - side), rng.randint(0, SIZE - side)
        box = np.array([x + xs.min(), y + ys.min(), x + xs.max(), y + ys.max()])
        if any(min(box[2], b[2]) - max(box[0], b[0]) > .3 * (box[2] - box[0])
               and min(box[3], b[3]) - max(box[1], b[1]) > .3 * (box[3] - box[1]) for b in boxes):
            continue
        tint = np.array([rng.uniform(.75, 1.15) for _ in range(3)]) * rng.uniform(.7, 1.3)
        area = canvas[y:y + side, x:x + side]
        area[:] = area * (1 - alpha[..., None]) + np.clip(crop * tint, 0, 255) * alpha[..., None]
        boxes.append(box)
    return np.clip(canvas, 0, 255).astype(np.uint8), np.array(boxes, float).reshape(-1, 4) / SIZE


def save(split, name, image, boxes):
    cv2.imwrite(f"{OUT}/images/{split}/{name}.jpg", image)
    with open(f"{OUT}/labels/{split}/{name}.txt", "w") as f:
        for x1, y1, x2, y2 in boxes:
            if (x2 - x1) * SIZE > 4 and (y2 - y1) * SIZE > 4:
                f.write(f"0 {(x1 + x2) / 2:.6f} {(y1 + y2) / 2:.6f} {x2 - x1:.6f} {y2 - y1:.6f}\n")


def build(job):
    split, i, path, backgrounds, kind = job
    rng = random.Random(f"{split}{i}{kind}")
    if kind == "empty":
        image = cv2.resize(cv2.imread(path), (SIZE, SIZE))
        if rng.random() < .5:
            draw_twigs(image, [], rng)
        return save(split, f"empty_{i}", image, [])
    image, boxes = cv2.imread(path), boxes_of(path)
    if kind == "group":
        image, boxes = group_of_larvae(backgrounds[0], cv2.imread(rng.choice(backgrounds[1])), rng)
        if rng.random() < .5:
            image, boxes = photo_of_print(image, boxes, cv2.imread(rng.choice(backgrounds[1])), rng, (.6, 1), .35)
        return save(split, f"group_{i}", image, boxes)
    if kind == "photo":
        return save(split, f"photo_{i}", cv2.resize(image, (SIZE, SIZE)), boxes)
    if rng.random() < .35:
        background = np.full((64, 64, 3), [rng.randint(30, 240) for _ in range(3)], np.uint8)
    else:
        background = cv2.imread(rng.choice(backgrounds))
    if rng.random() < .12:
        image, boxes = cv2.imread(rng.choice(backgrounds)), np.empty((0, 4))
    save(split, f"print_{i}", *photo_of_print(image, boxes, background, rng, twigs=.35))


if __name__ == "__main__":
    larvae = sorted(glob.glob(f"{RAW}/phone_photos/data/*/images/*"))
    empty = sorted(glob.glob(f"{RAW}/neg/stagnant-water-dataset/**/*.jpg", recursive=True))
    empty = list({re.sub(r"\.rf\..*", "", os.path.basename(p)): p for p in empty}.values())
    empty += [p for p in glob.glob(f"{RAW}/neg/drainage-channel-images/**/*.*", recursive=True)
              if cv2.imread(p) is not None]
    empty += sorted(glob.glob(f"{RAW}/coco/coco128/images/train2017/*.jpg"))
    random.Random(0).shuffle(empty)
    print(len(empty), "photos without larvae")
    a, b = int(len(empty) * .15), int(len(empty) * .3)
    empties = {"test": empty[:a], "val": empty[a:b], "train": empty[b:]}

    shutil.rmtree(OUT, ignore_errors=True)
    jobs = []
    for split, paths in split_by_group(larvae, glob.glob("candidates/*.*")).items():
        for kind in ("images", "labels"):
            os.makedirs(f"{OUT}/{kind}/{split}")
        jobs += [(split, i, p, empties[split], k) for i, p in enumerate(paths) for k in ("photo", "print")]
        jobs += [(split, i, p, None, "empty") for i, p in enumerate(empties[split][:700])]
        groups = {"train": 1300, "val": 200, "test": 200}[split]
        jobs += [(split, i, paths[0], (paths, empties[split]), "group") for i in range(groups)]
        print(split, len(paths), "larvae photos,", len(empties[split][:700]), "without larvae")
    with Pool(8) as pool:
        pool.map(build, jobs, chunksize=16)
    with open(f"{OUT}/data.yaml", "w") as f:
        f.write(f"path: {os.path.abspath(OUT)}\ntrain: images/train\nval: images/val\n"
                "test: images/test\nnames: [larva]\n")
