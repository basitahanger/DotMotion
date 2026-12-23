import subprocess
import numpy as np
import pytest
from core.presets import MODES, make_settings
from core.renderer import DotRenderer
from core.video import VideoError, convert, output_size, probe

def gradient():
    row = np.linspace(0, 255, 160, dtype=np.uint8)
    frame = np.repeat(np.tile(row, (90, 1))[..., None], 3, axis=2)
    frame[..., 1:] //= 3                     # make it reddish
    return frame

@pytest.mark.parametrize("mode", MODES)
def test_modes_follow_brightness(mode):
    out = DotRenderer(make_settings(mode=mode), 320, 180).render(gradient())
    assert out.shape == (180, 320, 3)
    assert out[:, -80:].mean() > out[:, :80].mean() + 20

def test_color_and_mono():
    color = DotRenderer(make_settings(mode="color-dot"), 160, 90).render(gradient())
    mono = DotRenderer(make_settings(mode="monochrome"), 160, 90).render(gradient())
    assert color[..., 0].mean() > color[..., 2].mean()
    assert np.array_equal(mono[..., 0], mono[..., 2])

def test_aspect_ratio():
    info = dict(width=1920, height=1080)
    assert output_size(info, make_settings(width=640)) == (640, 360)

@pytest.fixture
def sample(tmp_path):
    path = tmp_path / "sample.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=320x180:r=24",
                    "-f", "lavfi", "-i", "sine", "-t", "1", "-pix_fmt", "yuv420p",
                    str(path)], check=True)
    return path

def test_metadata_and_conversion(sample, tmp_path):
    assert probe(sample)["fps"] == 24
    result = convert(sample, tmp_path / "out.mp4", make_settings("fast"))
    out = probe(result["path"])
    assert out["has_audio"] and out["width"] == 640
    assert result["frames"] == 24
    subprocess.run(["ffmpeg", "-v", "error", "-xerror", "-i", result["path"],
                    "-f", "null", "-"], check=True)     # fully decodable

def test_invalid_input(tmp_path):
    bad = tmp_path / "bad.mp4"
    bad.write_text("not a video")
    with pytest.raises(VideoError):
        probe(bad)
    bad.write_text("")
    with pytest.raises(VideoError):
        probe(bad)


def test_output_must_be_mp4(sample, tmp_path):
    with pytest.raises(VideoError, match="end in .mp4"):
        convert(sample, tmp_path / "out.avi", make_settings("fast"))


def test_audio_can_be_disabled(sample, tmp_path):
    settings = make_settings("fast", width=320, audio=False)
    result = convert(sample, tmp_path / "silent.mp4", settings)
    assert not probe(result["path"])["has_audio"]
