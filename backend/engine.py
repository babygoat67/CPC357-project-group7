import json
import threading
import uuid
from datetime import datetime, timezone

import config
from growth import days_to_adults, growth_per_day

SIM_PREFIX = "sim-"
NEW_TEMP_C = 0.5
SAVED = ("last_dose_at", "larvae", "larvae_at", "confirmed", "treated")


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def in_days(days: float) -> str:
    if days < 1:
        return "less than a day"
    return f"about {days:.0f} day{'' if round(days) == 1 else 's'}"


class Engine:
    def __init__(self, db, publish, notify, now=utcnow):
        self.db = db
        self.publish = publish
        self.notify = notify
        self.now = now
        self.lock = threading.RLock()
        self.fast = False
        self.gutters = {}
        self._restore()

    def _restore(self):
        for doc in self.db.state.find():
            g = self._gutter(doc["_id"])
            g.update({key: doc[key] for key in SAVED if key in doc})
            g["last_dose_at"], g["larvae_at"] = _aware(g["last_dose_at"]), _aware(g["larvae_at"])

    def _gutter(self, gid):
        return self.gutters.setdefault(gid, {
            "id": gid, "telemetry": None, "updated": None,
            "temp": None,
            "growth": 0.0, "days_left": None,
            "larvae": 0, "larvae_at": None,
            "scans": 0, "confirmed": False,
            "clogged": False, "treated": False, "adults_told": False,
            "last_dose_at": None, "pending": None, "retry_after": None,
        })

    def _save_state(self, g):
        self.db.state.update_one(
            {"_id": g["id"]}, {"$set": {key: g[key] for key in SAVED}}, upsert=True)

    def _event(self, gid, kind, text, tell_resident=False):
        self.db.events.insert_one(
            {"gutter": gid, "ts": self.now(), "type": kind, "text": text})
        if tell_resident and not gid.startswith(SIM_PREFIX):
            self.notify(f"[{gid}] {text}")

    def _command(self, gid, message):
        self.publish(f"gutter/{gid}/command", json.dumps(message))

    def _age(self, moment):
        return float("inf") if moment is None else (self.now() - moment).total_seconds()

    @property
    def day_s(self):
        return config.FAST_DAY_S if self.fast else config.DAY_S

    def set_fast(self, on):
        with self.lock:
            self.fast = on and config.DEMO_MODE

    @staticmethod
    def status(g):
        if g["treated"]:
            return "treated"
        if g["confirmed"]:
            return "larvae"
        return "clogged" if g["clogged"] else "clear"

    @staticmethod
    def release_in(g):
        if g["days_left"] is None:
            return None
        return max(0.0, g["days_left"] - config.RELEASE_DAYS_BEFORE)

    def on_telemetry(self, gid, data):
        with self.lock:
            g = self._gutter(gid)
            old_doses = (g["telemetry"] or {}).get("doses_left")
            self._grow(g, data)
            g["telemetry"] = data
            g["updated"] = self.now()
            if g["treated"] and self._age(g["last_dose_at"]) >= config.DOSE_COOLDOWN_S:
                g["treated"] = False
                self._save_state(g)

            self.db.telemetry.insert_one({
                "gutter": gid, "ts": g["updated"], **data,
                "growth": g["growth"], "status": self.status(g),
                "simulated": gid.startswith(SIM_PREFIX)})

            self._check_clog(g, bool(data["clogged"]))
            self._check_adults(g)
            self._check_dose(g)
            if data["doses_left"] == 0 and old_doses not in (None, 0):
                self._event(gid, "hopper_empty",
                            "The larvicide hopper is empty. Please refill it.", True)

    def on_detection(self, gid, count, detector):
        with self.lock:
            g = self._gutter(gid)
            g["larvae"], g["larvae_at"] = count, self.now()
            self.db.detections.insert_one(
                {"gutter": gid, "ts": g["larvae_at"], "count": count, "detector": detector})
            standing = g["telemetry"] and g["telemetry"]["standing_s"] > 0
            g["scans"] = g["scans"] + 1 if count and standing and not g["treated"] else 0
            if g["scans"] >= config.SCANS_TO_CONFIRM and not g["confirmed"]:
                g["confirmed"] = True
                g["days_left"] = days_to_adults(0, g["temp"])
                self._event(gid, "larvae", self._larvae_text(g), True)
            self._save_state(g)
            return g["confirmed"]

    def _larvae_text(self, g):
        text = f"Larvae found ({g['larvae']}). "
        left = self.release_in(g)
        if left is None:
            return text + "Please clear the gutter."
        return text + f"Please clear the gutter within {in_days(left)}, or larvicide is released."

    def on_ack(self, gid, data):
        with self.lock:
            g = self._gutter(gid)
            if not g["pending"] or data.get("id") != g["pending"]["id"]:
                return
            g["pending"] = None
            if data["ok"]:
                g["last_dose_at"] = self.now()
                g["treated"], g["confirmed"], g["scans"] = True, False, 0
                g["growth"], g["days_left"] = 0.0, None
                self._save_state(g)
                self._event(gid, "dosed",
                            f"Larvicide released. {data['doses_left']} portions left. "
                            "Please still clear the clog.", True)
            else:
                g["retry_after"] = self.now()
                self._event(gid, "dose_refused", f"Board refused to dose: {data['reason']}.")

    def _grow(self, g, data):
        temp = data["temp"]
        if temp is None or g["temp"] is None or abs(temp - g["temp"]) >= NEW_TEMP_C:
            g["temp"] = temp
        standing = data["standing_s"]
        before = g["telemetry"]["standing_s"] if g["telemetry"] else self._resume(g, standing)
        if not standing or standing < before:
            if g["confirmed"] or g["treated"]:
                g["confirmed"] = g["treated"] = False
                self._save_state(g)
            g["scans"], g["adults_told"] = 0, False
        if not g["confirmed"]:
            g["growth"], g["days_left"] = 0.0, None
            return
        g["growth"] += growth_per_day(g["temp"]) * (standing - before) / self.day_s
        g["growth"] = min(1.0, g["growth"])
        g["days_left"] = days_to_adults(g["growth"], g["temp"])

    def _resume(self, g, standing):
        gone = float("inf")
        last = self.db.telemetry.find_one({"gutter": g["id"]}, sort=[("ts", -1)])
        if not last or self._age(_aware(last["ts"])) > standing - last["standing_s"] + 10:
            return gone
        g["growth"] = last.get("growth") or 0.0
        return last["standing_s"]

    def _check_clog(self, g, clogged):
        if clogged and not g["clogged"]:
            self._event(g["id"], "clogged", "Your gutter looks clogged: water is still standing after "
                        "the rain stopped. Mosquitoes can breed in it. Please clear it.", True)
        elif g["clogged"] and not clogged:
            self._event(g["id"], "cleared", "The gutter is draining again. Thank you!", True)
        g["clogged"] = clogged

    def _check_adults(self, g):
        if g["clogged"] and g["growth"] >= 1 and not g["adults_told"]:
            g["adults_told"] = True
            self._event(g["id"], "adults", "The larvae have had enough time to become "
                        "adult mosquitoes. Please clear the gutter now.", True)

    def _check_dose(self, g):
        if g["pending"]:
            self._chase_pending(g)
            return
        t = g["telemetry"]
        allowed = (g["confirmed"] and self.release_in(g) == 0
                   and t["clogged"] and not t["raining"] and t["doses_left"] > 0
                   and self._age(g["last_dose_at"]) >= config.DOSE_COOLDOWN_S
                   and self._age(g["retry_after"]) >= config.DOSE_RETRY_AFTER_S)
        if not allowed:
            return
        g["pending"] = {"id": uuid.uuid4().hex[:12], "sent_at": self.now(), "tries": 1}
        self._command(g["id"], {"action": "dose", "id": g["pending"]["id"]})
        self._event(g["id"], "dose_requested", "Not cleared in time: asked the board to release larvicide.")

    def _chase_pending(self, g):
        p = g["pending"]
        if self._age(p["sent_at"]) < config.DOSE_ACK_TIMEOUT_S:
            return
        if p["tries"] >= config.DOSE_MAX_TRIES:
            g["pending"], g["retry_after"] = None, self.now()
            self._event(g["id"], "dose_failed", "The dropper did not answer. Please check it.", True)
            return
        p["tries"] += 1
        p["sent_at"] = self.now()
        self._command(g["id"], {"action": "dose", "id": p["id"]})


def _aware(moment):
    if moment is not None and moment.tzinfo is None:
        return moment.replace(tzinfo=timezone.utc)
    return moment
