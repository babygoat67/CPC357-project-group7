# Larvae detection model

`larvae.onnx` (10 MB) is a YOLO11n model trained on 22 December 2026 to find mosquito larvae, any species.

- Input: 640 x 640 RGB, values 0 to 1. Output: 1 x 5 x 8400 (x, y, width, height, confidence).
- Runs with `numpy` and `opencv-python-headless`, both already in `requirements.txt`. Tested with OpenCV 5.1.0.
- Confidence limit: 0.3, chosen on the validation photos.

Test on photos not used in training, right about "larvae or not": 93.7% of 269 real larvae photos,
95.5% of 269 simulated photos of prints, 97.3% of 297 photos without larvae. The count is approximate.

Training photos:
- [mosquito-larvae-dataset](https://www.kaggle.com/datasets/bodrul7/mosquito-larvae-dataset), listed as MIT
- [stagnant-water-dataset](https://www.kaggle.com/datasets/monumental610/stagnant-water-dataset), CC0
- [drainage-channel-images](https://www.kaggle.com/datasets/irenemargi/drainage-channel-images), Apache 2.0
- COCO128, from Ultralytics

Trained with [Ultralytics YOLO11](https://github.com/ultralytics/ultralytics), licence AGPL-3.0.

The training scripts are in [training/](../../training/README.md).
