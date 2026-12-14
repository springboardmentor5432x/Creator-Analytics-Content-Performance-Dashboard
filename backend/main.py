
import os
import traceback
from pathlib import Path
from datetime import datetime, timedelta, timezone
import secrets
import requests
from urllib.parse import urlencode

from fastapi.responses import RedirectResponse, JSONResponse
from google_auth_oauthlib.flow import Flow
os.environ["OAUTHLIB_INSECURE_TRANSPORT"] = "1"

from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request as GoogleAuthRequest

# -------------------- EXTERNAL SERVICE IMPORTS --------------------
# Use absolute imports so the module works even when run as a script
# (e.g. via `python -m uvicorn backend.main:app` or the provided start‑backend.ps1).
from backend.instagram_service import (
    get_instagram_profile,
    get_instagram_media,
)

from backend.youtube_service import (
    create_youtube_oauth_flow,
    get_my_youtube_channel,
    get_recent_youtube_videos,
)

from dotenv import load_dotenv
import jwt
from pwdlib import PasswordHash
from fastapi import FastAPI, HTTPException, Header, Request, status
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

load_dotenv(Path(__file__).resolve().parent / ".env", override=True)

from database import engine, test_database_connection

from campaign_routes import router as campaign_router
from creator_routes import router as creator_router
from revenue_routes import router as revenue_router
from notification_routes import router as notification_router
from analytics_routes import router as analytics_router
from report_routes import router as report_router
from admin_routes import router as admin_router
from workspace_routes import router as workspace_router


app = FastAPI(title="CreatorIQ API")
app.include_router(campaign_router)
app.include_router(creator_router)
app.include_router(revenue_router)
app.include_router(notification_router)
app.include_router(analytics_router)
app.include_router(report_router)
app.include_router(admin_router)
app.include_router(workspace_router)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:5174",
        "http://127.0.0.1:5174",
    ],
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization"],
)

password_hash = PasswordHash.recommended()

JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY")
JWT_ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60 * 24 * 7  # 7 days

if not JWT_SECRET_KEY:
    raise RuntimeError(
        "JWT_SECRET_KEY is missing. Add it to backend/.env."
    )


# -------------------- REQUEST MODELS --------------------

class RegisterRequest(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    role: str = "creator"


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


# -------------------- HOME ENDPOINT --------------------

@app.get("/")
def home():
    return {
        "message": "Welcome to CreatorIQ API!",
        "status": "running",
    }


# -------------------- DATABASE HEALTH --------------------

@app.get("/health/database")
def database_health():
    try:
        result = test_database_connection()
        return {
            "database": "connected",
            "test_query_result": result,
        }
    except SQLAlchemyError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database connection failed.",
        )



# -------------------- REGISTRATION --------------------

@app.post(
    "/api/auth/register",
    status_code=status.HTTP_201_CREATED,
)
def register_user(user: RegisterRequest):
    name = user.name.strip()
    email = str(user.email).strip().lower()
    role = user.role.strip().lower()

    if not name:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Name cannot be empty.",
        )

    if role not in {"creator", "agency", "marketing_team", "admin"}:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Role must be creator, agency, marketing_team, or admin.",
        )

    hashed_password = password_hash.hash(user.password)

    try:
        with engine.begin() as connection:
            existing_user = connection.execute(
                text("""
                    SELECT user_id
                    FROM users
                    WHERE email = :email
                """),
                {"email": email},
            ).first()

            if existing_user:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="An account with this email already exists.",
                )

            result = connection.execute(
                text("""
                    INSERT INTO users
                        (name, email, password_hash, role)
                    VALUES
                        (:name, :email, :password_hash, :role)
                    RETURNING
                        user_id, name, email, role, created_at
                """),
                {
                    "name": name,
                    "email": email,
                    "password_hash": hashed_password,
                    "role": role,
                },
            )

            new_user = result.mappings().one()

            # Create a creator profile automatically for creator accounts.
            if role == "creator":
                connection.execute(
                    text("""
                        INSERT INTO creators (user_id, creator_name)
                        VALUES (:user_id, :creator_name)
                    """),
                    {
                        "user_id": new_user["user_id"],
                        "creator_name": name,
                    },
                )
            elif role in ("agency", "marketing_team"):
                org_res = connection.execute(
                    text("""
                        INSERT INTO organizations (organization_name, organization_type, created_by)
                        VALUES (:name, :type, :user_id)
                        RETURNING organization_id
                    """),
                    {
                        "name": f"{name}'s Workspace",
                        "type": role,
                        "user_id": new_user["user_id"],
                    },
                )
                org_id = org_res.scalar_one()
                connection.execute(
                    text("""
                        INSERT INTO organization_members (organization_id, user_id, member_role)
                        VALUES (:org_id, :user_id, 'owner')
                    """),
                    {"org_id": org_id, "user_id": new_user["user_id"]},
                )

            # Insert welcome notification
            connection.execute(
                text("""
                    INSERT INTO notifications (user_id, message, type)
                    VALUES (:user_id, :message, 'welcome')
                """),
                {
                    "user_id": new_user["user_id"],
                    "message": f"Welcome to CreatorIQ, {name}! Your {role.replace('_', ' ')} workspace is active.",
                },
            )

        return {
            "message": "User registered successfully.",
            "user": {
                "user_id": new_user["user_id"],
                "name": new_user["name"],
                "email": new_user["email"],
                "role": new_user["role"],
                "created_at": new_user["created_at"],
            },
        }

    except HTTPException:
        raise

    except IntegrityError as exc:
        print("REGISTRATION INTEGRITY ERROR:", str(exc.orig), flush=True)
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Registration conflict. Check the backend terminal for the database constraint.",
            )

    except SQLAlchemyError:
        print("REGISTRATION DATABASE ERROR:", flush=True)
        traceback.print_exc()
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Could not save the user. Check the VS Code terminal.",
        )

# -------------------- LOGIN WITH JWT --------------------

@app.post("/api/auth/login")
def login_user(user: LoginRequest):
    email = str(user.email).strip().lower()

    try:
        with engine.connect() as connection:
            result = connection.execute(
                text("""
                    SELECT
                        user_id, name, email,
                        password_hash, role, is_active
                    FROM users
                    WHERE email = :email
                """),
                {"email": email},
            )

            db_user = result.mappings().first()

    except SQLAlchemyError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database error. Please try again.",
        )

    # Use the same generic error for unknown emails and wrong passwords.
    if not db_user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        password_is_valid = password_hash.verify(
            user.password,
            db_user["password_hash"],
        )
    except (ValueError, TypeError):
        password_is_valid = False

    if not password_is_valid:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if not db_user["is_active"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This account is inactive.",
        )

    now = datetime.now(timezone.utc)

    payload = {
        "sub": str(db_user["user_id"]),
        "email": db_user["email"],
        "role": db_user["role"],
        "iat": now,
        "exp": now + timedelta(
            minutes=ACCESS_TOKEN_EXPIRE_MINUTES
        ),
    }

    access_token = jwt.encode(
        payload,
        JWT_SECRET_KEY,
        algorithm=JWT_ALGORITHM,
    )

    return {
        "message": "Login successful.",
        "access_token": access_token,
        "token_type": "bearer",
        "expires_in": ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        "user": {
            "user_id": db_user["user_id"],
            "name": db_user["name"],
            "email": db_user["email"],
            "role": db_user["role"],
        },
    }

# -------------------- AUTHENTICATED DASHBOARD API --------------------

@app.get("/api/dashboard")
def get_dashboard(authorization: str | None = Header(default=None)):
    # Require a Bearer token.
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Bearer access token is required.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    token = authorization[7:].strip()

    try:
        payload = jwt.decode(
            token,
            JWT_SECRET_KEY,
            algorithms=[JWT_ALGORITHM],
        )
        user_id = int(payload["sub"])
    except (jwt.InvalidTokenError, KeyError, TypeError, ValueError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired access token.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        with engine.connect() as connection:
            user_result = connection.execute(
                text("""
                    SELECT user_id, name, email, role
                    FROM users
                    WHERE user_id = :user_id
                      AND is_active = TRUE
                """),
                {"user_id": user_id},
            )
            user = user_result.mappings().first()

            if not user:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="User not found or inactive.",
                )

            creator_result = connection.execute(
                text("""
                    SELECT creator_id, creator_name
                    FROM creators
                    WHERE user_id = :user_id
                """),
                {"user_id": user_id},
            )
            creator = creator_result.mappings().first()

            accounts = []
            stats = {
                "total_followers": 0,
                "total_views": 0,
                "total_likes": 0,
                "total_comments": 0,
                "total_shares": 0,
                "engagement_rate": 0,
                "recorded_revenue": 0,
            }
            top_content = []

            if creator:
                creator_id = creator["creator_id"]

                account_result = connection.execute(
                    text("""
                        SELECT account_id, platform, username, followers,
                               is_active, connected_at
                        FROM social_accounts
                        WHERE creator_id = :creator_id
                          AND is_active = TRUE
                        ORDER BY account_id
                    """),
                    {"creator_id": creator_id},
                )
                accounts = [
                    dict(row)
                    for row in account_result.mappings().all()
                ]

                metrics_result = connection.execute(
                    text("""
                        SELECT
                            COALESCE(SUM(sa.followers), 0) AS total_followers,
                            COALESCE(SUM(pa.views), 0) AS total_views,
                            COALESCE(SUM(pa.likes), 0) AS total_likes,
                            COALESCE(SUM(pa.comments), 0) AS total_comments,
                            COALESCE(SUM(pa.shares), 0) AS total_shares,
                            COALESCE(AVG(pa.engagement_rate), 0)
                                AS engagement_rate
                        FROM social_accounts sa
                        LEFT JOIN posts p
                            ON p.account_id = sa.account_id
                        LEFT JOIN post_analytics pa
                            ON pa.post_id = p.post_id
                        WHERE sa.creator_id = :creator_id
                          AND sa.is_active = TRUE
                    """),
                    {"creator_id": creator_id},
                )
                metrics = metrics_result.mappings().one()

                # Followers are stored per account, so calculate them
                # separately to avoid counting them once per post.
                follower_result = connection.execute(
                    text("""
                        SELECT COALESCE(SUM(followers), 0)
                        FROM social_accounts
                        WHERE creator_id = :creator_id
                          AND is_active = TRUE
                    """),
                    {"creator_id": creator_id},
                )

                revenue_result = connection.execute(
                    text("""
                        SELECT COALESCE(SUM(amount), 0)
                        FROM revenue
                        WHERE creator_id = :creator_id
                    """),
                    {"creator_id": creator_id},
                )

                # Keep each platform's follower contribution separate for the
                # Overview distribution chart. This is scoped to this creator.
                platform_distribution_result = connection.execute(
                    text("""
                        SELECT
                            INITCAP(LOWER(platform)) AS platform,
                            COALESCE(SUM(followers), 0) AS followers
                        FROM social_accounts
                        WHERE creator_id = :creator_id
                          AND is_active = TRUE
                        GROUP BY LOWER(platform)
                        ORDER BY LOWER(platform)
                    """),
                    {"creator_id": creator_id},
                )
                platform_distribution = [
                    {"platform": row["platform"], "followers": int(row["followers"] or 0)}
                    for row in platform_distribution_result.mappings().all()
                ]

                content_result = connection.execute(
                    text("""
                        SELECT
                            p.post_id,
                            p.caption,
                            p.content_type,
                            p.post_url,
                            COALESCE(pa.views, 0) AS views,
                            COALESCE(pa.likes, 0) AS likes,
                            COALESCE(pa.comments, 0) AS comments,
                            COALESCE(pa.engagement_rate, 0)
                                AS engagement_rate
                        FROM posts p
                        JOIN social_accounts sa
                            ON sa.account_id = p.account_id
                        LEFT JOIN post_analytics pa
                            ON pa.post_id = p.post_id
                        WHERE sa.creator_id = :creator_id
                          AND sa.is_active = TRUE
                        ORDER BY COALESCE(pa.views, 0) DESC
                        LIMIT 5
                    """),
                    {"creator_id": creator_id},
                )

                stats = {
                    "total_followers": int(follower_result.scalar_one()),
                    "total_views": int(metrics["total_views"]),
                    "total_likes": int(metrics["total_likes"]),
                    "total_comments": int(metrics["total_comments"]),
                    "total_shares": int(metrics["total_shares"]),
                    "engagement_rate": float(metrics["engagement_rate"]),
                    "recorded_revenue": float(revenue_result.scalar_one()),
                }
                top_content = [
                    dict(row)
                    for row in content_result.mappings().all()
                ]

    except HTTPException:
        raise
    except SQLAlchemyError:
        traceback.print_exc()
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Could not retrieve dashboard data.",
        )

    return {
        "user": {
            "user_id": user["user_id"],
            "name": user["name"],
            "email": user["email"],
            "role": user["role"],
        },
        "creator_profile_exists": creator is not None,
        "stats": stats,
        "social_accounts": accounts,
        "platform_distribution": platform_distribution if creator else [],
        "top_content": top_content,
    }





# -------------------- CREATOR SOCIAL ACCOUNT SEARCH / REMOVE --------------------

@app.get("/api/social/youtube/search")
def search_youtube_channels(
    q: str,
    max_results: int = 5,
    authorization: str | None = Header(default=None),
):
    """Search public YouTube channels and return statistics supplied by YouTube Data API v3."""
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Bearer access token is required.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    try:
        jwt.decode(
            authorization[7:].strip(),
            JWT_SECRET_KEY,
            algorithms=[JWT_ALGORITHM],
        )
    except jwt.InvalidTokenError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired access token.",
        )

    query = q.strip()
    if not query:
        raise HTTPException(status_code=400, detail="Enter a channel name to search.")
    if not 1 <= max_results <= 10:
        raise HTTPException(status_code=400, detail="max_results must be between 1 and 10.")

    api_key = os.getenv("YOUTUBE_API_KEY")
    if not api_key:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="YouTube public search needs YOUTUBE_API_KEY in backend/.env. Enable YouTube Data API v3 and add the API key; do not use your OAuth client secret as the API key.",
        )

    base_url = "https://www.googleapis.com/youtube/v3"
    try:
        search_response = requests.get(
            f"{base_url}/search",
            params={
                "part": "snippet",
                "type": "channel",
                "q": query,
                "maxResults": max_results,
                "key": api_key,
            },
            timeout=15,
        )
        search_response.raise_for_status()
        search_items = search_response.json().get("items", [])
        channel_ids = [
            item.get("id", {}).get("channelId")
            for item in search_items
            if item.get("id", {}).get("channelId")
        ]
        if not channel_ids:
            return {"query": query, "count": 0, "items": []}

        channel_response = requests.get(
            f"{base_url}/channels",
            params={
                "part": "snippet,statistics,contentDetails",
                "id": ",".join(channel_ids),
                "key": api_key,
            },
            timeout=15,
        )
        channel_response.raise_for_status()
        channels_by_id = {
            item["id"]: item for item in channel_response.json().get("items", [])
        }

        results = []
        for search_item in search_items:
            channel_id = search_item.get("id", {}).get("channelId")
            channel = channels_by_id.get(channel_id)
            if not channel:
                continue
            snippet = channel.get("snippet", {})
            statistics = channel.get("statistics", {})
            uploads_playlist = (
                channel.get("contentDetails", {})
                .get("relatedPlaylists", {})
                .get("uploads")
            )
            videos = []
            if uploads_playlist:
                playlist_response = requests.get(
                    f"{base_url}/playlistItems",
                    params={
                        "part": "snippet,contentDetails",
                        "playlistId": uploads_playlist,
                        "maxResults": 5,
                        "key": api_key,
                    },
                    timeout=15,
                )
                playlist_response.raise_for_status()
                playlist_items = playlist_response.json().get("items", [])
                video_ids = [
                    item.get("contentDetails", {}).get("videoId")
                    for item in playlist_items
                    if item.get("contentDetails", {}).get("videoId")
                ]
                video_stats = {}
                if video_ids:
                    videos_response = requests.get(
                        f"{base_url}/videos",
                        params={
                            "part": "statistics,snippet",
                            "id": ",".join(video_ids),
                            "key": api_key,
                        },
                        timeout=15,
                    )
                    videos_response.raise_for_status()
                    video_stats = {
                        item["id"]: item
                        for item in videos_response.json().get("items", [])
                    }
                for playlist_item in playlist_items:
                    video_id = playlist_item.get("contentDetails", {}).get("videoId")
                    if not video_id:
                        continue
                    video = video_stats.get(video_id, {})
                    video_snippet = video.get("snippet") or playlist_item.get("snippet", {})
                    video_statistics = video.get("statistics", {})
                    videos.append({
                        "video_id": video_id,
                        "title": video_snippet.get("title", "Untitled video"),
                        "published_at": video_snippet.get("publishedAt"),
                        "view_count": int(video_statistics.get("viewCount", 0) or 0),
                        "like_count": int(video_statistics.get("likeCount", 0) or 0),
                        "video_url": f"https://www.youtube.com/watch?v={video_id}",
                    })

            results.append({
                "channel_id": channel_id,
                "title": snippet.get("title", "YouTube channel"),
                "description": snippet.get("description", ""),
                "thumbnail_url": (snippet.get("thumbnails") or {}).get("default", {}).get("url"),
                "channel_url": f"https://www.youtube.com/channel/{channel_id}",
                "subscriber_count": (
                    int(statistics["subscriberCount"])
                    if statistics.get("subscriberCount") is not None else None
                ),
                "view_count": (
                    int(statistics["viewCount"])
                    if statistics.get("viewCount") is not None else None
                ),
                "video_count": (
                    int(statistics["videoCount"])
                    if statistics.get("videoCount") is not None else None
                ),
                "videos": videos,
            })
        return {"query": query, "count": len(results), "items": results}
    except requests.HTTPError as exc:
        detail = "YouTube API rejected the request. Check the API key, API quota, and YouTube Data API v3 settings."
        response = getattr(exc, "response", None)
        if response is not None:
            try:
                detail = response.json().get("error", {}).get("message", detail)
            except ValueError:
                pass
        raise HTTPException(status_code=502, detail=detail)
    except requests.RequestException:
        raise HTTPException(
            status_code=502,
            detail="Could not reach YouTube Data API. Check the backend internet connection and try again.",
        )


@app.delete("/api/social/accounts/{account_id}")
def remove_social_account(
    account_id: int,
    authorization: str | None = Header(default=None),
):
    """Deactivate only a social account owned by the currently authenticated creator."""
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Bearer access token is required.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    try:
        payload = jwt.decode(
            authorization[7:].strip(),
            JWT_SECRET_KEY,
            algorithms=[JWT_ALGORITHM],
        )
        user_id = int(payload["sub"])
    except (jwt.InvalidTokenError, KeyError, TypeError, ValueError):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired access token.")

    try:
        with engine.begin() as connection:
            result = connection.execute(
                text("""
                    UPDATE social_accounts sa
                    SET is_active = FALSE
                    FROM creators c
                    WHERE sa.account_id = :account_id
                      AND sa.creator_id = c.creator_id
                      AND c.user_id = :user_id
                      AND sa.is_active = TRUE
                    RETURNING sa.account_id
                """),
                {"account_id": account_id, "user_id": user_id},
            ).first()
            if not result:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Connected account not found or it does not belong to your profile.",
                )
        return {"message": "Social account removed from your dashboard.", "account_id": account_id}
    except HTTPException:
        raise
    except SQLAlchemyError:
        traceback.print_exc()
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Could not remove the social account from the database.",
        )


# -------------------- YOUTUBE OAUTH: CONNECT --------------------

# -------------------- YOUTUBE OAUTH: CONNECT --------------------

@app.get("/api/social/youtube/connect")
def connect_youtube(authorization: str | None = Header(default=None)):
    # Require an existing CreatorIQ login.
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Bearer access token is required.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    token = authorization[7:].strip()

    try:
        payload = jwt.decode(
            token,
            JWT_SECRET_KEY,
            algorithms=[JWT_ALGORITHM],
        )
        user_id = int(payload["sub"])
    except (jwt.InvalidTokenError, KeyError, TypeError, ValueError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired CreatorIQ token.",
        )

    # Only users with an existing creator profile can connect YouTube.
    try:
        with engine.connect() as connection:
            result = connection.execute(
                text("""
                    SELECT u.user_id, c.creator_id
                    FROM users u
                    JOIN creators c ON c.user_id = u.user_id
                    WHERE u.user_id = :user_id
                      AND u.is_active = TRUE
                """),
                {"user_id": user_id},
            ).mappings().first()
    except SQLAlchemyError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Could not verify the CreatorIQ account.",
        )

    if not result:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="An active CreatorIQ creator profile is required.",
        )

    try:
        # Create the first flow to generate a PKCE verifier.
        initial_flow = create_youtube_oauth_flow()
        code_verifier = initial_flow.code_verifier

        # Sign the user ID and PKCE verifier into short-lived OAuth state.
        oauth_state = jwt.encode(
            {
                "sub": str(user_id),
                "purpose": "youtube_oauth",
                "code_verifier": code_verifier,
                "exp": datetime.now(timezone.utc) + timedelta(minutes=10),
            },
            JWT_SECRET_KEY,
            algorithm=JWT_ALGORITHM,
        )

        # IMPORTANT: pass the signed state into Flow construction.
        # Assigning flow.state afterward does not reliably set the OAuth
        # state used by the underlying OAuth session.
        flow = create_youtube_oauth_flow(
            state=oauth_state,
            code_verifier=code_verifier,
        )

        authorization_url, _ = flow.authorization_url(
            access_type="offline",
            include_granted_scopes="true",
            prompt="consent",
        )
        print("Generated state matches:", oauth_state in authorization_url)
        print("Generated state length:", len(oauth_state))
    except Exception:
        traceback.print_exc()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not start YouTube authorization.",
        )

    return {
        "authorization_url": authorization_url,
        "message": "Open authorization_url to connect your YouTube account.",
    }


# -------------------- YOUTUBE OAUTH: CALLBACK --------------------

@app.get("/api/social/youtube/callback")
def youtube_oauth_callback(request: Request):
    # Handle a user declining Google's consent screen.
    if request.query_params.get("error"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="YouTube authorization was cancelled or denied.",
        )

    state = request.query_params.get("state")
    if not state:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Missing OAuth state.",
        )

    # Validate the signed state created by connect_youtube().
    try:
        state_payload = jwt.decode(
            state,
            JWT_SECRET_KEY,
            algorithms=[JWT_ALGORITHM],
        )

        print("OAuth state decoded successfully")
        print("OAuth purpose:", repr(state_payload.get("purpose")))
        print("OAuth payload keys:", list(state_payload.keys()))

        user_id = int(state_payload["sub"])
        code_verifier = state_payload.get("code_verifier")

    except (jwt.InvalidTokenError, KeyError, TypeError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"OAuth state validation failed: {str(exc)}",
        )

    # Exchange Google's authorization code for OAuth credentials.
    try:
        flow = create_youtube_oauth_flow(state=state)
        if code_verifier:
            flow.code_verifier = code_verifier
        flow.fetch_token(
            authorization_response=str(request.url),
            code_verifier=code_verifier,
        )
        credentials = flow.credentials
        channel = get_my_youtube_channel(credentials)
        print("YouTube channel response:", channel)

    except Exception:
        traceback.print_exc()
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="YouTube authorization failed. Check the backend terminal.",
        )

    if not channel or not channel.get("channel_id"):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No YouTube channel was returned for this Google account.",
        )

    channel_id = channel["channel_id"]
    channel_title = channel.get("title") or "YouTube channel"

    # Support common channel-statistics key formats.
    channel_stats = channel.get("statistics") or {}
    followers = int(
        channel.get(
            "subscriber_count",
            channel.get("subscribers", channel_stats.get("subscriberCount", 0)),
        ) or 0
    )

    try:
        with engine.begin() as connection:
            creator = connection.execute(
                text("""
                    SELECT c.creator_id
                    FROM creators c
                    JOIN users u ON u.user_id = c.user_id
                    WHERE c.user_id = :user_id
                      AND u.is_active = TRUE
                """),
                {"user_id": user_id},
            ).mappings().first()

            if not creator:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="An active CreatorIQ creator profile is required.",
                )

            creator_id = creator["creator_id"]

            existing = connection.execute(
                text("""
                    SELECT account_id, refresh_token
                    FROM social_accounts
                    WHERE creator_id = :creator_id
                      AND LOWER(platform) = 'youtube'
                      AND platform_user_id = :channel_id
                    LIMIT 1
                """),
                {
                    "creator_id": creator_id,
                    "channel_id": channel_id,
                },
            ).mappings().first()

            # Preserve an existing refresh token if Google doesn't return
            # a new one during reconnection.
            refresh_token = credentials.refresh_token
            if existing and not refresh_token:
                refresh_token = existing["refresh_token"]

            if existing:
                connection.execute(
                    text("""
                        UPDATE social_accounts
                        SET username = :username,
                            followers = :followers,
                            access_token = :access_token,
                            refresh_token = :refresh_token,
                            token_expires_at = :token_expires_at,
                            is_active = TRUE,
                            connected_at = CURRENT_TIMESTAMP
                        WHERE account_id = :account_id
                    """),
                    {
                        "username": channel_title,
                        "followers": followers,
                        "access_token": credentials.token,
                        "refresh_token": refresh_token,
                        "token_expires_at": credentials.expiry,
                        "account_id": existing["account_id"],
                    },
                )
            else:
                connection.execute(
                    text("""
                        INSERT INTO social_accounts (
                            creator_id,
                            platform,
                            username,
                            platform_user_id,
                            followers,
                            access_token,
                            refresh_token,
                            token_expires_at,
                            is_active,
                            connected_at
                        )
                        VALUES (
                            :creator_id,
                            'YouTube',
                            :username,
                            :channel_id,
                            :followers,
                            :access_token,
                            :refresh_token,
                            :token_expires_at,
                            TRUE,
                            CURRENT_TIMESTAMP
                        )
                    """),
                    {
                        "creator_id": creator_id,
                        "username": channel_title,
                        "channel_id": channel_id,
                        "followers": followers,
                        "access_token": credentials.token,
                        "refresh_token": refresh_token,
                        "token_expires_at": credentials.expiry,
                    },
                )

    except HTTPException:
        raise
    except SQLAlchemyError:
        traceback.print_exc()
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Could not save the YouTube connection to the database.",
        )

    # Never return OAuth access or refresh tokens to the browser.
    return {
        "message": "YouTube account connected successfully.",
        "channel": {
            "channel_id": channel_id,
            "title": channel_title,
            "subscribers": followers,
        },
    }


@app.get("/api/social/youtube/videos")
def get_youtube_videos(
    authorization: str | None = Header(default=None),
    max_results: int = 10,
):
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Bearer access token is required.",
        )

    try:
        payload = jwt.decode(
            authorization[7:].strip(),
            JWT_SECRET_KEY,
            algorithms=[JWT_ALGORITHM],
        )
        user_id = int(payload["sub"])
    except (jwt.InvalidTokenError, KeyError, TypeError, ValueError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired access token.",
        )

    if not 1 <= max_results <= 50:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="max_results must be between 1 and 50.",
        )

    try:
        with engine.connect() as connection:
            result = connection.execute(
                text("""
                    SELECT sa.account_id, sa.access_token, sa.refresh_token,
                           sa.token_expires_at
                    FROM social_accounts sa
                    JOIN creators c ON c.creator_id = sa.creator_id
                    WHERE c.user_id = :user_id
                      AND LOWER(sa.platform) = 'youtube'
                      AND sa.is_active = TRUE
                    ORDER BY sa.account_id DESC
                    LIMIT 1
                """),
                {"user_id": user_id},
            )
            account = result.mappings().first()

        if not account:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="No connected YouTube account found.",
            )

        credentials = Credentials(
            token=account["access_token"],
            refresh_token=account["refresh_token"],
            token_uri="https://oauth2.googleapis.com/token",
            client_id=os.getenv("YOUTUBE_CLIENT_ID"),
            client_secret=os.getenv("YOUTUBE_CLIENT_SECRET"),
            scopes=["https://www.googleapis.com/auth/youtube.readonly"],
        )

        if account["token_expires_at"]:
            credentials.expiry = account["token_expires_at"]

        if not credentials.valid:
            if not credentials.refresh_token:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="YouTube authorization expired. Reconnect YouTube.",
                )

            credentials.refresh(GoogleAuthRequest())

            with engine.begin() as connection:
                connection.execute(
                    text("""
                        UPDATE social_accounts
                        SET access_token = :access_token,
                            token_expires_at = :token_expires_at,
                            refresh_token = COALESCE(
                                :refresh_token, refresh_token
                            )
                        WHERE account_id = (
                            SELECT sa.account_id
                            FROM social_accounts sa
                            JOIN creators c
                              ON c.creator_id = sa.creator_id
                            WHERE c.user_id = :user_id
                              AND LOWER(sa.platform) = 'youtube'
                              AND sa.is_active = TRUE
                            ORDER BY sa.account_id DESC
                            LIMIT 1
                        )
                    """),
                    {
                        "access_token": credentials.token,
                        "token_expires_at": credentials.expiry,
                        "refresh_token": credentials.refresh_token,
                        "user_id": user_id,
                    },
                )

        videos = get_recent_youtube_videos(
            credentials,
            max_results=max_results,
        )

        # Sync fetched videos to posts & post_analytics
        if videos and account.get("account_id"):
            try:
                with engine.begin() as sync_conn:
                    for vid in videos:
                        existing = sync_conn.execute(
                            text("SELECT post_id FROM posts WHERE account_id = :acc_id AND platform_post_id = :vid_id"),
                            {"acc_id": account["account_id"], "vid_id": vid["video_id"]}
                        ).mappings().first()

                        if existing:
                            pid = existing["post_id"]
                        else:
                            ins = sync_conn.execute(
                                text("""
                                    INSERT INTO posts (account_id, platform_post_id, content_type, caption, thumbnail_url, post_url, published_at)
                                    VALUES (:acc_id, :vid_id, 'video', :caption, :thumb, :url, :pub)
                                    RETURNING post_id
                                """),
                                {
                                    "acc_id": account["account_id"],
                                    "vid_id": vid["video_id"],
                                    "caption": vid["title"],
                                    "thumb": vid["thumbnail"],
                                    "url": vid["url"],
                                    "pub": vid["published_at"],
                                }
                            )
                            pid = ins.scalar_one()

                        views_val = int(vid.get("views") or 0)
                        likes_val = int(vid.get("likes") or 0)
                        comments_val = int(vid.get("comments") or 0)
                        er_val = round(((likes_val + comments_val) / max(views_val, 1)) * 100, 2)

                        sync_conn.execute(
                            text("""
                                INSERT INTO post_analytics (post_id, views, likes, comments, engagement_rate, recorded_at)
                                VALUES (:post_id, :views, :likes, :comments, :er, CURRENT_TIMESTAMP)
                                ON CONFLICT (post_id) DO UPDATE SET
                                    views = EXCLUDED.views,
                                    likes = EXCLUDED.likes,
                                    comments = EXCLUDED.comments,
                                    engagement_rate = EXCLUDED.engagement_rate,
                                    recorded_at = CURRENT_TIMESTAMP
                            """),
                            {"post_id": pid, "views": views_val, "likes": likes_val, "comments": comments_val, "er": er_val}
                        )
            except Exception:
                traceback.print_exc()

        return {
            "message": "YouTube videos retrieved successfully.",
            "count": len(videos),
            "videos": videos,
        }

    except HTTPException:
        raise
    except Exception:
        traceback.print_exc()
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Could not retrieve YouTube videos. Check the backend terminal.",
        )


@app.get("/api/social/youtube/status")
def get_youtube_status(
    authorization: str | None = Header(default=None),
):
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Bearer access token is required.",
        )

    try:
        payload = jwt.decode(
            authorization[7:].strip(),
            JWT_SECRET_KEY,
            algorithms=[JWT_ALGORITHM],
        )
        user_id = int(payload["sub"])
    except (jwt.InvalidTokenError, KeyError, TypeError, ValueError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired access token.",
        )

    try:
        with engine.connect() as connection:
            result = connection.execute(
                text("""
                    SELECT sa.platform, sa.username, sa.platform_user_id,
                           sa.followers, sa.is_active, sa.connected_at
                    FROM social_accounts sa
                    JOIN creators c ON c.creator_id = sa.creator_id
                    WHERE c.user_id = :user_id
                      AND LOWER(sa.platform) = 'youtube'
                      AND sa.is_active = TRUE
                    ORDER BY sa.account_id DESC
                    LIMIT 1
                """),
                {"user_id": user_id},
            )
            account = result.mappings().first()

        if not account:
            return {
                "connected": False,
                "message": "No connected YouTube account found.",
            }

        return {
            "connected": True,
            "platform": account["platform"],
            "channel_name": account["username"],
            "channel_id": account["platform_user_id"],
            "subscribers": account["followers"],
            "connected_at": (
                account["connected_at"].isoformat()
                if account["connected_at"] else None
            ),
        }

    except SQLAlchemyError:
        traceback.print_exc()
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Could not retrieve YouTube connection status.",
        )



# ---------------- INSTAGRAM OAUTH (UNIFIED LOGIN) ----------------

def _get_instagram_creator_for_user(user_id: int):
    """Return the active CreatorIQ creator profile for a logged-in user."""
    with engine.connect() as connection:
        result = connection.execute(
            text("""
                SELECT u.user_id, c.creator_id
                FROM users u
                JOIN creators c ON c.user_id = u.user_id
                WHERE u.user_id = :user_id
                  AND u.is_active = TRUE
            """),
            {"user_id": user_id},
        ).mappings().first()
    return result


def _decode_creatoriq_user(authorization: str | None) -> int:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Bearer access token is required.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    try:
        payload = jwt.decode(
            authorization[7:].strip(),
            JWT_SECRET_KEY,
            algorithms=[JWT_ALGORITHM],
        )
        return int(payload["sub"])
    except (jwt.InvalidTokenError, KeyError, TypeError, ValueError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired CreatorIQ token.",
        )


@app.get("/api/social/instagram/connect")
def connect_instagram(authorization: str | None = Header(default=None)):
    """Start Meta's Facebook Login for Business flow using the selected Unified Login config."""
    user_id = _decode_creatoriq_user(authorization)

    app_id = os.getenv("INSTAGRAM_APP_ID")
    config_id = os.getenv("INSTAGRAM_CONFIG_ID")
    redirect_uri = os.getenv("INSTAGRAM_REDIRECT_URI")

    if not app_id or not config_id or not redirect_uri:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "Instagram OAuth is not fully configured. Check "
                "INSTAGRAM_APP_ID, INSTAGRAM_CONFIG_ID and INSTAGRAM_REDIRECT_URI "
                "in backend/.env."
            ),
        )

    try:
        creator = _get_instagram_creator_for_user(user_id)
    except SQLAlchemyError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Could not verify the CreatorIQ account.",
        )

    if not creator:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="An active CreatorIQ creator profile is required to connect Instagram.",
        )

    oauth_state = jwt.encode(
        {
            "sub": str(user_id),
            "purpose": "instagram_oauth",
            "exp": datetime.now(timezone.utc) + timedelta(minutes=10),
        },
        JWT_SECRET_KEY,
        algorithm=JWT_ALGORITHM,
    )

    authorization_url = "https://www.facebook.com/dialog/oauth?" + urlencode({
        "client_id": app_id,
        "config_id": config_id,
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "state": oauth_state,
        "override_default_response_type": "true",
        "prompt": "login",
    })

    return {
        "authorization_url": authorization_url,
        "message": "Open authorization_url to connect your Instagram professional account.",
    }


@app.get("/api/social/instagram/callback")
def instagram_oauth_callback(request: Request):
    """Complete Meta Unified Login, find the connected Instagram asset and save it for this creator."""
    frontend_url = os.getenv("FRONTEND_URL", "http://localhost:5173")

    if request.query_params.get("error"):
        error_text = request.query_params.get("error_description") or "Instagram authorization was cancelled."
        return RedirectResponse(
            f"{frontend_url}/?instagram_error=" + requests.utils.quote(error_text),
            status_code=303,
        )

    code = request.query_params.get("code")
    state = request.query_params.get("state")
    if not code or not state:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Meta did not return the authorization code and state.",
        )

    try:
        state_payload = jwt.decode(
            state,
            JWT_SECRET_KEY,
            algorithms=[JWT_ALGORITHM],
        )
        if state_payload.get("purpose") != "instagram_oauth":
            raise ValueError("Unexpected OAuth state purpose.")
        user_id = int(state_payload["sub"])
    except (jwt.InvalidTokenError, KeyError, TypeError, ValueError):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Instagram OAuth state is invalid or expired. Please connect again.",
        )

    app_id = os.getenv("INSTAGRAM_APP_ID")
    app_secret = os.getenv("INSTAGRAM_APP_SECRET")
    redirect_uri = os.getenv("INSTAGRAM_REDIRECT_URI")
    api_version = os.getenv("INSTAGRAM_API_VERSION", "v25.0")
    graph_base = f"https://graph.facebook.com/{api_version}"

    if not app_id or not app_secret or not redirect_uri:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Instagram app credentials or redirect URI are missing in backend/.env.",
        )

    try:
        token_response = requests.get(
            f"{graph_base}/oauth/access_token",
            params={
                "client_id": app_id,
                "client_secret": app_secret,
                "redirect_uri": redirect_uri,
                "code": code,
            },
            timeout=20,
        )
        token_response.raise_for_status()
        token_data = token_response.json()
        user_access_token = token_data.get("access_token")
        expires_in = int(token_data.get("expires_in") or 0)
        if not user_access_token:
            raise RuntimeError("Meta did not return an access token.")

        # Exchange the short-lived user token for a long-lived token.
        long_lived_response = requests.get(
            f"{graph_base}/oauth/access_token",
            params={
                "grant_type": "fb_exchange_token",
                "client_id": app_id,
                "client_secret": app_secret,
                "fb_exchange_token": user_access_token,
            },
            timeout=20,
        )
        if long_lived_response.ok:
            long_lived_data = long_lived_response.json()
            user_access_token = long_lived_data.get("access_token", user_access_token)
            expires_in = int(long_lived_data.get("expires_in") or expires_in)

                # Get Instagram accounts assigned through Meta Unified Login.
        accounts_response = requests.get(
            f"{graph_base}/me/assigned_instagram_accounts",
            params={
                "fields": "id,username",
                "access_token": user_access_token,
            },
            timeout=20,
        )
        accounts_response.raise_for_status()

        instagram_accounts = accounts_response.json().get("data", [])

        if not instagram_accounts:
            raise RuntimeError(
                "No Instagram accounts were returned by Meta. "
                "Check your business portfolio and Instagram permissions."
            )

        instagram_account = instagram_accounts[0]
        instagram_id = str(instagram_account["id"])
        username = instagram_account.get("username") or "Instagram account"

        profile_response = requests.get(
            f"{graph_base}/{instagram_id}",
            params={
                "fields": "id,username,followers_count,media_count",
                "access_token": user_access_token,
            },
            timeout=20,
        )
        profile_response.raise_for_status()

        profile_data = profile_response.json()
        username = profile_data.get("username") or username
        followers = int(profile_data.get("followers_count") or 0)

        instagram_access_token = user_access_token
        token_expires_at = None
        

        with engine.begin() as connection:
            creator = connection.execute(
                text("""
                    SELECT c.creator_id
                    FROM creators c
                    JOIN users u ON u.user_id = c.user_id
                    WHERE c.user_id = :user_id
                      AND u.is_active = TRUE
                """),
                {"user_id": user_id},
            ).mappings().first()

            if not creator:
                raise RuntimeError("The CreatorIQ creator profile is no longer active.")

            creator_id = creator["creator_id"]
            existing = connection.execute(
                text("""
                    SELECT account_id
                    FROM social_accounts
                    WHERE creator_id = :creator_id
                      AND LOWER(platform) = 'instagram'
                      AND platform_user_id = :platform_user_id
                    LIMIT 1
                """),
                {
                    "creator_id": creator_id,
                    "platform_user_id": instagram_id,
                },
            ).mappings().first()

            if existing:
                connection.execute(
                    text("""
                        UPDATE social_accounts
                        SET username = :username,
                            followers = :followers,
                            access_token = :access_token,
                            refresh_token = NULL,
                            token_expires_at = :token_expires_at,
                            is_active = TRUE,
                            connected_at = CURRENT_TIMESTAMP
                        WHERE account_id = :account_id
                    """),
                    {
                        "username": username,
                        "followers": followers,
                        "access_token": instagram_access_token,
                        "token_expires_at": token_expires_at,
                        "account_id": existing["account_id"],
                    },
                )
            else:
                connection.execute(
                    text("""
                        INSERT INTO social_accounts (
                            creator_id, platform, username, platform_user_id,
                            followers, access_token, refresh_token,
                            token_expires_at, is_active, connected_at
                        )
                        VALUES (
                            :creator_id, 'Instagram', :username, :platform_user_id,
                            :followers, :access_token, NULL,
                            :token_expires_at, TRUE, CURRENT_TIMESTAMP
                        )
                    """),
                    {
                        "creator_id": creator_id,
                        "username": username,
                        "platform_user_id": instagram_id,
                        "followers": followers,
                        "access_token": instagram_access_token,
                        "token_expires_at": token_expires_at,
                    },
                )

        return RedirectResponse(
            f"{frontend_url}/?instagram_connected=1",
            status_code=303,
        )

    except HTTPException:
        raise
    except requests.HTTPError as exc:
        detail = "Meta rejected the Instagram authorization request."
        try:
            detail = exc.response.json().get("error", {}).get("message", detail)
        except Exception:
            pass
        traceback.print_exc()
        return RedirectResponse(
            f"{frontend_url}/?instagram_error=" + requests.utils.quote(detail),
            status_code=303,
        )
    except Exception as exc:
        traceback.print_exc()
        return RedirectResponse(
            f"{frontend_url}/?instagram_error=" + requests.utils.quote(str(exc)),
            status_code=303,
        )


def _get_connected_instagram_for_user(user_id: int):
    with engine.connect() as connection:
        result = connection.execute(
            text("""
                SELECT sa.account_id, sa.platform_user_id, sa.access_token
                FROM social_accounts sa
                JOIN creators c ON c.creator_id = sa.creator_id
                WHERE c.user_id = :user_id
                  AND LOWER(sa.platform) = 'instagram'
                  AND sa.is_active = TRUE
                ORDER BY sa.account_id DESC
                LIMIT 1
            """),
            {"user_id": user_id},
        ).mappings().first()
    return result


@app.get("/api/social/instagram/profile")
def instagram_profile(authorization: str | None = Header(default=None)):
    user_id = _decode_creatoriq_user(authorization)
    try:
        account = _get_connected_instagram_for_user(user_id)
        if not account or not account["access_token"] or not account["platform_user_id"]:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="No connected Instagram account found. Connect Instagram first.",
            )
        profile = get_instagram_profile(
            account["access_token"],
            str(account["platform_user_id"]),
        )
        return {"success": True, "profile": profile}
    except HTTPException:
        raise
    except SQLAlchemyError:
        traceback.print_exc()
        raise HTTPException(status_code=503, detail="Could not retrieve the connected Instagram account.")
    except Exception as exc:
        traceback.print_exc()
        raise HTTPException(status_code=502, detail=f"Instagram API request failed: {str(exc)}")


@app.get("/api/social/instagram/media")
def instagram_media(
    authorization: str | None = Header(default=None),
    limit: int = 10,
):
    user_id = _decode_creatoriq_user(authorization)
    if not 1 <= limit <= 50:
        raise HTTPException(status_code=400, detail="Limit must be between 1 and 50.")

    try:
        account = _get_connected_instagram_for_user(user_id)
        if not account or not account["access_token"] or not account["platform_user_id"]:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="No connected Instagram account found. Connect Instagram first.",
            )
        media = get_instagram_media(
            account["access_token"],
            str(account["platform_user_id"]),
            limit,
        )
        return {"success": True, "count": len(media), "media": media}
    except HTTPException:
        raise
    except SQLAlchemyError:
        traceback.print_exc()
        raise HTTPException(status_code=503, detail="Could not retrieve the connected Instagram account.")
    except Exception:
        traceback.print_exc()
        raise HTTPException(status_code=502, detail="Instagram media request failed. Check the backend terminal.")

