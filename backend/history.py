# Simulated data, not field measurements
import math
import random
from datetime import datetime, timedelta, timezone

import config
from growth import days_to_adults, growth_per_day

DAYS, GUTTERS_PER_AREA, SEED = 30, 8, 357
HOURS = DAYS * 24
AREAS = {"Area A": 0.35, "Area B": 0.90, "Area C": 0.10, "Area D": 0.70, "Area E": 0.50}
HIGH_RISK, MEDIUM_RISK = 0.5, 0.25
CLOG_AFTER_H, COOLDOWN_H = 2, 7 * 24

RAIN_CHANCE = {"afternoon": 0.14, "other": 0.035}
DEBRIS_PER_DAY = (0.01, 0.09)
CLOG_AT = 1.0
DRY_OUT_H = 9 * 24
LARVAE_AFTER_H = 3 * 24
DOSE_WORKS_H = 7 * 24
CLEAN_AFTER_REMINDER_H = (24, 240)
CLEAN_UNPROMPTED = 1 / (45 * 24)


def make_weather(rng):
    rain, left = [], 0
    for h in range(HOURS):
        if left == 0:
            part = "afternoon" if 14 <= h % 24 <= 19 else "other"
            if rng.random() < RAIN_CHANCE[part]:
                left = rng.randint(1, 3)
        rain.append(left > 0)
        left = max(0, left - 1)
    air = [27.5 + 3.5 * math.sin((h % 24 - 9) / 24 * 2 * math.pi) - 1.5 * rain[h]
           for h in range(HOURS)]
    return rain, air


def simulate_gutter(gid, area, trees, start, rain, air, seed):
    rng = random.Random(seed)
    debris = rng.uniform(0.2, 0.9)
    trapped_h = 0
    standing_h = 0
    growth = 0.0
    larvae, water = 0, False
    had_larvae = in_clog = False
    clean_at = dosed_at = None
    rows = []
    for h in range(HOURS):
        low, high = DEBRIS_PER_DAY
        debris += (low + (high - low) * trees) / 24 * rng.uniform(0.5, 1.5)

        self_clean = rng.random() < CLEAN_UNPROMPTED
        delay = rng.randint(*CLEAN_AFTER_REMINDER_H)
        noise, hatch = rng.gauss(0, 0.6), rng.random()

        if self_clean or (clean_at is not None and h >= clean_at):
            debris, water, larvae, standing_h, clean_at = 0.0, False, 0, 0, None

        blocked = debris >= CLOG_AT
        if rain[h]:
            water, trapped_h = True, 0
        elif water:
            trapped_h += 1
            if not blocked or trapped_h > DRY_OUT_H:
                water = False
        standing_h = standing_h + 1 if water and blocked else 0
        clogged = standing_h >= CLOG_AFTER_H and not rain[h]
        temp = round(air[h] + 1.5 * (1 - trees) + noise, 2)

        protected = dosed_at is not None and h - dosed_at < DOSE_WORKS_H
        growth = min(1.0, growth + growth_per_day(temp) / 24) if larvae else 0.0
        if not standing_h or protected:
            larvae, growth = 0, 0.0
        elif standing_h >= LARVAE_AFTER_H and hatch < 0.15:
            larvae = min(20, larvae + 1)

        larvae_found = larvae > 0 and not had_larvae
        had_larvae = larvae > 0
        new_clog = clogged and not in_clog
        in_clog = (in_clog or clogged) and standing_h > 0

        dosed = False
        if clogged and clean_at is None:
            clean_at = h + delay
        if (larvae and clogged and days_to_adults(growth, temp) <= config.RELEASE_DAYS_BEFORE
                and (dosed_at is None or h - dosed_at >= COOLDOWN_H)):
            dosed_at, dosed = h, True
        rows.append({"gutter": gid, "area": area, "trees": round(trees, 2),
                     "ts": start + timedelta(hours=h), "raining": rain[h], "water": water,
                     "clogged": clogged, "new_clog": new_clog, "standing_s": standing_h * 3600, "temp": temp,
                     "larvae": larvae, "larvae_found": larvae_found, "growth": growth, "dosed": dosed})
    return rows


def generate():
    rng = random.Random(SEED)
    start = (datetime.now(timezone.utc) - timedelta(days=DAYS)).replace(
        minute=0, second=0, microsecond=0)
    rain, air = make_weather(rng)
    rows, number = [], 0
    for area, cover in AREAS.items():
        for _ in range(GUTTERS_PER_AREA):
            number += 1
            trees = min(1.0, max(0.0, cover + rng.uniform(-0.1, 0.1)))
            rows += simulate_gutter(f"sim-{number:02d}", area, trees, start, rain, air,
                                    SEED * 1000 + number)
    return rows


def risk_level(share):
    return "High" if share >= HIGH_RISK else "Medium" if share >= MEDIUM_RISK else "Low"


def analyse(db):
    rows = db.history.aggregate([
        {"$match": {"area": {"$exists": True}}},
        {"$group": {
            "_id": {"area": "$area", "gutter": "$gutter"},
            "clogs": {"$sum": {"$cond": ["$new_clog", 1, 0]}},
            "found": {"$sum": {"$cond": ["$larvae_found", 1, 0]}},
            "doses": {"$sum": {"$cond": ["$dosed", 1, 0]}}}},
        {"$group": {
            "_id": "$_id.area",
            "gutters": {"$sum": 1},
            "clogs": {"$sum": "$clogs"},
            "found": {"$sum": "$found"},
            "doses": {"$sum": "$doses"},
            "with_larvae": {"$sum": {"$cond": [{"$gt": ["$found", 0]}, 1, 0]}}}}])
    areas = [{"area": row.pop("_id"), **row,
              "risk": risk_level(row["with_larvae"] / row["gutters"])} for row in rows]
    areas.sort(key=lambda a: (-a["with_larvae"] / a["gutters"], -a["found"], a["area"]))
    return {"ready": bool(areas), "days": DAYS, "areas": areas}


if __name__ == "__main__":
    import pymongo
    database = pymongo.MongoClient(config.MONGO_URL)[config.MONGO_DB]
    data = generate()
    database.history.delete_many({})
    database.history.insert_many(data)
    print(f"Stored {len(data)} simulated readings for {len(AREAS)} areas over {DAYS} days.")
