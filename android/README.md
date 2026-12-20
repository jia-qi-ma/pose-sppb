# SPPB 评估助手 · Android 0.3.0

[手机操作](docs/SUMMARY.md) · [0.3.0 起坐计时与分组验证](docs/CHAIR.md) · [设备适配、评分说明和验证限制](docs/ADAPTIVE.md)

该应用用于辅助记录三项动作。自动计时和分数需人工复核。公开数据上的计分一致性有限，请勿将本项目作为已验证的医疗测量程序。

起坐新记录通过 `sppb_core/chair.py` 从首次起身计到第 5 次站直。旧记录保留原始计时和分数。请按实际动作与人工计时复核，尤其注意借力和中断。

## 1. 当前状态

| 环节 | 工作方式与验证范围 |
|---|---|
| 采集 | CameraX 预览与分析，前后镜头按设备能力切换。相机未授权时仍能用系统文件选择器导入视频。三项都能先点开始，再走到指定位置。录制前降低预览分析频率，正式采集保留实际帧时间。 |
| 检测 | MediaPipe Tasks Vision 0.10.35，单人 33 点。优先 GPU，初始化失败再尝试 CPU。MuMu 原生 x86_64 已完成三段视频导入。 |
| 评分 | Chaquopy 17.2.0 嵌入 Python 3.12 与 NumPy，在本机读取 JSONL。三项齐后回首页算分。单项失败会保留原因，分母只含计分项目。全部失败时不保存，原采集可供重新分析或重拍。 |
| 记录 | 姓名选填、编号必填、日期可改。示例仅在无存档时供预览。历史按保存时间排列，趋势只连接最新编号的最近 10 次评估。 |
| 报告 | 结果、明细、质量提醒和备注可在本机生成 A4 PDF。分享需要系统中的接收应用，打印需要系统打印服务。 |

### 相机准备阶段

取景页「开始测试」在相机和检测器就绪后可点击。步速须先标定有效的两条线并填写线距。点击后准备参数固定，期间可取消，切后台会取消尚未开始的倒数。视频导入保持原流程。

`CapturePreparation.advance` 使用相机帧时间和 `LiveGuide` 的阻断条件检查人体入镜、平衡机位以及步速起点。位置稳定约 1 秒后显示 3、2、1，倒数期间继续检查。失去人像、出现明显位移、时间倒退或帧间隔超过 750 毫秒时重新等待。该判断用于准备阶段，无法鉴定椅子、抱胸等动作细节。

`CaptureViewModel` 在最后一帧通过复核时才创建文件，并把该帧设为 0 秒。正式记录后继续原有的计时、手动停止和评分流程。提示音使用媒体音量，静音时可看大字提示。

## 2. 工程结构

| 位置 | 用途 |
|---|---|
| `app/src/main/java/com/sppb/assistant/core/` | 相机帧转换、视频解码、检测时钟、关键点保存与 Chaquopy 调用 |
| `app/src/main/python/sppb_bridge.py` | 逐行解析 Android 或旧自检 JSONL，校验标线与计时，调用评分模块并打包结果 |
| `app/src/main/python/sppb_core/` | 与项目根目录 `sppb_core/` 逐文件核对的评分源码 |
| `app/src/main/java/com/sppb/assistant/data/` | 报告解析、新结果校验和本地历史原子写入 |
| `app/src/main/java/com/sppb/assistant/ui/` | 评估状态、引导、取景、结果、历史与 PDF |
| `app/src/main/assets/` | 姿态模型与用于首页预览的样例结果，无受试者视频 |
| `app/src/debug/` | 本机可选诊断源码，非公开构建依赖。试用版不包含这些组件 |
| `app/src/test/` | Kotlin 单元测试和 Python 桥接回归测试 |

## 3. 数据契约（与 PC 版对齐）

对齐来源：`sppb_core/landmarks.py`、`analyze_video.py`。**改动契约时两边必须同步。**

| 项 | 约定 |
|---|---|
| 点数 | 33，编号即 MediaPipe PoseLandmarker 顺序 |
| 坐标 | 相对**该帧图像**宽高的归一化值，原点左上、y 向下 |
| 取值范围 | **可以超出 [0,1]**（点掉到画面外时会出现 1.05、1.2），下游必须自行判断合理性 |
| visibility | 0~1 |
| z | **不存储、不参与任何判定**。单目估出的 z 是相对量，无绝对尺度、抖动远大于 x/y，本项目只用 2D。`Landmarks.kt` 里刻意没有 z 字段，`PoseDetector` 也不读 MediaPipe 的 `z()` |
| 时间戳 `t` | 秒。相机路径为 `ImageInfo.timestamp` 相对采集首帧的偏移；视频路径为解码器 `presentationTimeUs / 1e6` |
| 精度 | x/y 保留 5 位小数，visibility 保留 3 位，t 保留 3 位 |

> PC 版 `t = idx / fps` 是**假想等间隔时间轴**（`analyze_video.py:99`），不处理 VFR。
> 安卓相机路径用真实传感器时间戳，视频路径用解码器真实 PTS，因此与 PC 的 `t`
> **不会逐帧相等**。下游若按 `1/median(diff(t))` 估 fps（`run_sppb.py:85-87`），
> 两边算法一致，但数值上要各自归一。

### JSONL 格式

首行是元信息，其后每行一帧。下例省略中间的点字段，仅示意格式。

```text
{"format":"sppb-keypoints/1","source":"camera","model":"pose_landmarker_lite.task","delegate":"GPU","num_landmarks":33,"coord":"normalized-2d, origin=top-left, may exceed [0,1]","z":"not stored: monocular z is unreliable, project uses 2D only","fps_hint":30.0}
{"frame":0,"t":0.0,"w":720,"h":960,"detected":true,"p0_x":0.51231,"p0_y":0.20311,"p0_v":0.998,...,"p32_x":...,"p32_y":...,"p32_v":...}
{"frame":1,"t":0.033,"w":720,"h":960,"detected":false}
```

未检出帧只有 `frame / t / w / h / detected`，关键点字段整体缺失
（语义等同 PC 版 CSV 的「整行留空」）。

### CSV 格式（与 `analyze_video.py` 表头逐列一致）

```
frame,t,p0_x,p0_y,p0_v,...,p32_x,p32_y,p32_v,elbow_l,elbow_r,knee_l,knee_r,hip_l,hip_r
```

未检出帧：`frame,t` 后面 99 个点列 + 6 个角度列全部留空。

### 检测参数（与 PC 版一致）

`RunningMode.VIDEO`、`num_poses = 1`、
`min_pose_detection_confidence = 0.5`、`min_pose_presence_confidence = 0.5`、
`min_tracking_confidence = 0.5`。

### 检测时间与评分时间

`DetectionTimeline` 给同一检测器提供严格递增的毫秒时间，切换相机和多段视频时重新建立偏移。文件里的 `t` 始终对应本段画面的时间。MediaCodec 主路径读取真实 PTS，解码器未产出任何帧时才尝试系统按时间抽帧。中途失败不会再从头追加一遍。帧率以正时间差中位数估算，实际动作分析使用帧时间戳。

桥接层同时接受早期 `width/height/points[]` 自检格式。空文件、无人体检出、关键点缺失、时间倒退、步速零时长等都会返回可读错误。平衡项的显示满分取报告单项上限 4，旧细节内的 `total_possible=3` 不作为分母。

相机步速先标起点和终点，在起点外侧就位。按画面等比居中位置换算相对坐标，忽略黑边，前置预览反镜像后交给评分。源图由右向左，按髋中点横坐标过线。导入视频使用宽度 92.5% 和 7.9% 作为估计线位，实际线距影响速度，评分仍沿用 4 米计时阈值。详见报告备注。

## 4. 构建

使用 Python 3.12、JDK 21、Android SDK 36 和仓库的 Gradle Wrapper 8.14.3。设置 `JAVA_HOME`、`ANDROID_HOME`，或通过 Android Studio 配置 SDK。首次构建需联网获取依赖。以下 PowerShell 命令在仓库根目录执行。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install numpy
.\.venv\Scripts\python.exe scripts/prepare_android_model.py
Set-Location android
.\gradlew.bat :app:assembleDebug :app:testDebugUnitTest :app:lintDebug
.\gradlew.bat :app:assembleLocalTest :app:lintLocalTest -PsppbArm64Only=true
Set-Location ..
.\.venv\Scripts\python.exe -B -m unittest discover -s android/app/src/test/python -v
```

若已有项目虚拟环境，可以跳过创建。非 Windows 环境使用 `./gradlew` 以及 `-PsppbPython=/path/to/python3.12`。模型准备脚本优先从仓库根目录复制匹配的模型，否则通过 HTTPS 下载指定版本的 Google 模型，并检查 SHA-256。APK、模型、受试者素材、签名文件与本机配置均不随源码发布。

| 用途 | 参数及输出 |
|---|---|
| ARM64 手机 | `:app:assembleLocalTest -PsppbArm64Only=true`，文件 `android/app/build/outputs/apk/localTest/app-localTest.apk`，包名 `com.sppb.assistant.trial`，版本代码 5 |
| 开发 | `:app:assembleDebug`，默认含 arm64-v8a 和 x86_64，包名 `com.sppb.assistant` |
| 隔离测试 | 调试命令追加 `-PsppbIsolatedTest=true`，包名 `com.sppb.assistant.verify`，与普通 debug 共用输出路径 |

试用包采用构建机的本地开发签名，不能调试。覆盖安装需要同一包名和同一签名。请勿将不同机器构建的 APK 当作原签名的升级包。

## 5. 验证

无需私有数据即可运行合成轨迹、时间戳、预览限速、标线及数据契约测试。涉及本机视频的测试在缺少对应文件时跳过。私有对照文件齐全时先运行 Kotlin 测试，生成的采集格式文件供 Python 测试复算。旧 PC 基线脚本需要本地 `samples/` 与 PC 项目的依赖。公开起坐数据的复现方法见 [CHAIR.md](docs/CHAIR.md)。

## 6. 数据位置与限制

应用私有目录中的 `files/captures/` 保存关键点 JSONL，标准模式另写 CSV，`files/assessments/records.json` 保存已出分的记录。报告临时文件在 `cache/reports/`，由 FileProvider 按用户选择授权读取。卸载或清除数据会移除本机存档。尚未出分的片段关联只在当前会话内维护，评估中途请勿强制结束应用。

本轮对比使用相同关键点作为输入。PC 和 Android 的 NumPy 版本、视频时间戳和推理设备可能不同，不能把相同输入的评分一致性外推为所有设备重新识别视频后都完全相同。实机相机、不同手机的硬件解码、长时间稳定性以及实际打印尚需设备验证。
