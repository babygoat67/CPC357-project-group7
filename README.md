# Aedes Gutter Monitor

An IoT system that notices a clogged roof gutter, reminds the resident to clear it, and releases a small portion of larvicide only when mosquito larvae have been seen in the trapped water.

Built by Group 7 for CPC357 with a NodeMCU-32S and Google Cloud, for SDG 11 (Sustainable Cities and Communities).

**Contents:** [Project description](#project-description) · [Requirements and dependencies](#requirements-and-dependencies) · [Setup and installation](#setup-and-installation) · [Tests](#tests) · [Folders](#folders) · [Known limits](#known-limits) · [Credits and licences](#credits-and-licences)

## Project description

### The problem

A clogged gutter holds rainwater out of sight, where mosquitoes can breed. In a survey of 123 houses in Guadeloupe, 35 had *Aedes aegypti* larvae in their roof gutters ([Gustave et al., 2012](https://pmc.ncbi.nlm.nih.gov/articles/PMC3323855/)). Nobody checks a roof every week, so this system checks for them.

### What the system does

1. **Detects a clog.** If water is still at the sensor some time after the rain has stopped, the gutter is clogged.
2. **Reminds the resident** with a banner on the dashboard and, if it is set up, a Telegram message.
3. **Looks for larvae.** When the gutter is clogged, a phone used as the camera starts scanning by itself. Every 10 seconds our own trained YOLO11n model checks one frame, until larvae are confirmed.
4. **Counts down to adult mosquitoes.** The countdown starts when larvae are found in two scans in a row. The water temperature sets the time: about 9 days at 28 °C, and less in warmer water.
5. **Releases larvicide only as a last step.** If the gutter is still clogged 3 days before adults are possible, one portion is released. A gutter cleared in time gets none. The board checks again by itself before it turns the servo.
6. **Ranks areas by risk.** The dashboard shows which area has the most gutters with larvae. This part uses simulated data.

### Why it fits SDG 11

- **Safer homes.** Gutters are a breeding place that people rarely see. The resident hears about it before the larvae become adults.
- **Less chemical.** Larvicide goes only into a gutter where larvae were found and that nobody cleared in time.
- **Better use of city resources.** "Risk by area" shows which area to check first. With real data from many homes, a city could send its teams there.

### How it fits together

```mermaid
flowchart LR
  subgraph Gutter["Roof gutter (edge)"]
    L[SEN0204<br>water level] --> E[NodeMCU-32S]
    T[KIT0021 DS18B20<br>water temperature] --> E
    R[Rain sensor] --> E
    E --> S[SG90 servo<br>larvicide dropper]
  end
  subgraph VM["Google Cloud VM"]
    M[Mosquitto<br>MQTT broker] <--> B[Backend app.py<br>countdown and rules]
    B <--> DB[(MongoDB)]
  end
  E <-- "readings, dose command, answer" --> M
  P[Phone camera page] -- "a frame every 10 s" --> B
  B -- frame --> G[Own trained model<br>finds larvae]
  G -- "count and boxes" --> B
  B -- "HTTP, every 2 s" --> W[Flutter web dashboard<br>on the laptop]
  B --> N[Telegram reminder]
  SIM[Simulated gutters] <--> M
```

## Requirements and dependencies

### Hardware

| Part | Used for |
|---|---|
| NodeMCU-32S (ESP32) and breadboard | Reads the sensors, runs the clog rule, talks to the cloud |
| DFRobot SEN0204 | Water level, through the gutter wall |
| DFRobot KIT0021 (DS18B20) | Water temperature |
| Rain sensor module | Tells "raining now" from "clogged" |
| SG90 servo | Opens the flap of the larvicide dropper |
| Push button | "Gutter cleaned and hopper refilled" |
| Jumper wires: 14 male-to-male, 3 male-to-female | Wiring |
| Phone with a camera | Larvae scanning |
| Laptop, USB cable and a 2.4 GHz Wi-Fi hotspot | Upload, dashboard, power and internet for the board |

### Software

| Where | What you need |
|---|---|
| Board | Arduino IDE with the `esp32` boards package by Espressif (compiled with 4.0.0) |
| Cloud | Google Cloud VM with Ubuntu 26.04, Mosquitto, MongoDB, Caddy 2.11 or newer, Git, and Python 3.10 or newer |
| Laptop | Git, Flutter 3.50 or newer, Chrome or Edge |

### Libraries

| Part | Dependencies | Listed in |
|---|---|---|
| Arduino sketch | PubSubClient, ESP32Servo, Arduino_JSON, OneWire, DallasTemperature | Library Manager in Arduino IDE |
| Backend | fastapi, uvicorn, python-multipart, paho-mqtt 2.0 or newer, pymongo, numpy, opencv-python-headless | [backend/requirements.txt](backend/requirements.txt) |
| Dashboard | http, fl_chart, material_ui | [dashboard/pubspec.yaml](dashboard/pubspec.yaml) |
| Backend tests only | pytest, mongomock | [Tests](#tests) |
| Model training only | ultralytics, torch, opencv-python, onnx | [training/requirements.txt](training/requirements.txt) |

## Setup and installation

`YOUR_IP` below means the External IP of your VM. It can change each time the VM starts.

### 1. Get the code

On the laptop:

```bash
git clone https://github.com/babygoat67/CPC357-project-group7.git
```

### 2. Wire the board

Unplug the USB cable before you move any wire.

| Part | Signal | Power | Ground |
|---|---|---|---|
| KIT0021 temperature | GPIO 33 | 3.3 V | GND |
| Rain sensor (DO) | GPIO 14 | 3.3 V | GND |
| SEN0204 water level | GPIO 35 | 3.3 V, **never 5 V** | GND |
| Push button | GPIO 32 | none | GND |
| SG90 servo | GPIO 17 | 5 V | Its own GND pin, away from the sensors |

> The SEN0204 signal is as strong as its supply. On 5 V it could destroy the board's pin.

- **KIT0021:** put the probe wires in its adapter as yellow to A, red to B and black to C, and keep the jumper cap on PULL UP.
- **SEN0204:** mount it on the outside of a plastic gutter, 1 to 2 cm above the bottom. It cannot read through metal. Keep its face dry.
- **Dropper:** an upside-down bottle with a 1 cm hole in its cap. The servo holds a flap under the hole, swings it 90 degrees aside for 0.3 seconds and closes it again.

### 3. Set up the VM

1. In Google Compute Engine, create a VM with **Ubuntu 26.04 LTS x86/64**.
2. Under **VPC network → Firewall**, allow incoming TCP **1883** (MQTT), **8000** (backend), **80 and 443** (https) from `0.0.0.0/0`.
3. In the VM's SSH window, install the MQTT broker and the database:

   ```bash
   sudo apt-get update
   sudo apt-get install -y mosquitto mosquitto-clients gnupg curl git python3-venv
   curl -fsSL https://pgp.mongodb.com/server-9.asc | sudo gpg -o /usr/share/keyrings/mongodb-server-9.gpg --dearmor
   echo "deb [ arch=amd64,arm64 signed-by=/usr/share/keyrings/mongodb-server-9.gpg ] https://repo.mongodb.org/apt/ubuntu resolute/mongodb-org/9.0 multiverse" | sudo tee /etc/apt/sources.list.d/mongodb-org-9.0.list
   sudo apt-get update
   sudo apt-get install -y mongodb-org
   sudo systemctl enable --now mongod
   ```

4. Create the MQTT user `gutter` and choose its password:

   ```bash
   sudo mosquitto_passwd -c /etc/mosquitto/passwd gutter
   sudo chown mosquitto: /etc/mosquitto/passwd
   sudo nano /etc/mosquitto/mosquitto.conf
   ```

   Add these lines above `persistence true` and save:

   ```
   listener 1883 0.0.0.0
   allow_anonymous false
   password_file /etc/mosquitto/passwd
   ```

   Then run `sudo systemctl restart mosquitto`.

### 4. Install and start the backend

In the VM's SSH window:

```bash
cd ~
git clone https://github.com/babygoat67/CPC357-project-group7.git
cd CPC357-project-group7/backend
python3 -m venv venv
venv/bin/pip install -r requirements.txt
cp .env.example .env
nano .env
```

In `.env`, fill in `MQTT_PASSWORD` and make up an `APP_KEY`. The phone page asks for that key. Then:

```bash
set -a; source .env; set +a
venv/bin/python history.py    # makes the simulated history for "Risk by area"
venv/bin/python app.py        # starts the backend, Ctrl+C stops it
```

You should see `MQTT: Success`, and `http://YOUR_IP:8000/api/gutters` answers with a line of text.

To let the backend start with the VM, stop it with Ctrl+C and install it as a service:

```bash
sed -e "s/YOUR_LINUX_USER/$USER/g" -e "s/CPC357_aedes-gutter-monitor/CPC357-project-group7/g" aedes.service | sudo tee /etc/systemd/system/aedes.service
sudo systemctl daemon-reload
sudo systemctl enable --now aedes
```

**Telegram reminders (optional).** Create a bot with **@BotFather** and send it any message. In `.env`, put its token in `TELEGRAM_TOKEN` and your chat ID in `TELEGRAM_CHAT_ID`. The chat ID is the number after `"chat":{"id":` at `https://api.telegram.org/botYOUR_TOKEN/getUpdates`. Then run `sudo systemctl restart aedes`.

### 5. Turn on https for the phone camera

Browsers allow live video only on https. Install [Caddy](https://caddyserver.com/docs/install#debian-ubuntu-raspbian) from its own package source, because Ubuntu's version is too old. Then use the settings in `backend/https/`:

```bash
cd ~/CPC357-project-group7/backend/https
sudo cp Caddyfile /etc/caddy/Caddyfile
sudo mkdir -p /etc/systemd/system/caddy.service.d
sudo cp public-ip.conf /etc/systemd/system/caddy.service.d/
sudo systemctl daemon-reload
sudo systemctl restart caddy
```

Caddy gets a free certificate for the VM's External IP, also after the IP changes. Wait a minute, then `https://YOUR_IP/camera` opens without a warning.

### 6. Upload the sketch

1. In Arduino IDE, install the `esp32` boards package and the five libraries listed above.
2. In `firmware/aedes_gutter/`, copy `secrets.example.h` and name the copy `secrets.h`. Fill in your Wi-Fi details, `YOUR_IP` and the MQTT password. Git ignores this file.
3. Open `aedes_gutter.ino`, choose the board **NodeMCU-32S** and its port, and click **Upload**.
4. Open the Serial Monitor at 115200 baud. It should say `Connecting to MQTT... connected`. Type `c` for live sensor values, or `d` to test the dropper.

### 7. Start the dashboard

In `dashboard/lib/config.dart`, replace `YOUR_IP` with the VM's External IP. If you finished step 5, write `https://` in front and leave out `:8000`, so that the access key you type is encrypted. Then run on the laptop:

```bash
cd dashboard
flutter pub get
flutter run -d chrome --web-port=8080
```

Keep port 8080, because the backend only accepts the dashboard from that address.

### 8. Try it

1. On the phone, open `https://YOUR_IP/camera`, allow the camera and enter your `APP_KEY`. Point it at a print of `demo/larvae-print.jpg` and leave the page open.
2. Hold the water level sensor against a cup of water while the rain plate is dry. After about 25 seconds the dashboard says the gutter is clogged, and the phone starts scanning by itself.
3. After two scans with larvae, the status changes to **Larvae found** and shows the time left to clear the gutter.
4. Turn on **Speed up** in the Countdown section and enter your `APP_KEY`. Now 5 seconds count as one day.
5. Take the cup away and the status goes back to **Clear**, without larvicide. Or leave it: about half a minute after you turned on **Speed up** (at 28 °C), the servo turns and the status changes to **Treated**. Then take the cup away, or another portion may be released.

For more gutters on the dashboard, run the simulator on the VM:

```bash
cd ~/CPC357-project-group7/backend
set -a; source .env; set +a
venv/bin/python simulator.py --gutters 10
```

The project starts in demo mode: a clog counts after 20 seconds instead of 2 hours, and the countdown can be sped up. For real use, set `DEMO_MODE` to `false` in both the sketch and `backend/.env`.

### 9. Run it again another day

1. Start the VM and look at its External IP. The services start by themselves.
2. If the IP changed, put the new one in `secrets.h` and upload the sketch, and put it in `dashboard/lib/config.dart`.
3. Turn on the hotspot, then power the board with the water level sensor dry and clear.
4. Start the dashboard as in step 7, and open `https://YOUR_IP/camera` on the phone.
5. When you finish, stop the VM so that it does not use up your credit.

## Tests

From the top folder of the repository:

```bash
cd backend
pip install -r requirements.txt pytest mongomock
python -m pytest

cd ../dashboard
flutter test
```

## Folders

| Folder | What is in it |
|---|---|
| `firmware/aedes_gutter/` | Arduino sketch for the NodeMCU-32S |
| `backend/` | Python backend, camera page, simulator and tests |
| `backend/https/` | Caddy settings that give the phone page its https address |
| `backend/model/` | The trained larvae detection model |
| `training/` | Scripts that trained and tested the model, see [training/README.md](training/README.md) |
| `dashboard/` | Flutter web dashboard |
| `demo/` | Larvae picture to print for the demo |

## Known limits

- The model finds mosquito larvae. It cannot tell *Aedes* from other mosquitoes, and its count is approximate.
- "Risk by area" and the `sim-` gutters use simulated data, not field evidence. The risk limits (50% and 25%) are our own choice.
- MQTT on port 1883 is not encrypted, and anyone with the VM's address can read the data. A real product needs MQTT over TLS and a login.
- The countdown treats the larvae as just hatched when they are first found. Larvae that are already older become adults sooner than it says.
- If the board loses power, the larvae must be found again before a new countdown starts.
- The dropper's portion is not a tested larvicide dose. The demo uses beads instead.

## Credits and licences

- Larvae model: trained with [Ultralytics YOLO11](https://github.com/ultralytics/ultralytics), licence **AGPL-3.0**. The model file `backend/model/larvae.onnx` comes under the same licence.
- Training photos: listed with their licences in [backend/model/README.md](backend/model/README.md).
- Demo picture: *Culex nigripalpus* larvae, Peggy Greb, USDA Agricultural Research Service, public domain. See [demo/README.md](demo/README.md).