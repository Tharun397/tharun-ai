
import os
import sqlite3
import secrets
import hashlib
import hmac
import re
from datetime import datetime
from functools import wraps

import requests
from flask import (
    Flask, render_template, request, redirect,
    url_for, session, jsonify, flash
)

app = Flask(__name__)

app.secret_key = os.getenv(
    "FLASK_SECRET_KEY",
    secrets.token_hex(32)
)

app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax"
)

DB = os.getenv("DATABASE_PATH", "chat_app.db")
TOKEN_LIMIT = 1_000_000


# DATABASE CONNECTION

def db():
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    return conn


# DATABASE INITIALIZATION

def init_db():
    with db() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            email TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            salt TEXT NOT NULL,
            tokens_used INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS chats (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            title TEXT NOT NULL,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            chat_id INTEGER NOT NULL,
            role TEXT NOT NULL,
            content TEXT NOT NULL,
            created_at TEXT NOT NULL
        );
        """)


# PASSWORD SECURITY

def hash_password(password, salt=None):
    salt = salt or secrets.token_hex(16)

    digest = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode(),
        salt.encode(),
        260000
    ).hex()

    return digest, salt


# LOGIN PROTECTION

def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if "user_id" not in session:
            return jsonify({
                "error": "Please log in again."
            }), 401

        return fn(*args, **kwargs)

    return wrapper


# CURRENT USER

def current_user():
    with db() as c:
        return c.execute(
            "SELECT * FROM users WHERE id=?",
            (session.get("user_id"),)
        ).fetchone()


# HOME PAGE

@app.route("/")
def index():
    if session.get("user_id"):
        return redirect(url_for("chat"))

    return redirect(url_for("auth"))


# AUTHENTICATION PAGE

@app.route("/auth", methods=["GET"])
def auth():
    a = secrets.randbelow(8) + 2
    b = secrets.randbelow(8) + 2

    session["captcha_answer"] = str(a + b)

    return render_template(
        "auth.html",
        captcha=f"{a} + {b}"
    )


# USER REGISTRATION

@app.route("/signup", methods=["POST"])
def signup():

    email = request.form.get(
        "email", ""
    ).strip().lower()

    password = request.form.get("password", "")
    confirm = request.form.get("confirm_password", "")
    captcha = request.form.get("captcha", "").strip()

    if not re.match(
        r"^[^@\s]+@[^@\s]+\.[^@\s]+$",
        email
    ):
        flash("Enter a valid email address.")
        return redirect(url_for("auth"))

    if len(password) < 8:
        flash("Password must contain at least 8 characters.")
        return redirect(url_for("auth"))

    if password != confirm:
        flash("Passwords do not match.")
        return redirect(url_for("auth"))

    expected = session.pop("captcha_answer", "")

    if not hmac.compare_digest(captcha, expected):
        flash("CAPTCHA answer is incorrect.")
        return redirect(url_for("auth"))

    password_hash, salt = hash_password(password)

    try:
        with db() as c:
            cur = c.execute("""
                INSERT INTO users
                (email, password_hash, salt, created_at)
                VALUES (?, ?, ?, ?)
            """, (
                email,
                password_hash,
                salt,
                datetime.utcnow().isoformat()
            ))

            user_id = cur.lastrowid

        session.clear()
        session["user_id"] = user_id

        return redirect(url_for("chat"))

    except sqlite3.IntegrityError:
        flash("An account with this email already exists.")
        return redirect(url_for("auth"))


# USER LOGIN

@app.route("/login", methods=["POST"])
def login():

    email = request.form.get(
        "email", ""
    ).strip().lower()

    password = request.form.get("password", "")

    with db() as c:
        user = c.execute(
            "SELECT * FROM users WHERE email=?",
            (email,)
        ).fetchone()

    if not user:
        flash("Email or password is incorrect.")
        return redirect(url_for("auth"))

    digest, _ = hash_password(
        password,
        user["salt"]
    )

    if not hmac.compare_digest(
        digest,
        user["password_hash"]
    ):
        flash("Email or password is incorrect.")
        return redirect(url_for("auth"))

    session.clear()
    session["user_id"] = user["id"]

    return redirect(url_for("chat"))


# USER LOGOUT

@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("auth"))


# MAIN CHAT PAGE

@app.route("/chat", methods=["GET"])
def chat():

    if not session.get("user_id"):
        return redirect(url_for("auth"))

    user = current_user()

    with db() as c:
        chats = c.execute("""
            SELECT * FROM chats
            WHERE user_id=?
            ORDER BY id DESC
        """, (user["id"],)).fetchall()

    return render_template(
        "chat.html",
        user=user,
        chats=chats,
        token_limit=TOKEN_LIMIT
    )


# CREATE AND GET CHATS

@app.route("/api/chats", methods=["GET", "POST"])
@login_required
def chats_api():

    user_id = session["user_id"]

    with db() as c:

        if request.method == "POST":

            data = request.get_json(silent=True) or {}

            title = (
                data.get("title") or "New chat"
            )[:80]

            cur = c.execute("""
                INSERT INTO chats
                (user_id, title, created_at)
                VALUES (?, ?, ?)
            """, (
                user_id,
                title,
                datetime.utcnow().isoformat()
            ))

            return jsonify({
                "id": cur.lastrowid,
                "title": title
            })

        rows = c.execute("""
            SELECT id, title FROM chats
            WHERE user_id=?
            ORDER BY id DESC
        """, (user_id,)).fetchall()

        return jsonify([dict(r) for r in rows])


# CHAT HISTORY

@app.route("/api/history/<int:chat_id>")
@login_required
def history(chat_id):

    with db() as c:

        own = c.execute("""
            SELECT id FROM chats
            WHERE id=? AND user_id=?
        """, (
            chat_id,
            session["user_id"]
        )).fetchone()

        if not own:
            return jsonify({
                "error": "Chat not found."
            }), 404

        rows = c.execute("""
            SELECT role, content FROM messages
            WHERE chat_id=?
            ORDER BY id
        """, (chat_id,)).fetchall()

        return jsonify([dict(r) for r in rows])


# AI CHAT API
# Supports both /chat and /api/chat

@app.route("/chat", methods=["POST"])
@app.route("/api/chat", methods=["POST"])
@login_required
def send_message():

    data = request.get_json(silent=True) or {}

    message = (
        data.get("message") or ""
    ).strip()

    chat_id = data.get("chat_id")

    if not message:
        return jsonify({
            "error": "Type a message first."
        }), 400

    if len(message) > 10000:
        return jsonify({
            "error": "Message is too long."
        }), 400

    with db() as c:

        user = c.execute("""
            SELECT * FROM users WHERE id=?
        """, (session["user_id"],)).fetchone()

        if not user:
            session.clear()
            return jsonify({
                "error": "User not found."
            }), 401

        if chat_id:
            try:
                chat_id = int(chat_id)
            except (ValueError, TypeError):
                return jsonify({
                    "error": "Invalid chat ID."
                }), 400

        if not chat_id:

            cur = c.execute("""
                INSERT INTO chats
                (user_id, title, created_at)
                VALUES (?, ?, ?)
            """, (
                session["user_id"],
                message[:42],
                datetime.utcnow().isoformat()
            ))

            chat_id = cur.lastrowid

        own = c.execute("""
            SELECT id FROM chats
            WHERE id=? AND user_id=?
        """, (
            chat_id,
            session["user_id"]
        )).fetchone()

        if not own:
            return jsonify({
                "error": "Chat not found."
            }), 404

        c.execute("""
            INSERT INTO messages
            (chat_id, role, content, created_at)
            VALUES (?, ?, ?, ?)
        """, (
            chat_id,
            "user",
            message,
            datetime.utcnow().isoformat()
        ))

        prior = c.execute("""
            SELECT role, content FROM messages
            WHERE chat_id=?
            ORDER BY id DESC
            LIMIT 20
        """, (chat_id,)).fetchall()

    # OPENAI API CONFIGURATION

    api_key = os.getenv("OPENAI_API_KEY")

    if not api_key:

        answer = (
            "Your Tharun AI chat interface is working! "
            "To activate real AI responses, configure "
            "your OPENAI_API_KEY in your environment."
        )

        used = max(
            1,
            (len(message) + len(answer)) // 4
        )

    else:

        msgs = [{
            "role": "system",
            "content": (
                "You are Tharun AI, a helpful, intelligent "
                "and friendly AI assistant. Give clear, "
                "accurate and useful answers."
            )
        }]

        msgs += [
            {
                "role": r["role"],
                "content": r["content"]
            }
            for r in reversed(prior)
        ]

        try:

            base_url = os.getenv(
                "OPENAI_BASE_URL",
                "https://api.openai.com/v1"
            ).rstrip("/")

            response = requests.post(
                base_url + "/chat/completions",

                headers={
                    "Authorization": "Bearer " + api_key,
                    "Content-Type": "application/json"
                },

                json={
                    "model": os.getenv(
                        "OPENAI_MODEL",
                        "gpt-4o-mini"
                    ),
                    "messages": msgs
                },

                timeout=90
            )

            response.raise_for_status()

            result = response.json()

            answer = result["choices"][0][
                "message"
            ]["content"]

            usage = result.get("usage", {})

            used = int(
                usage.get(
                    "total_tokens",
                    max(1, (len(message) + len(answer)) // 4)
                )
            )

        except Exception:
            app.logger.exception("AI service request failed")

            answer = (
                "Unable to connect to the AI service. "
                "Please check your API configuration "
                "and try again."
            )

            used = max(
                1,
                (len(message) + 3) // 4
            )

    # SAVE AI RESPONSE

    with db() as c:

        c.execute("""
            INSERT INTO messages
            (chat_id, role, content, created_at)
            VALUES (?, ?, ?, ?)
        """, (
            chat_id,
            "assistant",
            answer,
            datetime.utcnow().isoformat()
        ))

        c.execute("""
            UPDATE users
            SET tokens_used = tokens_used + ?
            WHERE id=?
        """, (
            used,
            session["user_id"]
        ))

        updated = c.execute("""
            SELECT tokens_used FROM users
            WHERE id=?
        """, (session["user_id"],)).fetchone()

    # RETURN BOTH answer AND reply
    # So both frontend versions can work.

    return jsonify({
        "chat_id": chat_id,
        "answer": answer,
        "reply": answer,
        "tokens_used": updated["tokens_used"],
        "token_limit": TOKEN_LIMIT,
        "tokens_this_turn": used
    })


# USER PROFILE API

@app.route("/api/profile")
@login_required
def profile():

    user = current_user()

    return jsonify({
        "email": user["email"],
        "tokens_used": user["tokens_used"],
        "token_limit": TOKEN_LIMIT
    })


# APPLICATION START

if __name__ == "__main__":

    init_db()

    app.run(
        host="0.0.0.0",
        port=int(os.getenv("PORT", 5000)),
        debug=False
    )
