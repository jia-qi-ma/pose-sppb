"""sppb_core —— SPPB 纯算法层（平台无关）

    from sppb_core import sts, balance, walk, quality, summary
    from sppb_core.framesource import PoseFrame, VideoInfo, SequencesFrameSource

设计约束
    - 只依赖 numpy 与标准库；cv2 / mediapipe 只出现在 framesource_opencv。
    - 所有阈值集中在 constants.py，每个常量都标注「文件:行号」出处。
    - 结果一律是 dataclass，`as_dict()` 产出可直接 JSON 序列化的结构。
    - adaptive 按时间分析变帧率，保留原始定长帧算法用于对照。
    - 历史入口与旧脚本（根目录 run_sppb.py / balance_video.py / sppb_report.py 等）
      的输出保持 1e-6 内一致，由 scripts/compare_core.py 守护。

坐标约定
    x、y 归一化到 [0,1]，原点左上。**z 一律不用**（见 landmarks.py 头注释）。
"""
from __future__ import annotations

from . import balance, constants, landmarks, quality, signals, sts, summary, walk
from .framesource import FrameSource, PoseFrame, SequencesFrameSource, VideoInfo, sample_frames
from .landmarks import Keypoints, Landmark

__all__ = [
    "constants", "landmarks", "signals", "sts", "balance", "walk", "quality", "summary",
    "Keypoints", "Landmark", "VideoInfo", "PoseFrame", "FrameSource",
    "SequencesFrameSource", "sample_frames",
]

__version__ = "1.2.0"
