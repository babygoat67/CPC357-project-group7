#include <WiFi.h>
#include <PubSubClient.h>
#include <Preferences.h>
#include <ESP32Servo.h>
#include <OneWire.h>
#include <DallasTemperature.h>
#include <Arduino_JSON.h>
#include "secrets.h"

const char* GUTTER_ID = "gutter-01";

// SEN0204: 3.3 V supply only, 5 V would damage the pin
const int LEVEL_PIN       = 35;
const int TEMP_PIN        = 33;
const int RAIN_PIN        = 14;
const int SERVO_PIN       = 17;
const int BUTTON_PIN      = 32;

const int ANGLE_CLOSED    = 10;
const int ANGLE_OPEN      = ANGLE_CLOSED + 90;
const int OPEN_MS         = 300;
const int TRAVEL_MS       = 250;
const int DOSES_WHEN_FULL = 5;

// Demo mode counts in seconds, set to false for real use
const bool DEMO_MODE = true;
const unsigned long CLOG_AFTER_MS    = DEMO_MODE ? 20000UL : 2UL * 60 * 60 * 1000;
const unsigned long DOSE_COOLDOWN_MS = DEMO_MODE ? 60000UL : 7UL * 24 * 60 * 60 * 1000;
const unsigned long PUBLISH_EVERY_MS = DEMO_MODE ? 2000UL  : 60000UL;
const int SAME_READINGS = 3;

WiFiClient wifiClient;
PubSubClient mqtt(wifiClient);
Preferences store;
Servo dropper;
OneWire oneWire(TEMP_PIN);
DallasTemperature tempSensor(&oneWire);

String topicTelemetry = String("gutter/") + GUTTER_ID + "/telemetry";
String topicCommand   = String("gutter/") + GUTTER_ID + "/command";
String topicAck       = String("gutter/") + GUTTER_ID + "/ack";

bool  water = false;
float waterTemp = NAN;
bool  raining = false;
bool  clogged = false;
unsigned long standingSince = 0;
unsigned long lastRead = 0, lastPublish = 0, lastMqttTry = 0, lastWifiTry = 0;
unsigned long lastDoseAt = 0;
bool  dosedSinceBoot = false;
int   dosesLeft = DOSES_WHEN_FULL;
String lastDoseId = "";

int levelMillivolts() {
  long sum = 0;
  for (int i = 0; i < 8; i++) sum += analogReadMilliVolts(LEVEL_PIN);
  pinMode(LEVEL_PIN, INPUT);
  return sum / 8;
}

void readSensors() {
  static int different = 0;
  bool now = digitalRead(LEVEL_PIN) == HIGH;
  different = (now == water) ? 0 : different + 1;
  if (different >= SAME_READINGS) {
    water = now;
    different = 0;
  }

  float t = tempSensor.getTempCByIndex(0);
  waterTemp = (t <= -100 || t == 85.0f) ? NAN : t;
  tempSensor.requestTemperatures();

  raining = digitalRead(RAIN_PIN) == LOW;
}

unsigned long standingMs() {
  return standingSince == 0 ? 0 : millis() - standingSince;
}

void updateClogState() {
  if (!water) {
    standingSince = 0;
    clogged = false;
    return;
  }
  if (raining && !clogged) {
    standingSince = 0;
    return;
  }
  if (standingSince == 0) standingSince = millis();
  if (standingMs() >= CLOG_AFTER_MS) clogged = true;
}

void dropOnePortion() {
  dropper.attach(SERVO_PIN, 500, 2500);
  dropper.write(ANGLE_OPEN);
  delay(TRAVEL_MS + OPEN_MS);
  dropper.write(ANGLE_CLOSED);
  delay(TRAVEL_MS + 150);
  dropper.detach();
}

void sendAck(const String& id, bool ok, const char* reason) {
  char msg[200];
  snprintf(msg, sizeof(msg),
           "{\"id\":\"%s\",\"ok\":%s,\"reason\":\"%s\",\"doses_left\":%d}",
           id.c_str(), ok ? "true" : "false", reason, dosesLeft);
  mqtt.publish(topicAck.c_str(), msg);
  Serial.println(String("Ack: ") + msg);
}

void handleDose(const String& id) {
  if (id == lastDoseId)          { sendAck(id, true,  "already done");         return; }
  if (!clogged)                  { sendAck(id, false, "no standing water");    return; }
  if (raining)                   { sendAck(id, false, "raining");              return; }
  if (dosesLeft <= 0)            { sendAck(id, false, "hopper empty");         return; }
  if (dosedSinceBoot && millis() - lastDoseAt < DOSE_COOLDOWN_MS)
                                 { sendAck(id, false, "cooldown");             return; }

  lastDoseId = id;
  dosesLeft--;
  lastDoseAt = millis();
  dosedSinceBoot = true;
  store.putString("doseId", lastDoseId);
  store.putInt("doses", dosesLeft);

  dropOnePortion();
  sendAck(id, true, "dropped");
}

void onMessage(char* topic, byte* payload, unsigned int length) {
  String text;
  for (unsigned int i = 0; i < length; i++) text += (char)payload[i];
  Serial.println("Command: " + text);

  JSONVar cmd = JSON.parse(text);
  if (JSON.typeof(cmd) != "object" || !cmd.hasOwnProperty("action")) return;
  String action = (const char*)cmd["action"];

  if (action == "dose" && cmd.hasOwnProperty("id")) {
    handleDose(String((const char*)cmd["id"]));
  }
}

void keepWifi() {
  if (WiFi.status() == WL_CONNECTED) return;
  if (lastWifiTry != 0 && millis() - lastWifiTry < 15000) return;
  lastWifiTry = millis();
  Serial.println(String("Connecting to Wi-Fi ") + WIFI_SSID);
  WiFi.disconnect();
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
}

void keepMqtt() {
  if (WiFi.status() != WL_CONNECTED || mqtt.connected()) return;
  if (lastMqttTry != 0 && millis() - lastMqttTry < 5000) return;
  lastMqttTry = millis();
  Serial.print("Connecting to MQTT... ");
  if (mqtt.connect(GUTTER_ID, MQTT_USER, MQTT_PASSWORD)) {
    mqtt.subscribe(topicCommand.c_str());
    Serial.println("connected");
  } else {
    Serial.println(String("failed, rc=") + mqtt.state());
  }
}

void publishTelemetry() {
  char temp[12];
  if (isnan(waterTemp)) strcpy(temp, "null");
  else snprintf(temp, sizeof(temp), "%.2f", waterTemp);

  char msg[240];
  snprintf(msg, sizeof(msg),
           "{\"water\":%s,\"standing_s\":%lu,\"temp\":%s,\"raining\":%s,"
           "\"clogged\":%s,\"doses_left\":%d}",
           water ? "true" : "false", standingMs() / 1000, temp,
           raining ? "true" : "false", clogged ? "true" : "false", dosesLeft);

  bool sent = mqtt.connected() && mqtt.publish(topicTelemetry.c_str(), msg);
  Serial.println(String(sent ? "Sent: " : "Offline: ") + msg);
}

void checkButton() {
  static bool wasDown = false;
  bool down = digitalRead(BUTTON_PIN) == LOW;
  if (down && !wasDown) {
    delay(30);
    if (digitalRead(BUTTON_PIN) == LOW) {
      standingSince = 0;
      clogged = false;
      dosesLeft = DOSES_WHEN_FULL;
      store.putInt("doses", dosesLeft);
      Serial.println("Button: gutter cleaned and hopper refilled");
    }
  }
  wasDown = down;
}

void checkSerial() {
  if (!Serial.available()) return;
  char c = Serial.read();
  if (c == 'd') {
    Serial.println("Testing the dropper (not counted as a dose)");
    dropOnePortion();
  } else if (c == 'c') {
    Serial.println("Live sensor values for 20 seconds");
    for (int i = 0; i < 20; i++) {
      int level = digitalRead(LEVEL_PIN);
      Serial.printf("water sensor=%d (%d mV)  rain DO=%d  temp=%.2f C\n",
                    level, levelMillivolts(), digitalRead(RAIN_PIN),
                    tempSensor.getTempCByIndex(0));
      tempSensor.requestTemperatures();
      delay(1000);
    }
  }
}

void setup() {
  Serial.begin(115200);

  pinMode(LEVEL_PIN, INPUT);
  pinMode(RAIN_PIN, INPUT);
  pinMode(BUTTON_PIN, INPUT_PULLUP);

  store.begin("gutter", false);
  dosesLeft  = store.getInt("doses", DOSES_WHEN_FULL);
  lastDoseId = store.getString("doseId", "");

  dropper.setPeriodHertz(50);
  dropper.attach(SERVO_PIN, 500, 2500);
  dropper.write(ANGLE_CLOSED);
  delay(500);
  dropper.detach();

  tempSensor.begin();
  tempSensor.setWaitForConversion(false);
  tempSensor.requestTemperatures();

  WiFi.mode(WIFI_STA);
  mqtt.setServer(MQTT_SERVER, 1883);
  mqtt.setBufferSize(512);
  mqtt.setSocketTimeout(3);
  mqtt.setCallback(onMessage);
}

void loop() {
  keepWifi();
  keepMqtt();
  mqtt.loop();
  checkButton();
  checkSerial();

  if (millis() - lastRead >= 1000) {
    lastRead = millis();
    readSensors();
    updateClogState();
  }
  if (millis() - lastPublish >= PUBLISH_EVERY_MS) {
    lastPublish = millis();
    publishTelemetry();
  }
}
