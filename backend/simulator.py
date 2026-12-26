import argparse
import json
import math
import random
import time

import paho.mqtt.client as mqtt

import config

CLOG_AFTER_S = 20
COOLDOWN_S = 60


class SimulatedGutter:
    def __init__(self, gid, rng):
        self.gid, self.rng = gid, rng
        self.clog_prone = rng.random() < 0.5
        self.blocked = self.clog_prone
        self.raining_until = self.next_rain = 0.0
        self.water, self.clogged = False, False
        self.standing_since = None
        self.doses_left, self.last_dose, self.last_id = 5, -1e9, None
        self.larvae, self.larvae_due = 0, None

    def step(self, now):
        if now >= self.next_rain:
            self.raining_until = now + self.rng.uniform(10, 25)
            self.next_rain = now + self.rng.uniform(90, 240)
            self.blocked = self.clog_prone and self.rng.random() < 0.8
        raining = now < self.raining_until

        if raining:
            self.water = True
            if not self.clogged:
                self.standing_since = None
        elif self.water and not self.blocked:
            self.water = False
        if not self.water:
            self.clogged, self.standing_since = False, None
            self.larvae, self.larvae_due = 0, None
        elif not raining or self.clogged:
            if self.standing_since is None:
                self.standing_since = now
                self.larvae_due = now + self.rng.uniform(25, 70)
            self.clogged = self.clogged or now - self.standing_since >= CLOG_AFTER_S

        standing = 0 if self.standing_since is None else int(now - self.standing_since)
        temp = 28 + 2.5 * math.sin(now / 120) + self.rng.gauss(0, 0.2)
        return {"water": self.water, "standing_s": standing, "temp": round(temp, 2),
                "raining": raining, "clogged": self.clogged, "doses_left": self.doses_left}

    def new_larvae(self, now):
        if self.larvae_due is not None and now >= self.larvae_due:
            self.larvae_due, self.larvae = None, self.rng.randint(1, 12)
        return self.larvae or None

    def dose(self, dose_id, now):
        if dose_id == self.last_id:
            ok, reason = True, "already done"
        elif not self.clogged:
            ok, reason = False, "no standing water"
        elif now < self.raining_until:
            ok, reason = False, "raining"
        elif self.doses_left <= 0:
            ok, reason = False, "hopper empty"
        elif now - self.last_dose < COOLDOWN_S:
            ok, reason = False, "cooldown"
        else:
            self.last_id, self.last_dose = dose_id, now
            self.doses_left -= 1
            self.larvae = 0
            ok, reason = True, "dropped"
        return {"id": dose_id, "ok": ok, "reason": reason, "doses_left": self.doses_left}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--gutters", type=int, default=10)
    parser.add_argument("--every", type=float, default=3, help="seconds between readings")
    parser.add_argument("--seed", type=int, default=357)
    args = parser.parse_args()

    rng = random.Random(args.seed)
    fleet = {f"sim-{i + 1:02d}": SimulatedGutter(f"sim-{i + 1:02d}", random.Random(rng.random()))
             for i in range(args.gutters)}
    start = time.monotonic()
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="aedes-simulator")

    def on_connect(client, userdata, flags, reason_code, properties):
        print("MQTT:", reason_code)
        client.subscribe("gutter/+/command")

    def on_message(client, userdata, message):
        gid = message.topic.split("/")[1]
        command = json.loads(message.payload)
        if gid in fleet and command.get("action") == "dose":
            answer = fleet[gid].dose(command["id"], time.monotonic() - start)
            client.publish(f"gutter/{gid}/ack", json.dumps(answer))
            print(gid, answer["reason"])

    client.on_connect, client.on_message = on_connect, on_message
    if config.MQTT_USER:
        client.username_pw_set(config.MQTT_USER, config.MQTT_PASSWORD)
    client.connect(config.MQTT_HOST, config.MQTT_PORT, 60)
    client.loop_start()
    print(f"Simulating {len(fleet)} gutters. Press Ctrl+C to stop.")
    try:
        while True:
            now = time.monotonic() - start
            for gid, gutter in fleet.items():
                client.publish(f"gutter/{gid}/telemetry", json.dumps(gutter.step(now)))
                count = gutter.new_larvae(now)
                if count is not None:
                    client.publish(f"gutter/{gid}/detection", json.dumps({"count": count}))
            time.sleep(args.every)
    except KeyboardInterrupt:
        pass
    finally:
        client.loop_stop()
        client.disconnect()


if __name__ == "__main__":
    main()
