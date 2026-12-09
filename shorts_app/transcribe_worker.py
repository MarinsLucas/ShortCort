"""Processo separado que transcreve trechos de um vídeo com faster-whisper.

Entrada (stdin, JSON):
    {"path": "...", "segments": [[início, fim], ...], "model": "large-v3-turbo",
     "language": "pt" | null}

Saída (stdout, uma linha JSON por evento):
    {"type": "status", "msg": "..."}
    {"type": "progress", "index": i, "frac": 0..1}
    {"type": "segment", "index": i, "words": [[início, fim, "palavra"], ...]}
    {"type": "done"}
    {"type": "error", "msg": "..."}

Os tempos das palavras são relativos ao início de cada trecho.
"""
from __future__ import annotations

import json
import subprocess
import sys

import numpy as np

from .sysdeps import FFMPEG, GPU_SUPPORTED, NO_WINDOW

SR = 16000


def emit(**kw) -> None:
    sys.stdout.write(json.dumps(kw, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def load_audio(path: str, start: float, end: float) -> np.ndarray:
    out = subprocess.run(
        [FFMPEG, "-v", "error", "-nostdin", "-ss", f"{start:.3f}", "-i", path,
         "-t", f"{end - start:.3f}", "-map", "0:a:0", "-vn", "-ac", "1", "-ar", str(SR),
         "-f", "f32le", "-"],
        capture_output=True, check=True, **NO_WINDOW,
    ).stdout
    return np.frombuffer(out, dtype=np.float32)


def load_model(name: str):
    from faster_whisper import WhisperModel

    try:
        import ctranslate2
        # GPU (CUDA) só no Linux; no Windows a transcrição roda na CPU.
        if GPU_SUPPORTED and ctranslate2.get_cuda_device_count() > 0:
            model = WhisperModel(name, device="cuda", compute_type="float16")
            return model, "GPU"
    except Exception as exc:  # CUDA indisponível: cai para CPU
        emit(type="status", msg=f"GPU indisponível ({exc}); usando CPU…")
    return WhisperModel(name, device="cpu", compute_type="int8"), "CPU"


def main() -> int:
    job = json.loads(sys.stdin.read())
    emit(type="status", msg="Carregando modelo de transcrição (o primeiro uso faz o download)…")
    model, device = load_model(job.get("model") or "large-v3-turbo")
    segments = job["segments"]
    for i, (start, end) in enumerate(segments):
        emit(type="status", msg=f"Transcrevendo corte {i + 1} de {len(segments)} ({device})…")
        emit(type="progress", index=i, frac=0.0)
        try:
            audio = load_audio(job["path"], start, end)
        except subprocess.CalledProcessError:
            audio = np.zeros(0, dtype=np.float32)  # vídeo sem áudio
        words: list[list] = []
        if len(audio) > SR // 10:
            parts, _info = model.transcribe(
                audio, language=job.get("language") or None, word_timestamps=True,
                vad_filter=True, beam_size=5, condition_on_previous_text=False,
            )
            duration = max(end - start, 1e-3)
            for part in parts:
                for w in part.words or []:
                    text = w.word.strip()
                    if text:
                        words.append([round(w.start, 3), round(w.end, 3), text])
                emit(type="progress", index=i, frac=min(1.0, part.end / duration))
        emit(type="segment", index=i, words=words)
    emit(type="done")
    return 0


def run() -> int:
    try:
        return main()
    except Exception as exc:
        emit(type="error", msg=f"{type(exc).__name__}: {exc}")
        return 1


if __name__ == "__main__":
    sys.exit(run())
