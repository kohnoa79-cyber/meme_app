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
        ("УСМІХАЄШСЯ, НІБИ ЩОСЬ ВМІЄШ", "А ПО ФАКТУ ЗНОВУ ПРОЇБАВСЯ"),
        ("РАДІЄ, БО ЗНАЙШОВ 20 ГРН", "І ВЖЕ УЯВИВ СЕБЕ МІЛЬЯРДЕРОМ"),
        ("ТАКЕ ЩАСЛИВЕ ЛИЦЕ,", "НІБИ ХОЧ РАЗ ДОДУМАВСЯ ДО ПРАВДИ"),
        ("ШКАЛА САМОВПЕВНЕНОСТІ: 100%", "ШКАЛА АДЕКВАТНОСТІ: ДЕСЬ У ПІДВАЛІ"),
        ("ЗАДОВОЛЕНИЙ, ЯК КІТ НА КАСІ", "ХОЧА В КИШЕНІ ВІТЕР І ДІРКА"),
        ("СЬОГОДНІ ВІН НА ЧІЛІ", "ЗАВТРА ЗНОВУ БУДЕ НИТИ"),
        ("ПІДКОРЮВАЧ ДИВАНУ", "ВЗЯВ ЧЕРГОВИЙ НЕВИДИМИЙ ТРОФЕЙ"),
        ("ОЦЕ ЕБАЛО ПОЗИТИВУ", "МОЖНА ПРОДАВАТИ ЯК ЗАСПОКІЙЛИВЕ"),
        ("КОЛИ ЗДАЛОСЯ, ЩО ТИ ТОП", "АЛЕ КАМЕРА ВСЕ БАЧИТЬ І РЖЕ"),
        ("ВИГЛЯДАЄ ТАК, НІБИ ПЛАН Є", "АЛЕ В ГОЛОВІ ПРОСТО ПЕРЕКОТІ-ПОЛЕ"),
        ("ПОЗИТИВ НА МІНІМАЛКАХ", "ПРОСТО НЕ ДАЙТЕ ЙОМУ НІЧОГО ДОВІРЯТИ"),
        ("УСМІШКА НА МІЛЬЙОН", "ЯКОСТІ — НА ДВІ КОПІЙКИ"),
        ("ЗНОВУ РАДІЄ ДРІБНИЦЯМ", "БО НА НОРМАЛЬНЕ НЕ ВИСТАЧАЄ МІЗКІВ"),
        ("ГЕРОЙ СВОГО ВЛАСНОГО ЦИРКУ", "КВИТКИ ВЖЕ РОЗКУПЛЕНІ"),
        ("ЛИЦЕ «Я ВСЕ ПОРІШАВ»", "НАСПРАВДІ ТІЛЬКИ ЩОСЬ НАКОСЯЧИВ"),
        ("ЗАРАЗ БИ ЙОМУ ЩЕ РОЗУМУ", "АЛЕ ВИДАЛИ ОДНУ УСМІШКУ"),
        ("СВЯТКУЄ ПЕРЕМОГУ НАД ЗДОРОВИМ ГЛУЗДОМ", "І ЙДЕ ДАЛІ ПО ГРАБЛЯХ"),
        ("ЕТАЛОННИЙ ВАЙБ «ПОХУЙ, ПЛЯШЕМ»", "ПОКИ НЕ ПРИЛЕТІЛА ОБРАТКА"),
    ],
    "gloomy": [
        ("ЗНОВУ СТРАЖДАЄ НА РІВНОМУ МІСЦІ", "АЖ СЛЬОЗИ НАВІРТАЮТЬСЯ ЗІ СМІХУ"),
        ("ВИРАЗ ЛИЦЯ: «МЕНЕ ВСІ ОБИДИЛИ»", "ХОЧА САМ ЖЕ Й ЗАМУТИВ ЦЮ ХУЙНЮ"),
        ("ВТОМИВСЯ ВІД ТОГО,", "ЩО НІХУЯ НЕ РОБИВ ЦІЛИЙ ДЕНЬ"),
        ("ЕМО-РЕЖИМ АКТИВОВАНО", "ДРАМИ БІЛЬШЕ, НІЖ СПРАВ"),
        ("ДИВИТЬСЯ, НІБИ ЙОМУ ЗАБОРОНИЛИ", "ПОБІДИТИ В КОНКУРСІ НИТТЯ"),
        ("СКОРБОТНЕ ЇБАЛО ДНЯ", "ЗАЙМАЄ ПЕРШЕ МІСЦЕ БЕЗ КАСТИНГУ"),
        ("ЗНОВУ ВСІ ВИГЛЯДАЮТЬ КРУТО", "КРІМ ЦЬОГО ЗАМУЧЕНОГО КАДРА"),
        ("НАСТРІЙ: «НЕ ЧІПАЙТЕ МЕНЕ, Я В ОФІСІ»", "А САМ ПРОСТО ЛЕЖИТЬ І ТУПИТЬ"),
        ("СТРАЖДАЄ ТАК, НІБИ ПІДНЯВ СТО ТОНН", "А ПО ФАКТУ ПРОСТО ВСТАВ НЕ З ТІЄЇ НОГИ"),
        ("ЖЕРТВА ВЛАСНИХ ДУРНИХ РІШЕНЬ", "ЗНОВУ ШУКАЄ ВИННИХ НАВКОЛО"),
        ("ПОХМУРИЙ, ЯК ПОНЕДІЛОК У КІНЦІ МІСЯЦЯ", "КОЛИ ЗАРПЛАТА ЩЕ НА ГОРИЗОНТІ"),
        ("ДИВИТЬСЯ ТАК, НІБИ ЩОЙНО ПОБАЧИВ", "СВІЙ БАЛАНС І ПЛАНИ НА ЖИТТЯ"),
        ("ЗАЙОБАНЕ ЇБАЛО ЕКСПЕРТА", "З УСІХ ПИТАНЬ НІ ПРО ЩО"),
        ("ПІДГОТУВАВСЯ ДО ВЕЛИКОЇ ТРАГЕДІЇ", "АЛЕ ПРОСТО ЗАБУВ ДЕ КЛЮЧІ"),
        ("ВСЕ ПОГАНО, ВСЕ ПРОПАЛО", "АЛЕ ЧАЙНИК ЗАКИПІВ — ВЖЕ УСПІХ"),
        ("РОБИТЬ ВИГЛЯД, ЩО МАЄ ГЛИБОКИЙ ВНУТРІШНІЙ СВІТ", "А ТАМ ПРОСТО ШУМ У ВУХАХ"),
        ("РЕЖИМ «МЕНІ БОЛЯЧЕ ВІД ЛОГІКИ»", "БО ВОНА ЗАЧАСТУ ПРОТИ НЬОГО"),
        ("ЗНОВУ ХТОСЬ НЕ ОЦІНИВ ГЕНІЯ", "ЯКИЙ НАВІТЬ НЕ ПОЧАВ"),
    ],
    "serious": [
        ("ВКЛЮЧИВ РЕЖИМ «ВЕЛИКИЙ БОС»", "ХОЧА НАВІТЬ СОБІ НЕ УКАЗ"),
        ("ДИВИТЬСЯ ТАК, НІБИ ЩОЙНО ПРОЧИТАВ", "ІНСТРУКЦІЮ ДО ВЛАСНОГО ЖИТТЯ"),
        ("СЕРЙОЗНЕ ЛИЦЕ НА ПАСПОРТ", "ЩОБ ВСІ ДУМАЛИ, ЩО ЦЕ НЕ ЖАРТ"),
        ("НАСУПИВСЯ, ЯК ГЛАВБУХ ПЕРЕД ЗВІТОМ", "АЛЕ ПРОСТО НЕ МОЖЕ ЗГАДАТИ ПАРОЛЬ"),
        ("РОБИТЬ ВИГЛЯД, ЩО ВСЕ КОНТРОЛЮЄ", "ХОЧА ВЖЕ ЗАГУБИВ НИТКУ РОЗМОВИ"),
        ("СУВОРИЙ ПОГЛЯД ПРОФЕСОРА", "З КАФЕДРИ НЕЗРОЗУМІЛОЇ ХУЙНІ"),
        ("ЗАРАЗ ВИДАСТЬ УМНУ ДУМКУ", "АЛЕ ПОКИ ПРОСТО МОВЧИТЬ І СУПИТЬСЯ"),
        ("ПОГЛЯД «Я ВСЕ ЗНАЮ»", "ПІДТВЕРДЖЕНИЙ НУЛЕМ ФАКТІВ"),
        ("ПОВАЖНИЙ, НІБИ ПІДПИСУЄ КОНТРАКТ", "А НАСПРАВДІ ВИБИРАЄ ШАУРМУ"),
        ("ГОЛОВНИЙ РЕВІЗОР ЧУЖИХ ПОМИЛОК", "СВОЇ ЗАМІТАЄ ПІД КИЛИМ"),
        ("ДИВИТЬСЯ ТАК СУВОРО,", "НІБИ ХТОСЬ ЗНОВУ СКАЗАВ ПРАВДУ"),
        ("РЕЖИМ «НЕ ПЕРЕБИВАЙТЕ, Я ДУМАЮ»", "ПРОЦЕС ТРИВАЄ ТРЕТІЙ РІК"),
        ("АВТОРИТЕТ В ОЧАХ САМОГО СЕБЕ", "НА ЦЬОМУ ПОВНОВАЖЕННЯ ВСЕ"),
        ("РОЗУМНИЙ ВИГЛЯД ПОРТИТЬ", "ТІЛЬКИ САМ ВИРАЗ ОБЛИЧЧЯ"),
        ("ЗАРАЗ БУДЕ ЛЕКЦІЯ ПРО УСПІХ", "ВІД ЛЮДИНИ, ЯКА ЗНОВУ ЗАПІЗНИЛАСЬ"),
        ("ПОГЛЯД «Я НЕ ЗЛЮСЬ, Я РОЗЧАРОВАНИЙ»", "ПІДХОДИТЬ ДЛЯ БУДЬ-ЯКОЇ ХУЙНІ"),
        ("СИДИТЬ І ФІЛОСОФСТВУЄ", "ЗАМІСТЬ ТОГО, ЩОБ ЩОСЬ ЗРОБИТИ"),
        ("ЗАЛІЗНЕ ЛИЦЕ «ПОЧНЕМО З ПОЧАТКУ»", "КОЛИ ЗНОВУ ВСІ ЗАПОРОЛИ"),
    ],
    "funny": [
        ("ОЦЕ Ж ТРЕБА БУЛО ТАК", "ОПОЗОРИТИСЬ НА РІВНОМУ МІСЦІ"),
        ("ДИВИТЬСЯ ТАК, НІБИ ЩОЙНО ЗРОЗУМІВ", "ЧОМУ ЙОГО НІХТО НЕ БЕРЕ В СЕРЙОЗ"),
        ("КОЛИ СПРОБУВАВ ЗРОБИТИ КРАСИВО", "А ВИЙШОВ ЧИСТИЙ КРІНЖ"),
        ("ЗАВИС, ЯК СТАРИЙ РОУТЕР", "ПІД ЧАС ЗАВАНТАЖЕННЯ ЗДОРОВОГО ГЛУЗДУ"),
        ("ОБЛИЧЧЯ «А ЩО, ВЖЕ ПОЧАЛОСЯ?»", "ХОЧА ВСІ ДАВНО В КУРСІ"),
        ("ЗНОВУ ВТРАТИВ ДУМКУ", "ЩЕ НА ПЕРШОМУ СЛОВІ"),
        ("ВИГЛЯДАЄ ТАК, НІБИ ЩОЙНО ВПАВ", "ЗІ СТІЛЬЦЯ І ЗРОБИВ ВИГЛЯД, ЩО ТАК І ТРЕБА"),
        ("ШІ ПОДИВИВСЯ НА ЦЕ ФОТО", "І САМ ЗАПРОСИВ ВИХІДНИЙ"),
        ("КОЛИ ХОТІВ ЗАСВІТИТИСЬ РОЗУМОМ", "АЛЕ ОСВІТЛЕННЯ ВИМКНУЛИ"),
        ("ЛИЦЕ «ЦЕ НЕ Я, ВОНО САМО»", "КЛАСИКА ЖАНРУ НА ВСІ ЧАСИ"),
        ("ЗНОВУ КОСЯК НА КОСЯКУ", "АЛЕ СТИЛЬ ВИТРИМАНИЙ"),
        ("ДИВИТЬСЯ ТАК, НІБИ ПЕРШИЙ РАЗ БАЧИТЬ", "ВЛАСНУ РЕАКЦІЮ НА ДРІБНИЦІ"),
        ("ВІДЧУТТЯ, ЩО В ГОЛОВІ КРУТИТЬСЯ", "ОДИН КОЛЕСАТИЙ ХОМ'ЯК І ТО ВТОМИВСЯ"),
        ("ПІДБІРКА «ЯК НЕ ТРЕБА РОБИТИ»", "ОДНЕ ФОТО ЗАМІСТЬ ЦІЛОГО ГАЙДУ"),
        ("ТАКИЙ ЗДИВОВАНИЙ,", "НІБИ САМ НЕ ЗНАВ, ЩО НАТВОРИВ"),
        ("КОЛИ ПЛАН БУВ «НА ШАРУ»", "А ШАРА СЬОГОДНІ ВІДПУСТИЛА"),
        ("РОБИТЬ ЛИЦЕ «Я В ДОМІКУ»", "КОЛИ ПРИХОДИТЬ ЧАС ВІДПОВІДАТИ"),
        ("ШЕДЕВР У СТИЛІ «НУ Й ХУЙНЯ ВИЙШЛА»", "АЛЕ З ПЕЧАТКОЮ ЯКОСТІ"),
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
            "Подивися на фото людини та її вираз обличчя/емоцію (веселий, похмурий, серйозний, смішний/розгублений). "
            "Обери з каталогу НАЙКРАЩИЙ їдкий мемний підкол/стьоб під цей кадр. "
            "НЕ вигадуй власних фраз — бери лише з каталогу нижче. "
            f"Каталог: {json.dumps(catalog, ensure_ascii=False)} "
            'Відповідай СТРОГО JSON: {"mood": "happy|gloomy|serious|funny", "id": 0}'
        )

        response = client.models.generate_content(
            model="gemini-3.5-flash-lite",
            contents=[image, prompt],
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                temperature=0.75,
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
