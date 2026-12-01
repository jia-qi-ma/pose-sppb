"""fetch_balance_data.py —— 从开源数据集里取少量 SPPB 站姿样本

只下 test 集每类前 N 张，避免拉整个 273MB 仓库。
"""
import json
import ssl
import sys
import urllib.request
from pathlib import Path

API = "https://api.github.com/repos/agascocompte/balance-postures-dataset/contents/test"
OUT = Path(r"D:/WORKBUDDYproject/pose-sppb/datasets/balance/test")

ctx = ssl.create_default_context()
ctx.check_hostname = False
ctx.verify_mode = ssl.CERT_NONE


def get_json(url):
    with urllib.request.urlopen(url, context=ctx, timeout=60) as r:
        return json.load(r)


def main():
    per_class = int(sys.argv[1]) if len(sys.argv) > 1 else 8
    OUT.mkdir(parents=True, exist_ok=True)

    dirs = [d for d in get_json(API) if d["type"] == "dir"]
    print(f"类别: {[d['name'] for d in dirs]}")

    total = 0
    for d in dirs:
        cls_dir = OUT / d["name"]
        cls_dir.mkdir(exist_ok=True)
        files = [f for f in get_json(d["url"]) if f["type"] == "file"][:per_class]
        for f in files:
            dst = cls_dir / f["name"]
            if dst.exists():
                continue
            try:
                with urllib.request.urlopen(f["download_url"], context=ctx, timeout=60) as r:
                    dst.write_bytes(r.read())
                total += 1
                print(f"  {d['name']}/{f['name']}")
            except Exception as e:
                print(f"  失败 {f['name']}: {e}")

    print(f"\n共下载 {total} 张 -> {OUT}")


if __name__ == "__main__":
    main()
