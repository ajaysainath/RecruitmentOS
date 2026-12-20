
from typing import Any, Literal

from pydantic import BaseModel, Field

ScreeningOutcome = Literal[
    "eligible",
    "ineligible",
    "needs_review",
]


class ScreeningCheck(BaseModel):
    field: str
    result: Literal["pass", "fail", "unknown"]
    reason: str


class ScreeningResult(BaseModel):
    outcome: ScreeningOutcome
    checks: list[ScreeningCheck] = Field(default_factory=list)


def normalize(value: str) -> str:
    return " ".join(value.casefold().strip().split())


def evaluate_candidate(
    candidate: dict[str, Any],
    rules: dict[str, Any],
) -> ScreeningResult:
    checks: list[ScreeningCheck] = []

    # 1. Required skills
    required_skills = rules.get("required_skills") or []
    candidate_skills = candidate.get("skills") or []

    known_skills = {normalize(s) for s in candidate_skills}
    missing_skills = [
        s for s in required_skills
        if normalize(s) not in known_skills
    ]

    if not required_skills:
        checks.append(ScreeningCheck(
            field="skills",
            result="pass",
            reason="No mandatory skills configured",
        ))
    elif not missing_skills:
        checks.append(ScreeningCheck(
            field="skills",
            result="pass",
            reason="All required skills are listed",
        ))
    else:
        # Absence from a skills list is not proof that
        # the applicant lacks those skills.
        checks.append(ScreeningCheck(
            field="skills",
            result="unknown",
            reason="Skills not verified: " + ", ".join(missing_skills),
        ))

    # 2. Experience
    years = candidate.get("experience_years")
    minimum = rules.get("minimum_experience", 0)
    maximum = rules.get("maximum_experience")

    if years is None:
        checks.append(ScreeningCheck(
            field="experience",
            result="unknown",
            reason="Experience information is missing",
        ))
    elif years < minimum:
        checks.append(ScreeningCheck(
            field="experience",
            result="fail",
            reason=f"{years} years is below the minimum of {minimum}",
        ))
    elif maximum is not None and years > maximum:
        checks.append(ScreeningCheck(
            field="experience",
            result="fail",
            reason=f"{years} years exceeds the maximum of {maximum}",
        ))
    else:
        checks.append(ScreeningCheck(
            field="experience",
            result="pass",
            reason="Experience meets the configured range",
        ))

    # 3. Qualification
    accepted = rules.get("accepted_qualifications") or []
    qualification = candidate.get("qualification")

    if not accepted:
        checks.append(ScreeningCheck(
            field="qualification",
            result="pass",
            reason="No qualification restriction configured",
        ))
    elif not qualification:
        checks.append(ScreeningCheck(
            field="qualification",
            result="unknown",
            reason="Qualification information is missing",
        ))
    elif normalize(qualification) in {
        normalize(q) for q in accepted
    }:
        checks.append(ScreeningCheck(
            field="qualification",
            result="pass",
            reason="Qualification matches an accepted value",
        ))
    else:
        checks.append(ScreeningCheck(
            field="qualification",
            result="unknown",
            reason="Qualification needs equivalence verification",
        ))

    # 4. Location
    locations = rules.get("eligible_locations") or []
    location = candidate.get("location")

    if not locations:
        checks.append(ScreeningCheck(
            field="location",
            result="pass",
            reason="No location restriction configured",
        ))
    elif not location:
        checks.append(ScreeningCheck(
            field="location",
            result="unknown",
            reason="Location information is missing",
        ))
    elif normalize(location) in {
        normalize(place) for place in locations
    }:
        checks.append(ScreeningCheck(
            field="location",
            result="pass",
            reason="Location matches an eligible location",
        ))
    else:
        checks.append(ScreeningCheck(
            field="location",
            result="unknown",
            reason="Location eligibility needs verification",
        ))

    results = {check.result for check in checks}

    if "fail" in results:
        outcome: ScreeningOutcome = "ineligible"
    elif "unknown" in results:
        outcome = "needs_review"
    else:
        outcome = "eligible"

    return ScreeningResult(
        outcome=outcome,
        checks=checks,
    )
