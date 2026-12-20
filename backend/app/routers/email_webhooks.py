import logging

from fastapi import APIRouter, Request, HTTPException
from fastapi.concurrency import run_in_threadpool

from pymongo.errors import PyMongoError

from app.services.email_delivery_ledger import (
    DeliveryLedgerError,
    ensure_test_database,
)

from app.services.email_webhook_security import (
    MAX_WEBHOOK_BYTES,
    WebhookSecurityError,
    verify_simulated_webhook,
)

from app.services.email_webhook_ledger import (
    WebhookEventConflict,
    register_verified_webhook,
)

from app.services.email_delivery_tracking import (
    DeliveryTrackingError,
)

from app.services.email_webhook_reconciliation import (
    reconcile_provider_delivery,
)


logger = logging.getLogger(__name__)


def create_simulated_webhook_router(
    db,
    signing_secret,
):

    ensure_test_database(db)

    router = APIRouter(
        prefix="/api/webhooks",
        tags=["Email Webhooks"],
    )

    def process_webhook(body, headers):

        event = verify_simulated_webhook(
            body,
            headers,
            signing_secret,
        )

        registration = register_verified_webhook(
            db,
            body,
            headers,
            signing_secret,
        )

        reconciliation = reconcile_provider_delivery(
            db,
            event.provider_message_id,
        )

        return {
            "received": True,
            "duplicate": not registration["created"],
            "reconciled": reconciliation["reconciled"],
            "processed_events": reconciliation[
                "processed_events"
            ],
            "simulated": True,
        }

    @router.post("/resend")
    async def receive_resend_webhook(request: Request):

        required_headers = (
            "svix-id",
            "svix-timestamp",
            "svix-signature",
        )

        headers = {}

        for name in required_headers:

            values = request.headers.getlist(name)

            if len(values) != 1:

                raise HTTPException(
                    status_code=400,
                    detail="Invalid webhook headers",
                )

            headers[name] = values[0]

        content_type = request.headers.get(
            "content-type",
            "",
        )

        if (
            content_type.split(";")[0].strip().lower()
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

            if len(body) + len(chunk) > MAX_WEBHOOK_BYTES:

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

        except WebhookEventConflict:

            raise HTTPException(
                status_code=409,
                detail="Webhook event conflict",
            ) from None

        except (
            DeliveryLedgerError,
            DeliveryTrackingError,
            PyMongoError,
        ):

            logger.warning(
                "Webhook processing temporarily unavailable"
            )

            raise HTTPException(
                status_code=503,
                detail="Webhook processing unavailable",
            ) from None

        except Exception:

            logger.error(
                "Unexpected webhook processing failure"
            )

            raise HTTPException(
                status_code=503,
                detail="Webhook processing unavailable",
            ) from None

    return router