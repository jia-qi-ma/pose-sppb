# pose-sppb

用普通单目摄像头评估老年人 SPPB（简易体能状况量表）三项：平衡、4 米步速、5 次起坐。

技术路线：PC + Python + MediaPipe + 普通摄像头。不训练模型，不用深度相机。

---

## 边界（先读这段）

- **不做诊断，不出医学结论，不替代治疗师判断**
- 不扩展到标准外的量表（不做 Berg / Tinetti / TUG）
- 只用 2D 关键点，不做三维重建、不多机位
- 不训练模型
- 依据是 WS/T 888—2026 附录 B.3 的 SPPB

本项目做的是**用视觉替代人工秒表和人工观察**，不是发明新量表。

---

## 当前进度

| 项 | 状态 |
| --- | --- |
| 环境与离线视频骨架 | 完成 |
| 5 次起坐：自动计数 + 计时 + 评分 | 完成 |
| 4 米步速 | 未开始 |
| 平衡三姿势识别 | 进行中（单帧 84%，多帧投票 4/4） |
| 失衡与支撑检测 | 未开始 |
| 与治疗师的一致性验证 | 未开始 |

---

## 快速开始

```bash
# 1. 建环境（Python 3.12）
python -m venv .venv
.venv/Scripts/pip install -r requirements.txt

# 2. 下载姿态模型
python fetch_model.py

# 3. 摄像头实时骨架
.venv/Scripts/python live_pose.py

# 4. 视频离线分析 + 出分
.venv/Scripts/python run_sppb.py 你的视频.mp4
```

---

## 典型工作流

### 完整评估（平衡 + 起坐）

```bash
.venv/Scripts/python sppb_report.py --sts 起坐.mp4 --balance 平衡.mp4
```

输出：控制台报告 + `samples/sppb_report_*.png`（左栏平衡三项对 10 秒线，右栏起坐曲线）。

### 只测一项

```bash
.venv/Scripts/python run_sppb.py 起坐.mp4        # 5 次起坐，出秒数与得分
.venv/Scripts/python balance_video.py 平衡.mp4   # 三种站姿分段判定
```

### 拍摄清单

| 项目 | 机位 | 要点 |
| --- | --- | --- |
| 5 次起坐 | 正面 | 全身入镜，椅子完整，人别太远；双手抱胸 |
| 平衡三姿势 | **斜侧 30 度** | 脚要清楚（脚长 ≥ 80 像素）；每姿势保持 10 秒 |
| 4 米步速 | 待定 | 需两条间距 4 米的标记线；相机要能装下全程 |

平衡项**不能正面拍**：正面视角下脚的前后朝向不可辨，半足距与全足距无法区分。

---

## 脚本分工

| 文件 | 作用 |
| --- | --- |
| `live_pose.py` | 摄像头实时骨架，认关键点用 |
| `snapshot.py` | 抓一帧出带编号的骨架图 |
| `analyze_video.py` | 视频逐帧检测，输出骨架视频 + CSV |
| `count_sts.py` | 从 CSV 数坐下-站起次数，看状态切换明细 |
| `compare_stopwatch.py` | 算法计时 vs 人工秒表 |
| `check_frame.py` | 截出判定帧，供人工逐帧核对 |
| `run_sppb.py` | 一条命令：视频进，分数出 |
| `balance_pose.py` | 三种站姿的几何特征与分类 |

---

## 几个已经验证的结论

1. **判坐/站用髋部高度，不用膝角。** 膝角对弯腰、讲解动作太敏感，髋高曲线始终是干净台阶。
2. **绝对阈值不可移植。** 换机位、换椅子，坐标全变。必须用分位数算相对基线。
3. **必须清洗离群点。** 髋点偶尔跳到画面外（归一化 y 冲到 1.2），插值后会伪造出一次假的坐下。
4. **脚部关键点不可靠。** 两脚靠近时左右脚的点会串，单帧分类天花板约 84%，需要多帧投票。
5. **人工秒表不是金标准。** 实测系统性偏大 1.3–2.3 秒（停表延迟），帧级核对比秒表可靠。

---

## 数据与伦理

- 本仓库**不含任何受试者的照片、视频或评估数据**
- `samples/`、`datasets/` 已在 `.gitignore` 中屏蔽
- 影像数据只保存在本地，不随代码分发

---

## 环境

- Python 3.12（`C:\Program Files\Python312\python.exe`）
- mediapipe 1.2.3 / opencv-python 5.1.0 / numpy 2.5.5
- 模型：`pose_landmarker_lite.task`

注意：`mp.solutions.pose` 在 MediaPipe 1.x 已删除，必须用 `mp.tasks.vision.PoseLandmarker`。
