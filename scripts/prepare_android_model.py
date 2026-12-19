"""Install the pinned Google model for local builds without committing model weights."""
from hashlib import sha256
from pathlib import Path
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
NAME = "pose_landmarker_lite.task"
TARGET = ROOT / "android/app/src/main/assets" / NAME
CHECKSUM = "59929e1d1ee95287735ddd833b19cf4ac46d29bc7afddbbf6753c459690d574a"
URL = "https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_lite/float16/1/" + NAME


def main():
    if TARGET.exists():
        if sha256(TARGET.read_bytes()).hexdigest() != CHECKSUM:
            raise SystemExit("Existing target differs. Back it up before replacing it.")
        print("Model verified")
        return
    local = ROOT / NAME
    if local.is_file() and sha256(local.read_bytes()).hexdigest() == CHECKSUM:
        data = local.read_bytes()
    else:
        with urlopen(URL, timeout=90) as response:
            data = response.read(8 * 1024 * 1024)
    if sha256(data).hexdigest() != CHECKSUM:
        raise SystemExit("Unexpected model checksum. No file was installed.")
    TARGET.parent.mkdir(parents=True, exist_ok=True)
    with TARGET.open("xb") as stream:
        stream.write(data)
    print("Model installed and verified")


if __name__ == "__main__":
    main()
