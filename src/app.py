"""
High School Management System API

A super simple FastAPI application that allows students to view and sign up
for extracurricular activities at Mergington High School.
"""

import base64
import binascii
import hashlib
import hmac
import json
import os
import secrets
import time
from pathlib import Path
from typing import TypedDict

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

app = FastAPI(title="Mergington High School API",
              description="API for viewing and signing up for extracurricular activities")

# Mount the static files directory
current_dir = Path(__file__).parent
app.mount("/static", StaticFiles(directory=current_dir / "static"), name="static")

TEACHERS_FILE = Path(os.getenv("TEACHERS_FILE", current_dir / "teachers.json"))
SESSION_COOKIE_NAME = "teacher_session"
SESSION_TTL_SECONDS = 8 * 60 * 60
PASSWORD_HASH_ITERATIONS = 310_000
PASSWORD_HASH_ALGORITHM = "pbkdf2_sha256"


class LoginRequest(BaseModel):
    username: str
    password: str


class SessionData(TypedDict):
    username: str
    expires: int
    csrf_token: str


def _session_secret() -> bytes:
    secret = os.getenv("SESSION_SECRET", "")
    if len(secret) < 32:
        raise HTTPException(
            status_code=503,
            detail="Teacher authentication is not configured",
        )
    return secret.encode("utf-8")


def _load_teachers() -> dict[str, str]:
    try:
        config = json.loads(TEACHERS_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise HTTPException(
            status_code=503,
            detail="Teacher credentials are unavailable or invalid",
        ) from error

    teachers = config.get("teachers") if isinstance(config, dict) else None
    if (
        not isinstance(teachers, dict)
        or not teachers
        or not all(
            isinstance(username, str)
            and isinstance(password_hash, str)
            for username, password_hash in teachers.items()
        )
    ):
        raise HTTPException(
            status_code=503,
            detail="Teacher credentials are unavailable or invalid",
        )
    return teachers


def _encode_base64(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).decode("ascii").rstrip("=")


def _decode_base64(value: str) -> bytes:
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    password_hash = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt, PASSWORD_HASH_ITERATIONS
    )
    return (
        f"{PASSWORD_HASH_ALGORITHM}${PASSWORD_HASH_ITERATIONS}"
        f"${_encode_base64(salt)}${_encode_base64(password_hash)}"
    )


def _verify_password(password: str, stored_hash: str) -> bool:
    try:
        algorithm, iterations_text, salt_text, expected_hash_text = stored_hash.split("$")
        iterations = int(iterations_text)
        salt = _decode_base64(salt_text)
        expected_hash = _decode_base64(expected_hash_text)
    except (ValueError, binascii.Error):
        return False

    if (
        algorithm != PASSWORD_HASH_ALGORITHM
        or not 100_000 <= iterations <= 1_000_000
        or len(salt) != 16
        or len(expected_hash) != 32
    ):
        return False

    actual_hash = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt, iterations
    )
    return hmac.compare_digest(actual_hash, expected_hash)


def _create_session(username: str) -> tuple[str, str]:
    csrf_token = secrets.token_urlsafe(32)
    payload = json.dumps(
        {
            "username": username,
            "expires": int(time.time()) + SESSION_TTL_SECONDS,
            "csrf_token": csrf_token,
        },
        separators=(",", ":"),
    ).encode("utf-8")
    encoded_payload = _encode_base64(payload)
    signature = hmac.new(
        _session_secret(), encoded_payload.encode("ascii"), hashlib.sha256
    ).digest()
    return f"{encoded_payload}.{_encode_base64(signature)}", csrf_token


def _read_session(cookie: str | None) -> SessionData | None:
    if not cookie:
        return None

    try:
        encoded_payload, encoded_signature = cookie.split(".")
        signature = _decode_base64(encoded_signature)
        expected_signature = hmac.new(
            _session_secret(), encoded_payload.encode("ascii"), hashlib.sha256
        ).digest()
        if not hmac.compare_digest(signature, expected_signature):
            return None

        payload = json.loads(_decode_base64(encoded_payload))
        if (
            not isinstance(payload, dict)
            or not isinstance(payload.get("username"), str)
            or not isinstance(payload.get("csrf_token"), str)
            or not isinstance(payload.get("expires"), int)
            or payload["expires"] <= int(time.time())
        ):
            return None
        return {
            "username": payload["username"],
            "expires": payload["expires"],
            "csrf_token": payload["csrf_token"],
        }
    except (ValueError, binascii.Error, UnicodeDecodeError, json.JSONDecodeError):
        return None


def _require_same_origin(request: Request) -> None:
    origin = request.headers.get("origin")
    expected_origin = f"{request.url.scheme}://{request.url.netloc}"
    if not origin or not hmac.compare_digest(origin, expected_origin):
        raise HTTPException(status_code=403, detail="Request origin is not allowed")


def require_teacher(request: Request) -> str:
    _require_same_origin(request)
    session = _read_session(request.cookies.get(SESSION_COOKIE_NAME))
    if session is None:
        raise HTTPException(status_code=401, detail="Teacher login required")

    teachers = _load_teachers()
    if session["username"] not in teachers:
        raise HTTPException(status_code=401, detail="Teacher login required")

    csrf_token = request.headers.get("x-csrf-token", "")
    if not hmac.compare_digest(csrf_token, session["csrf_token"]):
        raise HTTPException(status_code=403, detail="Invalid CSRF token")
    return session["username"]


def _cookie_secure() -> bool:
    secure = os.getenv("SESSION_COOKIE_SECURE", "true").lower()
    if secure not in {"true", "false"}:
        raise HTTPException(
            status_code=503,
            detail="SESSION_COOKIE_SECURE must be set to true or false",
        )
    return secure == "true"

# In-memory activity database
activities = {
    "Chess Club": {
        "description": "Learn strategies and compete in chess tournaments",
        "schedule": "Fridays, 3:30 PM - 5:00 PM",
        "max_participants": 12,
        "participants": ["michael@mergington.edu", "daniel@mergington.edu"]
    },
    "Programming Class": {
        "description": "Learn programming fundamentals and build software projects",
        "schedule": "Tuesdays and Thursdays, 3:30 PM - 4:30 PM",
        "max_participants": 20,
        "participants": ["emma@mergington.edu", "sophia@mergington.edu"]
    },
    "Gym Class": {
        "description": "Physical education and sports activities",
        "schedule": "Mondays, Wednesdays, Fridays, 2:00 PM - 3:00 PM",
        "max_participants": 30,
        "participants": ["john@mergington.edu", "olivia@mergington.edu"]
    },
    "Soccer Team": {
        "description": "Join the school soccer team and compete in matches",
        "schedule": "Tuesdays and Thursdays, 4:00 PM - 5:30 PM",
        "max_participants": 22,
        "participants": ["liam@mergington.edu", "noah@mergington.edu"]
    },
    "Basketball Team": {
        "description": "Practice and play basketball with the school team",
        "schedule": "Wednesdays and Fridays, 3:30 PM - 5:00 PM",
        "max_participants": 15,
        "participants": ["ava@mergington.edu", "mia@mergington.edu"]
    },
    "Art Club": {
        "description": "Explore your creativity through painting and drawing",
        "schedule": "Thursdays, 3:30 PM - 5:00 PM",
        "max_participants": 15,
        "participants": ["amelia@mergington.edu", "harper@mergington.edu"]
    },
    "Drama Club": {
        "description": "Act, direct, and produce plays and performances",
        "schedule": "Mondays and Wednesdays, 4:00 PM - 5:30 PM",
        "max_participants": 20,
        "participants": ["ella@mergington.edu", "scarlett@mergington.edu"]
    },
    "Math Club": {
        "description": "Solve challenging problems and participate in math competitions",
        "schedule": "Tuesdays, 3:30 PM - 4:30 PM",
        "max_participants": 10,
        "participants": ["james@mergington.edu", "benjamin@mergington.edu"]
    },
    "Debate Team": {
        "description": "Develop public speaking and argumentation skills",
        "schedule": "Fridays, 4:00 PM - 5:30 PM",
        "max_participants": 12,
        "participants": ["charlotte@mergington.edu", "henry@mergington.edu"]
    }
}


@app.get("/")
def root():
    return RedirectResponse(url="/static/index.html")


@app.get("/activities")
def get_activities():
    return activities


@app.get("/auth/session")
def get_auth_session(request: Request, response: Response):
    response.headers["Cache-Control"] = "no-store"
    session = _read_session(request.cookies.get(SESSION_COOKIE_NAME))
    if session is None:
        return {"authenticated": False}

    teachers = _load_teachers()
    if session["username"] not in teachers:
        return {"authenticated": False}
    return {
        "authenticated": True,
        "username": session["username"],
        "csrf_token": session["csrf_token"],
    }


@app.post("/auth/login")
def login(credentials: LoginRequest, request: Request, response: Response):
    _require_same_origin(request)
    teachers = _load_teachers()
    password_hash = teachers.get(credentials.username)
    if password_hash is None or not _verify_password(credentials.password, password_hash):
        raise HTTPException(status_code=401, detail="Invalid username or password")

    session_cookie, csrf_token = _create_session(credentials.username)
    response.headers["Cache-Control"] = "no-store"
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=session_cookie,
        max_age=SESSION_TTL_SECONDS,
        httponly=True,
        secure=_cookie_secure(),
        samesite="strict",
        path="/",
    )
    return {
        "authenticated": True,
        "username": credentials.username,
        "csrf_token": csrf_token,
    }


@app.post("/auth/logout")
def logout(
    request: Request,
    response: Response,
    _teacher: str = Depends(require_teacher),
):
    response.headers["Cache-Control"] = "no-store"
    response.delete_cookie(
        key=SESSION_COOKIE_NAME,
        httponly=True,
        secure=_cookie_secure(),
        samesite="strict",
        path="/",
    )
    return {"authenticated": False}


@app.post("/activities/{activity_name}/signup")
def signup_for_activity(
    activity_name: str,
    email: str,
    _teacher: str = Depends(require_teacher),
):
    """Sign up a student for an activity"""
    # Validate activity exists
    if activity_name not in activities:
        raise HTTPException(status_code=404, detail="Activity not found")

    # Get the specific activity
    activity = activities[activity_name]

    # Validate student is not already signed up
    if email in activity["participants"]:
        raise HTTPException(
            status_code=400,
            detail="Student is already signed up"
        )

    # Add student
    activity["participants"].append(email)
    return {"message": f"Signed up {email} for {activity_name}"}


@app.delete("/activities/{activity_name}/unregister")
def unregister_from_activity(
    activity_name: str,
    email: str,
    _teacher: str = Depends(require_teacher),
):
    """Unregister a student from an activity"""
    # Validate activity exists
    if activity_name not in activities:
        raise HTTPException(status_code=404, detail="Activity not found")

    # Get the specific activity
    activity = activities[activity_name]

    # Validate student is signed up
    if email not in activity["participants"]:
        raise HTTPException(
            status_code=400,
            detail="Student is not signed up for this activity"
        )

    # Remove student
    activity["participants"].remove(email)
    return {"message": f"Unregistered {email} from {activity_name}"}
