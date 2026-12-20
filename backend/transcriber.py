"""
Local audio transcription using openai-whisper.

Whisper normally shells out to ffmpeg to decode audio. If ffmpeg isn't installed
we fall back to decoding with soundfile (+ torchaudio resampling) and pass a raw
16 kHz numpy array straight to the model, so WAV/FLAC/OGG still work.
"""
import os
import shutil
import tempfile

_model_cache = {}


def _ffmpeg_available() -> bool:
    return shutil.which("ffmpeg") is not None


def _decode_without_ffmpeg(path: str):
    """Return a mono float32 numpy array at 16 kHz using soundfile + torchaudio."""
    import numpy as np
    import soundfile as sf
    import torch
    import torchaudio.functional as AF

    data, sr = sf.read(path, always_2d=False)
    if getattr(data, "ndim", 1) > 1:
        data = data.mean(axis=1)
    data = np.asarray(data, dtype=np.float32)
    if sr != 16000:
        resampled = AF.resample(torch.from_numpy(data), sr, 16000)
        data = resampled.numpy().astype(np.float32)
    return data


def transcribe_audio(filename: str, content: bytes, model_size: str = "base") -> str:
    """Transcribe audio bytes with Whisper, fully locally."""
    import whisper  # lazy import keeps app start-up fast

    tmp_dir = tempfile.mkdtemp(prefix="meetnote_audio_")
    original_path = os.path.join(tmp_dir, os.path.basename(filename))
    with open(original_path, "wb") as f:
        f.write(content)

    try:
        if _ffmpeg_available():
            audio_input = original_path
        else:
            try:
                audio_input = _decode_without_ffmpeg(original_path)
            except Exception as e:
                raise RuntimeError(
                    "This audio format needs ffmpeg to decode. Install ffmpeg "
                    "(https://ffmpeg.org) and add it to PATH, or upload a WAV/FLAC/OGG file, "
                    "or paste the transcript as text."
                ) from e

        model = _model_cache.get(model_size)
        if model is None:
            model = whisper.load_model(model_size)
            _model_cache[model_size] = model

        result = model.transcribe(audio_input, fp16=False)
        return (result.get("text") or "").strip()

    except RuntimeError:
        raise
    except Exception as e:
        raise RuntimeError(f"Transcription failed: {e}")
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)
