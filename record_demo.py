"""
Record the demo walkthrough to an mp4.

Rebuilds outputs/demo.html, opens it in autoplay mode (demo.html?play) in a
headless browser, records the screen until the walkthrough ends, and converts
the recording to outputs/demo.mp4. No API call is made.

One-time setup (not in requirements.txt — only the person recording needs it):
    pip install playwright imageio-ffmpeg
    playwright install chromium ffmpeg

Usage:
    python record_demo.py                  # 1920x1080, outputs/demo.mp4
    python record_demo.py --size 1280x720
"""

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import build_demo_ui

try:
    import imageio_ffmpeg
    from playwright.sync_api import sync_playwright
except ImportError:
    raise SystemExit(
        "Missing recording tools. Run:\n"
        "  pip install playwright imageio-ffmpeg\n"
        "  playwright install chromium ffmpeg"
    )


OUTPUT = Path("outputs/demo.mp4")
TIMEOUT_MS = 300_000


def parse_size() -> tuple[int, int]:
    if "--size" in sys.argv:
        width, _, height = sys.argv[sys.argv.index("--size") + 1].partition("x")
        return int(width), int(height)
    return 1920, 1080


def main() -> None:
    width, height = parse_size()
    page_path = build_demo_ui.build().resolve()

    with tempfile.TemporaryDirectory() as tmp:
        print(f"Recording the walkthrough at {width}x{height} (about two minutes)...")
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch()
            context = browser.new_context(
                viewport={"width": width, "height": height},
                record_video_dir=tmp,
                record_video_size={"width": width, "height": height},
                color_scheme="light",
            )
            page = context.new_page()
            page.goto(f"{page_path.as_uri()}?play")
            page.wait_for_function("window.demoFinished === true", timeout=TIMEOUT_MS)
            page.wait_for_timeout(1500)  # hold the closing card
            context.close()  # flushes the video file
            browser.close()

        recording = next(Path(tmp).glob("*.webm"))
        print("Converting to mp4...")
        subprocess.run(
            [
                imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-loglevel", "error",
                "-i", str(recording),
                "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18", "-r", "30",
                "-movflags", "+faststart",
                str(OUTPUT),
            ],
            check=True,
        )

    size_mb = OUTPUT.stat().st_size / 1_000_000
    print(f"Wrote {OUTPUT} ({size_mb:.1f} MB)")
    if shutil.which("explorer.exe"):
        print("Open it from Windows with:  explorer.exe outputs")


if __name__ == "__main__":
    main()
