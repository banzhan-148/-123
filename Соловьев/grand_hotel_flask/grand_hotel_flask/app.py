"""
Гранд Отель — веб-система управления гостиницей (Flask)
Лабораторная работа 7: авторизация с ролями + бронирование номеров
"""

from __future__ import annotations

import os
import re
import sqlite3
from datetime import datetime, timedelta, date
from functools import wraps

from flask import (
    Flask, render_template, request, redirect, url_for,
    session, flash, g, abort,
)
from werkzeug.security import generate_password_hash, check_password_hash

# ---------------------------------------------------------------------------
# Конфигурация
# ---------------------------------------------------------------------------

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "data", "grand_hotel.db")

app = Flask(__name__)
app.secret_key = "grand-hotel-secret-key-lab7-2026"
app.config["DATABASE"] = DB_PATH

ROLE_ADMIN = "Администратор"
ROLE_USER = "Пользователь"

MSG_INVALID = (
    "Вы ввели неверный логин или пароль. "
    "Пожалуйста проверьте ещё раз введенные данные"
)
MSG_SUCCESS = "Вы успешно авторизовались"
MSG_BLOCKED = "Вы заблокированы. Обратитесь к администратору"
MSG_REQUIRED = "Поля «Логин» и «Пароль» обязательны для заполнения."
MSG_PASSWORD_CHANGED = "Пароль успешно изменён."

DEFAULT_ROOMS = (
    ("101", "Стандарт", 2, 3500),
    ("102", "Стандарт", 2, 3500),
    ("201", "Комфорт", 2, 5200),
    ("202", "Комфорт", 3, 5800),
    ("301", "Люкс", 3, 8900),
    ("302", "Люкс", 4, 9800),
    ("401", "Сюит", 4, 14500),
)

# ---------------------------------------------------------------------------
# База данных
# ---------------------------------------------------------------------------

def get_db() -> sqlite3.Connection:
    if "db" not in g:
        g.db = sqlite3.connect(app.config["DATABASE"])
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


@app.teardown_appcontext
def close_db(_exc=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    db = sqlite3.connect(DB_PATH)
    db.row_factory = sqlite3.Row
    db.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            login TEXT NOT NULL UNIQUE COLLATE NOCASE,
            full_name TEXT NOT NULL,
            role TEXT NOT NULL CHECK (role IN ('Администратор', 'Пользователь')),
            password_hash TEXT NOT NULL,
            is_blocked INTEGER NOT NULL DEFAULT 0,
            failed_attempts INTEGER NOT NULL DEFAULT 0,
            must_change_password INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL,
            last_login TEXT,
            unblocked_at TEXT
        );
        CREATE TABLE IF NOT EXISTS rooms (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            number TEXT NOT NULL UNIQUE,
            room_type TEXT NOT NULL,
            capacity INTEGER NOT NULL,
            price_per_night REAL NOT NULL
        );
        CREATE TABLE IF NOT EXISTS bookings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            room_id INTEGER NOT NULL REFERENCES rooms(id),
            user_id INTEGER NOT NULL REFERENCES users(id),
            guest_name TEXT NOT NULL,
            check_in TEXT NOT NULL,
            check_out TEXT NOT NULL,
            total_cost REAL NOT NULL,
            status TEXT NOT NULL DEFAULT 'Активно',
            created_at TEXT NOT NULL
        );
    """)
    # Пользователи
    count = db.execute("SELECT COUNT(*) AS c FROM users").fetchone()["c"]
    if count == 0:
        now = datetime.now().isoformat(timespec="seconds")
        users = [
            ("admin", "Администратор системы", ROLE_ADMIN,
             generate_password_hash("admin123"), 0, 0, 1, now, None, None),
            ("ivanov", "Иванов Иван Иванович", ROLE_USER,
             generate_password_hash("user123"), 0, 0, 1, now, None, None),
        ]
        db.executemany(
            """INSERT INTO users
               (login, full_name, role, password_hash, is_blocked,
                failed_attempts, must_change_password, created_at,
                last_login, unblocked_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            users,
        )
    # Номера
    count = db.execute("SELECT COUNT(*) AS c FROM rooms").fetchone()["c"]
    if count == 0:
        db.executemany(
            "INSERT INTO rooms (number, room_type, capacity, price_per_night) "
            "VALUES (?, ?, ?, ?)",
            DEFAULT_ROOMS,
        )
    db.commit()
    db.close()


# ---------------------------------------------------------------------------
# Вспомогательные функции
# ---------------------------------------------------------------------------

def get_user_by_login(login: str):
    return get_db().execute(
        "SELECT * FROM users WHERE login = ? COLLATE NOCASE", (login,)
    ).fetchone()


def get_user_by_id(user_id: int):
    return get_db().execute(
        "SELECT * FROM users WHERE id = ?", (user_id,)
    ).fetchone()


def is_inactive_month(user) -> bool:
    """Блокировка, если нет активности > 30 дней (с учётом unblocked_at)."""
    dates = []
    for key in ("created_at", "last_login", "unblocked_at"):
        val = user[key]
        if val:
            try:
                dates.append(datetime.fromisoformat(val))
            except ValueError:
                pass
    if not dates:
        return False
    ref = max(dates)
    return datetime.now() - ref > timedelta(days=30)


def validate_password(password: str) -> str | None:
    if len(password) < 6:
        return "Пароль должен содержать не менее 6 символов."
    if not re.search(r"[A-Za-zА-Яа-я]", password):
        return "Пароль должен содержать хотя бы одну букву."
    if not re.search(r"\d", password):
        return "Пароль должен содержать хотя бы одну цифру."
    return None


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if "user_id" not in session:
            flash("Для доступа необходимо авторизоваться.", "warning")
            return redirect(url_for("login"))
        user = get_user_by_id(session["user_id"])
        if user is None or user["is_blocked"]:
            session.clear()
            flash(MSG_BLOCKED, "error")
            return redirect(url_for("login"))
        if user["must_change_password"] and request.endpoint != "change_password":
            return redirect(url_for("change_password"))
        return view(*args, **kwargs)
    return wrapped


def admin_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if "user_id" not in session:
            flash("Для доступа необходимо авторизоваться.", "warning")
            return redirect(url_for("login"))
        if session.get("role") != ROLE_ADMIN:
            flash("Доступ разрешён только администратору.", "error")
            return redirect(url_for("dashboard"))
        return view(*args, **kwargs)
    return wrapped


def parse_date(value: str) -> date | None:
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except (ValueError, TypeError):
        return None


# ---------------------------------------------------------------------------
# Авторизация
# ---------------------------------------------------------------------------

@app.route("/")
def index():
    if "user_id" in session:
        return redirect(url_for("dashboard"))
    return redirect(url_for("login"))


@app.route("/login", methods=["GET", "POST"])
def login():
    if "user_id" in session:
        return redirect(url_for("dashboard"))

    error = None
    if request.method == "POST":
        login_val = (request.form.get("login") or "").strip()
        password = request.form.get("password") or ""

        if not login_val or not password:
            error = MSG_REQUIRED
        else:
            user = get_user_by_login(login_val)
            db = get_db()
            if user is None:
                error = MSG_INVALID
            elif user["is_blocked"]:
                error = MSG_BLOCKED
            elif is_inactive_month(user):
                db.execute(
                    "UPDATE users SET is_blocked = 1 WHERE id = ?",
                    (user["id"],),
                )
                db.commit()
                error = MSG_BLOCKED
            elif not check_password_hash(user["password_hash"], password):
                attempts = user["failed_attempts"] + 1
                blocked = 1 if attempts >= 3 else 0
                db.execute(
                    "UPDATE users SET failed_attempts = ?, is_blocked = ? WHERE id = ?",
                    (attempts, blocked, user["id"]),
                )
                db.commit()
                error = MSG_BLOCKED if blocked else MSG_INVALID
            else:
                db.execute(
                    """UPDATE users
                       SET failed_attempts = 0,
                           last_login = ?
                       WHERE id = ?""",
                    (datetime.now().isoformat(timespec="seconds"), user["id"]),
                )
                db.commit()
                session.clear()
                session["user_id"] = user["id"]
                session["login"] = user["login"]
                session["role"] = user["role"]
                session["full_name"] = user["full_name"]
                flash(MSG_SUCCESS, "success")
                if user["must_change_password"]:
                    return redirect(url_for("change_password"))
                return redirect(url_for("dashboard"))

    return render_template("login.html", error=error)


@app.route("/change-password", methods=["GET", "POST"])
@login_required
def change_password():
    user = get_user_by_id(session["user_id"])
    error = None
    forced = bool(user["must_change_password"])

    if request.method == "POST":
        current = request.form.get("current_password") or ""
        new_pass = request.form.get("new_password") or ""
        confirm = request.form.get("confirm_password") or ""

        if not current or not new_pass or not confirm:
            error = "Все поля формы обязательны для заполнения."
        elif not check_password_hash(user["password_hash"], current):
            error = "Текущий пароль введён неверно."
        elif new_pass != confirm:
            error = "Новый пароль и подтверждение не совпадают."
        else:
            pwd_err = validate_password(new_pass)
            if pwd_err:
                error = pwd_err
            elif check_password_hash(user["password_hash"], new_pass):
                error = "Новый пароль должен отличаться от текущего."
            else:
                db = get_db()
                db.execute(
                    """UPDATE users
                       SET password_hash = ?, must_change_password = 0
                       WHERE id = ?""",
                    (generate_password_hash(new_pass), user["id"]),
                )
                db.commit()
                flash(MSG_PASSWORD_CHANGED, "success")
                return redirect(url_for("dashboard"))

    return render_template(
        "change_password.html", error=error, forced=forced
    )


@app.route("/logout")
def logout():
    session.clear()
    flash("Вы вышли из системы.", "info")
    return redirect(url_for("login"))


# ---------------------------------------------------------------------------
# Рабочий стол
# ---------------------------------------------------------------------------

@app.route("/dashboard")
@login_required
def dashboard():
    db = get_db()
    rooms_count = db.execute("SELECT COUNT(*) AS c FROM rooms").fetchone()["c"]
    my_bookings = db.execute(
        "SELECT COUNT(*) AS c FROM bookings WHERE user_id = ? AND status = 'Активно'",
        (session["user_id"],),
    ).fetchone()["c"]
    users_count = None
    if session.get("role") == ROLE_ADMIN:
        users_count = db.execute("SELECT COUNT(*) AS c FROM users").fetchone()["c"]
    return render_template(
        "dashboard.html",
        rooms_count=rooms_count,
        my_bookings=my_bookings,
        users_count=users_count,
    )


# ---------------------------------------------------------------------------
# Номера
# ---------------------------------------------------------------------------

@app.route("/rooms")
@login_required
def rooms():
    db = get_db()
    rooms_list = db.execute(
        "SELECT * FROM rooms ORDER BY number"
    ).fetchall()
    return render_template("rooms.html", rooms=rooms_list)


@app.route("/rooms/<int:room_id>/book", methods=["GET", "POST"])
@login_required
def book_room(room_id):
    db = get_db()
    room = db.execute("SELECT * FROM rooms WHERE id = ?", (room_id,)).fetchone()
    if room is None:
        flash("Номер не найден.", "error")
        return redirect(url_for("rooms"))

    error = None
    if request.method == "POST":
        guest_name = (request.form.get("guest_name") or "").strip()
        check_in_s = request.form.get("check_in") or ""
        check_out_s = request.form.get("check_out") or ""

        check_in = parse_date(check_in_s)
        check_out = parse_date(check_out_s)

        if not guest_name:
            error = "Укажите имя гостя."
        elif not check_in or not check_out:
            error = "Укажите даты заезда и выезда в формате ГГГГ-ММ-ДД."
        elif check_out <= check_in:
            error = "Дата выезда должна быть позже даты заезда."
        elif check_in < date.today():
            error = "Дата заезда не может быть в прошлом."
        else:
            # Проверка пересечений
            overlap = db.execute(
                """SELECT COUNT(*) AS c FROM bookings
                   WHERE room_id = ? AND status = 'Активно'
                     AND check_in < ? AND check_out > ?""",
                (room_id, check_out_s, check_in_s),
            ).fetchone()["c"]
            if overlap:
                error = "Номер занят на выбранные даты. Выберите другие даты."
            else:
                nights = (check_out - check_in).days
                total = nights * float(room["price_per_night"])
                # Скидка: от 7 ночей — 10%
                discount = 10 if nights >= 7 else 0
                total = total * (1 - discount / 100)
                db.execute(
                    """INSERT INTO bookings
                       (room_id, user_id, guest_name, check_in, check_out,
                        total_cost, status, created_at)
                       VALUES (?, ?, ?, ?, ?, ?, 'Активно', ?)""",
                    (
                        room_id, session["user_id"], guest_name,
                        check_in_s, check_out_s, round(total, 2),
                        datetime.now().isoformat(timespec="seconds"),
                    ),
                )
                db.commit()
                flash(
                    f"Бронирование создано. Ночей: {nights}, "
                    f"сумма: {total:,.0f} ₽"
                    + (f" (скидка {discount}%)" if discount else ""),
                    "success",
                )
                return redirect(url_for("bookings"))

    return render_template("book_room.html", room=room, error=error)


# ---------------------------------------------------------------------------
# Бронирования
# ---------------------------------------------------------------------------

@app.route("/bookings")
@login_required
def bookings():
    db = get_db()
    if session.get("role") == ROLE_ADMIN:
        rows = db.execute(
            """SELECT b.*, r.number AS room_number, r.room_type,
                      u.login AS user_login
               FROM bookings b
               JOIN rooms r ON r.id = b.room_id
               JOIN users u ON u.id = b.user_id
               ORDER BY b.created_at DESC"""
        ).fetchall()
    else:
        rows = db.execute(
            """SELECT b.*, r.number AS room_number, r.room_type,
                      u.login AS user_login
               FROM bookings b
               JOIN rooms r ON r.id = b.room_id
               JOIN users u ON u.id = b.user_id
               WHERE b.user_id = ?
               ORDER BY b.created_at DESC""",
            (session["user_id"],),
        ).fetchall()
    return render_template("bookings.html", bookings=rows)


@app.route("/bookings/<int:booking_id>/cancel", methods=["POST"])
@login_required
def cancel_booking(booking_id):
    db = get_db()
    booking = db.execute(
        "SELECT * FROM bookings WHERE id = ?", (booking_id,)
    ).fetchone()
    if booking is None:
        flash("Бронирование не найдено.", "error")
        return redirect(url_for("bookings"))
    if session.get("role") != ROLE_ADMIN and booking["user_id"] != session["user_id"]:
        flash("Нельзя отменить чужое бронирование.", "error")
        return redirect(url_for("bookings"))
    if booking["status"] != "Активно":
        flash("Бронирование уже отменено.", "warning")
        return redirect(url_for("bookings"))
    db.execute(
        "UPDATE bookings SET status = 'Отменено' WHERE id = ?",
        (booking_id,),
    )
    db.commit()
    flash("Бронирование отменено.", "success")
    return redirect(url_for("bookings"))


# ---------------------------------------------------------------------------
# Администрирование пользователей
# ---------------------------------------------------------------------------

@app.route("/admin/users")
@admin_required
def admin_users():
    users = get_db().execute(
        "SELECT * FROM users ORDER BY role, login"
    ).fetchall()
    return render_template("admin_users.html", users=users)


@app.route("/admin/users/add", methods=["GET", "POST"])
@admin_required
def admin_add_user():
    error = None
    if request.method == "POST":
        login_val = (request.form.get("login") or "").strip()
        password = request.form.get("password") or ""
        role = request.form.get("role") or ROLE_USER
        full_name = (request.form.get("full_name") or "").strip()

        if not login_val or not password or not full_name:
            error = "Все поля обязательны для заполнения."
        elif role not in (ROLE_ADMIN, ROLE_USER):
            error = "Недопустимая роль."
        elif get_user_by_login(login_val) is not None:
            error = f"Пользователь с логином «{login_val}» уже существует."
        else:
            pwd_err = validate_password(password)
            if pwd_err:
                error = pwd_err
            else:
                db = get_db()
                db.execute(
                    """INSERT INTO users
                       (login, full_name, role, password_hash, is_blocked,
                        failed_attempts, must_change_password, created_at,
                        last_login, unblocked_at)
                       VALUES (?, ?, ?, ?, 0, 0, 1, ?, NULL, NULL)""",
                    (
                        login_val, full_name, role,
                        generate_password_hash(password),
                        datetime.now().isoformat(timespec="seconds"),
                    ),
                )
                db.commit()
                flash(f"Пользователь «{login_val}» успешно добавлен.", "success")
                return redirect(url_for("admin_users"))

    return render_template("admin_user_form.html", mode="add", error=error, user=None)


@app.route("/admin/users/<int:user_id>/edit", methods=["GET", "POST"])
@admin_required
def admin_edit_user(user_id):
    user = get_user_by_id(user_id)
    if user is None:
        flash("Пользователь не найден.", "error")
        return redirect(url_for("admin_users"))

    error = None
    if request.method == "POST":
        full_name = (request.form.get("full_name") or "").strip()
        role = request.form.get("role") or user["role"]
        is_blocked = 1 if request.form.get("is_blocked") == "1" else 0
        new_password = request.form.get("new_password") or ""
        reset_attempts = request.form.get("reset_attempts") == "1"
        must_change = 1 if request.form.get("must_change_password") == "1" else 0

        if not full_name:
            error = "ФИО обязательно для заполнения."
        elif role not in (ROLE_ADMIN, ROLE_USER):
            error = "Недопустимая роль."
        else:
            db = get_db()
            # Разблокировка
            unblocked_at = user["unblocked_at"]
            if user["is_blocked"] and not is_blocked:
                unblocked_at = datetime.now().isoformat(timespec="seconds")
            failed = 0 if (reset_attempts or not is_blocked) else user["failed_attempts"]

            if new_password:
                pwd_err = validate_password(new_password)
                if pwd_err:
                    error = pwd_err
                else:
                    db.execute(
                        """UPDATE users
                           SET full_name=?, role=?, is_blocked=?,
                               password_hash=?, must_change_password=?,
                               failed_attempts=?, unblocked_at=?
                           WHERE id=?""",
                        (
                            full_name, role, is_blocked,
                            generate_password_hash(new_password),
                            must_change, failed, unblocked_at, user_id,
                        ),
                    )
                    db.commit()
                    flash("Данные пользователя обновлены.", "success")
                    return redirect(url_for("admin_users"))
            else:
                db.execute(
                    """UPDATE users
                       SET full_name=?, role=?, is_blocked=?,
                           must_change_password=?, failed_attempts=?,
                           unblocked_at=?
                       WHERE id=?""",
                    (
                        full_name, role, is_blocked, must_change,
                        failed, unblocked_at, user_id,
                    ),
                )
                db.commit()
                flash("Данные пользователя обновлены.", "success")
                return redirect(url_for("admin_users"))

    return render_template(
        "admin_user_form.html", mode="edit", error=error, user=user
    )


@app.route("/admin/users/<int:user_id>/unblock", methods=["POST"])
@admin_required
def admin_unblock_user(user_id):
    user = get_user_by_id(user_id)
    if user is None:
        flash("Пользователь не найден.", "error")
    else:
        db = get_db()
        db.execute(
            """UPDATE users
               SET is_blocked = 0, failed_attempts = 0,
                   unblocked_at = ?
               WHERE id = ?""",
            (datetime.now().isoformat(timespec="seconds"), user_id),
        )
        db.commit()
        flash(f"Учётная запись «{user['login']}» разблокирована.", "success")
    return redirect(url_for("admin_users"))


# ---------------------------------------------------------------------------
# Запуск
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    init_db()
    print("БД:", DB_PATH)
    print("Учётные записи: admin/admin123  |  ivanov/user123")
    print("Сервер: http://127.0.0.1:5050")
    app.run(host="0.0.0.0", port=5050, debug=True)
