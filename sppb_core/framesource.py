"""framesource.py —— 帧来源抽象

纯算法层不关心帧从哪来。它只向「帧来源」要两样东西：
    1. 逐帧的 2D 关键点（已经检测好的）
    2. 视频元信息（宽、高、帧率）

PC 端实现在 framesource_opencv.py（OpenCV + MediaPipe）。
安卓端将来实现同一个 Protocol：CameraX 的 ImageAnalysis 回调里跑 MLKit
PoseDetection，把每个 `pose.getPoseLandmark(i)` 塞进 `Landmark` 即可，
一行 cv2 都不用写。

为什么要单独抽出「检测」这一层：
    仓库里原先每个脚本各跑一遍检测，同一段视频能得出不同结论
    （quality_check.py 文档里记着「2 次 vs 6 次」的教训）。
    现在统一成：帧来源 -> PoseStream -> 纯算法模块。
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Iterator, Protocol, Sequence, runtime_checkable

from .landmarks import Keypoints


@dataclass(frozen=True)
class VideoInfo:
    """帧来源的元信息。width/height 是原始图像像素尺寸，fps 是标称帧率。"""
    width: int
    height: int
    fps: float

    def as_dict(self) -> dict:
        return {"width": int(self.width), "height": int(self.height), "fps": float(self.fps)}


@dataclass(frozen=True, slots=True)
class PoseFrame:
    """一帧。t 是时间戳（秒）；keypoints 为 None 表示这一帧没检出人。"""
    index: int
    t: float
    keypoints: Keypoints | None


@runtime_checkable
class FrameSource(Protocol):
    """帧来源的最小能力集合。

    实现者只需保证：
      - info 在 open 时确定；
      - iter_pose_frames() 产出的 PoseFrame 按 index 递增、t 单调不减；
      - 关掉来源用 close()（幂等）。
    """

    @property
    def info(self) -> VideoInfo: ...

    def iter_pose_frames(self) -> Iterator[PoseFrame]: ...

    def close(self) -> None: ...


class SequencesFrameSource:
    """内存版帧来源：直接给一串「已检测好」的帧。

    用途：
      - 回归测试 / 单元测试（喂 CSV 里存下来的关键点）
      - 安卓端把 CameraX 回调攒成序列后一次性交给算法层
      - PC 端复用现有 *_pose.csv，不必重跑模型
    """

    def __init__(self, info: VideoInfo, frames: Sequence[PoseFrame]):
        self._info = info
        self._frames = list(frames)
        self._closed = False

    @property
    def info(self) -> VideoInfo:
        return self._info

    def iter_pose_frames(self) -> Iterator[PoseFrame]:
        yield from self._frames

    def close(self) -> None:
        self._closed = True

    # -- 构造辅助 ---------------------------------------------------------
    @classmethod
    def from_keypoints(cls, info: VideoInfo,
                       items: Iterable[tuple[int, float, Keypoints | None]]) -> "SequencesFrameSource":
        return cls(info, [PoseFrame(i, float(t), kp) for i, t, kp in items])


def sample_frames(source: FrameSource) -> tuple[list[PoseFrame], VideoInfo]:
    """跑完整个来源，返回帧列表 + 元信息（用完自动 close）。"""
    info = source.info
    try:
        frames = list(source.iter_pose_frames())
    finally:
        source.close()
    return frames, info
