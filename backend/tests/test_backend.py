import json
import os
import pathlib
import sys
from datetime import datetime, timedelta, timezone

os.environ["DEMO_MODE"] = "true"
sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))

import cv2
import mongomock
import numpy as np
import pytest

import config
import detector
import history
from engine import Engine
from growth import days_to_adults, growth_per_day


class World:
    def __init__(self):
        self.time = datetime(2027, 1, 1, tzinfo=timezone.utc)
        self.standing = 0
        self.sent, self.reminders = [], []
        self.db = mongomock.MongoClient(tz_aware=False).db
        self.engine = self.new_engine()

    def new_engine(self):
        engine = Engine(self.db, lambda topic, text: self.sent.append(json.loads(text)),
                        self.reminders.append, now=lambda: self.time)
        engine.set_fast(True)
        return engine

    def wait(self, seconds, **changes):
        for _ in range(seconds // 2):
            self.time += timedelta(seconds=2)
            self.standing += 2
            data = {"water": True, "standing_s": self.standing, "temp": 28.0, "raining": False,
                    "clogged": self.standing >= 20, "doses_left": 5} | changes
            self.engine.on_telemetry("gutter-01", data)

    def drain(self):
        self.standing = 0
        self.time += timedelta(seconds=2)
        self.engine.on_telemetry("gutter-01", {
            "water": False, "standing_s": 0, "temp": 28.0, "raining": False,
            "clogged": False, "doses_left": 5})

    def scan(self, *counts):
        for count in counts:
            self.engine.on_detection("gutter-01", count, "test")

    def doses(self):
        return [m["id"] for m in self.sent if m["action"] == "dose"]

    def ack(self, **changes):
        self.engine.on_ack("gutter-01", {"id": self.doses()[-1], "ok": True,
                                         "reason": "dropped", "doses_left": 4} | changes)

    @property
    def gutter(self):
        return self.engine.gutters["gutter-01"]

    @property
    def status(self):
        return self.engine.status(self.gutter)


@pytest.fixture
def world():
    return World()


def test_growth_matches_the_study():
    days = lambda t: days_to_adults(0, t)
    assert days(28) == pytest.approx(9.2, abs=0.05)
    assert days(23) == pytest.approx(12.3, abs=0.05)
    assert days(35) == days(40)
    assert days(8) is None
    assert growth_per_day(None) == growth_per_day(28)
    assert days_to_adults(1, 28) == 0


def test_clog_reminds_resident_once_and_never_doses_without_larvae(world):
    world.wait(18)
    assert world.status == "clear" and world.reminders == []
    world.wait(60)
    assert world.status == "clogged"
    assert len(world.reminders) == 1 and "looks clogged" in world.reminders[0]
    world.scan(0, 0)
    world.wait(100)
    assert world.doses() == [] and len(world.reminders) == 1


def test_countdown_starts_only_when_larvae_are_confirmed(world):
    world.wait(100)
    world.scan(6)
    world.wait(2)
    assert world.gutter["growth"] == 0 and world.gutter["days_left"] is None
    world.scan(6)
    assert world.gutter["days_left"] == pytest.approx(9.2, abs=0.05)
    world.wait(10)
    assert world.gutter["days_left"] == pytest.approx(7.2, abs=0.05)


def test_countdown_runs_in_real_time_until_sped_up(world):
    world.engine.set_fast(False)
    world.wait(30)
    world.scan(6, 6)
    world.wait(200)
    assert world.gutter["days_left"] == pytest.approx(9.2, abs=0.05) and world.doses() == []
    world.engine.set_fast(True)
    world.wait(10)
    left = world.gutter["days_left"]
    assert left == pytest.approx(7.2, abs=0.05)
    world.engine.set_fast(False)
    world.wait(200)
    assert world.gutter["days_left"] == pytest.approx(left, abs=0.01)


def test_no_speed_up_in_real_use(world, monkeypatch):
    monkeypatch.setattr(config, "DEMO_MODE", False)
    world.engine.set_fast(True)
    assert world.engine.day_s == 86400


def test_sensor_noise_does_not_move_the_countdown(world):
    world.engine.set_fast(False)
    world.wait(30)
    world.scan(6, 6)
    before = world.gutter["days_left"]
    world.wait(2, temp=28.3)
    assert world.gutter["days_left"] == pytest.approx(before, abs=0.001)
    world.wait(2, temp=29.0)
    assert world.gutter["days_left"] < before - 0.3


def test_one_scan_is_not_enough(world):
    world.wait(30)
    world.scan(6, 0, 6)
    assert world.status == "clogged"
    world.scan(3)
    assert world.status == "larvae"
    assert "within about 6 days, or larvicide is released" in world.reminders[-1]


def test_larvicide_waits_until_three_days_before_adults(world):
    world.wait(30)
    world.scan(6, 6)
    world.wait(30)
    assert world.doses() == []
    world.wait(4)
    assert len(world.doses()) == 1
    assert world.gutter["days_left"] == pytest.approx(3, abs=0.7)


def test_clearing_in_time_needs_no_larvicide(world):
    world.wait(30)
    world.scan(6, 6)
    world.wait(20)
    world.drain()
    assert world.status == "clear" and world.gutter["days_left"] is None
    assert "draining again" in world.reminders[-1]
    world.wait(100)
    assert world.doses() == []


def test_adults_are_reported_when_no_larvicide_is_left(world):
    world.wait(30)
    world.scan(6, 6)
    world.wait(100, doses_left=0)
    assert world.doses() == []
    assert sum("become adult mosquitoes" in r for r in world.reminders) == 1


def test_cold_water_gives_more_time(world):
    world.wait(30)
    world.scan(6, 6)
    warm = world.gutter["days_left"]
    world.wait(2, temp=12.0)
    assert world.gutter["days_left"] > 4 * warm


def test_treated_then_waits_for_new_larvae(world):
    world.wait(30)
    world.scan(6, 6)
    world.wait(34)
    world.ack()
    assert world.status == "treated" and world.gutter["days_left"] is None
    world.scan(6, 6)
    assert world.status == "treated"
    world.wait(64)
    assert world.status == "clogged" and len(world.doses()) == 1
    world.scan(6, 6)
    world.wait(30)
    assert len(world.doses()) == 1
    world.wait(4)
    assert len(set(world.doses())) == 2


@pytest.mark.parametrize("unsafe", [{"raining": True}, {"clogged": False}, {"doses_left": 0}])
def test_no_dose_when_unsafe(world, unsafe):
    world.wait(30, **unsafe)
    world.scan(6, 6)
    world.wait(100, **unsafe)
    assert world.doses() == []


def test_larvae_picture_without_standing_water_is_ignored(world):
    world.drain()
    world.scan(6, 6, 6)
    assert world.status == "clear"


def test_silent_board_gets_same_id_three_times(world):
    world.wait(30)
    world.scan(6, 6)
    world.wait(66)
    assert len(world.doses()) == 3 and len(set(world.doses())) == 1
    assert any("did not answer" in r for r in world.reminders)


def test_restart_goes_on_where_it_stopped(world):
    world.wait(30)
    world.scan(6, 6)
    world.wait(20)
    growth = world.gutter["growth"]
    world.engine = world.new_engine()
    world.wait(2)
    assert world.status == "larvae"
    assert world.gutter["growth"] == pytest.approx(growth, abs=0.05)
    world.wait(12)
    assert len(world.doses()) == 1
    world.ack()
    world.engine = world.new_engine()
    world.wait(10)
    assert world.status == "treated" and world.gutter["growth"] == 0
    assert len(world.doses()) == 1


def test_restart_after_the_water_was_replaced_forgets_the_larvae(world):
    world.wait(30)
    world.scan(6, 6)
    world.engine = world.new_engine()
    world.time += timedelta(hours=1)
    world.standing = 0
    world.wait(4)
    assert world.status == "clear" and world.gutter["days_left"] is None


def test_history_is_repeatable_and_ranks_areas(world):
    first, second = history.generate(), history.generate()
    strip = lambda rows: [{k: v for k, v in r.items() if k != "ts"} for r in rows]
    assert strip(first) == strip(second)

    assert history.analyse(world.db)["ready"] is False
    world.db.history.insert_many(first)
    result = history.analyse(world.db)
    areas = result["areas"]
    assert {a["area"] for a in areas} == set(history.AREAS)
    assert all(a["gutters"] == history.GUTTERS_PER_AREA for a in areas)
    shares = [a["with_larvae"] / a["gutters"] for a in areas]
    assert shares == sorted(shares, reverse=True)
    for a in areas:
        gutters = {r["gutter"] for r in first if r["area"] == a["area"] and r["larvae"] > 0}
        assert a["with_larvae"] == len(gutters)
    assert 0 < sum(a["doses"] for a in areas) < sum(a["found"] for a in areas)


def test_risk_level_limits():
    assert [history.risk_level(s) for s in (0, 0.24, 0.25, 0.49, 0.5, 1)] == [
        "Low", "Low", "Medium", "Medium", "High", "High"]


def test_model_finds_larvae_in_the_demo_picture_only():
    picture = pathlib.Path(__file__).parents[2] / "demo" / "larvae-print.jpg"
    larvae = detector.find_larvae(picture.read_bytes())
    assert 12 <= len(larvae) <= 16
    assert all(0 <= v <= 1 for larva in larvae for v in larva["box"])
    blank = cv2.imencode(".jpg", np.full((600, 800, 3), 235, np.uint8))[1].tobytes()
    assert detector.find_larvae(blank) == []


def test_missing_model_is_an_error_not_zero_larvae(monkeypatch, tmp_path):
    monkeypatch.setattr(detector, "MODEL", tmp_path / "larvae.onnx")
    monkeypatch.setattr(detector, "_net", None)
    blank = cv2.imencode(".jpg", np.zeros((60, 80, 3), np.uint8))[1].tobytes()
    with pytest.raises(RuntimeError, match="is missing"):
        detector.find_larvae(blank)
