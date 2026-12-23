"""Read a video with FFmpeg, render each frame, encode an MP4 with audio."""
import json, logging, shutil, subprocess, tempfile, time
from pathlib import Path
import numpy as np
from .renderer import DotRenderer

log = logging.getLogger("dotmotion")

class VideoError(Exception):
    """An error with a message that is safe to show to users."""

class Cancelled(VideoError):
    pass

def probe(path):
    """Return width, height, fps, duration, size and has_audio."""
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        raise VideoError("FFmpeg is not installed or not on PATH. See the README.")
    path = Path(path)
    if not path.is_file() or path.stat().st_size == 0:
        raise VideoError("The video file is missing or empty.")
    try:
        run = subprocess.run(
            ["ffprobe", "-v", "error", "-print_format", "json",
             "-show_streams", "-show_format", str(path)],
            capture_output=True, text=True, check=False, timeout=30
        )
        if run.returncode != 0:
            raise ValueError("ffprobe returned an error")
        data = json.loads(run.stdout)
        video = next(x for x in data["streams"] if x["codec_type"] == "video")
        width, height = int(video["width"]), int(video["height"])

        # Some files report avg_frame_rate as N/A or 0/0. Fall back to
        # r_frame_rate rather than allowing a division-by-zero later.
        fps = 0.0
        for rate in (video.get("avg_frame_rate"), video.get("r_frame_rate")):
            try:
                num, den = map(int, rate.split("/"))
                if den and num:
                    fps = num / den
                    break
            except (AttributeError, ValueError, ZeroDivisionError):
                continue

        duration_value = video.get("duration") or data.get("format", {}).get("duration")
        duration = float(duration_value)
        if width <= 0 or height <= 0 or fps <= 0 or duration <= 0:
            raise ValueError("Invalid video metadata")
    except (KeyError, StopIteration, ValueError, ZeroDivisionError, TypeError,
            subprocess.TimeoutExpired):
        log.error("ffprobe failed: %s", run.stderr)
        raise VideoError("This file is corrupted, unsupported or has no video.")
    turn = next((d.get("rotation", 0) for d in video.get("side_data_list", [])
                 if "rotation" in d), 0)
    if abs(round(float(turn))) % 180 == 90:  # phone videos stored sideways
        width, height = height, width
    return dict(width=width, height=height, fps=fps, duration=duration,
                size=path.stat().st_size,
                has_audio=any(x["codec_type"] == "audio" for x in data["streams"]))

def output_size(info, s):
    """Even dimensions (needed by H.264); keeps aspect ratio if height is 0."""
    width = max(2, s.width // 2 * 2)
    height = s.height or width * info["height"] / info["width"]
    return width, max(2, round(height / 2) * 2)

def convert(source, target, s, progress=None, cancel=None):
    """Convert source to a dot-art MP4. Returns a dict describing the result."""
    info = probe(source)
    if Path(source).resolve() == Path(target).resolve():
        raise VideoError("The output file must be different from the input.")
    if Path(target).suffix.lower() != ".mp4":
        raise VideoError("The output filename must end in .mp4.")
    if s.width < 2 or s.spacing < 1 or s.dot_size <= 0 or s.density <= 0:
        raise VideoError("Rendering width, spacing, dot size and density must be positive.")
    width, height = output_size(info, s)
    fps = s.fps or min(info["fps"], 60)
    total = max(1, round(info["duration"] * fps))
    target = Path(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    # A fixed 500 MB minimum wrongly rejects short, low-resolution clips.
    # Keep a modest safety margin and let FFmpeg report genuine write failures.
    if shutil.disk_usage(target.parent).free < 64 * 1024 * 1024:
        raise VideoError("Less than 64 MB of disk space is free.")
    renderer = DotRenderer(s, width, height)
    start, count, warning = time.time(), 0, ""

    with tempfile.TemporaryDirectory() as tmp:
        silent, final = Path(tmp) / "silent.mp4", Path(tmp) / "final.mp4"
        with open(Path(tmp) / "ffmpeg.log", "w+") as errors:
            # The fps filter gives a constant rate, even for variable-rate input
            reader = subprocess.Popen(
                ["ffmpeg", "-nostdin", "-v", "error", "-i", str(source), "-map", "0:v:0",
                 "-vf", f"fps={fps},scale={width}:{height}:flags=area",
                 "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                stdout=subprocess.PIPE, stderr=errors)
            writer = subprocess.Popen(
                ["ffmpeg", "-nostdin", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
                 "-s", f"{width}x{height}", "-r", str(fps), "-i", "-",
                 "-c:v", "libx264", "-preset", "medium", "-crf", "18",
                 "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(silent)],
                stdin=subprocess.PIPE, stderr=errors)
            try:
                size = width * height * 3

                def read_frame(stream, frame_size):
                    # A pipe read is allowed to return fewer bytes than asked
                    # for, so collect a complete frame before reshaping it.
                    chunks = bytearray()
                    while len(chunks) < frame_size:
                        part = stream.read(frame_size - len(chunks))
                        if not part:
                            break
                        chunks.extend(part)
                    return bytes(chunks)

                while True:
                    if cancel and cancel.is_set():
                        raise Cancelled("Conversion cancelled.")
                    raw = read_frame(reader.stdout, size)
                    if not raw:
                        break
                    if len(raw) != size:
                        raise VideoError("The video decoder returned an incomplete frame.")
                    frame = np.frombuffer(raw, np.uint8).reshape(height, width, 3)
                    writer.stdin.write(renderer.render(frame).tobytes())
                    count += 1
                    if progress:
                        speed = count / max(time.time() - start, 1e-6)
                        progress(count, max(total, count), speed)
                writer.stdin.close()
                failed = reader.wait() != 0 or writer.wait() != 0 or count == 0
            except BrokenPipeError:
                failed = True
            finally:
                if reader.stdout:
                    reader.stdout.close()
                for process in (reader, writer):
                    if process.poll() is None:
                        process.kill()
                        process.wait()
            if failed:
                errors.seek(0)
                log.error(errors.read())
                raise VideoError("Decoding or encoding failed. See the log for details.")

        result = silent
        if s.audio and info["has_audio"]:
            mux = subprocess.run(
                ["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", str(silent), "-i", str(source),
                 "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy", "-c:a", "aac",
                 "-b:a", "192k", "-t", str(count / fps), str(final)],
                capture_output=True, text=True)
            if mux.returncode == 0:
                result = final
            else:
                log.error(mux.stderr)
                warning = "Audio could not be preserved. The video is silent."
        shutil.move(result, target)

    probe(target)                         # make sure the output is readable
    return dict(path=str(target), width=width, height=height, fps=fps, frames=count,
                duration=count / fps, size=target.stat().st_size,
                seconds=time.time() - start, warning=warning)
