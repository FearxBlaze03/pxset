import os
import sqlite3
import shutil
import io
import zipfile
from flask import Flask, render_template, request, redirect, url_for, session, send_from_directory, send_file, jsonify
from werkzeug.utils import secure_filename
from PIL import Image


app = Flask(__name__)
app.secret_key = "cambia_questa_chiave_segreta_con_una_lunga"  # Cambiala in produzione
ADMIN_PASSWORD = "tua_password_admin"  # Password per accedere al pannello di caricamento

UPLOAD_FOLDER = os.path.join("static", "uploads")
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
DB_PATH = "gallerie.db"

def init_db():
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS album (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                titolo TEXT NOT NULL,
                slug TEXT UNIQUE NOT NULL,
                password TEXT NOT NULL
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS preferiti (
                slug TEXT NOT NULL,
                nome_file TEXT NOT NULL,
                PRIMARY KEY (slug, nome_file)
            )
        """)

def genera_anteprima(percorso_originale, percorso_thumb):
    with Image.open(percorso_originale) as img:
        img.thumbnail((1200, 1200))  # Ridimensiona per caricamento rapido sul web
        img.save(percorso_thumb, "JPEG", quality=85, optimize=True)

# --- PANNELLO ADMIN (CREAZIONE ALBUM E UPLOAD) ---
@app.route("/admin", methods=["GET", "POST"])
def admin():
    if request.method == "POST" and "admin_pass" in request.form:
        if request.form["admin_pass"] == ADMIN_PASSWORD:
            session["is_admin"] = True
        return redirect(url_for("admin"))

    if not session.get("is_admin"):
        return '''
            <!DOCTYPE html>
            <html lang="it">
            <head>
                <meta charset="UTF-8">
                <meta name="viewport" content="width=device-width, initial-scale=1.0">
                <title>Accesso Admin | PXSet</title>
                <link rel="preconnect" href="https://fonts.googleapis.com">
                <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
                <link href="https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600&display=swap" rel="stylesheet">
                <style>
                    body { font-family: 'Plus Jakarta Sans', sans-serif; background: #0f1117; color: #f3f4f6; display: flex; height: 100vh; align-items: center; justify-content: center; margin: 0; }
                    .login-card { background: #181b25; border: 1px solid rgba(255,255,255,0.08); padding: 40px; border-radius: 16px; width: 100%; max-width: 360px; box-shadow: 0 20px 40px rgba(0,0,0,0.5); }
                    .brand { font-size: 13px; text-transform: uppercase; letter-spacing: 3px; color: #a1a1aa; margin-bottom: 24px; text-align: center; }
                    h2 { font-size: 20px; font-weight: 500; text-align: center; margin: 0 0 24px; color: #fff; }
                    input { width: 100%; padding: 14px 16px; background: #0f1117; border: 1px solid #272a38; border-radius: 8px; color: #fff; font-size: 14px; box-sizing: border-box; outline: none; transition: border 0.2s; }
                    input:focus { border-color: #6366f1; }
                    button { width: 100%; margin-top: 16px; padding: 14px; background: #6366f1; color: #fff; border: none; border-radius: 8px; font-weight: 600; cursor: pointer; transition: background 0.2s; }
                    button:hover { background: #4f46e5; }
                </style>
            </head>
            <body>
                <div class="login-card">
                    <div class="brand">PXSet Studio</div>
                    <h2>Area Riservata Fotografo</h2>
                    <form method="post">
                        <input type="password" name="admin_pass" placeholder="Password Admin" required autofocus>
                        <button type="submit">Accedi al Dashboard</button>
                    </form>
                </div>
            </body>
            </html>
        '''

    if request.method == "POST" and "titolo" in request.form:
        titolo = request.form["titolo"]
        slug = secure_filename(titolo.lower().replace(" ", "-"))
        password = request.form["password"]
        files = request.files.getlist("foto")

        album_dir = os.path.join(UPLOAD_FOLDER, slug)
        os.makedirs(os.path.join(album_dir, "originali"), exist_ok=True)
        os.makedirs(os.path.join(album_dir, "thumb"), exist_ok=True)

        with sqlite3.connect(DB_PATH) as conn:
            conn.execute("INSERT OR IGNORE INTO album (titolo, slug, password) VALUES (?, ?, ?)", (titolo, slug, password))

        for file in files:
            if file and file.filename:
                nome = secure_filename(file.filename)
                path_orig = os.path.join(album_dir, "originali", nome)
                path_thumb = os.path.join(album_dir, "thumb", nome)
                file.save(path_orig)
                genera_anteprima(path_orig, path_thumb)

        return redirect(url_for("admin"))

    with sqlite3.connect(DB_PATH) as conn:
        albums_raw = conn.execute("SELECT titolo, slug, password FROM album").fetchall()
        albums = []
        for titolo, slug, pwd in albums_raw:
            thumb_dir = os.path.join(UPLOAD_FOLDER, slug, "thumb")
            foto_list = sorted(os.listdir(thumb_dir)) if os.path.exists(thumb_dir) else []
            num_foto = len(foto_list)
            num_pref = conn.execute("SELECT COUNT(*) FROM preferiti WHERE slug = ?", (slug,)).fetchone()[0]
            cover = foto_list[0] if num_foto > 0 else None
            albums.append({
                "titolo": titolo,
                "slug": slug,
                "password": pwd,
                "num_foto": num_foto,
                "num_pref": num_pref,
                "cover": cover
            })

    return render_template("admin.html", albums=albums)

# --- AGGIUNTA FOTO A GALLERIA ESISTENTE ---
@app.route("/admin/aggiungi-foto/<slug>", methods=["POST"])
def aggiungi_foto(slug):
    if not session.get("is_admin"):
        return "Non autorizzato", 403

    files = request.files.getlist("foto")
    album_dir = os.path.join(UPLOAD_FOLDER, slug)

    for file in files:
        if file and file.filename:
            nome = secure_filename(file.filename)
            path_orig = os.path.join(album_dir, "originali", nome)
            path_thumb = os.path.join(album_dir, "thumb", nome)
            file.save(path_orig)
            genera_anteprima(path_orig, path_thumb)

    return redirect(url_for("admin"))

# --- ELIMINAZIONE GALLERIA ---
@app.route("/admin/elimina/<slug>", methods=["POST"])
def elimina_album(slug):
    if not session.get("is_admin"):
        return "Non autorizzato", 403

    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("DELETE FROM album WHERE slug = ?", (slug,))
        conn.execute("DELETE FROM preferiti WHERE slug = ?", (slug,))

    album_dir = os.path.join(UPLOAD_FOLDER, slug)
    if os.path.exists(album_dir):
        shutil.rmtree(album_dir, ignore_errors=True)

    return redirect(url_for("admin"))

# --- VISUALIZZAZIONE GALLERIA CLIENTE ---
@app.route("/galleria/<slug>", methods=["GET", "POST"])
def galleria(slug):
    with sqlite3.connect(DB_PATH) as conn:
        row = conn.execute("SELECT titolo, password FROM album WHERE slug = ?", (slug,)).fetchone()

    if not row:
        return "Galleria non trovata", 404

    titolo, album_password = row
    thumb_dir = os.path.join(UPLOAD_FOLDER, slug, "thumb")
    foto = sorted(os.listdir(thumb_dir)) if os.path.exists(thumb_dir) else []
    cover = foto[0] if foto else None

    if request.method == "POST":
        if request.form.get("password") == album_password:
            session[f"auth_{slug}"] = True
        else:
            return render_template("login_album.html", titolo=titolo, slug=slug, cover=cover, errore="Password errata. Riprova.")

    if not session.get(f"auth_{slug}") and not session.get("is_admin"):
        return render_template("login_album.html", titolo=titolo, slug=slug, cover=cover)

    with sqlite3.connect(DB_PATH) as conn:
        fav_rows = conn.execute("SELECT nome_file FROM preferiti WHERE slug = ?", (slug,)).fetchall()
        preferiti = [r[0] for r in fav_rows]

    return render_template("galleria.html", titolo=titolo, slug=slug, foto=foto, preferiti=preferiti, cover=cover)

# --- DOWNLOAD ALTA RISOLUZIONE ---
@app.route("/download/<slug>/<nome_file>")
def download(slug, nome_file):
    if not session.get(f"auth_{slug}") and not session.get("is_admin"):
        return "Non autorizzato", 403
    orig_dir = os.path.join(UPLOAD_FOLDER, slug, "originali")
    return send_from_directory(orig_dir, nome_file, as_attachment=True)

# --- DOWNLOAD ZIP GALLERIA COMPLETA ---
@app.route("/download-zip/<slug>")
def download_zip(slug):
    if not session.get(f"auth_{slug}") and not session.get("is_admin"):
        return "Non autorizzato", 403

    orig_dir = os.path.join(UPLOAD_FOLDER, slug, "originali")
    if not os.path.exists(orig_dir):
        return "Galleria non trovata", 404

    # Crea lo zip in memoria
    memory_file = io.BytesIO()
    with zipfile.ZipFile(memory_file, 'w', zipfile.ZIP_DEFLATED) as zf:
        for root, dirs, files in os.walk(orig_dir):
            for file in files:
                file_path = os.path.join(root, file)
                arc_name = os.path.relpath(file_path, orig_dir)
                zf.write(file_path, arc_name)

    memory_file.seek(0)

    with sqlite3.connect(DB_PATH) as conn:
        row = conn.execute("SELECT titolo FROM album WHERE slug = ?", (slug,)).fetchone()
        titolo = row[0] if row else slug

    return send_file(
        memory_file,
        mimetype='application/zip',
        as_attachment=True,
        download_name=f"{secure_filename(titolo)}.zip"
    )

from flask import jsonify

@app.route("/preferito/<slug>/<path:nome_file>", methods=["POST"])
def toggle_preferito(slug, nome_file):
    if not session.get(f"auth_{slug}") and not session.get("is_admin"):
        return jsonify({"error": "Non autorizzato"}), 403

    with sqlite3.connect(DB_PATH) as conn:
        esiste = conn.execute(
            "SELECT 1 FROM preferiti WHERE slug = ? AND nome_file = ?",
            (slug, nome_file)
        ).fetchone()

        if esiste:
            conn.execute(
                "DELETE FROM preferiti WHERE slug = ? AND nome_file = ?",
                (slug, nome_file)
            )
            attivo = False
        else:
            conn.execute(
                "INSERT INTO preferiti (slug, nome_file) VALUES (?, ?)",
                (slug, nome_file)
            )
            attivo = True

    return jsonify({"preferito": attivo})


# --- API DI UPLOAD RAPIDO DA CELLULARE ---
@app.route("/api/upload/<slug>", methods=["POST"])
def api_upload(slug):
    auth_header = request.headers.get("Authorization")
    if auth_header != f"Bearer {ADMIN_PASSWORD}":
        return jsonify({"error": "Non autorizzato"}), 403

    with sqlite3.connect(DB_PATH) as conn:
        album = conn.execute("SELECT 1 FROM album WHERE slug = ?", (slug,)).fetchone()

    if not album:
        return jsonify({"error": "Galleria non trovata"}), 404

    files = request.files.getlist("foto")
    album_dir = os.path.join(UPLOAD_FOLDER, slug)
    os.makedirs(os.path.join(album_dir, "originali"), exist_ok=True)
    os.makedirs(os.path.join(album_dir, "thumb"), exist_ok=True)

    salvati = []
    for file in files:
        if file and file.filename:
            nome = secure_filename(file.filename)
            path_orig = os.path.join(album_dir, "originali", nome)
            path_thumb = os.path.join(album_dir, "thumb", nome)
            file.save(path_orig)
            genera_anteprima(path_orig, path_thumb)
            salvati.append(nome)

    return jsonify({"success": True, "caricati": salvati})


if __name__ == "__main__":
    init_db()
    app.run(host="0.0.0.0", port=5000, debug=True)