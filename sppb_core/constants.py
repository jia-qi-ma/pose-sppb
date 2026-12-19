"""constants.py —— 所有阈值 / 魔法数字的唯一出处

规则（本次重构的硬约束）：
    数值**一个都不许改**。每一行都标出原始出处（文件:行号），便于回查。
    要调参只能改这里，并且必须同步更新 scripts/compare_core.py 的允许差异清单。

大部分常量来自 2026-12-01 前后已跑通的版本；行号对应重构前的仓库状态。
"""
from __future__ import annotations

# ---------------------------------------------------------------------------
# 1. 5 次起坐 —— 髋高状态机   [count_sts.py]
# ---------------------------------------------------------------------------
# count_sts.py:46  5 / 95 分位数容忍带
OUTLIER_P5, OUTLIER_P95 = 5.0, 95.0
# count_sts.py:48  带外判定：> p95 + 0.3*span 或 < p5 - 0.5*span
OUTLIER_HIGH_K, OUTLIER_LOW_K = 0.3, 0.5
# count_sts.py:47  防止 span=0 时除零
SPAN_EPS = 1e-6
# count_sts.py:41  有效帧少于这个数就放弃
MIN_VALID_FRAMES = 10
# count_sts.py:36  中值滤波窗口（帧）
SMOOTH_K = 5
# count_sts.py:62-63  站立/坐下基线分位
STAND_BASELINE_PCT, SIT_BASELINE_PCT = 10, 90
# count_sts.py:65  髋高总幅度小于这个值 -> 认为没有真正的坐下站起动作
MIN_HIP_SPAN = 0.02
# count_sts.py:69-70  迟滞带：上阈 0.62、下阈 0.38（中间 24% 不敏感带）
TH_SIT_FRAC, TH_STAND_FRAC = 0.62, 0.38
# count_sts.py:60  状态切换要连续持续的秒数
MIN_HOLD_SEC = 0.30
# count_sts.py:71  至少连续帧数下限
MIN_HOLD_FRAMES_MIN = 2

# compare_stopwatch.py:30  「坐稳」段最短持续（秒），用来跳过开头的准备动作
STABLE_SIT_MIN_SEC = 1.0
# run_sppb.py:98  站直时刻回溯窗口（帧）：在判定的站起帧前 15 帧里找第一次越过站立阈值
PRECISE_BACKTRACK_FRAMES = 15
# 起坐要完整的次数
STS_TARGET_REPS = 5

# 5 次起坐评分（秒）  [run_sppb.py:30-38]
STS_SCORE_BOUNDS = (
    (11.19, 4),   # <= 11.19 -> 4
    (13.69, 3),   # <= 13.69 -> 3
    (16.69, 2),   # <= 16.69 -> 2
)                 # 其余 -> 1

# ---------------------------------------------------------------------------
# 2. 平衡三姿势   [balance_pose.py / balance_video.py / sppb_report.py]
# ---------------------------------------------------------------------------
# balance_pose.py:67  脚长像素下限（<1px 判无效）
FOOT_LEN_MIN_PX = 1.0
# balance_pose.py:88-89  肩宽像素下限
SHOULDER_MIN_PX = 1.0
# balance_pose.py:66  方向向量归一化的除零保护
NORM_EPS = 1e-6
# balance_pose.py:106  前后错开 > 0.70 脚长 -> 全足距
ALONG_TANDEM_TH = 0.70
# balance_pose.py:108  左右分开 > 0.70 脚长 -> 并排
ACROSS_TOGETHER_TH = 0.70
# balance_video.py:66  滑窗多数票窗口（帧）
BALANCE_VOTE_WIN = 30
# balance_video.py:76  段最短持续（秒）
BALANCE_SEG_MIN_SEC = 1.5
# balance_stability.py:147  稳定性分析只取 >= 2.0 秒的段
BALANCE_STAB_MIN_SEC = 2.0
# balance_stability.py:152-153  段内少于 40 帧跳过、metrics 少于 30 帧返回 None
BALANCE_STAB_MIN_FRAMES = 40
BALANCE_METRIC_MIN_FRAMES = 30
# sppb_report.py:32  每个姿势的达标保持时长（秒）
BALANCE_HOLD_SEC = 10.0
# sppb_report.py:34  滑窗投票在切换点会吃掉头尾各约 0.5 秒，给的容差
BALANCE_HOLD_TOL = 0.35
# sppb_report.py:59  全足距「部分得分」的保持时长下限（秒）
BALANCE_TANDEM_PARTIAL_SEC = 3.0
# sppb_report.py:40-45  refine_bounds：原始标签集合两侧各扩 1.5s，取 3%/97% 分位
REFINE_EXPAND_SEC = 1.5
REFINE_MIN_LABELS = 10
REFINE_LO_FRAC, REFINE_HI_FRAC = 0.03, 0.97
# balance_stability.py:88-92  手臂外展：腕 - 肩横向距离 > 0.75 肩宽，间隔 > 0.5s 重新计数
ARM_OUT_TH = 0.75
ARM_OUT_GAP_SEC = 0.5
# balance_stability.py:76-77  挪脚：0.10 肩宽跳变，保持 0.4s
FOOT_JUMP_TH = 0.10
FOOT_JUMP_HOLD_SEC = 0.4
# balance_stability.py:70  挪脚检测前的中值平滑窗口
ANK_SMOOTH_K = 15
# balance_stability.py:77,92  【已知不一致项】挪脚保持帧数与手臂外展间隔帧数
#   原实现写死了 30fps（max(3,int(0.4*30)) / int(0.5*30)），没用真实帧率。
#   60fps 视频上这相当于 0.2s / 0.25s。重构只是把这个 30 提出来，
#   **不改数值**，否则会改变既有输出；要不要按真实 fps 走留给后续单独评审。
STABILITY_REF_FPS = 30
# balance_stability.py:120-121,123  trim_edges：MAD×1.4826，2.5 倍阈值，下限 0.03 肩宽
MAD_K = 1.4826
TRIM_K = 2.5
TRIM_FLOOR = 0.03
TRIM_HOLD_SEC = 0.6
# balance_stability.py:30  肩宽像素 < 10 的帧直接跳过
STAB_SHOULDER_MIN_PX = 10
# balance_stability.py:137  裁剪后剩余长度不足 hold*3 就不裁
TRIM_MIN_MULT = 3

# ---------------------------------------------------------------------------
# 3. 4 米步速   [sppb_report.py / walk_cross.py]
# ---------------------------------------------------------------------------
# 4 米这个距离由人工卷尺确认，算法不验证（NOTES.md 第 12 节）
WALK_DISTANCE_M = 4.0
# 汇总口径。出处 sppb_report.py:326-338：
#     n_items = 本次实际跑了哪几项（0..3）
#     full    = 4 * n_items        <-- 「满分」跟着实测项数走，不是固定 12
#     总分    = 平衡原始分 + 步速分 + 起坐分（平衡原始分最高 4，见 balance.py）
# 所以三项全测时分子可能超过 12（平衡 4 + 步速 4 + 起坐 4 = 12 是巧合的地板，
# 平衡的「全足距部分得分」口径不会让它超过 4；真正的偏差见 docs 的坑清单）。
TOTAL_PER_ITEM = 4
N_ITEMS = 3
# sppb_report.py:101  / walk_cross.py:68  髋部 x 中值滤波窗口（帧）
WALK_SMOOTH_K = 9
# sppb_report.py:67-73  单步计时评分（秒）
WALK_SCORE_BOUNDS = (
    (4.83, 4),    # <  4.83 -> 4（注意这里是严格小于，与原实现一致）
    (6.20, 3),    # <= 6.20 -> 3
    (8.70, 2),    # <= 8.70 -> 2
)                 # 其余 -> 1

# ---------------------------------------------------------------------------
# 4. 视频质量校验   [quality_check.py]
# ---------------------------------------------------------------------------
# quality_check.py:107-110  检出率
DETECT_FATAL, DETECT_WARN = 0.45, 0.75
# quality_check.py:112-115  人体高度（像素）
BODY_H_FATAL, BODY_H_WARN = 260, 400
# quality_check.py:117-120  踝关节可见度
ANKLE_VIS_FATAL, ANKLE_VIS_WARN = 0.4, 0.6
# quality_check.py:123-126  平衡项脚长（像素）
FOOT_PX_FATAL, FOOT_PX_WARN = 55, 80
# quality_check.py:129-132  起坐项髋高幅度下限
STS_HIP_SPAN_MIN = 0.08
# quality_check.py:128  髋高序列少于 30 帧就不用做起坐完整性检查
STS_QLTY_MIN_FRAMES = 30
# quality_check.py:148-153  站起次数门槛：<4 拒绝，<5 警告
STS_MIN_STANDS_FATAL, STS_MIN_STANDS_WARN = 4, 5

# 平衡 / 步速类质量检查的脚长硬门槛（README「脚长 >= 80 像素」）
FOOT_PX_REQUIRED = 80

# ---------------------------------------------------------------------------
# 5. 视频解码与采样
# ---------------------------------------------------------------------------
# analyze_video.py:55  OpenCV 读不到帧率时的兜底
DEFAULT_FALLBACK_FPS = 25.0
# balance_video.py / quality_check.py / sppb_report.py 取不到视频信息时的兜底
DEFAULT_VIDEO_SIZE = (1920, 1080)
DEFAULT_VIDEO_FPS = 30.0
# count_sts.main:106  --fps 参数默认值（实际会被 CSV 时间轴覆盖）
CLI_DEFAULT_FPS = 30.0


def score_rule(bounds, value: float) -> int:
    """按 (上界, 分数) 列表打分，命中即返回。bounds 的最后一项之外返回 1 分。

    注意两处原始实现的边界写法并不统一：
        run_sppb.score_5xsts  : <= 11.19 / <= 13.69 / <= 16.69  （闭区间）
        sppb_report.score_walk: <  4.83 / <= 6.20 / <= 8.70     （第一档开区间）
    bounds 里用 (上限, 分数, strict) 三元组表达，strict=True 表示「严格小于」。
    """
    for row in bounds:
        limit, score = row[0], row[1]
        strict = row[2] if len(row) > 2 else False
        if (value < limit) if strict else (value <= limit):
            return int(score)
    return 1


# 给 score_rule 用的展开形式
STS_SCORE_TABLE = tuple((lim, sc, False) for lim, sc in STS_SCORE_BOUNDS)
WALK_SCORE_TABLE = ((4.83, 4, True), (6.20, 3, False), (8.70, 2, False))
