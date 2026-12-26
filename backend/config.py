import os

MONGO_URL = os.getenv("MONGO_URL", "mongodb://localhost:27017/")
MONGO_DB = os.getenv("MONGO_DB", "aedes")

MQTT_HOST = os.getenv("MQTT_HOST", "localhost")
MQTT_PORT = int(os.getenv("MQTT_PORT", "1883"))
MQTT_USER = os.getenv("MQTT_USER", "")
MQTT_PASSWORD = os.getenv("MQTT_PASSWORD", "")

APP_KEY = os.getenv("APP_KEY", "")
API_PORT = int(os.getenv("API_PORT", "8000"))

TELEGRAM_TOKEN = os.getenv("TELEGRAM_TOKEN", "")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "")

DEMO_MODE = os.getenv("DEMO_MODE", "true").lower() == "true"

DAY_S = 86400
FAST_DAY_S = 5

RELEASE_DAYS_BEFORE = 3
SCANS_TO_CONFIRM = 2
DOSE_COOLDOWN_S = 60 if DEMO_MODE else 7 * DAY_S
DOSE_ACK_TIMEOUT_S = 10
DOSE_MAX_TRIES = 3
DOSE_RETRY_AFTER_S = 30 if DEMO_MODE else 3600
