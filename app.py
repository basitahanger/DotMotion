"""DotMotion web app: streamlit run app.py"""
import hashlib, logging, tempfile, threading
from pathlib import Path
import streamlit as st
from core.presets import MODES, PRESETS, make_settings
from core.video import Cancelled, VideoError, convert, output_size, probe

VERSION = "1.0.0"
logging.basicConfig(filename="dotmotion.log")
st.set_page_config("DotMotion", "⚫", layout="wide")
# A dot-grid header is the one decorative element; the rest stays quiet
st.markdown("""<style>
.hero{padding:28px 24px;border:1px solid #2a2a2e;border-radius:6px;
background:radial-gradient(#55555c 1px,transparent 1.6px) 0 0/10px 10px}
.hero h1{margin:0;font-size:3rem;letter-spacing:-.03em}
.hero p{margin:0;color:#b9b9c0}</style>
<div class="hero"><h1>DotMotion</h1><p>Turn every frame into art. Version 1.0.0</p></div>""",
            unsafe_allow_html=True)

state = st.session_state
if "folder" not in state:
    state.folder = tempfile.TemporaryDirectory()   # removed with the session
    state.job = None
folder = Path(state.folder.name)
job = state.job
busy = bool(job and job["thread"].is_alive())

upload = st.file_uploader("Drop a video here (MP4, MOV, AVI, MKV, WEBM)",
                          type=["mp4", "mov", "avi", "mkv", "webm", "m4v"], disabled=busy)
if not upload:
    st.info("Upload a video to begin.")
    st.stop()

source = folder / ("input" + Path(upload.name).suffix.lower())
upload_bytes = upload.getvalue()
upload_id = hashlib.sha256(upload_bytes).hexdigest()
if state.get("file_id") != upload_id:
    source.write_bytes(upload_bytes)
    state.file_id, state.job = upload_id, None
    st.rerun()
try:
    info = probe(source)
except VideoError as error:
    st.error(str(error))
    st.stop()

with st.sidebar:
    st.header("Settings")
    quality = st.selectbox("Quality preset", list(PRESETS), index=1)
    base = make_settings(quality)
    mode = st.selectbox("Rendering mode", MODES, index=MODES.index("color-dot"))
    # Keys include the preset, so picking a preset resets these sliders
    width = st.slider("Output width", 320, 3840, base.width, 2, key=f"w{quality}")
    spacing = st.slider("Dot spacing (smaller = more detail)", 3, 20, base.spacing,
                        key=f"s{quality}")
    dot_size = st.slider("Dot size", 0.5, 1.5, 1.0)
    density = st.slider("Dot density", 0.5, 2.0, 1.0)
    brightness = st.slider("Brightness", -0.5, 0.5, 0.0)
    contrast = st.slider("Contrast", 0.5, 2.0, 1.15)
    gamma = st.slider("Gamma (lower = lighter)", 0.4, 2.0, 0.9)
    sharpness = st.slider("Sharpness", 0.0, 2.0, 0.6)
    color = st.radio("Colour", ["rgb", "gray", "mono"], horizontal=True,
                     index=2 if mode == "monochrome" else 0,
                     disabled=mode == "color-dot", key=f"c{mode}")
    white = st.toggle("White background")
    fg = st.color_picker("Dot colour (mono)", "#000000" if white else "#ffffff", key=f"f{white}")
    bg = st.color_picker("Background", "#ffffff" if white else "#000000", key=f"b{white}")
    fps = st.number_input("Output FPS (0 = original)", 0, 60, 0)
    keep = st.toggle("Keep original aspect ratio", True)
    height = 0 if keep else st.number_input("Output height", 2, 2160, 720, 2)
    audio = st.toggle("Keep original audio", True)
    loop = st.toggle("Loop previews")

settings = make_settings(quality, mode=mode, width=width, height=height, fps=fps,
                         spacing=spacing, dot_size=dot_size, density=density,
                         brightness=brightness, contrast=contrast, gamma=gamma,
                         sharpness=sharpness, color=color, fg=fg, bg=bg, audio=audio)
out_w, out_h = output_size(info, settings)

left, right = st.columns(2)
with left:
    st.subheader("Original video")
    st.video(str(source), loop=loop)
    st.caption(f"{info['width']}×{info['height']}, {info['duration']:.1f} s, "
               f"{info['fps']:.2f} fps, {info['size'] / 1e6:.1f} MB")
if info["duration"] * info["fps"] > 5000 or out_w * out_h > 2560 * 1440:
    st.warning("This is a large job and may take a long time. Try the fast preset first.")

def start(preview):
    job = dict(done=0, total=1, speed=0.0, result=None, error=None, preview=preview,
               quality=quality, cancel=threading.Event())
    chosen, clip = settings, source
    def work():
        def progress(done, total, speed):
            job.update(done=done, total=total, speed=speed)
        try:
            video = clip
            if preview:                      # cut the first 3 seconds
                import subprocess
                video = folder / "clip.mkv"
                subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(clip), "-t", "3",
                                "-c:v", "libx264", "-c:a", "aac", str(video)], check=True)
            name = "preview.mp4" if preview else "dots.mp4"
            job["result"] = convert(video, folder / name, chosen, progress, job["cancel"])
        except Cancelled as error:
            job["error"] = str(error)
        except VideoError as error:
            job["error"] = str(error)
        except Exception:
            logging.exception("Conversion failed")
            job["error"] = "Conversion failed. Details are in dotmotion.log."
    job["thread"] = threading.Thread(target=work, daemon=True)
    job["thread"].start()
    state.job = job

a, b, _ = st.columns([1, 1, 3])
if a.button("Generate video", type="primary", disabled=busy):
    start(False)
    st.rerun()
if b.button("Preview 3 seconds", disabled=busy):
    start(True)
    st.rerun()

@st.fragment(run_every=1 if busy else None)
def status():
    job = state.job
    if not job:
        return
    if job["thread"].is_alive():
        share = min(job["done"] / job["total"], 1.0)
        eta = (job["total"] - job["done"]) / job["speed"] if job["speed"] else 0
        st.progress(share, f"{share:.0%}: frame {job['done']} of {job['total']}, "
                    f"{job['speed']:.1f} fps, about {eta:.0f} s left ({job['quality']} preset)")
        if st.button("Cancel"):
            job["cancel"].set()
    elif busy:
        st.rerun()          # finished: redraw the whole page once

status()
if job and not busy:
    if job["error"]:
        st.error(job["error"])
    elif job["result"]:
        r = job["result"]
        with right:
            st.subheader("3-second preview" if job["preview"] else "Dot video")
            st.video(r["path"], loop=loop)
            st.caption(f"{r['width']}×{r['height']}, {r['duration']:.1f} s, "
                       f"{r['size'] / 1e6:.1f} MB, rendered in {r['seconds']:.1f} s")
            if r["warning"]:
                st.warning(r["warning"])
            st.download_button("Download MP4", Path(r["path"]).read_bytes(),
                               "dotmotion.mp4", "video/mp4")
