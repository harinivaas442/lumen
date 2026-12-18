"""Download the two OpenCV Zoo models Lumen uses (YuNet face detector + SFace recognizer).

    python scripts/fetch_models.py
"""
import pathlib
import sys
import urllib.request

DEST = pathlib.Path(__file__).resolve().parent.parent / "app" / "resources" / "models"
BASE = "opencv/opencv_zoo/main/models"
FILES = {
    "face_detection_yunet_2023mar.onnx": "face_detection_yunet",
    "face_recognition_sface_2021dec.onnx": "face_recognition_sface",
}
# The .onnx files live in Git LFS. github.com/.../raw/ redirects to the real file;
# media.githubusercontent.com is the fallback.
TEMPLATES = [
    "https://github.com/opencv/opencv_zoo/raw/main/models/{folder}/{name}",
    "https://media.githubusercontent.com/media/opencv/opencv_zoo/main/models/{folder}/{name}",
]


def fetch(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "lumen-build"})
    with urllib.request.urlopen(req, timeout=120) as r:
        return r.read()


def main() -> int:
    DEST.mkdir(parents=True, exist_ok=True)
    for name, folder in FILES.items():
        out = DEST / name
        if out.exists() and out.stat().st_size > 100_000:
            print("have", name)
            continue
        for t in TEMPLATES:
            url = t.format(folder=folder, name=name)
            try:
                data = fetch(url)
            except Exception as e:
                print("failed", url, e)
                continue
            if len(data) < 100_000 or data.startswith(b"version https://git-lfs"):
                print("not the real file (LFS pointer?)", url)
                continue
            out.write_bytes(data)
            print("downloaded", name, len(data), "bytes")
            break
        else:
            print("ERROR: could not download", name)
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
