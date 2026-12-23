import hashlib, os, sqlite3
from pathlib import Path

BASE = Path(__file__).parent
ADMIN, USER = "Администратор", "Пользователь"

def query(sql, *args):
    con = sqlite3.connect(BASE / "users.db")
    try:
        with con:  # фиксация или откат транзакции
            return con.execute(sql, args).fetchall()
    finally:
        con.close()

def hash_password(password, salt=None):
    salt = salt or os.urandom(16)
    return salt.hex() + ":" + hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 100_000).hex()

def check_password(password, stored):
    return hash_password(password, bytes.fromhex(stored.split(":")[0])) == stored

def find(login):
    rows = query("SELECT id, password_hash, role, failed, blocked FROM users WHERE login = ?", login)
    return rows[0] if rows else None

def add(login, password, role=USER):
    query("INSERT INTO users (login, password_hash, role) VALUES (?, ?, ?)", login, hash_password(password), role)

def fail(user_id):
    """Считает неудачную попытку; на третьей подряд блокирует."""
    query("UPDATE users SET failed = failed + 1, blocked = (failed + 1 >= 3) WHERE id = ?", user_id)
    return bool(query("SELECT blocked FROM users WHERE id = ?", user_id)[0][0])

def init():
    query((BASE / "schema.sql").read_text(encoding="utf-8"))
    if not query("SELECT 1 FROM users"):
        add("admin", "admin", ADMIN)
