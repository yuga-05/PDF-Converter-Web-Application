import os
import sqlite3
from flask import (
    Flask, render_template, request, redirect, url_for, flash,
    session, send_from_directory, g, send_file
)
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from utils import (
    ensure_dir, random_filename, convert_office_to_pdf,
    allowed_file, merge_pdfs, split_pdf
)
from PIL import Image, ExifTags   # JPG/PNG → PDF

# CONFIG
BASE_DIR = os.path.abspath(os.path.dirname(__file__))
UPLOAD_DIR = os.path.join(BASE_DIR, 'uploads')
CONVERTED_DIR = os.path.join(BASE_DIR, 'converted')
DB_PATH = os.path.join(BASE_DIR, 'app.db')

# ensure folders exist
for d in (UPLOAD_DIR, CONVERTED_DIR):
    ensure_dir(d)

app = Flask(__name__)
app.config.update(SECRET_KEY="change-this-in-prod", UPLOAD_FOLDER=UPLOAD_DIR)


# ---------------- DATABASE HELPERS ----------------
def get_db():
    db = getattr(g, "_database", None)
    if db is None:
        db = g._database = sqlite3.connect(DB_PATH)
        db.row_factory = sqlite3.Row
    return db


@app.teardown_appcontext
def close_connection(exception):
    db = getattr(g, "_database", None)
    if db:
        db.close()


def init_db():
    with app.app_context():
        db = get_db()
        with open(os.path.join(BASE_DIR, 'schema.sql')) as f:
            db.executescript(f.read())
        db.commit()


# ---------------- TOOL MAP ----------------
TOOL_MAP = {
    "word-to-pdf": {
        "title": "Word → PDF",
        "subtitle": "Upload your Word document to convert it into a high-quality PDF.",
        "direction": "to_pdf"
    },

    "excel-to-pdf": {
        "title": "Excel → PDF",
        "subtitle": "Turn your Excel sheets into a clean, printable PDF.",
        "direction": "to_pdf"
    },

    "ppt-to-pdf": {
        "title": "PowerPoint → PDF",
        "subtitle": "Convert your PowerPoint presentation into a polished PDF.",
        "direction": "to_pdf"
    },

    "jpg-to-pdf": {
        "title": "JPG → PDF",
        "subtitle": "Convert any JPG or PNG image into a PDF document.",
        "action": "jpg_to_pdf"
    },

    "merge-pdfs": {
        "title": "Merge PDFs",
        "subtitle": "Combine multiple PDF files into a single organized PDF.",
        "action": "merge"
    },

    "split-pdf": {
        "title": "Split PDF",
        "subtitle": "Extract specific pages from your PDF.",
        "action": "split"
    }
}


# ---------------- TOOL ROUTE ----------------
@app.route("/tool/<tool_type>", methods=["GET", "POST"])
def tool(tool_type):
    tool = TOOL_MAP.get(tool_type)
    if not tool:
        flash("Invalid tool!", "danger")
        return redirect(url_for("dashboard"))

    if request.method == "POST":

        # ---------- MERGE PDFs ----------
        if tool.get("action") == "merge":
            files = request.files.getlist("files")
            if not files or len(files) < 2:
                flash("Please upload at least TWO PDF files to merge.", "danger")
                return redirect(request.url)

            pdf_paths = []
            for f in files:
                if not f or f.filename == "":
                    continue
                fname = secure_filename(f.filename)
                if not fname.lower().endswith(".pdf"):
                    flash("All uploaded files must be PDF.", "danger")
                    return redirect(request.url)

                saved_path = os.path.join(UPLOAD_DIR, random_filename(fname))
                f.save(saved_path)
                pdf_paths.append(saved_path)

            out_name = random_filename("merged.pdf")
            output_path = os.path.join(CONVERTED_DIR, out_name)

            try:
                merge_pdfs(pdf_paths, output_path)
                return send_file(output_path, as_attachment=True)
            except Exception as e:
                flash(f"Merge failed: {str(e)}", "danger")
                return redirect(request.url)

        # ---------- SPLIT PDF ----------
        elif tool.get("action") == "split":
            f = request.files.get("file")
            pages_text = request.form.get("pages", "")

            if not f or f.filename == "" or not pages_text:
                flash("Please upload a PDF and enter pages like 1,3,5-7.", "danger")
                return redirect(request.url)

            fname = secure_filename(f.filename)
            if not fname.lower().endswith(".pdf"):
                flash("Split tool only accepts PDF files.", "danger")
                return redirect(request.url)

            saved_path = os.path.join(UPLOAD_DIR, random_filename(fname))
            f.save(saved_path)

            pages = []
            try:
                for part in pages_text.split(","):
                    if "-" in part:
                        a, b = part.split("-", 1)
                        pages.extend(range(int(a), int(b) + 1))
                    else:
                        pages.append(int(part))
            except:
                flash("Invalid pages. Use example: 1,3-5", "danger")
                return redirect(request.url)

            out_name = random_filename("split.pdf")
            output_path = os.path.join(CONVERTED_DIR, out_name)

            try:
                split_pdf(saved_path, pages, output_path)
                return send_file(output_path, as_attachment=True)
            except Exception as e:
                flash(f"Split failed: {str(e)}", "danger")
                return redirect(request.url)

        # ---------- JPG / PNG → PDF ----------
        elif tool.get("action") == "jpg_to_pdf":
            f = request.files.get("file")
            if not f or f.filename == "":
                flash("Please upload an image.", "danger")
                return redirect(request.url)

            filename = secure_filename(f.filename).lower()
            if not (filename.endswith(".jpg") or filename.endswith(".jpeg") or filename.endswith(".png")):
                flash("Only JPG or PNG files are allowed.", "danger")
                return redirect(request.url)

            saved_path = os.path.join(UPLOAD_DIR, random_filename(filename))
            f.save(saved_path)

            img = Image.open(saved_path)

            # Handle EXIF rotation
            try:
                for orientation in ExifTags.TAGS.keys():
                    if ExifTags.TAGS[orientation] == 'Orientation':
                        break

                exif = img._getexif()
                if exif and orientation in exif:
                    o = exif[orientation]
                    if o == 3:
                        img = img.rotate(180, expand=True)
                    elif o == 6:
                        img = img.rotate(270, expand=True)
                    elif o == 8:
                        img = img.rotate(90, expand=True)
            except:
                pass

            # Fix RGBA/Palette images
            if img.mode in ("RGBA", "P"):
                img = img.convert("RGB")

            out_name = random_filename("image.pdf")
            output_path = os.path.join(CONVERTED_DIR, out_name)

            img.save(output_path, "PDF", resolution=100.0)

            return send_file(output_path, as_attachment=True)

        # ---------- OFFICE → PDF ----------
        else:
            f = request.files.get("file")
            if not f or f.filename == "":
                flash("Please upload a file.", "danger")
                return redirect(request.url)

            filename = secure_filename(f.filename)
            if not allowed_file(filename):
                flash("Unsupported file format.", "danger")
                return redirect(request.url)

            saved_path = os.path.join(UPLOAD_DIR, random_filename(filename))
            f.save(saved_path)

            try:
                output_path = convert_office_to_pdf(saved_path, CONVERTED_DIR)
                return send_file(output_path, as_attachment=True)
            except Exception as e:
                flash(f"Conversion failed: {str(e)}", "danger")
                return redirect(request.url)

    return render_template("convert_tool.html", tool=tool, tool_type=tool_type)


# ---------------- AUTH ----------------
@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "").strip()

        if not username or not password:
            flash("Username and password required.", "danger")
            return redirect(url_for("register"))

        db = get_db()
        try:
            db.execute(
                "INSERT INTO users (username, password_hash) VALUES (?, ?)",
                (username, generate_password_hash(password))
            )
            db.commit()
            flash("Registration successful!", "success")
            return redirect(url_for("login"))
        except sqlite3.IntegrityError:
            flash("Username already exists.", "danger")
            return redirect(url_for("register"))

    return render_template("register.html")


# ---------------- LOGIN ----------------
@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == "POST":
        username = request.form.get("username", "")
        password = request.form.get("password", "")

        db = get_db()
        user = db.execute(
            "SELECT * FROM users WHERE username = ?",
            (username,)
        ).fetchone()

        if user and check_password_hash(user["password_hash"], password):
            session["user_id"] = user["id"]
            session["username"] = user["username"]
            return redirect(url_for("dashboard"))

        flash("Invalid username or password.", "danger")
        return redirect(url_for("login"))

    return render_template("login.html")


# ---------------- LOGOUT ----------------
@app.route('/logout')
def logout():
    session.clear()
    flash("Logged out successfully.", "info")
    return redirect(url_for("index"))


# ---------------- PAGES ----------------
@app.route('/')
def index():
    return render_template("index.html")


@app.route('/dashboard')
def dashboard():
    if "user_id" not in session:
        return redirect(url_for("login"))
    return render_template("dashboard.html")


# ---------------- DOWNLOAD ----------------
@app.route('/download/<path:filename>')
def download(filename):
    return send_from_directory(CONVERTED_DIR, filename, as_attachment=True)


# ---------------- MAIN ----------------
if __name__ == "__main__":
    if not os.path.exists(DB_PATH):
        init_db()
    app.run(debug=True)
