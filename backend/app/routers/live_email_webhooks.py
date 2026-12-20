
import logging

from fastapi import APIRouter, Request, HTTPException
from fastapi.concurrency import run_in_threadpool

from pymongo.errors import PyMongoError

from app.services.email_webhook_security import (
    MAX_WEBHOOK_BYTES,
    WebhookSecurityError,
)

from app.services.live_email_webhook_ledger import (
    LiveWebhookLedgerError,
    LiveWebhookEventConflict,
    register_live_webhook,
    validate_database,
    get_collection,
)

from app.services.live_email_webhook_reconciliation import (
    reconcile_live_delivery,
)


logger = logging.getLogger(__name__)


def create_live_webhook_router(db):

    validate_database(db)

    router = APIRouter(
        prefix="/api/webhooks",
        tags=["Live Email Webhooks"],
    )

    def process_webhook(body, headers):

        registration = register_live_webhook(
            db,
            body,
            headers,
        )

        record = get_collection(db).find_one({
            "_id": registration["ledger_id"],
        })

        if record is None:

            raise LiveWebhookLedgerError(
                "Registered event unavailable"
            )

        result = reconcile_live_delivery(
            db,
            record["provider_message_id"],
        )

        if result.get("reconciled") is not True:

            raise LiveWebhookLedgerError(
                "Reconciliation incomplete"
            )

        return {
            "received": True,
            "duplicate": not registration["created"],
            "reconciled": True,
            "processed_events":
                result["processed_events"],
            "simulated": False,
        }

    @router.post("/resend")
    async def receive_live_webhook(request: Request):

        headers = {}

        for name in (
            "svix-id",
            "svix-timestamp",
            "svix-signature",
        ):

            values = request.headers.getlist(name)

            if len(values) != 1:

                raise HTTPException(
                    status_code=400,
                    detail="Invalid webhook headers",
                )

            headers[name] = values[0]

        content_types = request.headers.getlist(
            "content-type"
        )

        if (
            len(content_types) != 1
            or content_types[0]
            .split(";")[0].strip().lower()
            != "application/json"
        ):

            raise HTTPException(
                status_code=415,
                detail="Unsupported content type",
            )

        lengths = request.headers.getlist(
            "content-length"
        )

        if lengths:

            if (
                len(lengths) != 1
                or not lengths[0].isascii()
                or not lengths[0].isdigit()
                or len(lengths[0]) > 12
            ):

                raise HTTPException(
                    status_code=400,
                    detail="Invalid content length",
                )

            if int(lengths[0]) > MAX_WEBHOOK_BYTES:

                raise HTTPException(
                    status_code=413,
                    detail="Webhook body too large",
                )

        body = bytearray()

        async for chunk in request.stream():

            if (
                len(body) + len(chunk)
                > MAX_WEBHOOK_BYTES
            ):

                raise HTTPException(
                    status_code=413,
                    detail="Webhook body too large",
                )

            body.extend(chunk)

        if not body:

            raise HTTPException(
                status_code=400,
                detail="Empty webhook body",
            )

        if lengths and int(lengths[0]) != len(body):

            raise HTTPException(
                status_code=400,
                detail="Content length mismatch",
            )

        try:

            return await run_in_threadpool(
                process_webhook,
                bytes(body),
                headers,
            )

        except WebhookSecurityError:

            raise HTTPException(
                status_code=400,
                detail="Webhook verification failed",
            ) from None

        except LiveWebhookEventConflict:

            raise HTTPException(
                status_code=409,
                detail="Webhook event conflict",
            ) from None

        except (
            LiveWebhookLedgerError,
            PyMongoError,
        ):

            logger.warning(
                "Live webhook processing unavailable"
            )

            raise HTTPException(
                status_code=503,
                detail="Webhook processing unavailable",
            ) from None

        except Exception:

            logger.error(
                "Unexpected live webhook processing failure"
            )

            raise HTTPException(
                status_code=503,
                detail="Webhook processing unavailable",
            ) from None

    return router
