"""Render an explicitly aligned portrait from the recorder's mono PCM audio.

The mouth opening follows speech energy and narrows on fricatives. This is
an approximate visual cue, not phoneme recognition or a camera recording.
"""
import io
import tempfile
import wave
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageOps


FPS = 25
SIZE = 320


def _speech_frames(audio):
    try:
        with wave.open(io.BytesIO(audio)) as wav:
            if (wav.getnchannels(), wav.getsampwidth(), wav.getframerate()) != (1, 2, 16000):
                raise ValueError("Record a new voice walkthrough using the web recorder.")
            count = wav.getnframes()
            if not 0 < count <= 181 * 16000:
                raise ValueError("Record up to three minutes of speech.")
            data = wav.readframes(count)
            if len(data) != count * 2:
                raise ValueError("Incomplete recording.")
    except (EOFError, wave.Error) as exc:
        raise ValueError("Record a new walkthrough to produce compatible WAV audio.") from exc
    samples = np.frombuffer(data, dtype="<i2").astype(np.float32) / 32768
    step = 16000 // FPS
    frames = np.pad(samples, (0, -count % step)).reshape(-1, step)
    energy = np.sqrt(np.mean(frames ** 2, axis=1))
    if energy.max() < .004:
        raise ValueError("No audible speech. Check your microphone and record again.")
    reference = max(.02, float(np.percentile(energy, 94)))
    opening = np.sqrt(np.clip((energy - .004) / reference, 0, 1))
    crossings = np.mean(np.diff(np.signbit(frames), axis=1), axis=1)
    opening *= 1 - .65 * np.clip(crossings * 3, 0, 1)
    return np.convolve(np.pad(opening, 1), [.18, .64, .18], mode="valid")


def _mouth_frames(face, cx, cy, width):
    """Precompute jaw positions, keeping the corners and upper face fixed."""
    y, x = np.indices((SIZE, SIZE), dtype=np.float32)
    dx, dy = (x - cx) / width, (y - cy) / width
    arch = np.clip(1 - (dx * 2) ** 2, 0, 1) ** .8
    falloff = np.clip(1 - np.abs(dy) / .62, 0, 1) ** 2
    for level in range(13):
        if not level:
            yield face
            continue
        gap = arch * (.22 * level / 12)
        top, bottom = -.22 * gap, .78 * gap
        offset = np.where(dy < 0, top, bottom) * falloff
        frame = cv2.remap(face, x, y - offset * width, cv2.INTER_LINEAR,
                          borderMode=cv2.BORDER_REPLICATE)
        # Feather the opening and leave a thin highlight below the upper lip.
        mask = np.clip(np.minimum(dy - top, bottom - dy) * width, 0, 1)[..., None]
        interior = np.where((dy < top + gap * .14)[..., None],
                            [144, 160, 176], [24, 19, 55])
        yield (frame * (1 - mask) + interior * mask).astype(np.uint8)


def animate_portrait(photo, audio, x, y, width):
    if not (.06 <= width <= .55 and width / 2 <= x <= 1 - width / 2 and .1 <= y <= .9):
        raise ValueError("Align the line with both corners of your lips inside the photo.")
    openings = _speech_frames(audio)
    with Image.open(io.BytesIO(photo)) as image:
        if image.width * image.height > 25_000_000:
            raise ValueError("Choose a smaller profile photo.")
        square = ImageOps.fit(ImageOps.exif_transpose(image).convert("RGB"), (SIZE, SIZE))
        face = cv2.cvtColor(np.asarray(square), cv2.COLOR_RGB2BGR)
    poses = list(_mouth_frames(face, x * SIZE, y * SIZE, width * SIZE))
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "portrait.webm"
        writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"VP80"), FPS, (SIZE, SIZE))
        if not writer.isOpened():
            raise RuntimeError("VP8 encoding unavailable")
        try:
            for level in np.rint(openings * 12).astype(int):
                writer.write(poses[level])
        finally:
            writer.release()
        if not 0 < path.stat().st_size <= 20 * 1024 * 1024:
            raise RuntimeError("Invalid animation size")
        return path.read_bytes()
