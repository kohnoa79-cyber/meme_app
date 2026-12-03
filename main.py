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
app.mount("/uploads", StaticFiles(directory="uploads"), name="uploads")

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

MEME_BANK = {
    "happy": [
        ("А СЬОГОДНІ В ЗАВТРАШНІЙ ДЕНЬ", "НЕ ВСІ ЗМОЖУТЬ ВЕРНУТИСЬ, АЛЕ ВАЙБ ТОП"),
        ("Я ТАКИЙ ЩАСЛИВИЙ,", "НІБИ ЩОЙНО ПОБАЧИВ КОРОВУ В ПАРКУ"),
        ("КОЛИ ВСЕ ЙДЕ ЗА ПЛАНОМ,", "ХОЧА ПЛАНУ ВЗАГАЛІ НЕ БУЛО"),
        ("НАСТРІЙ:", "«У МЕНЕ Є ДВА СТІЛЬЦІ І НА ОБОХ ЗРУЧНО»"),
        ("КОЛИ ЗГАДАВ ЩОСЬ СМІШНЕ", "ПІД ЧАС ДУЖЕ СЕРЙОЗНОЇ РОЗМОВИ"),
        ("ПОЗИТИВ НА МАКСИМУМІ:", "«Я БАЧУ МЕТА — НЕ БАЧУ ПЕРЕШКОД»"),
        ("КОЛИ КАЖУТЬ «ТИ Ж НЕ ВТОМИВСЯ?»", "А ТИ НА ЧІЛІ: «ТА Я ЩЕ Й НЕ ПОЧИНАВ»"),
        ("КОЛИ ВІДКРИВ ХОЛОДИЛЬНИК,", "А ТАМ ВСЕ НА МІСЦІ І НАВІТЬ БІЛЬШЕ"),
        ("КРАСОТА Ж ЯКА:", "«ХТО НЕ РИЗИКУЄ — ТОЙ НЕ П'Є ШАМПАНСЬКЕ»"),
        ("КОЛИ ЗНАЙШОВ ГРОШІ ТАМ,", "ДЕ ВЖЕ ДАВНО НІЧОГО НЕ ЧЕКАВ"),
        ("НАСТРІЙ «ЛЕГКИЙ ФЛЕКС»:", "«А ЧОМУ Б І НІ, ЯКЩО ТАК?»"),
        ("КОЛИ НАРЕШТІ П'ЯТНИЦЯ", "І МОЖНА ЗАБУТИ ПРО БУДИЛЬНИК"),
        ("КОЛИ ВСІ ПРОБЛЕМИ ВИРІШИЛИСЬ САМІ,", "А ТИ ПРОСТО ПОСТОЯВ ПОРУЧ"),
        ("ВАЙБ «ВСЕ ЗАЄБІСЬ»:", "«НЕ ПИТАЙ ЯК, ПРОСТО НАСОЛОДЖУЙСЯ»"),
        ("КОЛИ ПЛАНИ НА ВЕЧІР ОБІЦЯЮТЬ", "БУТИ СТРОГО 18+ І БЕЗ РАНОК-РЕЖИМУ"),
        ("КОЛИ ЗНАЙШОВ ПРИВІД НЕ ПРАЦЮВАТИ", "І ВІН НАВІТЬ ВИГЛЯДАЄ ЛЕГАЛЬНО"),
        ("НАСТРІЙ ПЕРЕМОЖЦЯ:", "«ТА Я КРАСАВЧИК, ПРОСТО ПРИЙМИ ЦЕ»"),
        ("КОЛИ ЗАКРИВ УСІ СПРАВИ ДО ОБІДУ", "І ТЕПЕР МОЖНА ПРОСТО ВИДОВУВАТИ"),
    ],
    "gloomy": [
        ("А ВЕЧЕРАМ ЗЕМЛЯ", "ОБЕРТАЄТЬСЯ НАВКОЛО МЕНЕ І МЕНІ ВАЖКО"),
        ("ОБЛИЧЧЯ КОЛИ КАЖУТЬ:", "«ТАМ ТРІШЕЧКИ ПОПРАЦЮВАТИ НА ВИХІДНИХ»"),
        ("НАСТРІЙ:", "«ХТО ПІДСТАВИВ? ЧОГО Я ТУТ?»"),
        ("КОЛИ ВТОМИВСЯ ЩЕ ДО ТОГО,", "ЯК ЩОСЬ ПОЧАВ РОБИТИ"),
        ("ПОХМУРИЙ ВАЙБ:", "«НЕ ВСІ ДОЖИВАЮТЬ ДО КОНЦЯ П'ЯТНИЦІ»"),
        ("КОЛИ ПОДИВИВСЯ В ГАМАНЕЦЬ,", "А ВІН ТАМ НАЧЕ ПРОСТО ДЛЯ КРАСИ"),
        ("КОЛИ КАЖУТЬ «НЕ СУМУЙ»", "А ТИ ПРОСТО В РЕЖИМІ ЕНЕРГОЗБЕРЕЖЕННЯ"),
        ("ПОНЕДІЛОК ЗРАНКУ:", "«А ХТО ЦЕЙ ЛЮДИНА У ДЗЕРКАЛІ?»"),
        ("КОЛИ ХОТІВ ВІДПОЧИТИ 15 ХВИЛИН,", "А ПРОКИНУВСЯ В ІНШІЙ РЕАЛЬНОСТІ"),
        ("НАСТРІЙ «НЕ ЧІПАЙТЕ МЕНЕ»:", "«Я ВЖЕ СКАЗАВ — НЕ СЬОГОДНІ»"),
        ("КОЛИ ПЛАНИ НА ВЕЧІР ЗМІНИЛИСЬ", "НА «ЛЕЖАТИ І ДИВИТИСЬ У СТЕЛЮ»"),
        ("КОЛИ ЗГАДАВ, ЩО ЗАВТРА ЗНОВУ", "ТРЕБА ПРОКИДАТИСЬ ПО БУДИЛЬНИКУ"),
        ("КОЛИ ВНУТРІШНІЙ ГОЛОС КАЖЕ:", "«ТА ПІШЛО ВОНО ВСЕ ДО БІСА»"),
        ("РЕЖИМ «ЗАЄБАЛО»:", "«ПРОСТО ДАЙТЕ МЕНІ ТИШУ І КАВУ»"),
        ("КОЛИ ЗРОЗУМІВ, ЩО ДО ВІДПУСТКИ", "ЩЕ ЯК ДО МІСЯЦЯ ПІШКИ"),
        ("НАСТРІЙ «18+ ЧЕРЕЗ БОЛЬОВИЙ ПОРІГ»:", "«Я ЦЬОГО НЕ ПРОСИВ, АЛЕ МАЮ»"),
        ("КОЛИ КАЖУТЬ «ТРИМАЙСЯ»", "А ТИ ВЖЕ НА ОДНІЙ СИЛІ ВОЛІ"),
        ("КОЛИ ЗАЙШОВ НА 5 ХВИЛИН", "А ЗАСТРЯГ НА ВЕСЬ ДЕНЬ"),
    ],
    "serious": [
        ("Я ЗАРАЗ СКАЖУ ОДНУ РІЧ,", "АЛЕ ВИ ЇЇ НЕ ЗРОЗУМІЄТЕ"),
        ("ДУЖЕ СЕРЙОЗНЕ ОБЛИЧЧЯ:", "«ХТО ДОЗВОЛИВ? ЧОМУ НЕ ПОГОДЖЕНО?»"),
        ("КОЛИ ВКЛЮЧИВ РЕЖИМ:", "«ЗАРАЗ БУДЕ РОЗБІР ПОЛЬОТІВ»"),
        ("ВИГЛЯД ТАКИЙ,", "НІБИ ЦЕ Я ПРИДУМАВ ІНТЕРНЕТ"),
        ("КОЛИ ПОДИВИВСЯ НА ПОМИЛКУ", "І ЗРОЗУМІВ, ЩО ВОНА ЖИВЕ СВОЇМ ЖИТТЯМ"),
        ("СТРОГИЙ ПОГЛЯД:", "«А ДЕ ДОКАЗИ? ДЕ ФАКТИ?»"),
        ("КОЛИ ХТОСЬ КАЖЕ «ТАМ І ТАК СОЙДЕ»", "А ТИ ВМИКАЄШ ВНУТРІШНЬОГО РЕВІЗОРА"),
        ("ПОГЛЯД НА 1000 КРОКІВ УПЕРЕД:", "«Я ВСЕ БАЧУ, Я ВСЕ РОЗУМІЮ»"),
        ("КОЛИ ПОЧАВ РОЗМОВУ ЗІ СЛІВ:", "«ДАВАЙТЕ ПОФІЛОСОФСТВУЄМО НА ЦЮ ТЕМУ»"),
        ("РЕЖИМ «СУВОРИЙ ЕКСПЕРТ»:", "«НЕ ВІРЮ. ПЕРЕВІРЯЙТЕ ЩЕ РАЗ»"),
        ("КОЛИ ЗАПИТАЛИ «ХТО ГОЛОВНИЙ?»", "А ТИ ПРОСТО ПОМОВЧАВ І ПОДИВИВСЯ"),
        ("СЕРЙОЗНИЙ ВАЙБ:", "«ТУТ ПОТРІБЕН ХОЛОДНИЙ РОЗУМ»"),
        ("КОЛИ СЛУХАЄШ ЧИЙСЬ МАЯЧНЮ", "І ДУМАЄШ: «БЛЯ, ЯК ТИ ДО ЦЬОГО ДОДУМАВСЯ?»"),
        ("ПОГЛЯД «ЗАРАЗ БУДЕ БОЛЯЧЕ»:", "«АБО ПО-МОЄМУ, АБО НІЯК»"),
        ("КОЛИ ХТОСЬ КАЖЕ «ВІДПОВІДАЛЬНІСТЬ НА МЕНІ»", "А ТИ ВЖЕ ЗНАЄШ, ЧИМ ЦЕ ЗАКІНЧИТЬСЯ"),
        ("РЕЖИМ «КАБІНЕТ МІНІСТРІВ»:", "«ПІДПИСУЙТЕ, АЛЕ БЕЗ САМОДІЯЛЬНОСТІ»"),
        ("КОЛИ ПОГЛЯД КАЖЕ:", "«ЦЕ НЕ ЖАРТ, ЦЕ РЕАЛЬНІСТЬ»"),
        ("СТРОГА ПРАВДА ЖИТТЯ:", "«ХТО НЕ ВСТИГ — ТОЙ ЗАПІЗНИВСЯ»"),
    ],
    "funny": [
        ("ОЦЕ ПОВОРОТ!", "А ХТО ЦЕ ЗРОБИВ, ЦІКАВО?"),
        ("КОЛИ ЗРОБИВ ВИГЛЯД,", "ЩО ВСЕ ЦЕ БУЛО ЗАДУМАНО ЗАЗДАЛЕГІДЬ"),
        ("Я ПІСЛЯ ФРАЗИ:", "«ТА ЗАРАЗ ШВИДКО ЗА 5 ХВИЛИН»"),
        ("КОЛИ СПРОБУВАВ ПРОСТО ПОСТОЯТИ,", "А ВИЙШОВ ЦІЛИЙ СЮЖЕТ"),
        ("РЕАКЦІЯ НА «НЕПЕРЕДБАЧУВАНІ ОБСТАВИНИ»:", "«ЗНОВУ ВОНИ?!»"),
        ("КОЛИ ЗАБУВ СЛОВА ПОСЕРЕД РЕЧЕННЯ", "І ДОКРУТИВ КІНЦОВКУ НА ХОДУ"),
        ("КОЛИ НЕ ПОЧУВ З ТРЕТЬОГО РАЗУ", "І ПРОСТО ЗАСМІЯВСЯ У ВІДПОВІДЬ"),
        ("КОЛИ ЗАЙШОВ У МАГАЗИН ЗА ХЛІБОМ", "А ВИЙШОВ З ЦІЛИМ ПАКЕТОМ ДРІБНИЦЬ"),
        ("Я, КОЛИ ХТОСЬ КАЖЕ:", "«ТАМ НІЧОГО СКЛАДНОГО НЕМАЄ»"),
        ("КОЛИ СКАЗАЛИ «ЗРОБИ НОРМАЛЬНЕ ФОТО»", "А ВИЙШОВ ОЦЕЙ ШЕДЕВР"),
        ("МОЯ РЕАКЦІЯ НА:", "«А ДАВАЙ ЩЕ ОДИН КАДР, ЦЕЙ НЕ ВДАВСЯ»"),
        ("КОЛИ ПІШОВ ПО ВОДУ", "І ЗАБУВ, НАВІЩО ВСТАВ ЗІ СТІЛЬЦЯ"),
        ("КОЛИ ХОТІВ СКАЗАТИ РОЗУМНО,", "А ВИЙШЛО ЯК ЗАВЖДИ — ЧИСТО НА ХАРИЗМІ"),
        ("МОМЕНТ, КОЛИ ЗРОЗУМІВ:", "«НУ ОЦЕ МИ І ПРИЇХАЛИ, БЛЯХА»"),
        ("КОЛИ ПЛАН БУВ ІДЕАЛЬНИМ,", "ДОКИ НЕ ПОЧАЛОСЯ ЖИТТЯ"),
        ("РЕЖИМ «18+ БЕЗ ГАЛЬМ»:", "«Я Ж КАЗАВ — НЕ ТРЕБА БУЛО ЧІПАТИ»"),
        ("КОЛИ ЗРОБИВ ЛИЦЕ «Я НЕ В КУРСІ»", "ХОЧА САМ ВСЕ БАЧИВ З ПЕРШОГО РЯДУ"),
        ("КОЛИ ВИЙШЛО СМІШНО І СТРАШНО ОДНОЧАСНО:", "«А ШО ЦЕ БУЛО ВЗАГАЛІ?!»"),
    ],
}

ALL_PHRASES = [(mood, t, b) for mood, items in MEME_BANK.items() for (t, b) in items]
recent_keys = []

def pick_from_bank(mood: str | None = None) -> tuple[str, str]:
    global recent_keys
    candidates = MEME_BANK.get(mood or "", [])
    if not candidates:
        pool = ALL_PHRASES
    else:
        pool = [(mood, t, b) for (t, b) in candidates]

    fresh = [item for item in pool if item not in recent_keys]
    chosen = random.choice(fresh if fresh else pool)

    recent_keys.append(chosen)
    if len(recent_keys) > 24:
        recent_keys.pop(0)

    return chosen[1], chosen[2]

class ImagePayload(BaseModel):
    image_base64: str

class MemeSavePayload(BaseModel):
    image_base64: str
    top_text: str = ""
    bottom_text: str = ""

def match_meme_from_bank(image_base64: str) -> tuple[str, str]:
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        return pick_from_bank()

    try:
        _, encoded = image_base64.split(",", 1)
        img_bytes = base64.b64decode(encoded)
        image = Image.open(BytesIO(img_bytes))

        catalog = {
            mood: [{"id": idx, "top": t, "bottom": b} for idx, (t, b) in enumerate(items)]
            for mood, items in MEME_BANK.items()
        }

        client = genai.Client(api_key=api_key)
        prompt = (
            "Подивися на фото людини та її емоцію/настрій (веселий, похмурий, серйозний, смішний/розгублений). "
            "Обери з каталогу НАЙКРАЩИЙ готовий мемний підпис під цей настрій. "
            "НЕ вигадуй власних фраз — бери лише з каталогу нижче. "
            f"Каталог: {json.dumps(catalog, ensure_ascii=False)} "
            'Відповідай СТРОГО JSON: {"mood": "happy|gloomy|serious|funny", "id": 0}'
        )

        response = client.models.generate_content(
            model="gemini-3.5-flash-lite",
            contents=[image, prompt],
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                temperature=0.65,
            ),
        )

        data = json.loads(response.text)
        mood = str(data.get("mood", "")).strip()
        idx = data.get("id")

        if mood in MEME_BANK and isinstance(idx, int) and 0 <= idx < len(MEME_BANK[mood]):
            top, bottom = MEME_BANK[mood][idx]
            key = (mood, top, bottom)
            if key not in recent_keys:
                recent_keys.append(key)
                if len(recent_keys) > 24:
                    recent_keys.pop(0)
                return top, bottom
            return pick_from_bank(mood)

        return pick_from_bank(mood)
    except Exception as e:
        print("Помилка підбору з каталогу:", repr(e))
        return pick_from_bank()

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
    top, bottom = match_meme_from_bank(payload.image_base64)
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
