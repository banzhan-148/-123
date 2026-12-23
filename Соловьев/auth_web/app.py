import random, secrets
from flask import Flask, abort, flash, redirect, render_template_string, request, send_file, session, url_for
import db

app = Flask(__name__)
app.secret_key = secrets.token_hex(32)
db.init()

PAGE = """<!doctype html><html lang="ru"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>{{title}}</title>
<style>
body{font-family:sans-serif;max-width:760px;margin:24px auto;padding:0 12px}
input,select,button{padding:7px;margin:3px}
.msg{border:2px solid;padding:10px;border-radius:6px;margin-bottom:8px}
.error{color:#b00020}.warning{color:#8a5a00}.info{color:#05527a}
.puzzle{display:grid;grid-template-columns:150px 150px}
.puzzle img{width:150px;height:150px;background:#fff;outline:1px solid #ddd;cursor:pointer}
.puzzle img.on{outline:3px solid #2d7ec0}
</style>
<h1>{{title}}</h1>
{% for kind, text in get_flashed_messages(with_categories=true) %}
<div class="msg {{kind}}"><b>{{ {'error':'⛔ Ошибка','warning':'⚠️ Предупреждение','info':'ℹ️ Информация'}[kind] }}</b><br>{{text}}</div>
{% endfor %}
"""

AUTH = PAGE + """
<form method="post">
<input type="hidden" name="token" value="{{session.token}}">
<input name="login" placeholder="Логин *" required><br>
<input name="password" type="password" placeholder="Пароль *" required>
<p>Соберите картинку: нажмите два фрагмента, чтобы поменять их местами.</p>
<div class="puzzle">{% for i in range(4) %}<img src="/tile/{{i}}?v={{nonce}}" data-i="{{i}}" alt="фрагмент">{% endfor %}</div>
<input type="hidden" name="order" id="order" value="0123">
<button>{{button}}</button> <a href="{{link}}">{{link_text}}</a>
</form>
<script>
const box = document.querySelector('.puzzle'); let first = null;
box.onclick = e => {
  const img = e.target.closest('img'); if (!img) return;
  if (!first) { first = img; img.classList.add('on'); return; }
  const mark = document.createTextNode('');
  first.replaceWith(mark); img.replaceWith(first); mark.replaceWith(img);
  first.classList.remove('on'); first = null;
  document.getElementById('order').value = [...box.children].map(x => x.dataset.i).join('');
};
</script>"""

DESK = PAGE + """
<p><a href="/logout">Выйти</a></p>
{% if user[2] != admin %}<p>Добро пожаловать!</p>{% else %}
<form><input name="q" value="{{q}}" placeholder="Поиск по логину"><button>Найти</button></form>
{% if not rows %}<p class="msg info">ℹ️ Пользователи не найдены. Измените строку поиска.</p>{% endif %}
<h3>Пользователи</h3>
{% for id, login, role, blocked in rows + [(0, '', 'Пользователь', 0)] %}
{% if id == 0 %}<h3>Новый пользователь</h3>{% endif %}
<form method="post" action="/save">
<input type="hidden" name="token" value="{{session.token}}"><input type="hidden" name="id" value="{{id}}">
<input name="login" value="{{login}}" placeholder="Логин" required>
<input name="password" type="password" placeholder="{{'Новый пароль' if id else 'Пароль'}}" {{'' if id else 'required'}}>
<select name="role">{% for r in roles %}<option {{'selected' if r == role}}>{{r}}</option>{% endfor %}</select>
<label><input type="checkbox" name="blocked" {{'checked' if blocked}}>Заблокирован</label>
<button>{{'Сохранить' if id else 'Добавить'}}</button>
</form>{% endfor %}{% endif %}"""

@app.before_request
def protect():
    session.setdefault("token", secrets.token_hex(16))
    if request.method == "POST" and request.form.get("token") != session["token"]:
        abort(400)  # защита от подделки запросов

@app.route("/tile/<int:i>")
def tile(i):
    perm = session.get("perm")
    if perm is None or i > 3:
        abort(404)
    response = send_file(db.BASE / "captcha" / f"{perm[i] + 1}.png")
    response.headers["Cache-Control"] = "no-store"
    return response

def solved():
    """Проверка пазла на сервере; каждый вариант действует один раз."""
    perm, order = session.pop("perm", None), request.form.get("order", "")
    if not perm or sorted(order) != list("0123"):
        return False
    return [perm[int(i)] for i in order] == [0, 1, 2, 3]

def auth_page(**kwargs):
    perm = [0, 1, 2, 3]
    while perm == [0, 1, 2, 3]:
        random.shuffle(perm)
    session["perm"] = perm
    return render_template_string(AUTH, nonce=secrets.token_hex(4), **kwargs)

def say(kind, text, to):
    flash(text, kind)
    return redirect(url_for(to))

@app.route("/", methods=["GET", "POST"])
def login():
    if request.method == "GET":
        return auth_page(title="Авторизация", button="Войти", link="/register", link_text="Регистрация")
    name, password = request.form.get("login", "").strip(), request.form.get("password", "")
    if not name or not password:
        return say("warning", "Заполните поля «Логин» и «Пароль».", "login")
    user, ok = db.find(name), solved()
    blocked = "Вы заблокированы. Обратитесь к администратору"
    if user and user[4]:
        return say("error", blocked, "login")
    if user and ok and db.check_password(password, user[1]):
        db.query("UPDATE users SET failed = 0 WHERE id = ?", user[0])
        session["user"] = name
        return say("info", "Вы успешно авторизовались", "desktop")
    if user and db.fail(user[0]):
        return say("error", blocked, "login")
    if not ok:
        return say("error", "Пазл собран неверно. Соберите картинку заново и повторите вход.", "login")
    return say("error", "Вы ввели неверный логин или пароль. Пожалуйста проверьте ещё раз введенные данные", "login")

@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "GET":
        return auth_page(title="Регистрация", button="Зарегистрироваться", link="/", link_text="Назад ко входу")
    name, password = request.form.get("login", "").strip(), request.form.get("password", "")
    if not name or not password:
        return say("warning", "Заполните поля «Логин» и «Пароль».", "register")
    if not solved():
        return say("error", "Пазл собран неверно. Соберите картинку заново.", "register")
    if db.find(name):
        return say("warning", "Пользователь с таким логином уже существует. Введите другой логин.", "register")
    db.add(name, password)
    return say("info", "Регистрация прошла успешно. Теперь войдите в систему.", "login")

def current():
    user = db.find(session.get("user", ""))
    return user if user and not user[4] else None

@app.route("/desktop")
def desktop():
    user, q = current(), request.args.get("q", "").strip()
    if not user:
        return redirect("/")
    rows = []
    if user[2] == db.ADMIN:
        rows = [r for r in db.query("SELECT id, login, role, blocked FROM users ORDER BY login") if q.lower() in r[1].lower()]
    return render_template_string(DESK, title="Рабочий стол: " + session["user"], user=user, admin=db.ADMIN,
                                  roles=(db.USER, db.ADMIN), rows=rows, q=q)

@app.post("/save")
def save():
    user = current()
    if not user or user[2] != db.ADMIN:
        abort(403)
    f = request.form
    uid, name, password = f.get("id", 0, type=int), f.get("login", "").strip(), f.get("password", "")
    role, blocked = f.get("role"), int("blocked" in f)
    found = db.find(name)
    if not name or (not uid and not password) or role not in (db.USER, db.ADMIN):
        return say("warning", "Заполните логин, пароль и роль.", "desktop")
    if found and found[0] != uid:
        return say("warning", "Пользователь с таким логином уже существует.", "desktop")
    if uid == user[0] and (blocked or role != db.ADMIN):
        return say("warning", "Нельзя заблокировать себя или снять с себя роль администратора.", "desktop")
    if not uid:
        db.add(name, password, role)
        uid = db.find(name)[0]
    db.query("UPDATE users SET login = ?, role = ?, blocked = ?, failed = 0 WHERE id = ?", name, role, blocked, uid)
    if password:
        db.query("UPDATE users SET password_hash = ? WHERE id = ?", db.hash_password(password), uid)
    if uid == user[0]:
        session["user"] = name
    return say("info", "Данные сохранены.", "desktop")

@app.route("/logout")
def logout():
    session.clear()
    return redirect("/")

@app.errorhandler(Exception)
def on_error(error):
    code = getattr(error, "code", 500)
    return f"<meta charset='utf-8'><h2>⛔ Ошибка {code}</h2><p>Обновите страницу и повторите действие.</p><a href='/'>На главную</a>", code

if __name__ == "__main__":
    app.run()
