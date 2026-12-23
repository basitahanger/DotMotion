# DotMotion
Turn every frame into art: converts ordinary video into dense dot-art MP4, keeping the audio.

## Features
Five dot modes, four presets, tone and colour controls, web UI with preview, progress and cancel, and a CLI.

## Screenshots
*Placeholder: add `assets/screenshot-app.png` and `assets/screenshot-output.png`.*

## Install (Python 3.10+)
FFmpeg:
- Windows: `winget install Gyan.FFmpeg` (then reopen the terminal)
- macOS: `brew install ffmpeg`
- Ubuntu/Debian: `sudo apt install ffmpeg`

Then, inside the project folder:

    python -m venv .venv
    .venv\Scripts\activate          # Windows
    source .venv/bin/activate       # macOS/Linux
    pip install -r requirements.txt

## Run

    streamlit run app.py

Upload a video, pick a preset and mode, try **Preview 3 seconds**, then **Generate video** and download.

## CLI

    python cli.py input.mp4 --mode pure-dot --quality ultra
    python cli.py input.mp4 --mode color-dot --width 1920
    python cli.py input.mp4 --mode stippling --fps 30
    python cli.py input.mp4 --mode monochrome --output result.mp4
    python cli.py input.mp4 --mode monochrome --bg "#ffffff" --fg "#000000" --no-audio
    python cli.py --help

## Modes
The dots are drawn as round shapes (the look of `.`), not typed font characters.
- **pure-dot**: a regular grid; size and opacity follow brightness.
- **dense**: tighter grid for small details.
- **stippling**: dot area follows tone, with a fixed slight scatter (no flicker).
- **color-dot**: dots take the source colour.
- **monochrome**: one dot colour on any background.

## Presets
| Preset | Width | Spacing |
|---|---|---|
| fast | 640 | 6 px |
| balanced | 1280 | 6 px |
| high | 1920 | 6 px |
| ultra | 1920 | 4 px |

## Troubleshooting
- *FFmpeg is not installed*: run `ffmpeg -version`; fix your PATH.
- *Slow*: use `fast`, lower the width or FPS.
- Technical errors are written to `dotmotion.log`.

## Limitations
No GIF or PNG-frame export. Only the first audio track is kept (as AAC); subtitles are dropped. Variable frame rate becomes constant. Output is capped at 60 fps unless set. Upload limit 500 MB. Fine dot patterns compress poorly, so files are large. HDR is not tone-mapped.

## Architecture
`core/presets.py` settings, `core/renderer.py` frame to dots, `core/video.py` FFmpeg decode, render, encode and audio. `app.py` and `cli.py` both call `convert()`. Frames are streamed one at a time.

## Tests

    python -m pytest -q

The test suite creates a short synthetic video with FFmpeg and checks that the
rendered MP4 is fully decodable. The converter also checks that the output path
uses an `.mp4` extension and allows short clips on machines with less than
500 MB of free disk space (a 64 MB minimum safety margin is used).

## Test footage

A separate `DotMotion-Test-Footage.zip` is provided with three short, synthetic
5-second MP4 clips: a moving test pattern, color bars, and a moving geometric
shape. Each includes a simple audio track so you can verify audio preservation.
These clips are generated for testing and contain no third-party footage.

## Contributing
Fork, create a branch, add a test, run pytest, open a pull request.

## License
MIT, see `LICENSE`.
