import os
import secrets
import tempfile
import threading

from functools import lru_cache
from pathlib import Path

from fastapi import FastAPI, File, UploadFile, Header, HTTPException
from starlette.concurrency import run_in_threadpool

app = FastAPI(
    title="RecruitmentOS Voice Service",
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
)

MAX_AUDIO_BYTES = 10 * 1024 * 1024

ALLOWED_TYPES = {
    "audio/webm": ".webm",
    "audio/wav": ".wav",
    "audio/x-wav": ".wav",
    "audio/mpeg": ".mp3",
    "audio/mp4": ".m4a",
    "audio/ogg": ".ogg",
}

model_lock = threading.Lock()

@lru_cache(maxsize=1)
def get_model():
    import whisper

    model_path = (
        Path.home() / ".cache" / "whisper" / "base.pt"
    )

    if not model_path.is_file():
        raise RuntimeError("Local Whisper model is unavailable")

    return whisper.load_model(
        str(model_path),
        device="cpu",
    )

def authorize(token):
    expected = os.environ.get(
        "RECRUITMENT_VOICE_TOKEN", ""
    )

    if not expected or len(expected) < 32:
        raise HTTPException(
            503, "Voice service is not configured"
        )

    if not secrets.compare_digest(
        token or "", expected
    ):
        raise HTTPException(401, "Unauthorized")

@app.get("/health")
def health():
    return {
        "status": "ok",
        "service": "recruitment-voice",
        "engine": "whisper-base",
        "model_cached": (
            Path.home() / ".cache" / "whisper" / "base.pt"
        ).is_file(),
    }

def transcribe_file(path):
    if not model_lock.acquire(blocking=False):
        raise HTTPException(429, "Voice engine is busy")

    try:
        model = get_model()

        result = model.transcribe(
            path,
            fp16=False,
            language="en",
        )

        text = result.get("text", "").strip()

        if not text:
            raise HTTPException(
                422, "No speech was recognized"
            )

        if len(text) > 12000:
            raise HTTPException(
                422, "Transcript is too long"
            )

        return {
            "text": text,
            "language": "en",
        }

    finally:
        model_lock.release()

@app.post("/transcribe")
async def transcribe(
    audio: UploadFile = File(...),
    x_voice_token: str = Header(default=""),
):
    path = None

    try:
        authorize(x_voice_token)

        content_type = (
            audio.content_type or ""
        ).split(";")[0].lower()

        suffix = ALLOWED_TYPES.get(content_type)

        if suffix is None:
            raise HTTPException(
                415, "Unsupported audio format"
            )

        content = await audio.read(
            MAX_AUDIO_BYTES + 1
        )

        if not content:
            raise HTTPException(422, "Empty audio")

        if len(content) > MAX_AUDIO_BYTES:
            raise HTTPException(413, "Audio too large")

        with tempfile.NamedTemporaryFile(
            suffix=suffix,
            delete=False,
        ) as temporary:
            temporary.write(content)
            path = temporary.name

        return await run_in_threadpool(
            transcribe_file, path
        )

    except HTTPException:
        raise

    except Exception:
        raise HTTPException(
            503, "Speech transcription failed"
        )

    finally:
        await audio.close()

        if path:
            Path(path).unlink(missing_ok=True)
