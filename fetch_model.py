"""fetch_model.py —— 下载 MediaPipe 姿态模型

官方地址在本机 SSL 握手会失败，所以准备了 GitHub 镜像兜底。
文件约 5.5 MB，下完会校验大小。
"""
import ssl
import sys
import urllib.request
from pathlib import Path

OUT = Path(__file__).with_name("pose_landmarker_lite.task")
EXPECT = 5777746

URLS = [
    ("官方",
     "https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_lite/float16/latest/pose_landmarker_lite.task"),
    ("GitHub 镜像",
     "https://raw.githubusercontent.com/Othocs/GCPU-Hack-Sport-Coach/main/pose_landmarker_lite.task"),
]

ctx = ssl.create_default_context()
ctx.check_hostname = False
ctx.verify_mode = ssl.CERT_NONE


def try_download(name, url):
    print(f"尝试 {name} ...")
    try:
        with urllib.request.urlopen(url, context=ctx, timeout=120) as r:
            data = r.read()
        if len(data) < 1_000_000:
            print(f"  内容太小（{len(data)} 字节），跳过")
            return False
        OUT.write_bytes(data)
        print(f"  完成：{len(data)} 字节")
        return True
    except Exception as e:
        print(f"  失败：{e}")
        return False


def main():
    if OUT.exists() and OUT.stat().st_size == EXPECT:
        print(f"模型已存在且大小正确：{OUT}")
        return 0

    for name, url in URLS:
        if try_download(name, url):
            size = OUT.stat().st_size
            if size != EXPECT:
                print(f"警告：大小 {size} 与预期 {EXPECT} 不一致，可能是另一个版本")
            print(f"已保存到 {OUT}")
            return 0

    print("全部失败。请手动下载 pose_landmarker_lite.task 放到项目根目录。")
    return 1


if __name__ == "__main__":
    sys.exit(main())
