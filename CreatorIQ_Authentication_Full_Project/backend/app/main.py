import utils.session
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from app.config import settings
from app.database import Base, engine
from app.routers import auth, users, admin, social_youtube, social_instagram, collaborations, agency, marketing
from app.services.youtube import YouTubeError
from app.services.instagram import InstagramError
from app import models  # noqa: F401 - register SQLAlchemy models
from app.scheduler import start_scheduler, stop_scheduler
from sqlalchemy import text


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Convenient for a local starter. Use Alembic migrations in production.
    Base.metadata.create_all(bind=engine)
    # Add new columns to existing tables (idempotent via IF NOT EXISTS where supported)
    with engine.connect() as connection:
        try:
            connection.execute(text(
                "ALTER TABLE youtube_snapshots ADD COLUMN IF NOT EXISTS subscribers_gained BIGINT"
            ))
            connection.execute(text(
                "ALTER TABLE youtube_snapshots ADD COLUMN IF NOT EXISTS subscribers_lost BIGINT"
            ))
            connection.execute(text(
                "ALTER TABLE campaign_contents ADD COLUMN IF NOT EXISTS actual_likes BIGINT"
            ))
            connection.execute(text(
                "ALTER TABLE campaign_contents ADD COLUMN IF NOT EXISTS actual_comments BIGINT"
            ))
            connection.commit()
        except Exception:
            connection.rollback()
            pass
    start_scheduler()
    yield
    stop_scheduler()


app = FastAPI(
    title="CreatorIQ API",
    description="Authentication and user-management APIs for CreatorIQ.",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(users.router)
app.include_router(admin.router)
app.include_router(social_youtube.router)
app.include_router(social_instagram.router)
app.include_router(collaborations.router)
app.include_router(agency.router)
app.include_router(marketing.router)


@app.exception_handler(YouTubeError)
async def youtube_error_handler(request: Request, exc: YouTubeError):
    # Specific, safe message + machine-readable code (no secrets, no raw upstream body).
    return JSONResponse(
        status_code=exc.http_status,
        content={"detail": exc.message, "code": exc.code},
    )


@app.exception_handler(InstagramError)
async def instagram_error_handler(request: Request, exc: InstagramError):
    return JSONResponse(
        status_code=exc.http_status,
        content={"detail": exc.message, "code": exc.code},
    )


@app.get("/")
def health():
    return {"message": "CreatorIQ API is running", "docs": "/docs"}
