"""quality_check.py —— 视频质量校验

原则：宁可拒绝分析，也不给一个看起来正常的错误分数。

数据来源
    统一从 analyze_video.py 生成的 CSV 读，不再自己跑一遍检测。
    之前各模块各跑一次，同一段视频能得出不同结果（2 次 vs 6 次），
    这是必须消除的不确定性。

检查项
    通用    检出率、人体高度像素、踝关节可见度
    平衡    脚部像素（决定能不能分清三种站姿）
    起坐    髋高变化幅度 + 状态机确认存在稳定坐姿

判定分三级
    拒绝  不给分数，提示重拍
    警告  出分数，但标注"结果可能不可靠"
    通过  正常出分
"""
import csv
import sys
from pathlib import Path

import cv2
import numpy as np

from run_sppb import to_csv


def angle3(a, b, c):
    """三点夹角（度），b 为顶点"""
    ba = np.array([a[0] - b[0], a[1] - b[1]], dtype=float)
    bc = np.array([c[0] - b[0], c[1] - b[1]], dtype=float)
    den = np.linalg.norm(ba) * np.linalg.norm(bc)
    if den < 1e-6:
        return float("nan")
    return float(np.degrees(np.arccos(np.clip(np.dot(ba, bc) / den, -1, 1))))


def collect(video):
    """从统一 CSV 读指标，保证与出分用的是同一份数据"""
    video = Path(video)
    csv_path = to_csv(video)

    cap = cv2.VideoCapture(str(video))
    w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)) or 1920
    h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)) or 1080
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    cap.release()

    return collect_from_rows(csv_path, w, h, fps)


def collect_from_rows(csv_path, w, h, fps, fps_reported=None):
    """collect() 的纯数据版本：只吃 CSV 行 + 已有帧尺寸/帧率。

    原 collect() 里除了读 CSV，只额外拿了 w/h/fps 三个量，
    这里把它们显式传进来，方便没有视频文件时（或安卓端）复用同一份统计。
    fps_reported 给 None 时，返回值里的 fps 就是传进来的 fps。
    """
    csv_path = Path(csv_path)
    fps = fps if fps_reported is None else fps_reported
    rows = list(csv.DictReader(open(csv_path, encoding="utf-8")))

    def num(r, key):
        try:
            return float(r[key])
        except (KeyError, TypeError, ValueError):
            return float("nan")

    body_h, foot_px, ankle_vis = [], [], []
    hip_y, knee, times = [], [], []
    hit = 0

    for r in rows:
        t = num(r, "t")
        if np.isnan(t) or np.isnan(num(r, "p23_y")):
            continue
        hit += 1
        times.append(t)

        def pt(i):
            return num(r, f"p{i}_x") * w, num(r, f"p{i}_y") * h

        head = pt(0)
        a_l, a_r = pt(27), pt(28)
        body_h.append(abs(a_l[1] - head[1]))

        h_l, h_r = pt(29), pt(30)
        t_l, t_r = pt(31), pt(32)
        foot_px.append((np.hypot(t_l[0] - h_l[0], t_l[1] - h_l[1]) +
                        np.hypot(t_r[0] - h_r[0], t_r[1] - h_r[1])) / 2)

        ankle_vis.append(min(num(r, "p27_v"), num(r, "p28_v")))
        hip_y.append((num(r, "p23_y") + num(r, "p24_y")) / 2)
        knee.append(np.nanmean([angle3(pt(23), pt(25), a_l),
                                angle3(pt(24), pt(26), a_r)]))

    return {
        "total": len(rows),
        "hit": hit,
        "detect_ratio": hit / len(rows) if rows else 0,
        "fps": fps,
        "duration": len(rows) / fps if fps else 0,
        "body_h": float(np.median(body_h)) if body_h else 0.0,
        "foot_px": float(np.median(foot_px)) if foot_px else 0.0,
        "ankle_vis": float(np.median(ankle_vis)) if ankle_vis else 0.0,
        "hip_y": np.array(hip_y) if hip_y else np.array([]),
        "knee": np.array(knee) if knee else np.array([]),
        "times": np.array(times) if times else np.array([]),
        "csv": str(csv_path),
    }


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

            # 复用已验证的状态机：它能区分「真坐下」和「原地半蹲」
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
    print(f"数据源 {Path(m['csv']).name}")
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
