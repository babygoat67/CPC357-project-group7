import json
import pathlib
import secrets
import threading
import urllib.parse
import urllib.request

import cv2
import numpy as np
import paho.mqtt.client as mqtt
import pymongo
import uvicorn
from fastapi import Depends, FastAPI, Header, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse

import config
import history
from detector import draw_boxes, find_larvae
from engine import SIM_PREFIX, Engine

HERE = pathlib.Path(__file__).parent
PHOTOS = HERE / "photos"
PHOTOS.mkdir(exist_ok=True)
MAX_PHOTO_BYTES = 8 * 1024 * 1024

mongo = pymongo.MongoClient(config.MONGO_URL, serverSelectionTimeoutMS=5000)
db = mongo[config.MONGO_DB]
db.telemetry.create_index([("gutter", 1), ("ts", -1)])
db.events.create_index([("ts", -1)])


def notify(text):
    print("REMINDER:", text)
    if config.TELEGRAM_TOKEN and config.TELEGRAM_CHAT_ID:
        threading.Thread(target=_send_telegram, args=(text,), daemon=True).start()


def _send_telegram(text):
    url = f"https://api.telegram.org/bot{config.TELEGRAM_TOKEN}/sendMessage"
    body = urllib.parse.urlencode({"chat_id": config.TELEGRAM_CHAT_ID, "text": text}).encode()
    try:
        urllib.request.urlopen(url, body, timeout=10).read()
    except OSError as error:
        print("Telegram failed:", error)


client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="aedes-backend")
engine = Engine(db, publish=lambda topic, text: client.publish(topic, text), notify=notify)


def on_connect(client, userdata, flags, reason_code, properties):
    print("MQTT:", reason_code)
    if reason_code == 0:
        client.subscribe("gutter/+/telemetry")
        client.subscribe("gutter/+/ack")
        client.subscribe("gutter/+/detection")


def on_message(client, userdata, message):
    try:
        _, gid, kind = message.topic.split("/")
        data = json.loads(message.payload)
        if kind == "telemetry":
            engine.on_telemetry(gid, data)
        elif kind == "ack":
            engine.on_ack(gid, data)
        elif kind == "detection" and gid.startswith(SIM_PREFIX):
            engine.on_detection(gid, int(data["count"]), "simulated")
    except (ValueError, KeyError, TypeError) as error:
        print(f"Ignored a bad message on {message.topic}: {error!r}")


client.on_connect = on_connect
client.on_message = on_message

app = FastAPI(title="Aedes Gutter Monitor")
app.add_middleware(CORSMiddleware, allow_methods=["GET", "POST"], allow_headers=["X-App-Key"],
                   allow_origins=["http://localhost:8080", "http://127.0.0.1:8080"])


def check_key(x_app_key: str = Header("")):
    if not config.APP_KEY or not secrets.compare_digest(
            urllib.parse.unquote(x_app_key).encode(), config.APP_KEY.encode()):
        raise HTTPException(401, "Wrong access key")


@app.get("/api/gutters")
def list_gutters():
    with engine.lock:
        rows = [{
            "id": g["id"], "updated": g["updated"], "telemetry": g["telemetry"],
            "status": engine.status(g), "growth": g["growth"],
            "days_left": g["days_left"], "release_in": engine.release_in(g),
            "larvae": g["larvae"], "larvae_at": g["larvae_at"],
            "simulated": g["id"].startswith(SIM_PREFIX),
        } for g in engine.gutters.values() if g["telemetry"]]
    return {"demo": config.DEMO_MODE, "fast": engine.fast, "day_s": engine.day_s,
            "release_days_before": config.RELEASE_DAYS_BEFORE,
            "gutters": sorted(rows, key=lambda r: (r["simulated"], r["id"]))}


@app.post("/api/speed", dependencies=[Depends(check_key)])
def set_speed(fast: bool):
    if fast and not config.DEMO_MODE:
        raise HTTPException(409, "The countdown can only be sped up in demo mode")
    engine.set_fast(fast)
    return {"fast": engine.fast}


@app.get("/api/gutters/{gid}/readings")
def readings(gid: str, limit: int = 150):
    limit = max(1, min(limit, 1000))
    rows = list(db.telemetry.find({"gutter": gid}, {"_id": 0})
                .sort("ts", -1).limit(limit))
    for row in rows:
        row["ts"] = row["ts"].isoformat() + "Z"
    return rows[::-1]


@app.get("/api/events")
def events(gutter: str | None = None, limit: int = 20):
    query = {"gutter": gutter} if gutter else {}
    rows = list(db.events.find(query, {"_id": 0}).sort("ts", -1).limit(max(1, min(limit, 200))))
    for row in rows:
        row["ts"] = row["ts"].isoformat() + "Z"
    return rows


@app.post("/api/gutters/{gid}/photo", dependencies=[Depends(check_key)])
def upload_photo(gid: str, photo: UploadFile):
    if gid not in engine.gutters:
        raise HTTPException(404, "This gutter has not sent any readings yet")
    raw = photo.file.read(MAX_PHOTO_BYTES + 1)
    if len(raw) > MAX_PHOTO_BYTES:
        raise HTTPException(413, "Photo is larger than 8 MB")
    image = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR) if raw else None
    if image is None:
        raise HTTPException(400, "This file is not a photo")
    jpeg = cv2.imencode(".jpg", image)[1].tobytes()

    try:
        larvae = find_larvae(jpeg)
    except Exception as error:
        print("Detection failed:", repr(error))
        raise HTTPException(502, f"Larvae detection failed: {error}")

    (PHOTOS / f"{gid}.jpg").write_bytes(draw_boxes(jpeg, larvae))
    confirmed = engine.on_detection(gid, len(larvae), "model")
    return {"count": len(larvae), "larvae": larvae, "confirmed": confirmed}


@app.get("/api/gutters/{gid}/photo")
def latest_photo(gid: str):
    if gid not in engine.gutters or not (PHOTOS / f"{gid}.jpg").exists():
        raise HTTPException(404, "No photo yet")
    return FileResponse(PHOTOS / f"{gid}.jpg", headers={"Cache-Control": "no-store"})


@app.get("/api/analysis")
def analysis():
    return history.analyse(db)


@app.get("/camera")
def camera():
    return FileResponse(HERE / "static" / "camera.html")


if __name__ == "__main__":
    if config.MQTT_USER:
        client.username_pw_set(config.MQTT_USER, config.MQTT_PASSWORD)
    client.connect(config.MQTT_HOST, config.MQTT_PORT, 60)
    client.loop_start()
    try:
        uvicorn.run(app, host="0.0.0.0", port=config.API_PORT)
    finally:
        client.loop_stop()
        client.disconnect()
        mongo.close()
