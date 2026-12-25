import os
import shutil
import sys

from ultralytics import YOLO

if __name__ == "__main__":
    model = YOLO(sys.argv[1] if len(sys.argv) > 1 else "yolo11n.pt")
    model.train(data="data/larvae/data.yaml", epochs=30, patience=10, imgsz=640, batch=16, workers=2,
                degrees=20, flipud=0.5, scale=0.6, hsv_h=0.03, close_mosaic=10,
                project=os.path.abspath("runs"), name="larvae", exist_ok=True, seed=0)
    os.makedirs("model", exist_ok=True)
    best = YOLO("runs/larvae/weights/best.pt")
    shutil.copy(best.export(format="onnx", imgsz=640, opset=12, simplify=True), "model/larvae.onnx")
