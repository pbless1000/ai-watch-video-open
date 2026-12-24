"""Put the helper programs AI Watch Video needs into the "bin" folder next to
this file: ffmpeg (from the imageio-ffmpeg package) and Deno (for YouTube
links). Used by the older-Windows-PC installer, which doesn't rely on winget.

Usage: python install_helpers.py [--deno-target x86_64-pc-windows-msvc]
"""
import argparse
import io
import shutil
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path

BIN = Path(__file__).resolve().parent / "bin"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--deno-target", default="x86_64-pc-windows-msvc")
    args = ap.parse_args()
    BIN.mkdir(exist_ok=True)
    exe = ".exe" if "windows" in args.deno_target else ""

    import imageio_ffmpeg
    shutil.copy(imageio_ffmpeg.get_ffmpeg_exe(), BIN / f"ffmpeg{exe}")
    print("  ffmpeg ready")

    url = f"https://github.com/denoland/deno/releases/latest/download/deno-{args.deno_target}.zip"
    try:
        data = urllib.request.urlopen(url, timeout=120).read()
        zipfile.ZipFile(io.BytesIO(data)).extract(f"deno{exe}", BIN)
        deno = BIN / f"deno{exe}"
        deno.chmod(0o755)
        if exe and sys.platform != "win32":
            print("  Deno downloaded")   # a Windows program; can't be tried on this computer
        else:
            subprocess.run([str(deno), "--version"], check=True, capture_output=True)
            print("  Deno ready")
    except Exception as e:
        print(f"  Note: Deno couldn't be set up ({e}). YouTube links may not work;")
        print("  video files and most other sites still do.")


if __name__ == "__main__":
    main()
