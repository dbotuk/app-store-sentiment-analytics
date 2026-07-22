from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api.routes_collections import router as collections_router
from app.api.routes_health import router as health_router
from app.api.routes_review_analyses import router as review_analyses_router
from app.core.config import settings
from app.core.errors import register_exception_handlers
from app.core.logging import configure_logging
from app.db.session import init_db
from app.nlp.sentiment import preload_sentiment_model


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    configure_logging(settings.log_level)
    init_db()
    preload_sentiment_model()
    yield


def create_app() -> FastAPI:
    app = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        lifespan=lifespan,
    )
    register_exception_handlers(app)
    app.include_router(health_router)
    app.include_router(collections_router)
    app.include_router(review_analyses_router)
    return app


app = create_app()
