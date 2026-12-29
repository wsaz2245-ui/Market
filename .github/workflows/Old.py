import json, re, time, random, sqlite3, smtplib, ssl
import urllib.request
from email.message import EmailMessage

TOKEN = "9226659820:AAE63ahDwI-15GiLWZuWuZhY25UTavPLbOY"          # от BotFather
ADMIN_ID =  8860089873            # твой ID: напиши боту /id
MAIL = ""                # твоя почта gmail
MAIL_PASS = ""           # пароль приложения (не обычный!)

CATS = ["PUBG Mobile", "Roblox", "Counter-Strike", "Brawl Stars", "Другое"]
BAD = re.compile(r"(ху[йяеё]|пизд|бля|[её]ба|сук[аи]|мудак|fuck|shit)", re.I)

db = sqlite3.connect("market.db")
db.executescript("""
create table if not exists users(id integer primary key, phone text, email text, deal integer);
create table if not exists items(id integer primary key, seller int, cat text, photo text, price int, info text, status text);
create table if not exists deals(id integer primary key, item int, buyer int, seller int, status text);
create table if not exists reviews(deal int primary key, seller int, stars int, text text);
""")
state = {}

def q(sql, *a):
    cur = db.execute(sql, a)
    db.commit()
    return cur

def one(sql, *a):
    return db.execute(sql, a).fetchone()

def api(method, **data):
    req = urllib.request.Request(
        f"https://api.telegram.org/bot{TOKEN}/{method}",
        json.dumps(data).encode(), {"Content-Type": "application/json"})
    try:
        return json.load(urllib.request.urlopen(req, timeout=60))["result"]
    except Exception as e:
        print(method, "ошибка:", e)

def btn(text, data, style=None):
    b = {"text": text, "callback_data": data}
    if style:
        b["style"] = style
    return b

def say(uid, text, rows=None, kb=None):
    extra = {}
    if rows:
        extra["reply_markup"] = {"inline_keyboard": rows}
    if kb:
        extra["reply_markup"] = kb
    api("sendMessage", chat_id=uid, text=text, **extra)

def menu(uid):
    say(uid, "Главное меню", kb={"resize_keyboard": True, "keyboard": [
        [{"text": "🛒 Купить"}, {"text": "💰 Продать"}]]})

def ask_phone(uid):
    say(uid, "Регистрация. Нажми кнопку и отправь свой номер.",
        kb={"resize_keyboard": True, "keyboard": [
            [{"text": "📱 Отправить мой номер", "request_contact": True}]]})

def send_code(email, code):
    m = EmailMessage()
    m["Subject"], m["From"], m["To"] = "Код регистрации", MAIL, email
    m.set_content(f"Твой код: {code}")
    with smtplib.SMTP_SSL("smtp.gmail.com", 465, context=ssl.create_default_context(), timeout=20) as s:
        s.login(MAIL, MAIL_PASS)
        s.send_message(m)

def show(uid, item, rows):
    i, seller, cat, photo, price, info, status = item
    r = one("select round(avg(stars),1), count(*) from reviews where seller=?", seller)
    rating = f"⭐ {r[0]} ({r[1]})" if r[1] else "нет отзывов"
    text = f"{cat}\n{info}\nЦена: {price} ₽\nПродавец: {rating}"
    if photo:
        api("sendPhoto", chat_id=uid, photo=photo, caption=text, reply_markup={"inline_keyboard": rows})
    else:
        say(uid, text, rows)

def on_message(m):
    uid = m["chat"]["id"]
    text = m.get("text", "")
    if m["chat"]["type"] != "private":
        return
    if text == "/id":
        return say(uid, f"Твой ID: {uid}")
    q("insert or ignore into users(id) values(?)", uid)
    phone, email, deal = one("select phone, email, deal from users where id=?", uid)
    st = state.get(uid, {})

    if "contact" in m:
        c = m["contact"]
        if c.get("user_id") != uid:
            return say(uid, "Нужен именно твой номер, по кнопке.")
        q("update users set phone=? where id=?", c["phone_number"], uid)
        state[uid] = {"step": "email"}
        return say(uid, "Номер принят. Теперь напиши свою почту.", kb={"remove_keyboard": True})
    if not phone:
        return ask_phone(uid)

    if not email:
        if st.get("step") == "code":
            if text.strip() == st["code"]:
                q("update users set email=? where id=?", st["email"], uid)
                state.pop(uid)
                return menu(uid)
            st["tries"] -= 1
            if st["tries"] < 1:
                state[uid] = {"step": "email"}
                return say(uid, "Много ошибок. Напиши почту заново.")
            return say(uid, "Неверный код.")
        mail = text.strip()
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[a-zA-Z]{2,}", mail):
            state[uid] = {"step": "email"}
            return say(uid, "Напиши свою почту.")
        if time.time() - st.get("sent", 0) < 60:
            return say(uid, "Подожди минуту.")
        code = str(random.SystemRandom().randint(100000, 999999))
        try:
            send_code(mail, code)
        except Exception as e:
            print("почта:", e)
            return say(uid, "Не получилось отправить письмо. Попробуй позже.")
        state[uid] = {"step": "code", "code": code, "email": mail, "tries": 3, "sent": time.time()}
        return say(uid, "Отправил код на почту. Напиши его сюда.")

    if deal:
        d = one("select buyer, seller from deals where id=?", deal)
        other = d[1] if uid == d[0] else d[0]
        who = "Покупатель" if uid == d[0] else "Продавец"
        for chat in {other, ADMIN_ID} - {uid, 0}:
            say(chat, f"{who} (сделка {deal}):")
            api("copyMessage", chat_id=chat, from_chat_id=uid, message_id=m["message_id"])
        return

    if text in ("/start", "Отмена"):
        state.pop(uid, None)
        return menu(uid)
    if text == "🛒 Купить":
        state.pop(uid, None)
        return say(uid, "Категория:", [[btn(c, f"cat:{n}")] for n, c in enumerate(CATS)])
    if text == "💰 Продать":
        state[uid] = {"step": "sell"}
        return say(uid, "Что продаёшь?", [[btn(c, f"sell:{n}")] for n, c in enumerate(CATS)])

    step = st.get("step")
    if step == "photo":
        if "photo" not in m:
            return say(uid, "Пришли фото товара.")
        st.update(photo=m["photo"][-1]["file_id"], step="price")
        return say(uid, "Цена в рублях (от 50):")
    if step == "price":
        if not re.fullmatch(r"[0-9]{2,7}", text) or int(text) < 50:
            return say(uid, "Напиши число от 50.")
        st.update(price=int(text), step="info")
        return say(uid, "Описание товара:")
    if step == "info":
        if not text or len(text) > 500 or BAD.search(text):
            return say(uid, "Напиши описание без мата, до 500 символов.")
        i = q("insert into items(seller,cat,photo,price,info,status) values(?,?,?,?,?,'wait')",
              uid, st["cat"], st["photo"], st["price"], text).lastrowid
        state.pop(uid)
        say(uid, "Товар отправлен на модерацию.")
        if ADMIN_ID:
            show(ADMIN_ID, one("select * from items where id=?", i),
                 [[btn("Одобрить", f"ok:{i}", "success"), btn("Отклонить", f"no:{i}", "danger")]])
        return
    if step == "review":
        if not text or BAD.search(text):
            return say(uid, "Напиши отзыв без мата.")
        q("insert or ignore into reviews values(?,?,?,?)", st["deal"], st["seller"], st["stars"], text[:200])
        state.pop(uid)
        return say(uid, "Спасибо за отзыв!")
    menu(uid)

def on_button(c):
    uid = c["from"]["id"]
    parts = c["data"].split(":")
    cmd, n = parts[0], int(parts[1])
    api("answerCallbackQuery", callback_query_id=c["id"])
    user = one("select phone, email, deal from users where id=?", uid)
    if not user or not user[0] or not user[1]:
        return say(uid, "Сначала зарегистрируйся: /start")

    if cmd == "sell":
        state[uid] = {"step": "photo", "cat": CATS[n]}
        say(uid, "Пришли фото товара.")
    elif cmd == "cat":
        rows = db.execute("select * from items where cat=? and status='ok' order by id desc limit 10", (CATS[n],)).fetchall()
        if not rows:
            say(uid, "Тут пока пусто.")
        for it in rows:
            show(uid, it, [[btn(f"Купить за {it[4]} ₽", f"buy:{it[0]}", "danger")]])
    elif cmd in ("ok", "no") and uid == ADMIN_ID:
        it = one("select seller from items where id=? and status='wait'", n)
        if it:
            q("update items set status=? where id=?", cmd, n)
            say(it[0], "Товар одобрен ✅" if cmd == "ok" else "Товар отклонён ❌")
            say(uid, "Готово.")
    elif cmd == "buy":
        it = one("select seller from items where id=? and status='ok'", n)
        if not it or it[0] == uid or user[2]:
            return say(uid, "Купить нельзя: товар занят, твой, или у тебя уже есть сделка.")
        if one("select deal from users where id=?", it[0])[0]:
            return say(uid, "Продавец сейчас занят, попробуй позже.")
        d = q("insert into deals(item,buyer,seller,status) values(?,?,?,'open')", n, uid, it[0]).lastrowid
        q("update items set status='deal' where id=?", n)
        q("update users set deal=? where id in (?,?)", d, uid, it[0])
        warn = f"Чат сделки {d} открыт. Пиши сюда. Администрация может читать чат. Не переводите деньги, пока не уверены."
        cancel = [btn("Отменить сделку", f"cancel:{d}")]
        help_ = [btn("Позвать админа", f"help:{d}")]
        say(uid, warn, [[btn("Получил товар", f"done:{d}", "success")], cancel, help_])
        say(it[0], warn, [cancel, help_])
    elif cmd in ("done", "cancel", "help"):
        d = one("select item, buyer, seller from deals where id=? and status='open'", n)
        if not d or uid not in (d[1], d[2], ADMIN_ID):
            return
        if cmd == "help":
            if ADMIN_ID:
                say(ADMIN_ID, f"Зовут в сделку {n}", [[btn("Закрыть сделку", f"cancel:{n}", "danger")]])
            return say(uid, "Админа позвали.")
        if cmd == "done" and uid != d[1]:
            return
        q("update deals set status=? where id=?", cmd, n)
        q("update items set status=? where id=?", "sold" if cmd == "done" else "ok", d[0])
        q("update users set deal=null where deal=?", n)
        for chat in (d[1], d[2]):
            say(chat, "Сделка завершена ✅" if cmd == "done" else "Сделка отменена.")
        if cmd == "done":
            say(d[1], "Оцени продавца:", [[btn(f"{s}⭐", f"rev:{n}:{s}") for s in range(1, 6)]])
    elif cmd == "rev":
        d = one("select seller from deals where id=? and buyer=? and status='done'", n, uid)
        if d and parts[2] in "12345":
            state[uid] = {"step": "review", "deal": n, "seller": d[0], "stars": int(parts[2])}
            say(uid, "Напиши отзыв:")

api("deleteWebhook")
print("Бот запущен")
offset = 0
while True:
    updates = api("getUpdates", offset=offset, timeout=30)
    if updates is None:
        time.sleep(3)
        continue
    for u in updates:
        offset = u["update_id"] + 1
        try:
            if "message" in u:
                on_message(u["message"])
            elif "callback_query" in u:
                on_button(u["callback_query"])
        except Exception as e:
            print("ошибка:", e)
