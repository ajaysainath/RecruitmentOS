
from bson import ObjectId

from app.services.lifecycle_notifications import require


def validate_hiring_evidence(db, event):

    require(
        event.get("event_type") in {
            "hiring.selected",
            "hiring.rejected",
        },
        "Unsupported hiring event",
    )

    identity = {
        "org_id": event["org_id"],
        "application_id": event["application_id"],
        "candidate_id": event["candidate_id"],
        "job_id": event["job_id"],
    }

    decision = db.hiring_decisions.find_one({
        **identity,
        "_id": event["source_id"],
    })

    require(
        decision is not None,
        "Hiring decision unavailable",
    )

    expected_decision = event["event_type"].split(".")[1]

    require(
        decision.get("decision") == expected_decision
        and event.get("decision") == expected_decision,
        "Hiring decision mismatch",
    )

    require(
        decision.get("source")
        == "recruiter_approved_hiring_decision",
        "Recruiter approval unavailable",
    )

    application = db.applications.find_one({
        "_id": event["application_id"],
        "org_id": event["org_id"],
        "candidate_id": event["candidate_id"],
        "job_id": event["job_id"],
    })

    require(
        application is not None,
        "Application unavailable",
    )

    require(
        application.get("status") == expected_decision
        and application.get("hiring_decision_id")
        == decision["_id"],
        "Application final decision mismatch",
    )

    shortlist = application.get("recruitment_decision")

    require(
        isinstance(shortlist, dict)
        and shortlist.get("decision") == "shortlisted"
        and isinstance(shortlist.get("_id"), ObjectId)
        and shortlist["_id"]
        == decision.get("shortlisting_decision_id"),
        "Original shortlist approval unavailable",
    )

    interview_ids = decision.get("interview_ids")
    evaluation_ids = decision.get("evaluation_ids")
    snapshots = decision.get("evaluation_snapshots")
    total_rounds = decision.get("total_rounds")

    require(
        isinstance(interview_ids, list)
        and isinstance(evaluation_ids, list)
        and isinstance(snapshots, list),
        "Hiring evidence unavailable",
    )

    require(
        type(total_rounds) is int
        and 1 <= total_rounds <= 20
        and len(interview_ids) == total_rounds
        and len(evaluation_ids) == total_rounds
        and len(snapshots) == total_rounds,
        "Hiring evidence count mismatch",
    )

    require(
        all(
            isinstance(value, ObjectId)
            for value in interview_ids + evaluation_ids
        ),
        "Invalid hiring evidence identities",
    )

    require(
        len(set(interview_ids)) == total_rounds
        and len(set(evaluation_ids)) == total_rounds,
        "Duplicate hiring evidence",
    )

    interviews = list(
        db.interviews.find(identity).sort(
            "round_number", 1
        )
    )

    require(
        len(interviews) == total_rounds,
        "Interview history count mismatch",
    )

    evaluations = list(
        db.interview_evaluations.find(identity)
    )

    require(
        len(evaluations) == total_rounds,
        "Evaluation history count mismatch",
    )

    outcomes = []

    for index, interview in enumerate(interviews):

        round_number = index + 1

        require(
            interview["_id"] == interview_ids[index],
            "Interview identity mismatch",
        )

        require(
            interview.get("round_number") == round_number,
            "Interview round sequence mismatch",
        )

        require(
            interview.get("status") == "completed",
            "Unresolved interview exists",
        )

        require(
            interview.get("shortlisting_decision_id")
            == shortlist["_id"],
            "Interview shortlist identity mismatch",
        )

        evaluation = db.interview_evaluations.find_one({
            **identity,
            "_id": evaluation_ids[index],
            "interview_id": interview["_id"],
        })

        require(
            evaluation is not None,
            "Interview evaluation unavailable",
        )

        require(
            interview.get("evaluation_id")
            == evaluation["_id"],
            "Interview evaluation reference mismatch",
        )

        revision = interview.get("revision")

        require(
            type(revision) is int
            and revision >= 2
            and evaluation.get("interview_revision")
            == revision - 1,
            "Evaluation revision mismatch",
        )

        require(
            evaluation.get("round_number") == round_number,
            "Evaluation round mismatch",
        )

        outcome = evaluation.get("outcome")

        require(
            outcome in {"passed", "failed"}
            and outcome == interview.get("outcome"),
            "Invalid evaluation outcome",
        )

        require(
            isinstance(evaluation.get("feedback"), str)
            and bool(evaluation["feedback"].strip())
            and isinstance(evaluation.get("evaluated_by"), str)
            and bool(evaluation["evaluated_by"].strip()),
            "Evaluation approval evidence unavailable",
        )

        expected_snapshot = {
            "interview_id": interview["_id"],
            "evaluation_id": evaluation["_id"],
            "round_number": round_number,
            "interview_revision": evaluation["interview_revision"],
            "outcome": outcome,
            "score": evaluation.get("score"),
            "feedback": evaluation["feedback"],
            "evaluated_by": evaluation["evaluated_by"],
            "evaluated_at": evaluation.get("created_at"),
        }

        snapshot = snapshots[index]

        require(
            isinstance(snapshot, dict)
            and all(
                key in snapshot
                and snapshot[key] == value
                for key, value in expected_snapshot.items()
            ),
            "Hiring evaluation snapshot mismatch",
        )

        outcomes.append(outcome)

    require(
        all(outcome == "passed" for outcome in outcomes[:-1]),
        "Invalid progression after failed interview",
    )

    current = interviews[-1]

    require(
        current["_id"] == event.get("interview_id")
        == decision.get("current_interview_id")
        == application.get("current_interview_id"),
        "Final interview identity mismatch",
    )

    require(
        current["revision"] == event.get("interview_revision")
        == decision.get("current_interview_revision"),
        "Final interview revision mismatch",
    )

    if expected_decision == "selected":

        require(
            all(outcome == "passed" for outcome in outcomes),
            "Selection requires all interviews to pass",
        )

    else:

        require(
            "failed" in outcomes,
            "Rejection requires a failed interview",
        )

    return {
        "validated": True,
        "decision": expected_decision,
        "total_rounds": total_rounds,
    }
