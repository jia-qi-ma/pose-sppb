"""自检脚本：验证打包后路径、模型加载、完整分析流程

用法（命令行窗口直接可见，不需要点界面）：
    SPPB自检.exe --balance 平衡.mp4
    SPPB自检.exe --sts 起坐.mp4 --balance 平衡.mp4 --walk 步速.mp4 --walk-from 1775 --walk-to 151
"""
import sys
import traceback


def main():
    print("=" * 60)
    print("frozen:", getattr(sys, "frozen", False))
    from paths import MODEL, OUT_DIR, RES_DIR, ROOT
    print("ROOT   :", ROOT)
    print("RES_DIR:", RES_DIR)
    print("MODEL  :", MODEL)
    print("MODEL存在:", MODEL.exists())
    print("OUT_DIR:", OUT_DIR)

    print("-" * 60)
    print("加载 mediapipe 模型…")
    from mediapipe.tasks import python
    from mediapipe.tasks.python import vision
    opts = vision.PoseLandmarkerOptions(
        base_options=python.BaseOptions(model_asset_path=str(MODEL)), num_poses=1)
    lm = vision.PoseLandmarker.create_from_options(opts)
    lm.close()
    print("模型加载 OK")

    print("-" * 60)
    args = sys.argv[1:]
    if not any(a in args for a in ("--sts", "--balance", "--walk")):
        print("未提供分析参数，跳过")
        return 0

    print("跑完整报告流程:", " ".join(args))
    sys.argv = ["sppb_selftest"] + args + ["--tag", "selftest"]
    import sppb_report
    rc = sppb_report.main()
    print("report rc =", rc)

    pdf = OUT_DIR / "sppb_report_selftest.pdf"
    print("PDF 存在:", pdf.exists(), pdf)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except SystemExit:
        raise
    except Exception:
        traceback.print_exc()
        raise SystemExit(1)
