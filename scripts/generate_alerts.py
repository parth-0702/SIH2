"""Build offline TTS media from the same localized phrases as the capture UI.

Run with espeakng-loader installed and ffmpeg available. No patient data is used.
"""
import ctypes as c
from pathlib import Path
import re
import subprocess

import espeakng_loader

ROOT = Path(__file__).resolve().parents[1]
chunks = []


@c.CFUNCTYPE(c.c_int, c.POINTER(c.c_short), c.c_int, c.c_void_p)
def receive(samples, count, _events):
    if samples and count:
        chunks.append(c.string_at(samples, count * 2))
    return 0


def phrases(lang):
    def section(name):
        source = (ROOT / f"src/i18n/{name}.ts").read_text(encoding="utf-8")
        return source.split(f"  {lang}: {{\n")[-1].split("\n  },")[0]

    result = {name.lower(): text for name, text in re.findall(
        r"voiceAlert(Urgent|Uncertain|Routine|Normal): '([^']+)'", section("translations"))}
    issues = section("r1-strings").split("qcIssuesMap: {")[1].split("}")[0]
    for i, text in enumerate(re.findall(r": '([^']+)'", issues)):
        result[f"quality-{i}"] = text
    if len(result) != 9:
        raise ValueError(f"Check alert translations for {lang}")
    return result


def main():
    lib = espeakng_loader.load_library()
    location = str(Path(espeakng_loader.__file__).parent).encode()
    rate = lib.espeak_Initialize(2, 0, location, 0)
    if rate <= 0:
        raise RuntimeError("Speech engine did not initialize")
    lib.espeak_SetSynthCallback(receive)
    lib.espeak_SetParameter(1, 145, 0)
    for lang in ("en", "te", "hi"):
        if lib.espeak_SetVoiceByName(lang.encode()):
            raise RuntimeError(f"Missing voice {lang}")
        folder = ROOT / "public/alerts" / lang
        folder.mkdir(parents=True, exist_ok=True)
        for name, phrase in phrases(lang).items():
            chunks.clear()
            text = phrase.encode()
            if lib.espeak_Synth(text, c.c_size_t(len(text)+1), 0, 1, 0, 0x1001, None, None) or not chunks:
                raise RuntimeError(f"Cannot synthesize {lang}/{name}")
            subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "s16le",
                            "-ar", str(rate), "-ac", "1", "-i", "pipe:0", "-b:a", "40k",
                            str(folder / (name + ".mp3"))], input=b"".join(chunks), check=True)
        print(f"{lang} audio ready")


if __name__ == "__main__":
    main()
