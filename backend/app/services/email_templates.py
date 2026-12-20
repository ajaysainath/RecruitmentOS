
import re

from fastapi import HTTPException


ALLOWED_PLACEHOLDERS = {
    "candidate_name",
    "job_title",
    "company_name",
}

INTERVIEW_PLACEHOLDERS = {
    "interview_date",
    "interview_time",
    "interview_duration",
    "interview_round",
    "interview_mode",
    "interviewer_name",
    "meeting_link",
    "interview_location",
    "interview_instructions",
}

INTERVIEW_TEMPLATE_TYPES = {
    "interview_scheduled",
    "interview_rescheduled",
    "interview_cancelled",
}

PLACEHOLDER_PATTERN = re.compile(r"\{([^{}]+)\}")


def validate_template(
    text: str,
    template_type: str | None = None,
) -> None:
    placeholders = set(PLACEHOLDER_PATTERN.findall(text))

    allowed = set(ALLOWED_PLACEHOLDERS)

    if template_type in INTERVIEW_TEMPLATE_TYPES:
        allowed.update(INTERVIEW_PLACEHOLDERS)

    unsupported = placeholders - allowed

    if unsupported:
        raise HTTPException(
            status_code=422,
            detail=(
                "Unsupported placeholders: "
                + ", ".join(sorted(unsupported))
            ),
        )

    # Reject malformed placeholder syntax too.
    remainder = PLACEHOLDER_PATTERN.sub("", text)

    if "{" in remainder or "}" in remainder:
        raise HTTPException(
            status_code=422,
            detail="Invalid placeholder syntax",
        )


def render_template(
    text: str,
    values: dict[str, str],
    template_type: str | None = None,
) -> str:

    validate_template(text, template_type)

    required = set(PLACEHOLDER_PATTERN.findall(text))

    missing = {
        key for key in required
        if key not in values
        or not isinstance(values[key], str)
        or not values[key].strip()
    }

    if missing:
        raise HTTPException(
            status_code=422,
            detail="Missing placeholder values: "
            + ", ".join(sorted(missing)),
        )

    return PLACEHOLDER_PATTERN.sub(
        lambda match: values[match.group(1)],
        text,
    )
