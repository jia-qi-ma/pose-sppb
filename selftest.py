"""自检脚本：验证打包后路径、模型加载、完整分析流程

打成 console exe 运行，输出直接可见，不需要点界面。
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
    video = sys.argv[1] if len(sys.argv) > 1 else None
    if not video:
        print("未提供测试视频，跳过分析")
        return 0

    print("跑完整报告流程:", video)
    sys.argv = ["sppb_selftest", "--balance", video, "--tag", "selftest"]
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
        input("\n出错了，按回车关闭…")
        raise SystemExit(1)
