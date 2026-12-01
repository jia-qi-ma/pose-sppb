"""compare_stopwatch.py —— 算法计时 vs 人工秒表

计数口径：
    先找到第一段「坐稳」的状态（持续 >= 1 秒），从那之后开始数站起。
    这样能跳过开头站着整理设备的动作。

计时口径：
    起点 = 第一次起身前，髋高还停在坐下阈值的最后一个时刻
    终点 = 第 5 次站直，髋高第一次越过站立阈值的时刻
"""
import numpy as np

from count_sts import load_series, fill_and_smooth, detect_events

CASES = [
    ("b_185016", 13.39),
    ("b_185105", 12.50),
    ("b_185223", 11.61),
    ("b_185249", 13.54),
]


def thresholds(y):
    stand = np.percentile(y, 10)
    sit = np.percentile(y, 90)
    span = sit - stand
    return stand + 0.62 * span, stand + 0.38 * span


def first_stable_sit(events, t, min_dur=1.0):
    # 从 k=1 开始：events[0] 是程序对首帧的猜测，不能当证据
    for k in range(1, len(events) - 1):
        f, s = events[k]
        if s == "sit" and t[events[k + 1][0]] - t[f] >= min_dur:
            return k
    return None


def measure(t, y, events):
    k = first_stable_sit(events, t)
    if k is None:
        return None, 0, []

    stands = [f for f, s in events[k + 1:] if s == "stand"]
    if len(stands) < 5:
        return None, len(stands), stands

    th_sit, th_stand = thresholds(y)

    i = stands[0]
    while i > 0 and y[i] < th_sit:
        i -= 1
    t_start = t[i]

    j = stands[4]
    while j > 0 and y[j] < th_stand:
        j -= 1
    t_end = t[min(j + 1, len(t) - 1)]

    return t_end - t_start, len(stands), stands


def main():
    print(f"{'片段':<12}{'秒表':>8}{'算法':>8}{'误差':>8}{'站起':>6}")
    errs = []
    for name, sw in CASES:
        path = f"D:/WORKBUDDYproject/pose-sppb/samples/{name}.csv"
        t, y = load_series(path)
        y = fill_and_smooth(y)
        fps = 1.0 / np.median(np.diff(t))
        events, _, _ = detect_events(y, fps)
        dur, n, stands = measure(t, y, events)

        if dur is None:
            print(f"{name:<12}{sw:>8.2f}{'--':>8}{'--':>8}{n:>6}")
            continue

        e = dur - sw
        errs.append(e)
        print(f"{name:<12}{sw:>8.2f}{dur:>8.2f}{e:>+8.2f}{n:>6}")

    if errs:
        a = np.array(errs)
        print(f"\n平均误差 {a.mean():+.2f}s   平均绝对误差 {np.abs(a).mean():.2f}s   最大 {np.abs(a).max():.2f}s")


if __name__ == "__main__":
    main()
