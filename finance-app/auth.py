import os
from datetime import datetime, timedelta, timezone
import bcrypt
import jwt
from database import DB_NAME, get_connection

# Uses an environment variable in CI/production, falls back to a local dev secret
JWT_SECRET = os.getenv("JWT_SECRET", "hackathon-local-dev-secret-key-2026")
JWT_ALGORITHM = "HS256"
TOKEN_EXPIRY_HOURS = 24


def hash_password(plain_password: str) -> str:
    return bcrypt.hashpw(plain_password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(plain_password: str, password_hash: str) -> bool:
    return bcrypt.checkpw(plain_password.encode("utf-8"), password_hash.encode("utf-8"))


def create_jwt_token(user_id: int, username: str, expiry_hours: int = TOKEN_EXPIRY_HOURS) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "user_id": user_id,
        "username": username,
        "iat": now,
        "exp": now + timedelta(hours=expiry_hours),
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)


def verify_jwt_token(token: str) -> dict:
    """
    Validates signature and expiry. Raises ValueError if invalid, malformed, or expired.
    """
    if not token:
        raise ValueError("Authentication token is missing.")
    try:
        payload = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
        if "user_id" not in payload:
            raise ValueError("Invalid token claims.")
        return payload
    except jwt.ExpiredSignatureError:
        raise ValueError("Session expired. Please log in again.")
    except jwt.InvalidTokenError:
        raise ValueError("Invalid authentication token.")


def register_user(username: str, password: str, db_name: str = DB_NAME) -> dict:
    username = (username or "").strip()
    if len(username) < 3:
        raise ValueError("Username must be at least 3 characters long.")
    if len(password or "") < 6:
        raise ValueError("Password must be at least 6 characters long.")

    conn = get_connection(db_name)
    cur = conn.cursor()
    try:
        cur.execute(
            "INSERT INTO users (username, password_hash) VALUES (?, ?)",
            (username, hash_password(password)),
        )
        user_id = cur.lastrowid

        # Give new users starter categories automatically so they can log transactions right away
        starter_cats = [
            (user_id, "Salary", "income"),
            (user_id, "Food", "expense"),
            (user_id, "Rent", "expense"),
            (user_id, "Transport", "expense"),
        ]
        cur.executemany(
            "INSERT INTO categories (user_id, name, type) VALUES (?, ?, ?)",
            starter_cats,
        )
        conn.commit()
        return {"id": user_id, "username": username}
    except Exception as exc:
        if "UNIQUE constraint failed" in str(exc):
            raise ValueError("Username already exists. Choose another one.")
        raise
    finally:
        conn.close()


def login_user(username: str, password: str, db_name: str = DB_NAME) -> str:
    conn = get_connection(db_name)
    cur = conn.cursor()
    row = cur.execute(
        "SELECT id, username, password_hash FROM users WHERE username = ?",
        ((username or "").strip(),),
    ).fetchone()
    conn.close()

    if not row or not verify_password(password or "", row["password_hash"]):
        raise ValueError("Invalid username or password.")

    return create_jwt_token(row["id"], row["username"])
