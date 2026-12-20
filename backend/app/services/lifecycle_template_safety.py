
import re
import unicodedata

from fastapi import HTTPException


SUPPORTED_EVENTS = {
    "interview.scheduled",
    "interview.rescheduled",
    "interview.cancelled",
    "hiring.selected",
    "hiring.rejected",
}


REJECTION_PATTERNS = (
    r"\brejected\b",
    r"\bnot\s+(?:been\s+)?selected\b",
    r"\bunsuccessful\b",
    r"\bnot\s+(?:be\s+)?proceeding\b",
    r"\bnot\s+move\s+forward\b",
    r"\bnot\s+moving\s+forward\b",
    r"\bnot\s+(?:been\s+)?hired\b",
    r"\bunable\s+to\s+offer\b",
    r"\bno\s+longer\s+under\s+consideration\b",
    r"\bdecided\s+not\s+to\s+proceed\b",
)


SELECTION_PATTERNS = (
    r"\bcongratulations\b",
    r"\bselected\s+for\b",
    r"\byou\s+(?:are|were|have\s+been)\s+selected\b",
    r"\byou\s+(?:are|were|have\s+been)\s+hired\b",
    r"\bjob\s+offer\b",
    r"\bwelcome\s+to\s+(?:our|the)\s+team\b",
    r"\bpleased\s+to\s+offer\b",
)


CANCELLATION_PATTERNS = (
    r"\bcancelled\b",
    r"\bcanceled\b",
    r"\bcancellation\b",
    r"\bcalled\s+off\b",
    r"\bwill\s+not\s+take\s+place\b",
)


ATTENDANCE_PATTERNS = (
    r"\bplease\s+attend\b",
    r"\bplease\s+join\b",
    r"\bplease\s+report\b",
    r"\bjoin\s+your\s+interview\b",
    r"\battend\s+your\s+interview\b",
    r"\bmeeting\s+link\b",
    r"\bjoining\s+link\b",
    r"\binterview\s+is\s+scheduled\b",
    r"\binterview\s+has\s+been\s+scheduled\b",
    r"\binterview\s+scheduled\b",
    r"\binterview\s+rescheduled\b",
    r"\bhttps?://",
)


CANCELLATION_FORBIDDEN_PLACEHOLDERS = (
    "{meeting_link}",
    "{interview_instructions}",
)


def normalize_content(value):

    value = unicodedata.normalize(
        "NFKC",
        value,
    )

    value = "".join(
        char
        for char in value
        if unicodedata.category(char) != "Cf"
    )

    return re.sub(
        r"\s+",
        " ",
        value,
    ).strip().casefold()


def contains_pattern(content, patterns):

    return any(
        re.search(pattern, content)
        for pattern in patterns
    )


def require_safe(condition, message):

    if not condition:

        raise HTTPException(
            status_code=409,
            detail=(
                "Lifecycle template requires review: "
                + message
            ),
        )


def validate_lifecycle_template_safety(
    event_type,
    subject,
    body,
):

    require_safe(
        event_type in SUPPORTED_EVENTS,
        "Unsupported lifecycle event",
    )

    require_safe(
        isinstance(subject, str)
        and isinstance(body, str),
        "Invalid message content",
    )

    content = normalize_content(
        subject + "\n" + body
    )

    require_safe(
        bool(content),
        "Empty message content",
    )

    rejection = contains_pattern(
        content,
        REJECTION_PATTERNS,
    )

    selection = contains_pattern(
        content,
        SELECTION_PATTERNS,
    )

    cancellation = contains_pattern(
        content,
        CANCELLATION_PATTERNS,
    )

    if event_type == "hiring.selected":

        require_safe(
            not rejection,
            "Selection message contains rejection language",
        )

        require_safe(
            not cancellation,
            "Selection message contains cancellation language",
        )

    elif event_type == "hiring.rejected":

        require_safe(
            not selection,
            "Rejection message contains selection language",
        )

    elif event_type in {
        "interview.scheduled",
        "interview.rescheduled",
    }:

        require_safe(
            not cancellation,
            "Interview invitation contains cancellation language",
        )

        require_safe(
            not selection,
            "Interview invitation contains final selection language",
        )

        require_safe(
            not rejection,
            "Interview invitation contains rejection language",
        )

    elif event_type == "interview.cancelled":

        require_safe(
            not selection,
            "Cancellation contains selection language",
        )

        require_safe(
            not rejection,
            "Cancellation contains rejection language",
        )

        require_safe(
            not contains_pattern(
                content,
                ATTENDANCE_PATTERNS,
            ),
            "Cancellation contains active attendance instructions",
        )

        for placeholder in (
            CANCELLATION_FORBIDDEN_PLACEHOLDERS
        ):

            require_safe(
                placeholder not in content,
                "Cancellation contains unsafe joining placeholder",
            )

    return True

