"""
«Смаколик» — інформаційний веб-ресурс кулінарних рецептів.
Курсова робота з дисципліни «WEB-програмування та WEB-дизайн».

Стек: Python 3, Flask, Jinja2, SQLite, HTML5, CSS3, JavaScript.
"""
import os
import sqlite3
from functools import wraps

from flask import (Flask, render_template, request, redirect, url_for,
                   session, flash, g, abort)
from werkzeug.security import generate_password_hash, check_password_hash

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATABASE = os.path.join(BASE_DIR, "smakolyk.db")

app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "smakolyk-dev-secret-key")


# ---------------------------------------------------------------------------
# Робота з базою даних
# ---------------------------------------------------------------------------
def get_db():
    """Повертає з'єднання з БД для поточного запиту."""
    if "db" not in g:
        g.db = sqlite3.connect(DATABASE)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
        # LIKE в SQLite не враховує регістр лише для латиниці,
        # тому для пошуку кирилицею реєструємо власну функцію
        g.db.create_function("py_lower", 1, lambda s: s.lower() if s else s)
    return g.db


@app.teardown_appcontext
def close_db(exception=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    """Створює таблиці та заповнює БД початковими даними."""
    db = sqlite3.connect(DATABASE)
    with open(os.path.join(BASE_DIR, "schema.sql"), encoding="utf-8") as f:
        db.executescript(f.read())
    # Адміністратор та демонстраційні користувачі
    users = [
        ("admin", "admin@smakolyk.ua", "admin123", 1),
        ("olena", "olena@example.com", "olena123", 0),
        ("andrii", "andrii@example.com", "andrii123", 0),
    ]
    for username, email, password, is_admin in users:
        db.execute(
            "INSERT INTO users (username, email, password_hash, is_admin) VALUES (?, ?, ?, ?)",
            (username, email, generate_password_hash(password), is_admin),
        )
    with open(os.path.join(BASE_DIR, "seed.sql"), encoding="utf-8") as f:
        db.executescript(f.read())
    db.commit()
    db.close()


@app.cli.command("init-db")
def init_db_command():
    """flask --app app init-db"""
    init_db()
    print("Базу даних створено.")


# ---------------------------------------------------------------------------
# Допоміжні функції та декоратори
# ---------------------------------------------------------------------------
@app.before_request
def load_user():
    user_id = session.get("user_id")
    g.user = None
    if user_id is not None:
        g.user = get_db().execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()


@app.context_processor
def inject_categories():
    categories = get_db().execute("SELECT * FROM categories ORDER BY id").fetchall()
    return {"all_categories": categories}


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if g.user is None:
            flash("Увійдіть до облікового запису, щоб продовжити.", "warning")
            return redirect(url_for("login", next=request.path))
        return view(*args, **kwargs)
    return wrapped


def admin_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if g.user is None or not g.user["is_admin"]:
            abort(403)
        return view(*args, **kwargs)
    return wrapped


RECIPE_LIST_SQL = """
    SELECT r.*, c.name AS category_name, c.slug AS category_slug,
           ROUND(AVG(rv.rating), 1) AS avg_rating, COUNT(rv.id) AS reviews_count
    FROM recipes r
    JOIN categories c ON c.id = r.category_id
    LEFT JOIN reviews rv ON rv.recipe_id = r.id
"""


# ---------------------------------------------------------------------------
# Публічна частина
# ---------------------------------------------------------------------------
@app.route("/")
def index():
    q = request.args.get("q", "").strip()
    if q:
        recipes = get_db().execute(
            RECIPE_LIST_SQL + " WHERE py_lower(r.title) LIKE ? OR py_lower(r.ingredients) LIKE ?"
            " GROUP BY r.id ORDER BY r.created_at DESC",
            (f"%{q.lower()}%", f"%{q.lower()}%"),
        ).fetchall()
    else:
        recipes = get_db().execute(
            RECIPE_LIST_SQL + " GROUP BY r.id ORDER BY r.created_at DESC LIMIT 6"
        ).fetchall()
    popular = get_db().execute(
        RECIPE_LIST_SQL + " GROUP BY r.id HAVING reviews_count > 0"
        " ORDER BY avg_rating DESC, reviews_count DESC LIMIT 3"
    ).fetchall()
    return render_template("index.html", recipes=recipes, popular=popular, q=q)


@app.route("/category/<slug>")
def category(slug):
    db = get_db()
    cat = db.execute("SELECT * FROM categories WHERE slug = ?", (slug,)).fetchone()
    if cat is None:
        abort(404)
    difficulty = request.args.get("difficulty", "")
    sql = RECIPE_LIST_SQL + " WHERE r.category_id = ?"
    params = [cat["id"]]
    if difficulty in ("Легко", "Середньо", "Складно"):
        sql += " AND r.difficulty = ?"
        params.append(difficulty)
    recipes = db.execute(sql + " GROUP BY r.id ORDER BY r.title", params).fetchall()
    return render_template("category.html", category=cat, recipes=recipes,
                           difficulty=difficulty)


@app.route("/recipe/<int:recipe_id>", methods=["GET", "POST"])
def recipe(recipe_id):
    db = get_db()
    item = db.execute(
        RECIPE_LIST_SQL + " WHERE r.id = ? GROUP BY r.id", (recipe_id,)
    ).fetchone()
    if item is None:
        abort(404)

    if request.method == "POST":
        if g.user is None:
            flash("Щоб залишити відгук, увійдіть до облікового запису.", "warning")
            return redirect(url_for("login", next=request.path))
        text = request.form.get("text", "").strip()
        try:
            rating = int(request.form.get("rating", 0))
        except ValueError:
            rating = 0
        if not text or not 1 <= rating <= 5:
            flash("Вкажіть оцінку від 1 до 5 та напишіть текст відгуку.", "error")
        else:
            db.execute(
                "INSERT INTO reviews (recipe_id, user_id, rating, text) VALUES (?, ?, ?, ?)",
                (recipe_id, g.user["id"], rating, text),
            )
            db.commit()
            flash("Дякуємо! Ваш відгук додано.", "success")
        return redirect(url_for("recipe", recipe_id=recipe_id) + "#reviews")

    reviews = db.execute(
        "SELECT rv.*, u.username FROM reviews rv JOIN users u ON u.id = rv.user_id"
        " WHERE rv.recipe_id = ? ORDER BY rv.created_at DESC",
        (recipe_id,),
    ).fetchall()
    ingredients = [s.strip() for s in item["ingredients"].splitlines() if s.strip()]
    steps = [s.strip() for s in item["steps"].splitlines() if s.strip()]
    return render_template("recipe.html", recipe=item, reviews=reviews,
                           ingredients=ingredients, steps=steps)


# ---------------------------------------------------------------------------
# Реєстрація та авторизація
# ---------------------------------------------------------------------------
@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        password2 = request.form.get("password2", "")
        db = get_db()
        error = None
        if len(username) < 3:
            error = "Ім'я користувача має містити щонайменше 3 символи."
        elif "@" not in email:
            error = "Вкажіть коректну електронну адресу."
        elif len(password) < 6:
            error = "Пароль має містити щонайменше 6 символів."
        elif password != password2:
            error = "Паролі не збігаються."
        elif db.execute("SELECT id FROM users WHERE username = ? OR email = ?",
                        (username, email)).fetchone():
            error = "Користувач з таким ім'ям або email вже існує."
        if error:
            flash(error, "error")
        else:
            db.execute(
                "INSERT INTO users (username, email, password_hash) VALUES (?, ?, ?)",
                (username, email, generate_password_hash(password)),
            )
            db.commit()
            flash("Реєстрація успішна! Тепер увійдіть до облікового запису.", "success")
            return redirect(url_for("login"))
    return render_template("register.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        user = get_db().execute("SELECT * FROM users WHERE username = ?",
                                (username,)).fetchone()
        if user is None or not check_password_hash(user["password_hash"], password):
            flash("Неправильне ім'я користувача або пароль.", "error")
        else:
            session.clear()
            session["user_id"] = user["id"]
            flash(f"Вітаємо, {user['username']}!", "success")
            next_url = request.args.get("next", "")
            if next_url.startswith("/") and not next_url.startswith("//"):
                return redirect(next_url)
            return redirect(url_for("index"))
    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    flash("Ви вийшли з облікового запису.", "success")
    return redirect(url_for("index"))


# ---------------------------------------------------------------------------
# Адміністративна панель
# ---------------------------------------------------------------------------
@app.route("/admin")
@admin_required
def admin_dashboard():
    db = get_db()
    recipes = db.execute(RECIPE_LIST_SQL + " GROUP BY r.id ORDER BY r.id DESC").fetchall()
    reviews = db.execute(
        "SELECT rv.*, u.username, r.title AS recipe_title FROM reviews rv"
        " JOIN users u ON u.id = rv.user_id JOIN recipes r ON r.id = rv.recipe_id"
        " ORDER BY rv.created_at DESC"
    ).fetchall()
    stats = {
        "recipes": db.execute("SELECT COUNT(*) FROM recipes").fetchone()[0],
        "users": db.execute("SELECT COUNT(*) FROM users").fetchone()[0],
        "reviews": db.execute("SELECT COUNT(*) FROM reviews").fetchone()[0],
    }
    return render_template("admin/dashboard.html", recipes=recipes,
                           reviews=reviews, stats=stats)


def recipe_form_data():
    f = request.form
    data = {
        "title": f.get("title", "").strip(),
        "category_id": f.get("category_id", type=int),
        "description": f.get("description", "").strip(),
        "ingredients": f.get("ingredients", "").strip(),
        "steps": f.get("steps", "").strip(),
        "cook_time": f.get("cook_time", type=int) or 0,
        "servings": f.get("servings", type=int) or 1,
        "difficulty": f.get("difficulty", "Легко"),
        "image": f.get("image", "").strip() or "default.svg",
    }
    errors = []
    if not data["title"]:
        errors.append("Вкажіть назву рецепта.")
    if not data["category_id"]:
        errors.append("Оберіть категорію.")
    if not data["ingredients"] or not data["steps"]:
        errors.append("Заповніть інгредієнти та кроки приготування.")
    return data, errors


@app.route("/admin/recipe/new", methods=["GET", "POST"])
@admin_required
def admin_recipe_new():
    if request.method == "POST":
        data, errors = recipe_form_data()
        if errors:
            for e in errors:
                flash(e, "error")
            return render_template("admin/recipe_form.html", recipe=data, is_new=True)
        db = get_db()
        db.execute(
            "INSERT INTO recipes (title, category_id, description, ingredients, steps,"
            " cook_time, servings, difficulty, image)"
            " VALUES (:title, :category_id, :description, :ingredients, :steps,"
            " :cook_time, :servings, :difficulty, :image)", data)
        db.commit()
        flash("Рецепт додано.", "success")
        return redirect(url_for("admin_dashboard"))
    return render_template("admin/recipe_form.html", recipe=None, is_new=True)


@app.route("/admin/recipe/<int:recipe_id>/edit", methods=["GET", "POST"])
@admin_required
def admin_recipe_edit(recipe_id):
    db = get_db()
    item = db.execute("SELECT * FROM recipes WHERE id = ?", (recipe_id,)).fetchone()
    if item is None:
        abort(404)
    if request.method == "POST":
        data, errors = recipe_form_data()
        if errors:
            for e in errors:
                flash(e, "error")
            return render_template("admin/recipe_form.html", recipe=data, is_new=False)
        data["id"] = recipe_id
        db.execute(
            "UPDATE recipes SET title=:title, category_id=:category_id,"
            " description=:description, ingredients=:ingredients, steps=:steps,"
            " cook_time=:cook_time, servings=:servings, difficulty=:difficulty,"
            " image=:image WHERE id=:id", data)
        db.commit()
        flash("Зміни збережено.", "success")
        return redirect(url_for("admin_dashboard"))
    return render_template("admin/recipe_form.html", recipe=item, is_new=False)


@app.route("/admin/recipe/<int:recipe_id>/delete", methods=["POST"])
@admin_required
def admin_recipe_delete(recipe_id):
    db = get_db()
    db.execute("DELETE FROM recipes WHERE id = ?", (recipe_id,))
    db.commit()
    flash("Рецепт видалено.", "success")
    return redirect(url_for("admin_dashboard"))


@app.route("/admin/review/<int:review_id>/delete", methods=["POST"])
@admin_required
def admin_review_delete(review_id):
    db = get_db()
    db.execute("DELETE FROM reviews WHERE id = ?", (review_id,))
    db.commit()
    flash("Відгук видалено.", "success")
    return redirect(url_for("admin_dashboard") + "#reviews")


# ---------------------------------------------------------------------------
# Сторінки помилок
# ---------------------------------------------------------------------------
@app.errorhandler(403)
def forbidden(e):
    return render_template("error.html", code=403,
                           message="Доступ заборонено. Ця сторінка лише для адміністратора."), 403


@app.errorhandler(404)
def not_found(e):
    return render_template("error.html", code=404,
                           message="Сторінку не знайдено."), 404


if __name__ == "__main__":
    if not os.path.exists(DATABASE):
        init_db()
    app.run(debug=True)
