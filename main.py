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
    ("ПІДНЯВ ГОЛОВУ ТАК, НІБИ ЩОСЬ ВИРІШУЄ", "А В БАШЦІ ПРОСТО ПЕРЕКОТІ-ПОЛЕ"),
    ("ВИРАЗ ЛИЦЯ «Я ВСЕ КОНТРОЛЮЮ»", "ДОКИ НЕ ЗГАДАВ СВОЇ КОСЯКИ"),
    ("ЕБАЛО ЛЮДИНИ, ЯКА ЗНОВУ", "ПРОЇБАЛА ВСІ ПОЛІМЕРИ НА РІВНОМУ МІСЦІ"),
    ("СИДИТЬ І ВИДАВЛЮЄ РОЗУМ", "А ВИХОДИТЬ ТІЛЬКИ КРІНЖ 18+"),
    ("ГОНОРУ — ЯК У ЦАРЯ ГОРИ", "ККД — ЯК У МОКРОГО СІРНИКА"),
    ("ДИВИТЬСЯ ТАК, НІБИ ЩОЙНО ПОБАЧИВ", "СВІЙ ПЛАН НА ЖИТТЯ БЕЗ ЦЕНЗУРИ"),
    ("ОЦЕ ПІДХОД ДО СПРАВИ:", "СНАЧАЛА НАКОСЯЧИТИ, ПОТІМ РОБИТИ ВИГЛЯД"),
    ("КОЛИ ХОТІВ ВИГЛЯДАТИ НЕБЕЗПЕЧНО", "А ВИЙШОВ ПРОСТО ПОТРЬОПАНИЙ КАДР"),
    ("ШІ ПОДИВИВСЯ НА ЦЕ ЛИЦЕ", "І САМ ЗАПРОСИВ ДОДАТКОВИЙ ВИХІДНИЙ"),
    ("РЕЖИМ «Я НЕ В КУРСІ, ВОНО САМО»", "ВКЛЮЧАЄТЬСЯ ЗА 0.1 СЕК ДО ПИЗДЕЦЮ"),
    ("ЗНОВУ КОРОЛЬ НЕВИДИМОГО ФРОНТУ", "З ПЕРШИМ МІСЦЕМ ПО ДУРНИХ ІДЕЯХ"),
    ("ДИВИТЬСЯ ТАК, НІБИ ЗАРАЗ ВСІМ", "РОЗКАЖЕ ПРАВДУ, ЯКУ НІХТО НЕ ПРОСИВ"),
    ("ПОГЛЯД «ЗАРАЗ БУДЕ БОЛЯЧЕ»", "АЛЕ БОЛЯЧЕ ТІЛЬКИ ВІД СМІХУ"),
    ("НАБИРАЄ ПОВІТРЯ ПЕРЕД ТИМ, ЯК", "СКАЗАТИ «ТА Я Ж ПРОСТО ПОЖАРТУВАВ»"),
    ("АБСОЛЮТНИЙ ЧЕМПІОН З ПОНТІВ", "БЕЗ ЄДИНОГО ПІДТВЕРДЖЕННЯ НА ПРАКТИЦІ"),
    ("ОБЛИЧЧЯ «ХТО ЦЕ ЗРОБИВ?»", "ХОЧА ВІДБИТКИ ПАЛЬЦІВ НА МІСЦІ ЗЛОЧИНУ"),
    ("КОЛИ В ГОЛОВІ КРУТИТЬСЯ ОДНА ДУМКА:", "«БЛЯ, А ШО Я ВЗАГАЛІ ТУТ ЗАБУВ?»"),
    ("ЖОРСТКИЙ ВАЙБ «МЕНЕ НЕ ЗЛАМАТИ»", "БО ЛАМАТИ ТАМ НІЧОГО ВЖЕ ДАВНО"),
    ("УСМІХАЄШСЯ, НІБИ ЩОСЬ ВМІЄШ", "А ПО ФАКТУ ЗНОВУ ПРОЇБАВСЯ"),
    ("ЗАЙОБАНЕ ЇБАЛО ЕКСПЕРТА", "З УСІХ ПИТАНЬ НІ ПРО ЩО"),
    ("ШЕДЕВР У СТИЛІ «НУ Й ХУЙНЯ ВИЙШЛА»", "АЛЕ З ПЕЧАТКОЮ ЯКОСТІ"),
    ("РОБИТЬ ЛИЦЕ «Я В ДОМІКУ»", "КОЛИ ПРИХОДИТЬ ЧАС ВІДПОВІДАТИ"),
    ("ЗАРАЗ ВИДАСТЬ БАЗУ НА 1000 IQ", "А НА ВИХОДІ БУДЕ ЧИСТИЙ БРЕД"),
    ("ПОГЛЯД ЛЮДИНИ, ЯКА ЩОЙНО", "ВІДХИЛИЛА ВЛАСНИЙ ЗДОРОВИЙ ГЛУЗД"),
    ("ПОВНЕ ВПЕВНЕНЕ ЇБАЛО", "НА ПОРОЖНЬОМУ МІСЦІ БЕЗ ПРИЧИН"),
    ("КОЛИ ХОТІВ ЗРОБИТИ «ПО КРАСОТІ»", "АЛЕ РУКИ РОСТУТЬ З ПОЯСНИЦЬ"),
    ("ЖИВА ІЛЮСТРАЦІЯ ФРАЗИ", "«ТА Я ЗАРАЗ, ДВІ ХВИЛИНИ» — І ЗНИК"),
    ("НЕ ВИГЛЯДАЄ ЯК ПЛАН А", "АЛЕ ДЛЯ ПЛАНУ Б ПІДІЙДЕ"),
    ("ЗНОВУ РЕЖИМ «ПОХУЙ, ДАЛІ БУДЕ»", "ДОКИ НЕ ПРИЛЕТІВ ПЕРШИЙ ПІДЙОБ"),
    ("СИДИТЬ ТАКИЙ ВАЖНИЙ, НАЧЕ", "ВІН ПРИДУМАВ ЦЕЙ ІНТЕРНЕТ"),
    ("ДИВИТЬСЯ З ТАКИМ ВИГЛЯДОМ,", "НІБИ ЩОЙНО ЗЛАМАВ СИСТЕМУ АБО СЕБЕ"),
    ("ЕТАЛОННИЙ КАДР ДЛЯ ОПИСУ", "«ТАМ ВСЕ СКЛАДНО, НЕ ПИТАЙ»"),
]

recent_captions = []

def pick_roast() -> tuple[str, str]:
    global recent_captions
    fresh = [c for c in ROAST_CAPTIONS if c not in recent_captions]
    chosen = random.choice(fresh if fresh else ROAST_CAPTIONS)
    recent_captions.append(chosen)
    if len(recent_captions) > 12:
        recent_captions.pop(0)
    return chosen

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
    prompt = (
        "Подивися на це фото людини та її вираз обличчя. "
        "Зроби максимально жорсткий, нахабний, брутальний і смішний мемний підйоб/стьоб "
        "(дозволено жорсткий сленг, матюки, 18+ приколи, жорсткий сарказм, щоб аж челюсть одвисла від сміху). "
        "Жодних нудних цитат, мотивації чи сопливої ввічливості — бий прямо в точку за виразом обличчя, "
        "позу, погляд чи загальний вайб. "
        "Верхній і нижній підпис — короткі, влучні, по 4-7 слів. "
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
    if ai_top or ai_bot:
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
            print(f"Gemini не встиг за {GEMINI_TIMEOUT_SEC}с, віддаємо готовий жорсткий стьоб")
        except Exception as e:
            print("Gemini помилка, беремо варіант з банку:", repr(e))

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
