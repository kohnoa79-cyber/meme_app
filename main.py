import base64
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeoutError
from io import BytesIO
import json
import os
import random
import sqlite3
import uuid
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from google import genai
from google.genai import types
from PIL import Image
from pydantic import BaseModel

app = FastAPI()
os.makedirs("uploads", exist_ok=True)
app.mount("/uploads", StaticFiles(directory="uploads"), name="uploads")

DB_NAME = "memes.db"
GEMINI_EXECUTOR = ThreadPoolExecutor(max_workers=2)
GEMINI_TIMEOUT_SEC = 5.0

def init_db():
    with sqlite3.connect(DB_NAME) as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS memes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                image_url TEXT NOT NULL,
                top_text TEXT,
                bottom_text TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

init_db()

ROAST_CAPTIONS = [
    ('БЕЗ ПОЩАДИ', 'ЯК ПОПРОСИШ'),
    ('ХУЙНЯ СТАЄТЬСЯ', 'ЗВИКАЙ'),
    ('НЕ ТРІСНУ', 'ХОЧ І НА МІЖІ'),
    ('ЗАКРИЙ РОТ', 'СЛУХАЙ ФАКТИ'),
    ('ВСЕ ПІД КОНТРОЛЕМ', 'КРІМ НЕРВІВ'),
    ('БАЗАР НУЛЬ', 'РУКИ В ДІЛІ'),
    ('НЕ ПОПАДЕШ', 'ЯКЩО НЕ ВЛУЧИШ'),
    ('ОСТАННЄ ПОПЕРЕДЖЕННЯ', 'ДАЛІ ПОХУЙ'),
    ('ЖИТТЯ ВДАЛОСЬ', 'АЛЕ НЕ З ПЕРШОГО РАЗУ'),
    ('ЖОДНИХ ВИПРАВДАВАНЬ', 'ТІЛЬКИ РЕЗУЛЬТАТ'),
    ('ТИХО НЕ БУДЕ', 'БУДЕ ГУЧНО'),
    ('НЕ ПАДАЮ', 'ПРОСТО ПЕРЕВІРЯЮ ПІДЛОГУ'),
    ('ХОЛОДНА ГОЛОВА', 'ГАРЯЧИЙ ВІДПОВІДЬ'),
    ('ПРАВИЛА ПРОСТІ', 'НЕ ЗАВАЖАЙ'),
    ('ФІНАЛЬНИЙ АКОРД', 'ЗАВІСА'),
    ('МЕНШЕ СЛІВ', 'БІЛЬШЕ ДІЛА НАХУЙ'),
    ('ПОХУЙ НА ДУМКУ', 'ГОЛОВНЕ РЕЗУЛЬТАТ'),
    ('НЕ ПОДОБАЄТЬСЯ?', 'ВІД’ЄБИСЬ'),
    ('ТЕРПІННЯ ЛОПНУЛО', 'ТЕПЕР ЖОРСТКО'),
    ('ПРАВДА В ОЧІ', 'БОЛЯЧЕ АЛЕ ЧЕСНО'),
    ('НІЯКОЇ ЖАЛОСТІ', 'ТІЛЬКИ ФАКТИ'),
    ('ЗАЙВІ ПИТАННЯ', 'ЙДУТЬ НАХУЙ'),
    ('СЛОВА ДЕШЕВІ', 'ВЧИНКИ ДОРОГІ'),
    ('ОЧІКУВАННЯ ЗДОХЛИ', 'ЗАЛИШИВСЯ ПІЗДЕЦ'),
    ('РОЗМОВА ЗАКІНЧЕНА', 'ЩО НЕ ЯСНО?'),
    ('ПОЗИЦІЯ ЧІТКА', 'БЕЗ КОМПРОМІСІВ'),
    ('НЕ ЗЛАМАТИ', 'НАВІТЬ НЕ НАМАГАЙСЯ'),
    ('ІЛЮЗІЇ В СМІТНИК', 'ХОЛОДНИЙ РОЗРАХУНОК'),
    ('ХАРАКТЕР ВАЖКИЙ', 'НЕ ДЛЯ ВСІХ'),
    ('КРАПКА ПОСТАВЛЕНА', 'ДАЛІ САМ'),
    ('ЕБАЛО ЛЮДИНИ, ЯКУ', 'НАВІТЬ ПЕКЛО ВІДМОВИЛОСЬ ПРИЙНЯТИ БЕЗ ДОПЛАТИ'),
    ('ВИГЛЯДАЄ ТАК, НІБИ ПЕРЕЖИВ', 'ТРИ ПОХМІЛЛЯ, РОЗЛУЧЕННЯ І ВИГНАННЯ З РАЮ'),
    ('КОЛИ ПРИРОДНИЙ ВІДБІР', 'ВЗЯВ ПАУЗУ, ЩОБ ПРОСТО ПОРЖАТИ З ЦЬОГО КАДРУ'),
    ('ЖИВИЙ ДОКАЗ ТОГО,', 'ЩО ІНСТРУКЦІЮ ДО МІЗКІВ ТАК І НЕ ПРОЧИТАЛИ'),
    ('ДИВИТЬСЯ ТАК, НІБИ ЩОЙНО ПОБАЧИВ', 'СВІЙ НЕКРОЛОГ ІЗ ПРИПИСКОЮ «НУ БУВАЄ»'),
    ('ПОГЛЯД «МЕНІ ВЖЕ ПОХУЙ»', 'АЛЕ КАРМА ВСЕ ОДНО ДОЖЕРАЄ НАЖИВЦЯ'),
    ('ШІ ПОДИВИВСЯ НА ЦЕ ЛИЦЕ', 'І ПОПРОСИВ ВИДАЛИТИ ЙОГО З БАЗИ'),
    ('РЕЖИМ «Я НЕ В КУРСІ, ВОНО САМО»', 'ВКЛЮЧАЄТЬСЯ ЗА 0.1 СЕК ДО ПОВНОГО ПИЗДЕЦЮ'),
    ('ЛИЦЕ ЛЮДИНИ, ЯКА ЗНОВУ', 'ПОВІРИЛА ВЛАСНІЙ БАШЦІ НА 100%'),
    ('ЧОРНИЙ ПОЯС З ДУРНИХ РІШЕНЬ', 'ЗНОВУ ВИЙШОВ НА ТАТАМІ БЕЗ ГОЛОВИ'),
    ('ДИВИТЬСЯ З ТАКИМ ВИГЛЯДОМ,', 'НІБИ ЩОЙНО ПОХОВАВ ОСТАННІ ІЛЮЗІЇ'),
    ('КОЛИ В ГОЛОВІ ЗАМІСТЬ ДУМОК', 'ГРАЄ ПОХОРОННИЙ МАРШ ПО ЗДОРОВОМУ ГЛУЗДУ'),
    ('АБСОЛЮТНИЙ ЧЕМПІОН З ПОНТІВ', 'БЕЗ ЄДИНОГО МОЗКОВОГО СИГНАЛУ'),
    ('ОБЛИЧЧЯ «ХТО ЦЕ ЗРОБИВ?»', 'ХОЧА ТИ САМ УСЕ ПІДПАЛИВ'),
    ('КОЛИ В ГОЛОВІ КРУТИТЬСЯ ОДНА ДУМКА:', '«БЛЯ, А ШО Я ВЗАГАЛІ ТУТ ЗАБУВ?»'),
    ('ЖОРСТКИЙ ВАЙБ «МЕНЕ НЕ ЗЛАМАТИ»', 'БО ЛАМАТИ ТАМ НІЧОГО ВЖЕ ДАВНО'),
    ('ЗАЙОБАНЕ ЇБАЛО ЕКСПЕРТА', 'З УСІХ ПИТАНЬ НІ ПРО ЩО'),
    ('ШЕДЕВР У СТИЛІ «НУ Й ХУЙНЯ ВИЙШЛА»', 'АЛЕ З ПЕЧАТКОЮ ЯКОСТІ'),
    ('ДИВИТЬСЯ ТАК, НІБИ ЩОЙНО ПРОДАВ', 'СВОЮ СОВІСТЬ ЗА ПАЧКУ СУХАРИКІВ'),
    ('КОЛИ РОЗУМ ПРИЙШОВ ПІЗНО,', 'А ПОХМІЛЛЯ ПРИЙШЛО ВЧАСНО'),
    ('ЗАРАЗ ВИДАСТЬ БАЗУ НА 1000 IQ', 'А НА ВИХОДІ БУДЕ ЧИСТИЙ БРЕД'),
    ('ПОГЛЯД ЛЮДИНИ, ЯКА ЩОЙНО', 'ВІДХИЛИЛА ВЛАСНИЙ ЗДОРОВИЙ ГЛУЗД'),
    ('ВИГЛЯДАЄ ТАК, НІБИ ВЧОРА', 'БУВ ЦАРЕМ ВЕЧІРКИ, А СЬОГОДНІ — ТРУП'),
    ('КОЛИ В ГОЛОВІ ВІДБУВСЯ', 'КОРОТКЕ ЗАМИКАННЯ ЗДОРОВОГО ГЛУЗДУ'),
    ('ЕБАЛО «ТА Я Ж НЕ ВИНЕН»', 'НА НАСТУПНИЙ ДЕНЬ ПІСЛЯ ТРЕШУ'),
    ('ДИВИТЬСЯ ТАК, НІБИ ЩОЙНО', 'ЗРОЗУМІВ, ЩО ВЕСЬ ЦЕЙ ЦИРК — ПРО НЬОГО'),
    ('ПОВНИЙ НАБІР ВПЕВНЕНОСТІ', 'БЕЗ ЖОДНОГО ПІДТВЕРДЖЕННЯ В РЕАЛЬНОСТІ'),
    ('КОЛИ ПОГЛЯД КАЖЕ «Я ВСІХ ПЕРЕХИТРЮ»', 'А ПЕРЕХИТРИВ ТІЛЬКИ САМОГО СЕБЕ'),
    ('СИДИТЬ І ДУМАЄ, КУДИ ЗНИКЛИ', 'ОСТАННІ КРАПЛІ АДЕКВАТНОСТІ'),
    ('ЧЕРГОВИЙ ШЕДЕВР З СЕРІЇ', '«НУ А ШО МОГЛО ПІТИ НЕ ТАК?»'),
    ('ДИВИТЬСЯ ТАК, НІБИ ЩОЙНО ПРОЧИТАВ', 'СВІЙ ДІАГНОЗ В ОЧАХ ПЕРЕХОЖИХ'),
    ('ЖОРСТКИЙ ВІДПОЧИНОК ВІД РОЗУМУ', 'ТРИВАЛІСТЮ В УСЕ ЖИТТЯ'),
    ('КОЛИ НА ЛИЦІ НАПИСАНО:', '«НЕ ЧІПАЙ, ВОНО І ТАК ЛЕДЬ ТРИМАЄТЬСЯ»'),
    ('ВИРАЗ ОБЛИЧЧЯ «Я ЗАРАЗ УСЕ ПОРІШАЮ»', 'ЗА ПЯТЬ ХВИЛИН ДО ПОВНОГО ПРОВАЛУ'),
    ('ДИВИТЬСЯ ТАК, НІБИ ЩОЙНО', 'ПОБАЧИВ СВІЙ ІСТОРИЧНИЙ ПРОЙОБ У ПРЯМОМУ ЕФІРІ'),
    ('ЗАЛІЗНА ЛОГІКА П’ЯНИЦІ І ФІЛОСОФА', 'В ОДНОМУ ПОТРЬОПАНОМУ ФЛАКОНІ'),
    ('КОЛИ В ГОЛОВІ КРУТИТЬСЯ ТІЛЬКИ', '«БЛЯХА, НАВІЩО Я ЦЕ СКАЗАВ?»'),
    ('ЕТАЛОННИЙ ПРИКЛАД ТОГО,', 'ЯК НЕ ТРЕБА РОБИТИ З ПЕРШОГО РАЗУ'),
    ('ДИВИТЬСЯ ТАК, НІБИ ЩОЙНО', 'ЗДАВ ОСТАННІЙ БАСТІОН ЗДОРОВОГО ГЛУЗДУ'),
    ('ПОГЛЯД «МЕНІ ПОХУЙ, Я В КАСЦІ»', 'ХОЧА КАСКИ НА ГОЛОВІ НЕМАЄ'),
    ('КОЛИ ВЕЧІР ПІШОВ НЕ ЗА ПЛАНОМ,', 'А ПЛАНУ ВЗАГАЛІ І НЕ БУЛО'),
    ('ПОГЛЯД ЛЮДИНИ, ЯКА ЗНОВУ', 'ПЕРЕПЛУТАЛА СМІЛИВІСТЬ ЗІ СЛАБОУМСТВОМ'),
    ('ЕТАЛОННИЙ ПОРТРЕТ ФРАЗИ', '«ТАМ УСЕ ПІД КОНТРОЛЕМ» ПЕРЕД КАТАСТРОФОЮ'),
    ('ДИВИТЬСЯ ТАК, НІБИ ЩОЙНО ПОБАЧИВ', 'СВІЙ КРЕДИТНИЙ РЕЙТИНГ І ПОСИВІВ'),
    ('КОЛИ В ГОЛОВІ ОДИН СІРНИК', 'І ЦІЛА КАСКАДА ПОРОХОВИХ БОЧОК'),
    ('ВИРАЗ ЛИЦЯ «Я ЗНАЮ, ЩО РОБЛЮ»', 'ВІД ЯКОГО ПЛАЧЕ НАВІТЬ СТАТИСТИКА'),
    ('ДИВИТЬСЯ ТАК, НІБИ ЩОЙНО ПОНЯВ,', 'ЩО ВЕЧІРКА ВЖЕ ДАВНО ЗАКІНЧИЛАСЬ'),
    ('ПОВНЕ ВПЕВНЕНЕ ЇБАЛО', 'НА ПОРОЖНЬОМУ МІСЦІ БЕЗ ЖОДНОЇ ПРИЧИНИ'),
    ('КОЛИ ХОТІВ ЗРОБИТИ «ПО КРАСОТІ»', 'АЛЕ РУКИ РОСТУТЬ З ПОЯСНИЦЬ'),
    ('ГОНОРУ — ЯК У ЦАРЯ ГОРИ', 'ККД — ЯК У МОКРОГО СІРНИКА'),
]

_deck: list[tuple[str, str]] = []
_recent_texts: list[str] = []

def _refill_deck() -> None:
    global _deck
    _deck = list(ROAST_CAPTIONS)
    random.shuffle(_deck)

def pick_roast() -> tuple[str, str]:
    if not _deck:
        _refill_deck()
    chosen = _deck.pop()
    _remember_caption(chosen[0], chosen[1])
    return chosen

def _remember_caption(top: str, bottom: str) -> None:
    combined = f"{top.strip().upper()} | {bottom.strip().upper()}"
    if combined and combined not in _recent_texts:
        _recent_texts.append(combined)
        if len(_recent_texts) > 30:
            _recent_texts.pop(0)

class ImagePayload(BaseModel):
    image_base64: str

class MemeSavePayload(BaseModel):
    image_base64: str
    top_text: str = ""
    bottom_text: str = ""

def _call_gemini_roast(image_base64: str, api_key: str) -> tuple[str, str] | None:
    _, encoded = image_base64.split(",", 1)
    img_bytes = base64.b64decode(encoded)
    image = Image.open(BytesIO(img_bytes))
    client = genai.Client(api_key=api_key)
    avoid_list = "\n".join(f"- {item}" for item in _recent_texts[-15:])
    prompt = (
        "Подивися на це фото людини та її вираз обличчя. "
        "Зроби ПОВНИЙ РОЗЙОБ: максимально жорсткий, безжальний, цинічний, 18+ мемний стьоб у стилі "
        "жорсткого чорного гумору та брутальної підйобки (жорсткий сленг, матюки, чорний гумор, гострі уколи, "
        "щоб аж задівало і викликало істеричний регіт). Жодних м'яких фраз, ввічливості чи середніх жартів — "
        "бий жорстко, смішно й влучно по виразу обличчя, погляду, втомі чи пафосу. "
        "Верхній і нижній підпис — короткі, жорсткі, влучні, по 4-7 слів. "
        "НЕ ПОВТОРЮЙ і не перефразовуй ці вже використані підписи:\n"
        f"{avoid_list}\n"
        'Відповідай СТРОГО JSON: {"top": "...", "bottom": "..."}'
    )
    resp = client.models.generate_content(
        model="gemini-3.5-flash-lite",
        contents=[image, prompt],
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            temperature=1.0,
        ),
    )
    parsed = json.loads(resp.text)
    ai_top = str(parsed.get("top", "")).strip()
    ai_bot = str(parsed.get("bottom", "")).strip()
    combined = f"{ai_top.upper()} | {ai_bot.upper()}"
    if (ai_top or ai_bot) and combined not in _recent_texts:
        _remember_caption(ai_top, ai_bot)
        return ai_top, ai_bot
    return None

def generate_roast_caption(image_base64: str) -> tuple[str, str]:
    top, bot = pick_roast()

    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if api_key:
        future = GEMINI_EXECUTOR.submit(_call_gemini_roast, image_base64, api_key)
        try:
            ai_result = future.result(timeout=GEMINI_TIMEOUT_SEC)
            if ai_result:
                return ai_result
        except FutureTimeoutError:
            future.cancel()
            print(f"Gemini не встиг за {GEMINI_TIMEOUT_SEC}с, віддаємо жорсткий підпис з колоди")
        except Exception as e:
            print("Gemini помилка, беремо жорсткий підпис з колоди:", repr(e))

    return top, bot

@app.get("/")
def index():
    return FileResponse("index.html")

@app.get("/manifest.json")
def manifest():
    return FileResponse("manifest.json", media_type="application/manifest+json")

@app.get("/sw.js")
def service_worker():
    return FileResponse("sw.js", media_type="application/javascript")

@app.get("/icon.png")
def icon():
    return FileResponse("icon.png", media_type="image/png")

@app.post("/api/suggest-text")
def suggest_text(payload: ImagePayload):
    top, bottom = generate_roast_caption(payload.image_base64)
    return {"top": top, "bottom": bottom}

@app.post("/api/memes")
def save_meme(data: MemeSavePayload):
    _, encoded = data.image_base64.split(",", 1)
    img_bytes = base64.b64decode(encoded)
    filename = f"uploads/{uuid.uuid4().hex}.jpg"

    with open(filename, "wb") as f:
        f.write(img_bytes)

    with sqlite3.connect(DB_NAME) as conn:
        conn.execute(
            "INSERT INTO memes (image_url, top_text, bottom_text) VALUES (?, ?, ?)",
            (f"/{filename}", data.top_text, data.bottom_text),
        )
        conn.commit()

    return {"status": "ok", "url": f"/{filename}"}

@app.get("/api/memes")
def get_memes():
    with sqlite3.connect(DB_NAME) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute("SELECT * FROM memes ORDER BY id DESC").fetchall()
        return [dict(row) for row in rows]

@app.delete("/api/memes/{meme_id}")
def delete_meme(meme_id: int):
    with sqlite3.connect(DB_NAME) as conn:
        conn.row_factory = sqlite3.Row
        row = conn.execute("SELECT * FROM memes WHERE id = ?", (meme_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Мем не знайдено")

        image_url = row["image_url"]
        conn.execute("DELETE FROM memes WHERE id = ?", (meme_id,))
        conn.commit()

    rel_path = image_url.lstrip("/")
    if rel_path.startswith("uploads/") and os.path.exists(rel_path):
        try:
            os.remove(rel_path)
        except OSError:
            pass

    return {"status": "deleted", "id": meme_id}


STYLE_POOLS = {
    "cold": [
        ('КОЛИ В ГОЛОВІ КРУТИТЬСЯ ОДНА ДУМКА', 'АЛЕ ВГОЛОС КРАЩЕ ПРОМОВЧАТИ'),
        ('ВИГЛЯДАЮ СПОКІЙНО', 'АЛЕ ВСЕРЕДИНІ ВЖЕ ПОВНИЙ ПІЗДЕЦ'),
        ('КОЛИ ХОТІВ ЗРОБИТИ НАЙКРАЩЕ', 'А ВИЙШЛО ЯК ЗАВЖДИ ЧЕРЕЗ ОДНЕ МІСЦЕ'),
        ('МОЯ РЕАКЦІЯ НА ЦЕЙ БРЕД', 'ПРОСТО ПІДНЯТИ БРОВУ І ПОСЛАТИ'),
    ],
    "street": [
        ('КОЛИ ПРОКИНУВСЯ ЗРАНКУ', 'І ЗРОЗУМІВ ЩО СЬОГОДНІ ЗНОВУ ТРЕБА ЖИТИ'),
        ('ІДЕАЛЬНИЙ ПЛАН НА ДЕНЬ', 'МЕНШЕ БАЗАРУ БІЛЬШЕ ДІЛА'),
        ('КОЛИ ХОТІВ СКАЗАТИ ЩОСЬ РОЗУМНЕ', 'АЛЕ ЯЗИК ЗАПЛІВСЯ І ВИЙШЛА ДИЧ'),
        ('ПОВНИЙ КОНТРОЛЬ СИТУАЦІЇ', 'ПРАВДА ЛИШЕ У МОЇЙ ХВОРІЙ УЯВІ'),
    ],
    "absurd": [
        ('КОЛИ ЗГАДАВ СВОЇ ВЧОРАШНІ ІДЕЇ', "І ЗАХОТІЛОСЬ СТЕРТИ СОБІ ПАМ'ЯТЬ"),
        ('МОЯ СУПЕРСИЛА НА СЬОГОДНІ', 'ІГНОРУВАТИ ВСІХ КРІМ КАВИ'),
        ('КОЛИ НАМАГАЄШСЯ БУТИ НОРМАЛЬНИМ', 'АЛЕ ХАРАКТЕР НЕ ДОЗВОЛЯЄ'),
        ('РЕЖИМ ВИЖИВАННЯ АКТИВОВАНО', 'НЕ ПІДХОДИТИ БЕЗ ПЕЧИВА'),
    ],
}

def pick_styled_caption(style: str, fallback_list):
    key = (style or "").strip().lower()
    pool = STYLE_POOLS.get(key)
    if pool:
        import random
        return random.choice(pool)
    import random
    return random.choice(fallback_list)



@app.get("/health")
def health_check():
    return {"status": "ok"}
