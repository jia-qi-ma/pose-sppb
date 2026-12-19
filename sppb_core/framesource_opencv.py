"""framesource_opencv.py —— PC 端的帧来源实现

依赖：cv2 + mediapipe。这是**唯一**允许 import 它们的模块；
sppb_core 其余部分只认 framesource.FrameSource 接口。

另外提供 CsvFrameSource：直接把 *_pose.csv 当成帧来源。
用途是「没有原始视频 / 视频损坏 / 只需要回归算法」的场合 —— 本仓库的
samples 里就有两段原始 mp4 已不可读，只留下 CSV。

安卓端不需要这个文件。它的实现见 docs/CORE-MODULE.md，
要点是：CameraX ImageAnalysis -> MLKit PoseDetection -> PoseFrame 列表
-> SequencesFrameSource。
"""
from __future__ import annotations

import csv
from pathlib import Path
from typing import Iterator

from . import constants as C
from .framesource import FrameSource, PoseFrame, VideoInfo
from .landmarks import Keypoints


# ---------------------------------------------------------------------------
# CSV 帧来源（PC 回归 / 无视频时使用）
# ---------------------------------------------------------------------------
class CsvFrameSource(FrameSource):
    """从 *_pose.csv 读关键点。

    CSV 结构：每行一帧，列 t + p0_x..p32_y(+p{i}_v)。空值 / NaN 的帧
    视作「未检出人」（keypoints=None），与运行时检测失败的处理一致。

    fps 优先取构造参数；否则用时间轴中位间隔反推；都拿不到用 30。
    """

    def __init__(self, path: str | Path, info: VideoInfo | None = None,
                 fps: float | None = None):
        self.path = Path(path)
        self._rows = list(csv.DictReader(open(self.path, encoding="utf-8")))
        self._frames: list[PoseFrame] = []
        for i, r in enumerate(self._rows):
            try:
                t = float(r["t"])
            except (KeyError, TypeError, ValueError):
                continue
            self._frames.append(PoseFrame(index=i, t=t,
                                          keypoints=Keypoints.from_rows(r)))
        if info is None:
            if fps is None:
                fps = self._guess_fps()
            info = VideoInfo(width=C.DEFAULT_VIDEO_SIZE[0],
                             height=C.DEFAULT_VIDEO_SIZE[1], fps=fps)
        elif fps is not None and fps != info.fps:
            info = VideoInfo(info.width, info.height, fps)
        self._info = info
        self._closed = False

    def _guess_fps(self) -> float:
        ts = [f.t for f in self._frames]
        if len(ts) < 2:
            return C.DEFAULT_VIDEO_FPS
        d = sorted(ts[i + 1] - ts[i] for i in range(len(ts) - 1))
        med = d[len(d) // 2]
        return 1.0 / med if med > 0 else C.DEFAULT_VIDEO_FPS

    @property
    def info(self) -> VideoInfo:
        return self._info

    def iter_pose_frames(self) -> Iterator[PoseFrame]:
        yield from self._frames

    def close(self) -> None:
        self._closed = True


# ---------------------------------------------------------------------------
# OpenCV + MediaPipe 帧来源
# ---------------------------------------------------------------------------
class OpenCvPoseFrameSource(FrameSource):
    """逐帧解码 + MediaPipe PoseLandmarker 推理。

    用法（PC 端脚本/CLI 用）：
        src = OpenCvPoseFrameSource("a.mp4")
        frames, info = sample_frames(src)
        result, series = sts.analyze_frames(frames)

    设计要点
      - 这里**只做检测**，不做任何业务判断，也不落 CSV；
      - 时间戳取 cv2 的 POS_MSEC / 1000（与 MediaPipe 的 detect_for_video
        要求毫秒单调递增一致）；
      - model_path 必须显式给。仓库用 paths.MODEL，
        本模块不 import 根目录脚本，避免把桌面端耦合进来。
    """

    def __init__(self, video: str | Path, model_path: str | Path,
                 *,
                 detector=None,
                 max_frames: int | None = None,
                 min_detection_confidence: float = 0.5,
                 fallback_fps: float = C.DEFAULT_FALLBACK_FPS):
        import cv2  # 局部 import：保证纯算法模块在没有 cv2 的环境也能用

        self.path = Path(video)
        self._max_frames = max_frames
        self._cap = cv2.VideoCapture(str(self.path))
        if not self._cap.isOpened():
            raise RuntimeError(f"打不开视频：{self.path}")
        self._cv2 = cv2

        w = int(self._cap.get(cv2.CAP_PROP_FRAME_WIDTH)) or C.DEFAULT_VIDEO_SIZE[0]
        h = int(self._cap.get(cv2.CAP_PROP_FRAME_HEIGHT)) or C.DEFAULT_VIDEO_SIZE[1]
        fps = self._cap.get(cv2.CAP_PROP_FPS) or fallback_fps
        self._info = VideoInfo(width=w, height=h, fps=float(fps))

        self._detector = detector
        self._owns_detector = detector is None
        self._model_path = Path(model_path)
        self._min_det = min_detection_confidence
        if self._owns_detector:
            self._detector = self._make_detector()

    def _make_detector(self):
        from mediapipe.tasks import python as mp_python
        from mediapipe.tasks.python import vision

        base = mp_python.BaseOptions(model_asset_path=str(self._model_path))
        opts = vision.PoseLandmarkerOptions(
            base_options=base, running_mode=vision.RunningMode.VIDEO)
        return vision.PoseLandmarker.create_from_options(opts)

    @property
    def info(self) -> VideoInfo:
        return self._info

    def _detect(self, bgr, ts_ms: int):
        import mediapipe as mp

        rgb = self._cv2.cvtColor(bgr, self._cv2.COLOR_BGR2RGB)
        img = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
        return self._detector.detect_for_video(img, ts_ms)

    def iter_pose_frames(self) -> Iterator[PoseFrame]:
        i = 0
        while True:
            ok, frame = self._cap.read()
            if not ok:
                break
            ts_ms = int(self._cap.get(self._cv2.CAP_PROP_POS_MSEC))
            t = ts_ms / 1000.0
            res = self._detect(frame, ts_ms)
            kp = None
            if getattr(res, "pose_landmarks", None):
                lms = res.pose_landmarks[0]
                kp = Keypoints.from_xy([(lm.x, lm.y) for lm in lms],
                                       [getattr(lm, "visibility", 1.0) for lm in lms])
            yield PoseFrame(index=i, t=t, keypoints=kp)
            i += 1
            if self._max_frames is not None and i >= self._max_frames:
                break

    def close(self) -> None:
        try:
            self._cap.release()
        finally:
            if self._owns_detector and self._detector is not None:
                self._detector.close()
                self._detector = None


def video_size(video: str | Path) -> VideoInfo:
    """只读元信息，不解码不检测（用于快速拿宽高做坐标换算）。"""
    import cv2

    cap = cv2.VideoCapture(str(video))
    try:
        w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)) or C.DEFAULT_VIDEO_SIZE[0]
        h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)) or C.DEFAULT_VIDEO_SIZE[1]
        fps = cap.get(cv2.CAP_PROP_FPS) or C.DEFAULT_VIDEO_FPS
    finally:
        cap.release()
    return VideoInfo(width=w, height=h, fps=float(fps))
