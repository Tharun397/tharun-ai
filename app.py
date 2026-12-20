import os, sqlite3, secrets, hashlib, hmac, re, json
from datetime import datetime
from functools import wraps
from flask import Flask, render_template, request, redirect, url_for, session, jsonify, flash
import requests

app = Flask(__name__)
app.secret_key = os.getenv("FLASK_SECRET_KEY", secrets.token_hex(32))
DB = os.getenv("DATABASE_PATH", "chat_app.db")
TOKEN_LIMIT = 1_000_000

def db():
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    with db() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS users(
          id INTEGER PRIMARY KEY AUTOINCREMENT, email TEXT UNIQUE NOT NULL,
          password_hash TEXT NOT NULL, salt TEXT NOT NULL,
          tokens_used INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS chats(
          id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL,
          title TEXT NOT NULL, created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS messages(
          id INTEGER PRIMARY KEY AUTOINCREMENT, chat_id INTEGER NOT NULL,
          role TEXT NOT NULL, content TEXT NOT NULL, created_at TEXT NOT NULL
        );
        """)

def hash_password(password, salt=None):
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 260000).hex()
    return digest, salt

def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if "user_id" not in session:
            return jsonify({"error":"Please log in again."}), 401
        return fn(*args, **kwargs)
    return wrapper

def current_user():
    with db() as c:
        return c.execute("SELECT * FROM users WHERE id=?", (session.get("user_id"),)).fetchone()

@app.route("/")
def index():
    return redirect(url_for("chat")) if session.get("user_id") else redirect(url_for("auth"))

@app.route("/auth", methods=["GET"])
def auth():
    a, b = secrets.randbelow(8)+2, secrets.randbelow(8)+2
    session["captcha_answer"] = str(a+b)
    return render_template("auth.html", captcha=f"{a} + {b}")

@app.route("/signup", methods=["POST"])
def signup():
    email = request.form.get("email","").strip().lower()
    password = request.form.get("password","")
    confirm = request.form.get("confirm_password","")
    captcha = request.form.get("captcha","").strip()
    if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email):
        flash("Enter a valid email address."); return redirect(url_for("auth"))
    if len(password) < 8:
        flash("Password must contain at least 8 characters."); return redirect(url_for("auth"))
    if password != confirm:
        flash("Passwords do not match."); return redirect(url_for("auth"))
    if not hmac.compare_digest(captcha, session.pop("captcha_answer","")):
        flash("CAPTCHA answer is incorrect. Please try again."); return redirect(url_for("auth"))
    ph, salt = hash_password(password)
    try:
        with db() as c:
            cur = c.execute("INSERT INTO users(email,password_hash,salt,created_at) VALUES(?,?,?,?)",
                            (email,ph,salt,datetime.utcnow().isoformat()))
            session["user_id"] = cur.lastrowid
        return redirect(url_for("chat"))
    except sqlite3.IntegrityError:
        flash("An account with this email already exists."); return redirect(url_for("auth"))

@app.route("/login", methods=["POST"])
def login():
    email = request.form.get("email","").strip().lower()
    password = request.form.get("password","")
    with db() as c:
        user = c.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
    if not user:
        flash("Email or password is incorrect."); return redirect(url_for("auth"))
    digest, _ = hash_password(password, user["salt"])
    if not hmac.compare_digest(digest, user["password_hash"]):
        flash("Email or password is incorrect."); return redirect(url_for("auth"))
    session.clear(); session["user_id"] = user["id"]
    return redirect(url_for("chat"))

@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("auth"))

@app.route("/chat")
def chat():
    if not session.get("user_id"): return redirect(url_for("auth"))
    user = current_user()
    with db() as c:
        chats = c.execute("SELECT * FROM chats WHERE user_id=? ORDER BY id DESC", (user["id"],)).fetchall()
    return render_template("chat.html", user=user, chats=chats, token_limit=TOKEN_LIMIT)

@app.route("/api/chats", methods=["GET","POST"])
@login_required
def chats_api():
    user_id = session["user_id"]
    with db() as c:
        if request.method == "POST":
            title = (request.json or {}).get("title","New chat")[:80]
            cur = c.execute("INSERT INTO chats(user_id,title,created_at) VALUES(?,?,?)",
                            (user_id,title,datetime.utcnow().isoformat()))
            return jsonify({"id":cur.lastrowid,"title":title})
        rows = c.execute("SELECT id,title FROM chats WHERE user_id=? ORDER BY id DESC", (user_id,)).fetchall()
        return jsonify([dict(r) for r in rows])

@app.route("/api/history/<int:chat_id>")
@login_required
def history(chat_id):
    with db() as c:
        own = c.execute("SELECT id FROM chats WHERE id=? AND user_id=?", (chat_id,session["user_id"])).fetchone()
        if not own: return jsonify({"error":"Not found"}),404
        rows = c.execute("SELECT role,content FROM messages WHERE chat_id=? ORDER BY id", (chat_id,)).fetchall()
        return jsonify([dict(r) for r in rows])

@app.route("/api/chat", methods=["POST"])
@login_required
def send_message():
    data = request.get_json(force=True)
    message = (data.get("message") or "").strip()
    chat_id = data.get("chat_id")
    if not message: return jsonify({"error":"Type a message first."}),400
    with db() as c:
        user = c.execute("SELECT * FROM users WHERE id=?", (session["user_id"],)).fetchone()
        if not chat_id:
            cur = c.execute("INSERT INTO chats(user_id,title,created_at) VALUES(?,?,?)",
                            (session["user_id"], message[:42],datetime.utcnow().isoformat()))
            chat_id = cur.lastrowid
        own = c.execute("SELECT id FROM chats WHERE id=? AND user_id=?", (chat_id,session["user_id"])).fetchone()
        if not own: return jsonify({"error":"Chat not found."}),404
        c.execute("INSERT INTO messages(chat_id,role,content,created_at) VALUES(?,?,?,?)",
                  (chat_id,"user",message,datetime.utcnow().isoformat()))
        prior = c.execute("SELECT role,content FROM messages WHERE chat_id=? ORDER BY id DESC LIMIT 20",(chat_id,)).fetchall()
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        answer = ("Your chat interface is working. To enable real AI answers, add your API key to the "
                  "OPENAI_API_KEY setting in the .env file, then restart the server.")
        used = max(1, (len(message)+3)//4) + (len(answer)+3)//4
    else:
        msgs = [{"role":"system","content":"You are a helpful, clear AI assistant. Answer naturally."}]
        msgs += [{"role":r["role"],"content":r["content"]} for r in reversed(prior)]
        try:
            resp = requests.post(os.getenv("OPENAI_BASE_URL","https://api.openai.com/v1") + "/chat/completions",
                headers={"Authorization":"Bearer "+api_key,"Content-Type":"application/json"},
                json={"model":os.getenv("OPENAI_MODEL","gpt-4o-mini"),"messages":msgs}, timeout=90)
            resp.raise_for_status()
            result = resp.json()
            answer = result["choices"][0]["message"]["content"]
            usage = result.get("usage",{})
            used = int(usage.get("total_tokens", max(1,(len(message)+len(answer))//4)))
        except Exception as e:
            answer = "I couldn't reach the AI service. Check your API key, model name, internet connection, and billing settings. Details: " + str(e)[:250]
            used = max(1,(len(message)+3)//4)
    with db() as c:
        c.execute("INSERT INTO messages(chat_id,role,content,created_at) VALUES(?,?,?,?)",
                  (chat_id,"assistant",answer,datetime.utcnow().isoformat()))
        c.execute("UPDATE users SET tokens_used=tokens_used+? WHERE id=?", (used,session["user_id"]))
        updated = c.execute("SELECT tokens_used FROM users WHERE id=?", (session["user_id"],)).fetchone()
    return jsonify({"chat_id":chat_id,"answer":answer,"tokens_used":updated["tokens_used"],
                    "token_limit":TOKEN_LIMIT,"tokens_this_turn":used})

@app.route("/api/profile")
@login_required
def profile():
    u=current_user()
    return jsonify({"email":u["email"],"tokens_used":u["tokens_used"],"token_limit":TOKEN_LIMIT})

if __name__ == "__main__":
    init_db()
    app.run(host="0.0.0.0", port=int(os.getenv("PORT",5000)), debug=False)
