"""paths.py —— 统一路径，兼容源码运行与 PyInstaller 打包

源码运行时：路径 = 本文件所在目录
打包成 exe 后：路径 = exe 所在目录（模型随包解压到 _MEIPASS）
"""
import shutil
import sys
import tempfile
from pathlib import Path

FROZEN = getattr(sys, "frozen", False)

APP_DIR = (Path(sys.executable).resolve().parent if FROZEN
           else Path(__file__).resolve().parent)
RES_DIR = Path(getattr(sys, "_MEIPASS", APP_DIR)) if FROZEN else APP_DIR

ROOT = APP_DIR


def _model_path(src: Path) -> Path:
    """返回一个 mediapipe 能打开的模型路径。

    mediapipe 的 C++ 层用窄字符打开文件，路径里有中文等非 ASCII 字符时
    会报 FileNotFoundError（文件明明存在）。所以遇到非 ASCII 路径时，
    把模型复制到临时目录，改用一个纯英文路径去加载。
    """
    try:
        str(src).encode("ascii")
        return src
    except UnicodeEncodeError:
        pass

    if not src.exists():
        return src          # 交给上层报原始路径的错误，便于排查

    dst_dir = Path(tempfile.gettempdir()) / "sppb_model"
    dst_dir.mkdir(parents=True, exist_ok=True)
    dst = dst_dir / src.name
    try:
        need_copy = (not dst.exists()) or dst.stat().st_size != src.stat().st_size
    except OSError:
        need_copy = True
    if need_copy:
        shutil.copy2(src, dst)
    return dst


MODEL = _model_path(RES_DIR / "pose_landmarker_lite.task")

OUT_DIR = APP_DIR / "samples"
OUT_DIR.mkdir(parents=True, exist_ok=True)
