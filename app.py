from flask import Flask, request, send_file, render_template, redirect, url_for, flash, session
from werkzeug.security import generate_password_hash, check_password_hash
import os, uuid, subprocess, sqlite3, secrets

app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY") or secrets.token_hex(32)
app.config["MAX_CONTENT_LENGTH"] = 500 * 1024 * 1024

BASE = os.path.dirname(os.path.abspath(__file__))
UPLOAD = os.path.join(BASE, "uploads")
EXPORT = os.path.join(BASE, "exports")
INSTANCE = os.path.join(BASE, "instance")
DB_PATH = os.path.join(INSTANCE, "users.db")
os.makedirs(UPLOAD, exist_ok=True)
os.makedirs(EXPORT, exist_ok=True)
os.makedirs(INSTANCE, exist_ok=True)
FONT = "/system/fonts/Roboto-Regular.ttf"

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    with get_db() as db:
        db.execute("""CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            email TEXT NOT NULL UNIQUE COLLATE NOCASE,
            password_hash TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )""")
init_db()

with get_db() as db:
    db.execute("""CREATE TABLE IF NOT EXISTS projects (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        title TEXT NOT NULL,
        filename TEXT NOT NULL,
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY(user_id) REFERENCES users(id)
    )""")

@app.context_processor
def inject_user():
    return {"current_user_email": session.get("user_email")}

@app.route("/")
def home():
    return render_template("editor.html")

@app.route("/signup", methods=["GET", "POST"])
def signup():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        confirm = request.form.get("confirm_password", "")
        if not email or "@" not in email or "." not in email.rsplit("@", 1)[-1]:
            flash("Please enter a valid email address.", "error")
        elif len(password) < 8:
            flash("Password must be at least 8 characters.", "error")
        elif password != confirm:
            flash("Passwords do not match.", "error")
        else:
            try:
                with get_db() as db:
                    db.execute("INSERT INTO users (email, password_hash) VALUES (?, ?)",
                               (email, generate_password_hash(password)))
                flash("Account created. You can now log in.", "success")
                return redirect(url_for("login"))
            except sqlite3.IntegrityError:
                flash("An account with this email already exists.", "error")
    return render_template("signup.html", title="Create account", button_text="Create account")

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        with get_db() as db:
            user = db.execute("SELECT id, email, password_hash FROM users WHERE email = ?",
                              (email,)).fetchone()
        if user and check_password_hash(user["password_hash"], password):
            session.clear()
            session["user_id"] = user["id"]
            session["user_email"] = user["email"]
            flash("You are logged in.", "success")
            return redirect(url_for("home"))
        flash("Email or password is incorrect.", "error")
    return render_template("login.html", title="Login", button_text="Login")

@app.route("/logout")
def logout():
    session.clear()
    flash("You have been logged out.", "success")
    return redirect(url_for("home"))

@app.route("/export", methods=["POST"])
def export_video():
    uid = uuid.uuid4().hex
    video = request.files.get("video")
    if not video or not video.filename:
        return "Please select a video.", 400
    inp = os.path.join(UPLOAD, uid + ".mp4")
    out = os.path.join(EXPORT, uid + ".mp4")
    video.save(inp)
    try:
        start = float(request.form.get("start", 0))
        end = float(request.form.get("end", 0))
        if start < 0 or end < 0 or (end > 0 and end <= start):
            return "Invalid trim time.", 400
        vf = []
        selected = request.form.get("filter", "none")
        if selected == "bright": vf.append("eq=brightness=0.12")
        elif selected == "bw": vf.append("hue=s=0")
        elif selected == "vintage": vf.append("colorbalance=rs=0.08:gs=-0.04:bs=-0.08")
        ratio = request.form.get("ratio", "original")
        if ratio == "9:16":
            vf.append("scale=720:1280:force_original_aspect_ratio=decrease,pad=720:1280:(ow-iw)/2:(oh-ih)/2")
        elif ratio == "16:9":
            vf.append("scale=1280:720:force_original_aspect_ratio=decrease,pad=1280:720:(ow-iw)/2:(oh-ih)/2")
        elif ratio == "1:1":
            vf.append("scale=720:720:force_original_aspect_ratio=decrease,pad=720:720:(ow-iw)/2:(oh-ih)/2")
        overlay = request.form.get("overlay", "").strip()
        if overlay:
            if not os.path.exists(FONT):
                return "Roboto font not found on this Android device.", 500
            textfile = os.path.join(UPLOAD, uid + "_text.txt")
            with open(textfile, "w", encoding="utf-8") as f: f.write(overlay)
            vf.append(f"drawtext=fontfile={FONT}:textfile={textfile}:fontcolor=white:fontsize=36:x=(w-text_w)/2:y=h-text_h-45:box=1:boxcolor=black@0.5:boxborderw=10")
        cmd = ["ffmpeg", "-y"]
        if start: cmd += ["-ss", str(start)]
        cmd += ["-i", inp]
        music = request.files.get("music")
        music_path = None
        if music and music.filename:
            music_path = os.path.join(UPLOAD, uid + "_music")
            music.save(music_path)
            cmd += ["-i", music_path]
        if end > 0: cmd += ["-t", str(end - start)]
        if vf: cmd += ["-vf", ",".join(vf)]
        if music_path:
            probe = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a:0",
                "-show_entries", "stream=index", "-of", "csv=p=0", inp], capture_output=True, text=True)
            if probe.stdout.strip():
                cmd += ["-filter_complex", "[0:a]volume=1[a0];[1:a]volume=0.35[a1];[a0][a1]amix=inputs=2:duration=first:dropout_transition=2[aout]", "-map", "0:v:0", "-map", "[aout]"]
            else: cmd += ["-map", "0:v:0", "-map", "1:a:0"]
        else: cmd += ["-map", "0:v:0", "-map", "0:a?"]
        cmd += ["-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
                "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", out]
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode != 0 or not os.path.exists(out):
            return "Export error:\\n" + result.stderr[-2500:], 500
        if session.get("user_id"):
            with get_db() as db:
                db.execute(
                    "INSERT INTO projects (user_id, title, filename) VALUES (?, ?, ?)",
                    (session["user_id"], overlay[:80] or "My Video", uid + ".mp4")
                )
        return send_file(out, as_attachment=True, download_name="AI_Video_Studio.mp4")
    except Exception as e:
        return "Error: " + str(e), 500

@app.errorhandler(413)
def too_large(_error):
    return "File too large. Maximum upload size is 500 MB.", 413


@app.route("/dashboard")
def dashboard():
    return render_template(
        "dashboard.html",
        logged_in=bool(session.get("user_id")),
        email=session.get("user_email")
    )


@app.route("/projects")
def projects():
    if not session.get("user_id"):
        return redirect(url_for("login"))

    with get_db() as db:
        items = db.execute(
            "SELECT id, title, filename, created_at FROM projects "
            "WHERE user_id = ? ORDER BY id DESC",
            (session["user_id"],)
        ).fetchall()

    return render_template("projects.html", projects=items)


@app.route("/project-video/<int:project_id>")
def project_video(project_id):
    if not session.get("user_id"):
        return redirect(url_for("login"))

    with get_db() as db:
        item = db.execute(
            "SELECT filename FROM projects WHERE id = ? AND user_id = ?",
            (project_id, session["user_id"])
        ).fetchone()

    if not item:
        return "Project not found.", 404

    filepath = os.path.join(EXPORT, item["filename"])
    if not os.path.isfile(filepath):
        return "Video file is missing.", 404

    return send_file(filepath, as_attachment=True)


@app.route("/project-delete/<int:project_id>", methods=["POST"])
def project_delete(project_id):
    if not session.get("user_id"):
        return redirect(url_for("login"))

    filename = None

    with get_db() as db:
        project = db.execute(
            "SELECT filename FROM projects WHERE id = ? AND user_id = ?",
            (project_id, session["user_id"])
        ).fetchone()

        if project:
            filename = project[0]
            db.execute(
                "DELETE FROM projects WHERE id = ? AND user_id = ?",
                (project_id, session["user_id"])
            )

    if not filename:
        flash("Project not found.", "error")
        return redirect(url_for("projects"))

    # Only remove a file inside the exports folder
    safe_name = os.path.basename(filename)
    video_path = os.path.join(EXPORT, safe_name)

    if os.path.isfile(video_path):
        try:
            os.remove(video_path)
        except OSError:
            flash("Project deleted, but video file could not be removed.", "warning")
            return redirect(url_for("projects"))

    flash("Project and video deleted.", "success")
    return redirect(url_for("projects"))


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=False)
