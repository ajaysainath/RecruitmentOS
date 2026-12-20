import os

import httpx
from fastapi import HTTPException


VOICE_BASE_URL = "http://127.0.0.1:8002"

MAX_AUDIO_BYTES = 10 * 1024 * 1024

ALLOWED_AUDIO_TYPES = {
    "audio/webm",
    "audio/wav",
    "audio/x-wav",
    "audio/mpeg",
    "audio/mp4",
    "audio/ogg",
}


def voice_token() -> str:
    token = os.environ.get(
        "RECRUITMENT_VOICE_TOKEN",
        "",
    )

    if len(token) < 32:
        raise HTTPException(
            503,
            "Voice service is not configured",
        )

    return token


def check_voice_health() -> dict:
    try:
        with httpx.Client(
            timeout=5,
            trust_env=False,
            follow_redirects=False,
        ) as client:
            response = client.get(
                f"{VOICE_BASE_URL}/health"
            )

        if response.status_code != 200:
            raise ValueError("Unexpected service response")

        data = response.json()

        if (
            data.get("service") != "recruitment-voice"
            or data.get("model_cached") is not True
        ):
            raise ValueError("Voice engine unavailable")

        return {
            "available": True,
            "engine": "whisper-base",
            "language": "en",
        }

    except (httpx.HTTPError, ValueError, AttributeError):
        return {
            "available": False,
            "engine": "whisper-base",
            "language": "en",
        }


def transcribe_audio(
    content: bytes,
    content_type: str,
) -> dict:

    media_type = content_type.split(";")[0].strip().lower()

    if media_type not in ALLOWED_AUDIO_TYPES:
        raise HTTPException(
            415,
            "Unsupported audio format",
        )

    if not content:
        raise HTTPException(
            422,
            "Audio is empty",
        )

    if len(content) > MAX_AUDIO_BYTES:
        raise HTTPException(
            413,
            "Audio exceeds the size limit",
        )

    token = voice_token()

    try:
        with httpx.Client(
            timeout=httpx.Timeout(
                120.0,
                connect=5.0,
            ),
            trust_env=False,
            follow_redirects=False,
        ) as client:

            response = client.post(
                f"{VOICE_BASE_URL}/transcribe",
                headers={
                    "X-Voice-Token": token,
                },
                files={
                    "audio": (
                        "interview-audio",
                        content,
                        media_type,
                    ),
                },
            )

    except httpx.TimeoutException:
        raise HTTPException(
            504,
            "Transcription timed out",
        ) from None

    except httpx.HTTPError:
        raise HTTPException(
            503,
            "Voice service unavailable",
        ) from None

    if response.status_code == 429:
        raise HTTPException(
            429,
            "Voice engine is busy. Try again shortly.",
        )

    if response.status_code == 422:
        raise HTTPException(
            422,
            "No usable speech was recognized",
        )

    if response.status_code != 200:
        raise HTTPException(
            503,
            "Speech transcription unavailable",
        )

    try:
        result = response.json()
        text = result["text"]

        if (
            not isinstance(text, str)
            or not text.strip()
            or len(text) > 12000
            or result.get("language") != "en"
        ):
            raise ValueError("Invalid transcript")

    except (ValueError, KeyError, TypeError):
        raise HTTPException(
            502,
            "Invalid transcription response",
        ) from None

    return {
        "text": text.strip(),
        "language": "en",
    }
