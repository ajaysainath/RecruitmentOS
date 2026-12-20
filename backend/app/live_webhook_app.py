
from fastapi import FastAPI

from app.routers.live_email_webhooks import (
    create_live_webhook_router,
)

from app.services.live_email_webhook_ledger import (
    validate_database,
)


def create_isolated_webhook_app(db):

    validate_database(db)

    app = FastAPI(
        title="RecruitmentOS Live Webhook Service",
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )

    app.include_router(
        create_live_webhook_router(db)
    )

    return app
