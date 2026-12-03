import base64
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
os.makedirs("templates", exist_ok=True)
app.mount("/uploads", StaticFiles(directory="uploads"), name="uploads")
app.mount("/templates", StaticFiles(directory="templates"), name="templates")

DB_NAME = "memes.db"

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
    ("УСМІХАЄШСЯ, НІБИ ЩОСЬ ВМІЄШ", "А ПО ФАКТУ ЗНОВУ ПРОЇБАВСЯ"),
    ("ВИГЛЯДАЄ ТАК, НІБИ ПЛАН Є", "АЛЕ В ГОЛОВІ ПРОСТО ПЕРЕКОТІ-ПОЛЕ"),
    ("ВКЛЮЧИВ РЕЖИМ «ВЕЛИКИЙ БОС»", "ХОЧА НАВІТЬ СОБІ НЕ УКАЗ"),
    ("КОЛИ СПРОБУВАВ ЗРОБИТИ КРАСИВО", "А ВИЙШОВ ЧИСТИЙ КРІНЖ"),
    ("ЗАВИС, ЯК СТАРИЙ РОУТЕР", "ПІД ЧАС ЗАВАНТАЖЕННЯ ЗДОРОВОГО ГЛУЗДУ"),
    ("ЗАЙОБАНЕ ЇБАЛО ЕКСПЕРТА", "З УСІХ ПИТАНЬ НІ ПРО ЩО"),
    ("ШЕДЕВР У СТИЛІ «НУ Й ХУЙНЯ ВИЙШЛА»", "АЛЕ З ПЕЧАТКОЮ ЯКОСТІ"),
    ("РОБИТЬ ЛИЦЕ «Я В ДОМІКУ»", "КОЛИ ПРИХОДИТЬ ЧАС ВІДПОВІДАТИ"),
    ("РАДІЄ, БО ЗНАЙШОВ 20 ГРН", "І ВЖЕ УЯВИВ СЕБЕ МІЛЬЯРДЕРОМ"),
    ("ШКАЛА САМОВПЕВНЕНОСТІ: 100%", "ШКАЛА АДЕКВАТНОСТІ: ДЕСЬ У ПІДВАЛІ"),
    ("ВТОМИВСЯ ВІД ТОГО,", "ЩО НІХУЯ НЕ РОБИВ ЦІЛИЙ ДЕНЬ"),
    ("ЖЕРТВА ВЛАСНИХ ДУРНИХ РІШЕНЬ", "ЗНОВУ ШУКАЄ ВИННИХ НАВКОЛО"),
    ("ДИВИТЬСЯ ТАК, НІБИ ЩОЙНО ПРОЧИТАВ", "ІНСТРУКЦІЮ ДО ВЛАСНОГО ЖИТТЯ"),
    ("АВТОРИТЕТ В ОЧАХ САМОГО СЕБЕ", "НА ЦЬОМУ ПОВНОВАЖЕННЯ ВСЕ"),
    ("ЗАРАЗ БУДЕ ЛЕКЦІЯ ПРО УСПІХ", "ВІД ЛЮДИНИ, ЯКА ЗНОВУ ЗАПІЗНИЛАСЬ"),
    ("ОЦЕ Ж ТРЕБА БУЛО ТАК", "ОПОЗОРИТИСЬ НА РІВНОМУ МІСЦІ"),
    ("КОЛИ ПЛАН БУВ «НА ШАРУ»", "А ШАРА СЬОГОДНІ ВІДПУСТИЛА"),
    ("ЗНОВУ КОСЯК НА КОСЯКУ", "АЛЕ СТИЛЬ ВИТРИМАНИЙ"),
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

def load_templates() -> list[dict]:
    valid = []
    if os.path.exists("templates.json"):
        try:
            with open("templates.json", "r", encoding="utf-8") as f:
                data = json.load(f)
            for item in data:
                fname = item.get("file", "")
                if fname and os.path.exists(os.path.join("templates", fname)):
                    face = item.get("face") or {}
                    valid.append({
                        "url": f"/templates/{fname}",
                        "top": item.get("top", ""),
                        "bottom": item.get("bottom", ""),
                        "face": {
                            "x": int(face.get("x", 256)),
                            "y": int(face.get("y", 290)),
                            "w": int(face.get("w", 140)),
                            "h": int(face.get("h", 165)),
                        },
                    })
        except Exception as e:
            print("Помилка читання templates.json:", repr(e))

    known_urls = {t["url"] for t in valid}
    for fname in sorted(os.listdir("templates")):
        if fname.lower().endswith((".jpg", ".jpeg", ".png", ".webp")):
            url = f"/templates/{fname}"
            if url not in known_urls:
                top, bot = pick_roast()
                valid.append({
                    "url": url,
                    "top": top,
                    "bottom": bot,
                    "face": {"x": 256, "y": 290, "w": 140, "h": 165},
                })
    return valid

class ImagePayload(BaseModel):
    image_base64: str

class MemeSavePayload(BaseModel):
    image_base64: str
    top_text: str = ""
    bottom_text: str = ""

def pick_template_and_roast(image_base64: str) -> dict:
    templates = load_templates()
    if not templates:
        top, bot = pick_roast()
        return {"template_url": "", "top": top, "bottom": bot, "face": {"x": 256, "y": 290, "w": 140, "h": 165}}

    chosen = random.choice(templates)
    top, bot = pick_roast()

    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if api_key:
        try:
            _, encoded = image_base64.split(",", 1)
            img_bytes = base64.b64decode(encoded)
            image = Image.open(BytesIO(img_bytes))
            client = genai.Client(api_key=api_key)
            prompt = (
                "Подивися на фото людини та її вираз обличчя. "
                "Придумай жорсткий, смішний мемний стьоб / підйоб (дозволено сленг, сарказм і 18+ приколи) "
                "для верхнього і нижнього підпису мему. Кожен рядок — до 6 слів, без нудних цитат. "
                'Відповідай СТРОГО JSON: {"top": "...", "bottom": "..."}'
            )
            resp = client.models.generate_content(
                model="gemini-3.5-flash-lite",
                contents=[image, prompt],
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    temperature=0.9,
                ),
            )
            parsed = json.loads(resp.text)
            ai_top = str(parsed.get("top", "")).strip()
            ai_bot = str(parsed.get("bottom", "")).strip()
            if ai_top or ai_bot:
                top, bot = ai_top, ai_bot
        except Exception as e:
            print("Gemini підпис не спрацював, беремо стьобний варіант:", repr(e))

    return {
        "template_url": chosen["url"],
        "top": top,
        "bottom": bot,
        "face": chosen["face"],
    }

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
    return pick_template_and_roast(payload.image_base64)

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
