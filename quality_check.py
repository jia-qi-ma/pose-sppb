"""quality_check.py —— 视频质量校验

原则：宁可拒绝分析，也不给一个看起来正常的错误分数。

检查项
    通用    检出率、人体高度像素、踝关节可见度
    平衡    脚部像素（决定能不能分清三种站姿）
    起坐    髋高变化幅度（决定有没有真的坐下站起）
    步速    是否越过两条起止线

判定分三级
    拒绝  不给分数，提示重拍
    警告  出分数，但标注"结果可能不可靠"
    通过  正常出分
"""
import sys

import cv2
import mediapipe as mp
import numpy as np
from mediapipe.tasks import python
from mediapipe.tasks.python import vision

MODEL = r"D:/WORKBUDDYproject/pose-sppb/pose_landmarker_lite.task"


def angle3(a, b, c):
    """三点夹角（度），b 为顶点"""
    ba = np.array([a[0] - b[0], a[1] - b[1]], dtype=float)
    bc = np.array([c[0] - b[0], c[1] - b[1]], dtype=float)
    den = np.linalg.norm(ba) * np.linalg.norm(bc)
    if den < 1e-6:
        return float("nan")
    return float(np.degrees(np.arccos(np.clip(np.dot(ba, bc) / den, -1, 1))))


def collect(video):
    """逐帧检测，收集质量指标"""
    base = python.BaseOptions(model_asset_path=MODEL)
    opts = vision.PoseLandmarkerOptions(
        base_options=base, running_mode=vision.RunningMode.VIDEO, num_poses=1,
        min_pose_detection_confidence=0.5, min_tracking_confidence=0.5)
    lm = vision.PoseLandmarker.create_from_options(opts)

    cap = cv2.VideoCapture(str(video))
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    total = 0
    hit = 0
    body_h, foot_px, ankle_vis = [], [], []
    hip_y, knee, times = [], [], []

    i = 0
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        total += 1
        h, w = frame.shape[:2]
        res = lm.detect_for_video(
            mp.Image(image_format=mp.ImageFormat.SRGB,
                     data=cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)),
            int(i * 1000 / fps))
        if res.pose_landmarks:
            hit += 1
            p = res.pose_landmarks[0]
            pts = [(q.x * w, q.y * h) for q in p]
            times.append(i / fps)
            body_h.append(abs(pts[27][1] - pts[0][1]))
            foot_px.append((np.hypot(pts[31][0] - pts[29][0], pts[31][1] - pts[29][1]) +
                            np.hypot(pts[32][0] - pts[30][0], pts[32][1] - pts[30][1])) / 2)
            ankle_vis.append(min(p[27].visibility, p[28].visibility))
            hip_y.append((p[23].y + p[24].y) / 2)
            kl = angle3(pts[23], pts[25], pts[27])
            kr = angle3(pts[24], pts[26], pts[28])
            knee.append(np.nanmean([kl, kr]))
        i += 1

    cap.release()
    lm.close()

    return {
        "total": total,
        "hit": hit,
        "detect_ratio": hit / total if total else 0,
        "fps": fps,
        "duration": total / fps if fps else 0,
        "body_h": float(np.median(body_h)) if body_h else 0,
        "foot_px": float(np.median(foot_px)) if foot_px else 0,
        "ankle_vis": float(np.median(ankle_vis)) if ankle_vis else 0,
        "hip_y": np.array(hip_y) if hip_y else np.array([]),
        "knee": np.array(knee) if knee else np.array([]),
        "times": np.array(times) if times else np.array([]),
    }


def count_cycles(y, fps=30.0):
    """简化状态机，只数「站起」次数。

    幅度大不代表动作对：原地半蹲的幅度可能比标准起坐还大，
    所以必须靠状态切换次数来判，而不是靠幅度。
    """
    if len(y) < 30:
        return 0
    stand = np.percentile(y, 10)
    sit = np.percentile(y, 90)
    span = sit - stand
    if span < 0.05:
        return 0

    th_sit = stand + 0.62 * span
    th_stand = stand + 0.38 * span
    min_frames = max(2, int(0.30 * fps))

    state = "sit" if y[0] > (th_sit + th_stand) / 2 else "stand"
    n_stand = 0
    pending, cnt = None, 0
    for v in y:
        if v > th_sit:
            target = "sit"
        elif v < th_stand:
            target = "stand"
        else:
            pending, cnt = None, 0
            continue
        if target == state:
            pending, cnt = None, 0
            continue
        if pending == target:
            cnt += 1
        else:
            pending, cnt = target, 1
        if cnt >= min_frames:
            state = target
            if state == "stand":
                n_stand += 1
            pending, cnt = None, 0
    return n_stand


def judge(m, kind):
    """返回 (等级, 问题列表)。等级：拒绝 / 警告 / 通过"""
    fatal, warn = [], []

    if m["detect_ratio"] < 0.45:
        fatal.append(f"只有 {m['detect_ratio']*100:.0f}% 的帧能检测到人，画面里可能没有人或严重遮挡")
    elif m["detect_ratio"] < 0.75:
        warn.append(f"检出率 {m['detect_ratio']*100:.0f}%，偏低，可能中途有人出画")

    if m["body_h"] < 260:
        fatal.append(f"人体高度仅 {m['body_h']:.0f} 像素，太远，关键点会不稳（建议 ≥ 400）")
    elif m["body_h"] < 400:
        warn.append(f"人体高度 {m['body_h']:.0f} 像素，偏小")

    if m["ankle_vis"] < 0.4:
        fatal.append(f"踝关节可见度仅 {m['ankle_vis']:.2f}，脚被遮挡或光线不足")
    elif m["ankle_vis"] < 0.6:
        warn.append(f"踝关节可见度 {m['ankle_vis']:.2f}，偏低")

    if kind == "balance":
        if m["foot_px"] < 55:
            fatal.append(f"脚长仅 {m['foot_px']:.0f} 像素，无法区分三种站姿（需 ≥ 80）")
        elif m["foot_px"] < 80:
            warn.append(f"脚长 {m['foot_px']:.0f} 像素，接近下限，建议靠近相机")

    if kind == "sts":
        if len(m["hip_y"]) > 30:
            span = float(np.percentile(m["hip_y"], 95) - np.percentile(m["hip_y"], 5))
            if span < 0.08:
                fatal.append(f"髋部高度只变化了 {span:.3f}，没有真正坐下再站起")

            # 复用已验证的状态机：它能区分"真坐下"和"原地半蹲"
            try:
                from compare_stopwatch import first_stable_sit
                from count_sts import detect_events, fill_and_smooth

                ys = fill_and_smooth(m["hip_y"])
                if ys is not None:
                    events, _, _ = detect_events(ys, m["fps"])
                    k = first_stable_sit(events, m["times"])
                    if k is None:
                        fatal.append("找不到稳定的坐姿段，没有真正坐到椅子上")
                    else:
                        stands = [j for j, s in events[k + 1:] if s == "stand"]
                        m["cycles"] = len(stands)
                        if len(stands) < 4:
                            fatal.append(
                                f"只识别到 {len(stands)} 次完整站起，"
                                "动作可能没做到位（要坐到底再站直，共 5 次）")
                        elif len(stands) < 5:
                            warn.append(f"识别到 {len(stands)} 次站起，少做或少识别一次")
            except Exception as e:
                warn.append(f"动作完整性检查未执行：{e}")

    if fatal:
        return "拒绝", fatal + warn
    if warn:
        return "警告", warn
    return "通过", []


def main():
    if len(sys.argv) < 3:
        print("用法: python quality_check.py 视频 类型(sts/balance/walk)")
        return 1
    video, kind = sys.argv[1], sys.argv[2]

    m = collect(video)
    print(f"视频 {m['duration']:.1f}s / {m['total']} 帧 / {m['fps']:.1f}fps")
    print(f"  检出率       {m['detect_ratio']*100:5.1f}%")
    print(f"  人体高度     {m['body_h']:5.0f} px")
    print(f"  脚长         {m['foot_px']:5.0f} px")
    print(f"  踝可见度     {m['ankle_vis']:5.2f}")
    if len(m["hip_y"]) > 10:
        print(f"  髋高变化幅度 {(np.percentile(m['hip_y'],95)-np.percentile(m['hip_y'],5)):.3f}")

    level, issues = judge(m, kind)
    print(f"\n判定：{level}")
    for it in issues:
        print(f"  - {it}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
