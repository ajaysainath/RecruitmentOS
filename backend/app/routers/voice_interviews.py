import hashlib
import io
import os
import secrets
import wave

from datetime import datetime, timezone, timedelta
from typing import Annotated
from uuid import UUID

from bson import ObjectId
from fastapi import (
    APIRouter,
    Depends,
    Header,
    HTTPException,
    Request,
    Response,
)
from pydantic import BaseModel, Field, StringConstraints
from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError
from pymongo.database import Database

from app.db import get_db
from app.deps import OrgContext, require_role
from app.services.voice_client import transcribe_audio
from starlette.concurrency import run_in_threadpool


router = APIRouter(
    prefix="/api",
    tags=["voice-interviews"],
)

TEST_DATABASE = "recruitmentos_test_ui_a22a826f"

MAX_AUDIO_BYTES = 6 * 1024 * 1024

Question = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        min_length=5,
        max_length=1000,
    ),
]


class SessionCreate(BaseModel):
    expected_revision: int = Field(ge=1)
    questions: list[Question] = Field(
        min_length=1,
        max_length=20,
    )


class ConsentInput(BaseModel):
    accepted: bool


class AnswerInput(BaseModel):
    request_id: UUID
    question_index: int = Field(ge=0, le=19)
    answer: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True,
            min_length=1,
            max_length=12000,
        ),
    ]


def now():
    return datetime.now(timezone.utc)


def voice_db(db: Database = Depends(get_db)):
    if (
        db.name != TEST_DATABASE
        or os.environ.get(
            "RECRUITMENT_VOICE_SESSIONS_ENABLED"
        ) != "true"
    ):
        raise HTTPException(
            503,
            "Voice interviews are disabled",
        )

    return db


def parse_id(value):
    if not ObjectId.is_valid(value):
        raise HTTPException(404, "Interview not found")

    return ObjectId(value)


def token_digest(token):
    return hashlib.sha256(
        token.encode("utf-8")
    ).hexdigest()


def interview_key(interview):
    return (
        f"{interview['org_id']}:"
        f"{interview['_id']}:"
        f"{interview['revision']}"
    )


def verify_interview(
    db,
    org_id,
    interview_id,
    revision,
    require_started=False,
):
    interview = db.interviews.find_one({
        "_id": interview_id,
        "org_id": org_id,
    })

    if interview is None:
        raise HTTPException(404, "Interview not found")

    if (
        interview["status"] != "scheduled"
        or interview["revision"] != revision
        or interview["mode"] != "online"
    ):
        raise HTTPException(
            409,
            "Interview is no longer eligible",
        )

    application = db.applications.find_one({
        "_id": interview["application_id"],
        "org_id": org_id,
        "job_id": interview["job_id"],
        "candidate_id": interview["candidate_id"],
        "status": "interview",
        "current_interview_id": interview["_id"],
        "recruitment_decision._id":
            interview["shortlisting_decision_id"],
        "recruitment_decision.decision": "shortlisted",
    })

    if application is None:
        raise HTTPException(
            409,
            "Application is no longer eligible",
        )

    start = interview["scheduled_at"]

    end = start + timedelta(
        minutes=interview["duration_minutes"]
    )

    timestamp = now()

    if timestamp >= end:
        raise HTTPException(410, "Interview has expired")

    if require_started and timestamp < start:
        raise HTTPException(
            409,
            "Interview has not started yet",
        )

    return interview, end


def recruiter_output(document):
    return {
        "session_id": document["_id"],
        "interview_id": str(document["interview_id"]),
        "interview_revision": document["interview_revision"],
        "status": document["status"],
        "questions": document["questions"],
        "answers": document["answers"],
        "consent_at": document.get("consent_at"),
        "created_at": document["created_at"],
        "expires_at": document["expires_at"],
        "completed_at": document.get("completed_at"),
        "evaluation_required": True,
    }


def candidate_output(document):
    index = len(document["answers"])
    questions = document["questions"]

    return {
        "status": document["status"],
        "consent_required": not bool(
            document.get("consent_at")
        ),
        "question_index": index,
        "total_questions": len(questions),
        "question": (
            questions[index]
            if (
                document.get("consent_at")
                and document["status"] == "active"
                and index < len(questions)
            )
            else None
        ),
        "expires_at": document["expires_at"],
        "privacy_notice": (
            "Your confirmed answers will be stored "
            "for recruiter review. Voice input is optional. "
            "Audio is processed by the local speech engine "
            "and is not intentionally retained. "
            "You may type your answers instead. "
            "Hiring decisions require human review."
        ),
    }


def load_candidate(
    db,
    token,
    require_started=True,
):
    if not token or not 32 <= len(token) <= 128:
        raise HTTPException(401, "Invalid session access")

    document = db.voice_interview_sessions.find_one({
        "token_hash": token_digest(token),
    })

    if document is None:
        raise HTTPException(401, "Invalid session access")

    if document["status"] == "revoked":
        raise HTTPException(410, "Session revoked")

    if document["expires_at"] <= now():
        raise HTTPException(410, "Session expired")

    verify_interview(
        db,
        document["org_id"],
        document["interview_id"],
        document["interview_revision"],
        require_started=require_started,
    )

    return document


def candidate_auth(
    token: str = Header(
        default="",
        alias="X-Candidate-Token",
    ),
    db: Database = Depends(voice_db),
):
    return load_candidate(
        db,
        token,
        require_started=False,
    )


def require_active(document):
    if document["status"] != "active":
        raise HTTPException(409, "Session is not active")

    if not document.get("consent_at"):
        raise HTTPException(403, "Consent is required")


@router.post(
    "/interviews/{interview_id}/voice-session",
    status_code=201,
)
def create_session(
    interview_id: str,
    body: SessionCreate,
    response: Response,
    ctx: OrgContext = Depends(require_role("recruiter")),
    db: Database = Depends(voice_db),
):
    interview, end = verify_interview(
        db,
        ctx.org_id,
        parse_id(interview_id),
        body.expected_revision,
    )

    token = secrets.token_urlsafe(48)

    document = {
        "_id": interview_key(interview),
        "org_id": ctx.org_id,
        "interview_id": interview["_id"],
        "interview_revision": interview["revision"],
        "application_id": interview["application_id"],
        "candidate_id": interview["candidate_id"],
        "token_hash": token_digest(token),
        "questions": body.questions,
        "answers": [],
        "status": "invited",
        "created_by": ctx.user_id,
        "created_at": now(),
        "expires_at": end,
        "consent_at": None,
        "version": 1,
        "transcription_attempts": 0,
    }

    try:
        db.voice_interview_sessions.insert_one(document)
    except DuplicateKeyError:
        raise HTTPException(
            409,
            "A session already exists for this revision",
        ) from None

    response.headers["Cache-Control"] = "no-store"

    return {
        **recruiter_output(document),
        "candidate_token": token,
    }


@router.get(
    "/interviews/{interview_id}/voice-session"
)
def read_report(
    interview_id: str,
    response: Response,
    ctx: OrgContext = Depends(require_role("recruiter")),
    db: Database = Depends(voice_db),
):
    document = db.voice_interview_sessions.find_one(
        {
            "org_id": ctx.org_id,
            "interview_id": parse_id(interview_id),
        },
        sort=[("interview_revision", -1)],
    )

    if document is None:
        raise HTTPException(404, "Voice session not found")

    response.headers["Cache-Control"] = "no-store"

    return recruiter_output(document)


@router.post(
    "/interviews/{interview_id}/voice-session/revoke"
)
def revoke_session(
    interview_id: str,
    ctx: OrgContext = Depends(require_role("recruiter")),
    db: Database = Depends(voice_db),
):
    result = db.voice_interview_sessions.update_many(
        {
            "org_id": ctx.org_id,
            "interview_id": parse_id(interview_id),
            "status": {"$in": ["invited", "active"]},
        },
        {
            "$set": {
                "status": "revoked",
                "revoked_at": now(),
                "revoked_by": ctx.user_id,
            },
            "$inc": {"version": 1},
        },
    )

    return {"revoked": result.modified_count}


@router.get("/voice/session")
def read_session(
    response: Response,
    document: dict = Depends(candidate_auth),
):
    response.headers["Cache-Control"] = "no-store"

    return candidate_output(document)


@router.post("/voice/consent")
def consent(
    body: ConsentInput,
    document: dict = Depends(candidate_auth),
    db: Database = Depends(voice_db),
):
    if not body.accepted:
        raise HTTPException(
            422,
            "Consent was not provided",
        )

    verify_interview(
        db,
        document["org_id"],
        document["interview_id"],
        document["interview_revision"],
        require_started=True,
    )

    if document["status"] == "active":
        return candidate_output(document)

    updated = db.voice_interview_sessions.find_one_and_update(
        {
            "_id": document["_id"],
            "status": "invited",
            "version": document["version"],
            "expires_at": {"$gt": now()},
        },
        {
            "$set": {
                "status": "active",
                "consent_at": now(),
                "consent_version": "1",
            },
            "$inc": {"version": 1},
        },
        return_document=ReturnDocument.AFTER,
    )

    if updated is None:
        raise HTTPException(409, "Session changed")

    return candidate_output(updated)


def validate_wav(content):
    try:
        with wave.open(io.BytesIO(content), "rb") as audio:
            rate = audio.getframerate()
            channels = audio.getnchannels()
            width = audio.getsampwidth()
            frames = audio.getnframes()

            if (
                not 8000 <= rate <= 48000
                or channels not in (1, 2)
                or width != 2
                or audio.getcomptype() != "NONE"
                or frames <= 0
                or frames / rate > 60
            ):
                raise ValueError("Unsupported audio")

            if len(audio.readframes(frames)) != (
                frames * channels * width
            ):
                raise ValueError("Incomplete audio")

    except (wave.Error, EOFError, ValueError):
        raise HTTPException(
            422,
            "Use valid PCM WAV audio, maximum 60 seconds",
        ) from None


@router.post("/voice/transcribe")
async def transcribe(
    request: Request,
    response: Response,
    document: dict = Depends(candidate_auth),
    db: Database = Depends(voice_db),
):
    require_active(document)

    await run_in_threadpool(
        verify_interview,
        db,
        document["org_id"],
        document["interview_id"],
        document["interview_revision"],
        True,
    )

    media_type = request.headers.get(
        "content-type", ""
    ).split(";")[0].lower()

    if media_type not in {"audio/wav", "audio/x-wav"}:
        raise HTTPException(415, "WAV audio required")

    content = bytearray()

    async for chunk in request.stream():
        if len(content) + len(chunk) > MAX_AUDIO_BYTES:
            raise HTTPException(413, "Audio too large")

        content.extend(chunk)

    validate_wav(content)

    reserved = await run_in_threadpool(
        db.voice_interview_sessions.update_one,
        {
            "_id": document["_id"],
            "status": "active",
            "version": document["version"],
            "expires_at": {"$gt": now()},
            "transcription_attempts": {"$lt": 60},
        },
        {"$inc": {"transcription_attempts": 1}},
    )

    if reserved.modified_count != 1:
        raise HTTPException(
            409,
            "Session changed or transcription limit reached",
        )

    result = await run_in_threadpool(
        transcribe_audio,
        bytes(content),
        "audio/wav",
    )

    latest = await run_in_threadpool(
        db.voice_interview_sessions.find_one,
        {"_id": document["_id"]},
    )

    if (
        latest is None
        or latest["status"] != "active"
        or latest["version"] != document["version"]
    ):
        raise HTTPException(409, "Session changed")

    await run_in_threadpool(
        verify_interview,
        db,
        document["org_id"],
        document["interview_id"],
        document["interview_revision"],
        True,
    )

    response.headers["Cache-Control"] = "no-store"

    return {
        "text": result["text"],
        "language": result["language"],
        "question_index": len(document["answers"]),
        "confirmation_required": True,
    }


@router.post("/voice/answer")
def submit_answer(
    body: AnswerInput,
    document: dict = Depends(candidate_auth),
    db: Database = Depends(voice_db),
):
    request_id = str(body.request_id)

    for previous in document["answers"]:
        if previous["request_id"] == request_id:
            if (
                previous["question_index"] == body.question_index
                and previous["answer"] == body.answer
            ):
                return candidate_output(document)

            raise HTTPException(409, "Request identity reused")

    require_active(document)

    verify_interview(
        db,
        document["org_id"],
        document["interview_id"],
        document["interview_revision"],
        require_started=True,
    )

    index = len(document["answers"])

    if body.question_index != index:
        raise HTTPException(409, "Question sequence mismatch")

    if index >= len(document["questions"]):
        raise HTTPException(409, "All questions answered")

    timestamp = now()

    answer = {
        "request_id": request_id,
        "question_index": index,
        "question": document["questions"][index],
        "answer": body.answer,
        "confirmed_at": timestamp,
    }

    completed = index + 1 == len(document["questions"])

    changes = {"updated_at": timestamp}

    if completed:
        changes.update({
            "status": "completed",
            "completed_at": timestamp,
        })

    updated = db.voice_interview_sessions.find_one_and_update(
        {
            "_id": document["_id"],
            "status": "active",
            "version": document["version"],
            "expires_at": {"$gt": timestamp},
        },
        {
            "$push": {"answers": answer},
            "$set": changes,
            "$inc": {"version": 1},
        },
        return_document=ReturnDocument.AFTER,
    )

    if updated is None:
        raise HTTPException(
            409,
            "Session changed. Reload and retry.",
        )

    return candidate_output(updated)
