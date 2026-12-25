# Training the larvae model

These scripts made [backend/model/larvae.onnx](../backend/model/larvae.onnx). You do not need them to run the system, because the trained model is already in this repository.

| Script | What it does |
|---|---|
| `prepare.py` | Builds the training, validation and test pictures from the downloaded photos |
| `train.py` | Trains YOLO11n for 30 rounds and exports `model/larvae.onnx` |
| `evaluate.py` | Scores the model on the test pictures |
| `detect.py` | Finds larvae in one photo |
| `test_print.py` | Tries 100 simulated phone photos of a printed picture |

## Install

Python 3.12 or newer and an NVIDIA graphics card. We used an RTX 4050 laptop.

```powershell
cd training
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
```

## Get the photos

The photos are not in this repository. Download them and unzip them here:

| Photos | Folder |
|---|---|
| [mosquito-larvae-dataset](https://www.kaggle.com/datasets/bodrul7/mosquito-larvae-dataset), listed as MIT | `data/raw/phone_photos/data/` (it holds `train`, `valid` and `test`) |
| [stagnant-water-dataset](https://www.kaggle.com/datasets/monumental610/stagnant-water-dataset), CC0 | `data/raw/neg/stagnant-water-dataset/` |
| [drainage-channel-images](https://www.kaggle.com/datasets/irenemargi/drainage-channel-images), Apache 2.0 | `data/raw/neg/drainage-channel-images/` |
| [COCO128](https://github.com/ultralytics/assets/releases/download/v0.0.0/coco128.zip), from Ultralytics | `data/raw/coco/coco128/` |

Copy `demo/larvae-print.jpg` into a folder `candidates/` here. `prepare.py` then keeps photos that look like the demo picture out of the training.

## Train and test

```powershell
.venv\Scripts\python prepare.py
.venv\Scripts\python train.py          # about 25 minutes
.venv\Scripts\python evaluate.py
```

Our model was trained in two stages: 40 rounds from `yolo11n.pt` without the pictures of groups, then 30 rounds with them, by giving `train.py` the weights of the first stage. A new training gives a similar model, not an identical one.

To use a new model, copy `model/larvae.onnx` to `backend/model/` and restart the backend. To score the model of this repository instead, copy it to `training/model/` first.

## Test results

Photos from one filming session, and near-copies, were kept together, so the test pictures are new to the model.

| Test pictures | Number | Right about "larvae or not" |
|---|---|---|
| Real photos of larvae | 269 | 93.7% |
| Simulated phone photos of prints | 269 | 95.5% |
| Computer-made groups of small larvae | 200 | 99.5% |
| No larvae: puddles, drains, everyday scenes | 297 | 97.3% |

In the groups it marked 733 of 902 larvae (81%), with 159 extra boxes, so the count is approximate.
