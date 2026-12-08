import sqlite3
from functools import wraps
from flask import (Flask, render_template, redirect, url_for, request,
                   session, flash, abort, g)
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.secret_key = "change-this-secret-before-deploying"
DB = "coffee.db"

SEED = [
    ("Ethiopian Yirgacheffe", "Bright and floral with notes of jasmine and bergamot.", 125),
    ("Sumatra Mandheling", "Earthy, full-bodied, with dark chocolate and cedar.", 150),
    ("Cold Brew Nitro", "Silky, smooth and naturally sweet, served on nitro.", 120),
    ("Vanilla Latte", "Espresso and steamed milk with a vanilla finish.", 125),
    ("Mexican Chiapas", "Balanced, nutty, with cocoa and a light citrus snap.", 90),
]

RATED = """SELECT c.*, COALESCE(ROUND(AVG(r.stars), 1), 0) AS avg, COUNT(r.id) AS n
           FROM coffees c LEFT JOIN ratings r ON r.coffee_id = c.id"""


# ---------- database helpers ----------
def db():
    if "db" not in g:
        g.db = sqlite3.connect(DB)
        g.db.row_factory = sqlite3.Row
    return g.db

def q(sql, args=()):
    return db().execute(sql, args).fetchall()

def one(sql, args=()):
    return db().execute(sql, args).fetchone()

def run(sql, args=()):
    db().execute(sql, args)
    db().commit()

@app.teardown_appcontext
def close_db(_):
    d = g.pop("db", None)
    if d:
        d.close()

def init_db():
    with app.app_context():
        db().executescript("""
        CREATE TABLE IF NOT EXISTS coffees (id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL, description TEXT, votes INTEGER NOT NULL DEFAULT 0);
        CREATE TABLE IF NOT EXISTS users (id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL, password TEXT NOT NULL, is_admin INTEGER NOT NULL DEFAULT 0);
        CREATE TABLE IF NOT EXISTS ratings (id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL, coffee_id INTEGER NOT NULL, stars INTEGER NOT NULL,
            UNIQUE(user_id, coffee_id));
        CREATE TABLE IF NOT EXISTS reviews (id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL, coffee_id INTEGER NOT NULL, text TEXT NOT NULL,
            created TEXT DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS favorites (user_id INTEGER NOT NULL, coffee_id INTEGER NOT NULL,
            PRIMARY KEY(user_id, coffee_id));
        """)
        if not one("SELECT 1 FROM coffees"):
            db().executemany("INSERT INTO coffees (name, description, votes) VALUES (?,?,?)", SEED)
        if not one("SELECT 1 FROM users WHERE is_admin = 1"):
            db().execute("INSERT OR IGNORE INTO users (username, password, is_admin) VALUES (?,?,1)",
                         ("admin", generate_password_hash("admin123")))
        db().commit()


# ---------- auth ----------
@app.before_request
def load_user():
    uid = session.get("uid")
    g.user = one("SELECT * FROM users WHERE id = ?", (uid,)) if uid else None

def login_required(f):
    @wraps(f)
    def wrapper(*a, **kw):
        if not g.user:
            flash("Please log in first.")
            return redirect(url_for("login"))
        return f(*a, **kw)
    return wrapper

def admin_required(f):
    @wraps(f)
    @login_required
    def wrapper(*a, **kw):
        if not g.user["is_admin"]:
            abort(403)
        return f(*a, **kw)
    return wrapper

def favs():
    if not g.user:
        return set()
    return {r["coffee_id"] for r in q("SELECT coffee_id FROM favorites WHERE user_id = ?", (g.user["id"],))}

def get_coffee(id):
    return one("SELECT * FROM coffees WHERE id = ?", (id,)) or abort(404)

@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        u, p = request.form.get("username", "").strip(), request.form.get("password", "")
        if len(u) < 3 or len(p) < 6:
            flash("Username needs 3+ characters and password 6+.")
        else:
            try:
                run("INSERT INTO users (username, password) VALUES (?,?)", (u, generate_password_hash(p)))
                flash("Account created. Log in to continue.")
                return redirect(url_for("login"))
            except sqlite3.IntegrityError:
                flash("That username is taken.")
    return render_template("register.html")

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        user = one("SELECT * FROM users WHERE username = ?", (request.form.get("username", "").strip(),))
        if user and check_password_hash(user["password"], request.form.get("password", "")):
            session["uid"] = user["id"]
            return redirect(url_for("home"))
        flash("Wrong username or password.")
    return render_template("login.html")

@app.route("/logout", methods=["POST"])
def logout():
    session.clear()
    return redirect(url_for("home"))


# ---------- public pages ----------
@app.route("/")
def home():
    top = q(RATED + " GROUP BY c.id ORDER BY avg DESC, c.votes DESC LIMIT 3")
    return render_template("home.html", coffees=top, favs=favs())

@app.route("/coffees")
def coffees():
    s = request.args.get("q", "").strip()
    rows = q(RATED + " WHERE c.name LIKE ? GROUP BY c.id ORDER BY c.votes DESC, c.name", (f"%{s}%",))
    return render_template("coffees.html", coffees=rows, favs=favs(), search=s)

@app.route("/coffee/<int:id>")
def detail(id):
    c = one(RATED + " WHERE c.id = ? GROUP BY c.id", (id,)) or abort(404)
    reviews = q("""SELECT rv.*, u.username FROM reviews rv JOIN users u ON u.id = rv.user_id
                   WHERE rv.coffee_id = ? ORDER BY rv.id DESC""", (id,))
    return render_template("detail.html", c=c, reviews=reviews, favs=favs())

@app.route("/add", methods=["POST"])
def add():
    name = request.form.get("name", "").strip()
    if name:
        run("INSERT INTO coffees (name, description) VALUES (?,?)",
            (name, request.form.get("description", "").strip()))
        flash(f"{name} added.")
    return redirect(url_for("coffees"))

@app.route("/vote/<int:id>", methods=["POST"])
def vote(id):
    get_coffee(id)
    run("UPDATE coffees SET votes = votes + 1 WHERE id = ?", (id,))
    return redirect(request.referrer or url_for("coffees"))


# ---------- logged-in pages ----------
@app.route("/rate/<int:id>", methods=["GET", "POST"])
@login_required
def rate(id):
    c = get_coffee(id)
    if request.method == "POST":
        stars = request.form.get("stars", type=int, default=0)
        if 1 <= stars <= 5:
            run("""INSERT INTO ratings (user_id, coffee_id, stars) VALUES (?,?,?)
                   ON CONFLICT(user_id, coffee_id) DO UPDATE SET stars = excluded.stars""",
                (g.user["id"], id, stars))
            flash("Rating saved.")
            return redirect(url_for("detail", id=id))
        flash("Pick between 1 and 5 stars.")
    mine = one("SELECT stars FROM ratings WHERE user_id = ? AND coffee_id = ?", (g.user["id"], id))
    return render_template("rate.html", c=c, mine=mine["stars"] if mine else 0)

@app.route("/review/<int:id>", methods=["GET", "POST"])
@login_required
def review(id):
    c = get_coffee(id)
    if request.method == "POST":
        text = request.form.get("text", "").strip()
        if text:
            run("INSERT INTO reviews (user_id, coffee_id, text) VALUES (?,?,?)", (g.user["id"], id, text))
            flash("Review posted.")
            return redirect(url_for("detail", id=id))
        flash("Write something before posting.")
    return render_template("review.html", c=c)

@app.route("/favorite/<int:id>", methods=["POST"])
@login_required
def favorite(id):
    get_coffee(id)
    args = (g.user["id"], id)
    if one("SELECT 1 FROM favorites WHERE user_id = ? AND coffee_id = ?", args):
        run("DELETE FROM favorites WHERE user_id = ? AND coffee_id = ?", args)
    else:
        run("INSERT INTO favorites (user_id, coffee_id) VALUES (?,?)", args)
    return redirect(request.referrer or url_for("favorites"))

@app.route("/favorites")
@login_required
def favorites():
    rows = q(RATED + " JOIN favorites f ON f.coffee_id = c.id AND f.user_id = ? GROUP BY c.id", (g.user["id"],))
    return render_template("favorites.html", coffees=rows, favs=favs())

@app.route("/dashboard")
@login_required
def dashboard():
    uid = g.user["id"]
    count = lambda sql, a=(): one(sql, a)[0]
    stats = {
        "Coffees": count("SELECT COUNT(*) FROM coffees"),
        "Users": count("SELECT COUNT(*) FROM users"),
        "Total votes": count("SELECT COALESCE(SUM(votes), 0) FROM coffees"),
        "Ratings": count("SELECT COUNT(*) FROM ratings"),
        "Reviews": count("SELECT COUNT(*) FROM reviews"),
    }
    mine = {
        "Your ratings": count("SELECT COUNT(*) FROM ratings WHERE user_id = ?", (uid,)),
        "Your reviews": count("SELECT COUNT(*) FROM reviews WHERE user_id = ?", (uid,)),
        "Your favorites": count("SELECT COUNT(*) FROM favorites WHERE user_id = ?", (uid,)),
    }
    top_voted = q("SELECT id, name, votes FROM coffees ORDER BY votes DESC LIMIT 5")
    best = q(RATED + " GROUP BY c.id HAVING n > 0 ORDER BY avg DESC, n DESC LIMIT 5")
    return render_template("dashboard.html", stats=stats, mine=mine, top_voted=top_voted, best=best)


# ---------- admin ----------
@app.route("/admin")
@admin_required
def admin():
    return render_template(
        "admin.html",
        coffees=q("SELECT * FROM coffees ORDER BY name"),
        users=q("SELECT id, username, is_admin FROM users ORDER BY id"),
        reviews=q("""SELECT rv.id, rv.text, u.username, c.name AS coffee FROM reviews rv
                     JOIN users u ON u.id = rv.user_id JOIN coffees c ON c.id = rv.coffee_id
                     ORDER BY rv.id DESC LIMIT 30"""))

@app.route("/admin/coffee", methods=["POST"])
@admin_required
def admin_add():
    name = request.form.get("name", "").strip()
    if name:
        run("INSERT INTO coffees (name, description) VALUES (?,?)", (name, request.form.get("description", "").strip()))
        flash("Coffee added.")
    return redirect(url_for("admin"))

@app.route("/admin/coffee/<int:id>/delete", methods=["POST"])
@admin_required
def admin_delete_coffee(id):
    for t in ("ratings", "reviews", "favorites"):
        run(f"DELETE FROM {t} WHERE coffee_id = ?", (id,))
    run("DELETE FROM coffees WHERE id = ?", (id,))
    flash("Coffee deleted.")
    return redirect(url_for("admin"))

@app.route("/admin/review/<int:id>/delete", methods=["POST"])
@admin_required
def admin_delete_review(id):
    run("DELETE FROM reviews WHERE id = ?", (id,))
    flash("Review deleted.")
    return redirect(url_for("admin"))

@app.route("/admin/user/<int:id>/delete", methods=["POST"])
@admin_required
def admin_delete_user(id):
    if id == g.user["id"]:
        flash("You can't delete your own account.")
    else:
        for t in ("ratings", "reviews", "favorites"):
            run(f"DELETE FROM {t} WHERE user_id = ?", (id,))
        run("DELETE FROM users WHERE id = ?", (id,))
        flash("User deleted.")
    return redirect(url_for("admin"))


if __name__ == "__main__":
    init_db()
    app.run(debug=True)
