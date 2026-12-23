"""Command line interface: python cli.py input.mp4 --mode pure-dot"""
import argparse, logging, sys
from pathlib import Path
from core.presets import MODES, PRESETS, make_settings
from core.video import VideoError, convert

def main():
    p = argparse.ArgumentParser(description="DotMotion: turn video into dot art.")
    p.add_argument("input")
    p.add_argument("--output", help="default: output/<name>_dots.mp4")
    p.add_argument("--mode", choices=MODES)
    p.add_argument("--quality", choices=PRESETS, default="balanced")
    for name, kind in [("width", int), ("height", int), ("fps", float), ("spacing", int),
                       ("dot-size", float), ("density", float), ("brightness", float),
                       ("contrast", float), ("gamma", float), ("sharpness", float)]:
        p.add_argument(f"--{name}", type=kind)
    p.add_argument("--color", choices=["rgb", "gray", "mono"])
    p.add_argument("--fg", help="dot colour for mono, e.g. #00ff99")
    p.add_argument("--bg", help="background colour, e.g. #ffffff")
    p.add_argument("--no-audio", dest="audio", action="store_false", default=None)
    args = vars(p.parse_args())
    source, target = args.pop("input"), args.pop("output")
    target = target or f"output/{Path(source).stem}_dots.mp4"
    settings = make_settings(args.pop("quality"), **args)

    def show(done, total, speed):
        print(f"\r{done}/{total} frames ({done / total:.0%}) {speed:.1f} fps "
              f"ETA {(total - done) / speed:.0f}s ", end="", flush=True)
    try:
        result = convert(source, target, settings, show)
    except (VideoError, OSError, ValueError) as error:
        sys.exit(f"\nError: {error}")
    except KeyboardInterrupt:
        sys.exit("\nCancelled.")
    print(f"\nSaved {result['path']}")
    if result["warning"]:
        print("Warning:", result["warning"])

if __name__ == "__main__":
    logging.basicConfig(filename="dotmotion.log")
    main()
