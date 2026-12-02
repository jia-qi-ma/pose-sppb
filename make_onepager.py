"""make_onepager.py —— 生成给老师的一页说明（A4 PDF）

内容固定，改动时直接改下面的 BLOCKS。
"""
import textwrap
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "samples" / "交付说明.pdf"

plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei"]
plt.rcParams["axes.unicode_minus"] = False

INK = "#1a202c"
SUB = "#4a5568"
GREY = "#718096"
ACCENT = "#2c5282"

# (类型, 文本)
BLOCKS = [
    ("h1", "SPPB 简易体能评估工具 · 交付说明"),
    ("sub", "张智博　｜　2026 年 12 月 2 日　｜　单人单机离线运行"),

    ("h2", "一、这是什么"),
    ("body", "用一部手机拍三段视频（5 次起坐、三种平衡站姿、4 米步行），程序自动给出 SPPB 三项分数，"
             "并生成一页 A4 报告。视频全程在本机处理，不联网、不上传。"),

    ("h2", "二、怎么用"),
    ("step", "1. 双击「SPPB评估助手.exe」"),
    ("step", "2. 三行分别选择起坐、平衡、步速视频"),
    ("step", "3. 步速那行点「在图上标线」，翻到地面干净的一帧，先点起点、再点终点"),
    ("step", "4. 点「开始分析」，约 3 分钟出报告，自动打开 PDF"),
    ("body", "报告同时存一份到程序文件夹下的 samples 目录，文件名带日期，可直接打印或存档。"),

    ("h2", "三、拍摄要求（决定结果能不能用）"),
    ("kv", ("5 次起坐", "正面拍摄，全身和椅子都要入镜；双手交叉抱胸；每次完整坐回椅子再站直")),
    ("kv", ("平衡三姿势", "机位斜侧约 30 度，脚要拍大；并排、半足、全足各站 10 秒")),
    ("kv", ("4 米步行", "人横穿画面，全程不出框；走之前说“开始”，过终点线说“结束”")),

    ("h2", "四、能做什么，不能做什么"),
    ("kv", ("能做到", "三项计时与评分、12 分制总分、一条曲线报告、不合格素材自动拦截")),
    ("kv", ("做不到", "判断动作是否规范（如是否坐到底、是否扶了椅子）——这一条必须人工看")),
    ("kv", ("定位", "辅助筛查与记录工具，非诊断设备，不能替代治疗师判断")),

    ("h2", "五、目前验证到哪一步"),
    ("body", "三项功能已在自己身上跑通，各项判定与人工核对一致；起坐站直时刻的误差在 2 帧以内"
             "（约 67 毫秒）。已用开源数据集做过对照，明确了机位约束的定量依据。"),
    ("body", "尚未做的：没有治疗师金标准对照，算不出 κ 值；只有健康青年一个样本；只在同一房间同一机位验证过。"
             "因此现在的结果可以说明流程成立，还不能说明对老年人同样准确。"),

    ("h2", "六、想请老师支持两件事"),
    ("step", "1. 5–10 段老年人测试视频（手机拍即可，拍到全身就行），用于校准阈值"),
    ("step", "2. 如果方便，请一位治疗师对同一批视频评分，作为对照"),
]


def wrap(text, width):
    """按显示宽度折行，中文按 2 计。"""
    out, cur, w = [], "", 0
    for ch in text:
        cw = 2 if ord(ch) > 127 else 1
        if w + cw > width:
            out.append(cur)
            cur, w = "", 0
        cur += ch
        w += cw
    if cur:
        out.append(cur)
    return out or [""]


def main():
    fig = plt.figure(figsize=(8.27, 11.69))
    fig.patch.set_facecolor("white")
    ax = fig.add_axes([0, 0, 1, 1])
    ax.axis("off")
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)

    x_body = 0.09
    y = 0.962
    WIDTH = 71

    for kind, val in BLOCKS:
        if kind == "h1":
            ax.text(0.5, y, val, ha="center", fontsize=18, fontweight="bold", color=INK)
            y -= 0.020
        elif kind == "sub":
            ax.text(0.5, y, val, ha="center", fontsize=9, color=GREY)
            y -= 0.036
        elif kind == "h2":
            y -= 0.008
            ax.text(x_body, y, val, fontsize=11, fontweight="bold", color=ACCENT)
            ax.plot([x_body, 0.91], [y - 0.008, y - 0.008], color="#cbd5e0", lw=0.8)
            y -= 0.029
        elif kind == "body":
            for ln in wrap(val, WIDTH):
                ax.text(x_body, y, ln, fontsize=9.3, color=SUB)
                y -= 0.0205
            y -= 0.005
        elif kind == "step":
            for ln in wrap(val, WIDTH - 2):
                ax.text(x_body + 0.012, y, ln, fontsize=9.3, color=SUB)
                y -= 0.0205
        elif kind == "kv":
            k, v = val
            ax.text(x_body, y, k, fontsize=9.3, fontweight="bold", color=INK)
            lines = wrap(v, WIDTH - 14)
            for i, ln in enumerate(lines):
                ax.text(x_body + 0.115, y, ln, fontsize=9.3, color=SUB)
                if i < len(lines) - 1:
                    y -= 0.0205
            y -= 0.020

    box = FancyBboxPatch((0.06, 0.035), 0.88, 0.052,
                         boxstyle="round,pad=0.008", linewidth=0.8,
                         edgecolor="#e2e8f0", facecolor="#f7fafc")
    ax.add_patch(box)
    ax.text(0.5, 0.061, "程序文件夹内附「使用说明.md」，含完整拍摄细则与常见问题；示例报告见附带的 PDF。",
            ha="center", fontsize=8.5, color=GREY)

    OUT.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT, format="pdf")
    plt.close(fig)
    print("已生成:", OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
