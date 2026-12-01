"""paths.py —— 统一路径，兼容源码运行与 PyInstaller 打包

源码运行时：路径 = 本文件所在目录
打包成 exe 后：路径 = exe 所在目录（模型随包解压到 _MEIPASS）
"""
import sys
from pathlib import Path

FROZEN = getattr(sys, "frozen", False)

APP_DIR = (Path(sys.executable).resolve().parent if FROZEN
           else Path(__file__).resolve().parent)
RES_DIR = Path(getattr(sys, "_MEIPASS", APP_DIR)) if FROZEN else APP_DIR

ROOT = APP_DIR
MODEL = RES_DIR / "pose_landmarker_lite.task"

OUT_DIR = APP_DIR / "samples"
OUT_DIR.mkdir(parents=True, exist_ok=True)
