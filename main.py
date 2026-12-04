import base64
import binascii
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeoutError
from io import BytesIO
import json
import os
import random
import re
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
MAX_GEMINI_RETRIES = 2

ALLOWED_CAPTION_RE = re.compile(r"^[А-Яа-яІіЇїЄєҐґ0-9\s,.\-–—!?…:;()«»'’\"]+$")
LATIN_WORD_RE = re.compile(r"[A-Za-z]")

MODE_PROMPTS = {
    "hard": (
        "Зроби ПОВНИЙ РОЗЙОБ: максимально жорсткий, безжальний, цинічний, 18+ мемний стьоб у стилі "
        "жорсткого чорного гумору та брутальної підйобки (жорсткий сленг, матюки, чорний гумор, гострі уколи, "
        "щоб аж задівало і викликало істеричний регіт). Жодних м'яких фраз, ввічливості чи солодкавих цитат."
    ),
    "face": (
        "Зроби жорсткий 18+ мемний розйоб СТРОГО по виразу обличчя, погляду, міміці, втомі чи пафосу людини "
        "на фото. Бий влучно й цинічно в те, що читається на пиці в цей момент, з жорстким сленгом і чорним гумором."
    ),
    "absurd": (
        "Зроби дикий, абсурдний, несподіваний 18+ мемний стьоб на межі чорного гумору й шизо-логіки. "
        "Неочікувані паралелі, жорсткий сленг, різкі панчі та повний треш без нудної води."
    ),
}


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
    ("БЕЗ ПОЩАДИ ЯК ПОПРОСИШ", ""),
    ("ХУЙНЯ СТАЄТЬСЯ, ЗВИКАЙ", ""),
    ("НЕ ТРІСНУ, ХОЧ І НА МІЖІ", ""),
    ("ЗАКРИЙ РОТ І СЛУХАЙ ФАКТИ", ""),
    ("ВСЕ ПІД КОНТРОЛЕМ, КРІМ НЕРВІВ", ""),
    ("БАЗАР НУЛЬ, РУКИ В ДІЛІ", ""),
    ("НЕ ПОПАДЕШ, ЯКЩО НЕ ВЛУЧИШ", ""),
    ("ОСТАННЄ ПОПЕРЕДЖЕННЯ — ДАЛІ ПОХУЙ", ""),
    ("ЖИТТЯ ВДАЛОСЬ, АЛЕ НЕ З ПЕРШОГО РАЗУ", ""),
    ("ЖОДНИХ ВИПРАВДАВАНЬ, ТІЛЬКИ РЕЗУЛЬТАТ", ""),
    ("ТИХО НЕ БУДЕ, БУДЕ ГУЧНО", ""),
    ("НЕ ПАДАЮ, ПРОСТО ПЕРЕВІРЯЮ ПІДЛОГУ", ""),
    ("ХОЛОДНА ГОЛОВА І ГАРЯЧА ВІДПОВІДЬ", ""),
    ("ПРАВИЛА ПРОСТІ — НЕ ЗАВАЖАЙ", ""),
    ("ФІНАЛЬНИЙ АКОРД ЗАВІСИ", ""),
    ("МЕНШЕ СЛІВ, БІЛЬШЕ ДІЛА НАХУЙ", ""),
    ("ПОХУЙ НА ДУМКУ, ГОЛОВНЕ РЕЗУЛЬТАТ", ""),
    ("НЕ ПОДОБАЄТЬСЯ? ВІД’ЄБИСЬ", ""),
    ("ТЕРПІННЯ ЛОПНУЛО, ТЕПЕР ЖОРСТКО", ""),
    ("ПРАВДА В ОЧІ: БОЛЯЧЕ, АЛЕ ЧЕСНО", ""),
    ("НІЯКОЇ ЖАЛОСТІ, ТІЛЬКИ ФАКТИ", ""),
    ("ЗАЙВІ ПИТАННЯ ЙДУТЬ НАХУЙ", ""),
    ("СЛОВА ДЕШЕВІ, ВЧИНКИ ДОРОГІ", ""),
    ("ОЧІКУВАННЯ ЗДОХЛИ, ЗАЛИШИВСЯ ПІЗДЕЦЬ", ""),
    ("РОЗМОВА ЗАКІНЧЕНА, ЩО НЕ ЯСНО?", ""),
    ("ПОЗИЦІЯ ЧІТКА, БЕЗ КОМПРОМІСІВ", ""),
    ("НЕ ЗЛАМАТИ, НАВІТЬ НЕ НАМАГАЙСЯ", ""),
    ("ІЛЮЗІЇ В СМІТНИК, ХОЛОДНИЙ РОЗРАХУНОК", ""),
    ("ХАРАКТЕР ВАЖКИЙ, НЕ ДЛЯ ВСІХ", ""),
    ("КРАПКА ПОСТАВЛЕНА, ДАЛІ САМ", ""),
    ("ЇБАЛО ЛЮДИНИ, ЯКУ НАВІТЬ ПЕКЛО ВІДМОВИЛОСЬ ПРИЙНЯТИ БЕЗ ДОПЛАТИ", ""),
    ("ВИГЛЯДАЄ ТАК, НІБИ ПЕРЕЖИВ ТРИ ПОХМІЛЛЯ, РОЗЛУЧЕННЯ І ВИГНАННЯ З РАЮ", ""),
    ("КОЛИ ПРИРОДНИЙ ВІДБІР ВЗЯВ ПАУЗУ, ЩОБ ПРОСТО ПОРЖАТИ З ЦЬОГО КАДРУ", ""),
    ("ЖИВИЙ ДОКАЗ ТОГО, ЩО ІНСТРУКЦІЮ ДО МІЗКІВ ТАК І НЕ ПРОЧИТАЛИ", ""),
    ("ДИВИТЬСЯ ТАК, НІБИ ЩОЙНО ПОБАЧИВ СВІЙ НЕКРОЛОГ ІЗ ПРИПИСКОЮ «НУ БУВАЄ»", ""),
    ("ПОГЛЯД «МЕНІ ВЖЕ ПОХУЙ», АЛЕ КАРМА ВСЕ ОДНО ДОЖЕРАЄ НАЖИВЦЯ", ""),
    ("ШІ ПОДИВИВСЯ НА ЦЕ ЛИЦЕ І ПОПРОСИВ ВИДАЛИТИ ЙОГО З БАЗИ", ""),
    ("РЕЖИМ «Я НЕ В КУРСІ, ВОНО САМО» ВКЛЮЧАЄТЬСЯ ЗА 0.1 СЕК ДО ПОВНОГО ПИЗДЕЦЮ", ""),
    ("ЛИЦЕ ЛЮДИНИ, ЯКА ЗНОВУ ПОВІРИЛА ВЛАСНІЙ БАШЦІ НА 100%", ""),
    ("ЧОРНИЙ ПОЯС З ДУРНИХ РІШЕНЬ ЗНОВУ ВИЙШОВ НА ТАТАМІ БЕЗ ГОЛОВИ", ""),
    ("ДИВИТЬСЯ З ТАКИМ ВИГЛЯДОМ, НІБИ ЩОЙНО ПОХОВАВ ОСТАННІ ІЛЮЗІЇ", ""),
    ("КОЛИ В ГОЛОВІ ЗАМІСТЬ ДУМОК ГРАЄ ПОХОРОННИЙ МАРШ ПО ЗДОРОВОМУ ГЛУЗДУ", ""),
    ("АБСОЛЮТНИЙ ЧЕМПІОН З ПОНТІВ БЕЗ ЄДИНОГО МОЗКОВОГО СИГНАЛУ", ""),
    ("ОБЛИЧЧЯ «ХТО ЦЕ ЗРОБИВ?», ХОЧА ТИ САМ УСЕ ПІДПАЛИВ", ""),
    ("КОЛИ В ГОЛОВІ КРУТИТЬСЯ ОДНА ДУМКА: «БЛЯ, А ШО Я ВЗАГАЛІ ТУТ ЗАБУВ?»", ""),
    ("ЖОРСТКИЙ ВАЙБ «МЕНЕ НЕ ЗЛАМАТИ», БО ЛАМАТИ ТАМ НІЧОГО ВЖЕ ДАВНО", ""),
    ("ЗАЙОБАНЕ ЇБАЛО ЕКСПЕРТА З УСІХ ПИТАНЬ НІ ПРО ЩО", ""),
    ("ШЕДЕВР У СТИЛІ «НУ Й ХУЙНЯ ВИЙШЛА», АЛЕ З ПЕЧАТКОЮ ЯКОСТІ", ""),
    ("ДИВИТЬСЯ ТАК, НІБИ ЩОЙНО ПРОДАВ СВОЮ СОВІСТЬ ЗА ПАЧКУ СУХАРИКІВ", ""),
    ("КОЛИ РОЗУМ ПРИЙШОВ ПІЗНО, А ПОХМІЛЛЯ ПРИЙШЛО ВЧАСНО", ""),
    ("ЗАРАЗ ВИДАСТЬ БАЗУ НА 1000 IQ, А НА ВИХОДІ БУДЕ ЧИСТИЙ БРЕД", ""),
    ("ПОГЛЯД ЛЮДИНИ, ЯКА ЩОЙНО ВІДХИЛИЛА ВЛАСНИЙ ЗДОРОВИЙ ГЛУЗД", ""),
    ("ВИГЛЯДАЄ ТАК, НІБИ ВЧОРА БУВ ЦАРЕМ ВЕЧІРКИ, А СЬОГОДНІ — ТРУП", ""),
    ("КОЛИ В ГОЛОВІ ВІДБУЛОСЬ КОРОТКЕ ЗАМИКАННЯ ЗДОРОВОГО ГЛУЗДУ", ""),
    ("ЇБАЛО «ТА Я Ж НЕ ВИНЕН» НА НАСТУПНИЙ ДЕНЬ ПІСЛЯ ТРЕШУ", ""),
    ("ДИВИТЬСЯ ТАК, НІБИ ЩОЙНО ЗРОЗУМІВ, ЩО ВЕСЬ ЦЕЙ ЦИРК — ПРО НЬОГО", ""),
    ("ПОВНИЙ НАБІР ВПЕВНЕНОСТІ БЕЗ ЖОДНОГО ПІДТВЕРДЕННЯ В РЕАЛЬНОСТІ", ""),
    ("КОЛИ ПОГЛЯД КАЖЕ «Я ВСІХ ПЕРЕХИТРЮ», А ПЕРЕХИТРИВ ТІЛЬКИ САМОГО СЕБЕ", ""),
    ("СИДИТЬ І ДУМАЄ, КУДИ ЗНИКЛИ ОСТАННІ КРАПЛІ АДЕКВАТНОСТІ", ""),
    ("ЧЕРГОВИЙ ШЕДЕВР З СЕРІЇ «НУ А ШО МОГЛО ПІТИ НЕ ТАК?»", ""),
    ("ДИВИТЬСЯ ТАК, НІБИ ЩОЙНО ПРОЧИТАВ СВІЙ ДІАГНОЗ В ОЧАХ ПЕРЕХОЖИХ", ""),
    ("ЖОРСТКИЙ ВІДПОЧИНОК ВІД РОЗУМУ ТРИВАЛІСТЮ В УСЕ ЖИТТЯ", ""),
    ("КОЛИ НА ЛИЦІ НАПИСАНО: «НЕ ЧІПАЙ, ВОНО І ТАК ЛЕДЬ ТРИМАЄТЬСЯ»", ""),
    ("ВИРАЗ ОБЛИЧЧЯ «Я ЗАРАЗ УСЕ ПОРІШАЮ» ЗА П’ЯТЬ ХВИЛИН ДО ПОВНОГО ПРОВАЛУ", ""),
    ("ДИВИТЬСЯ ТАК, НІБИ ЩОЙНО ПОБАЧИВ СВІЙ ІСТОРИЧНИЙ ПРОЙОБ У ПРЯМОМУ ЕФІРІ", ""),
    ("ЗАЛІЗНА ЛОГІКА П’ЯНИЦІ І ФІЛОСОФА В ОДНОМУ ПОТРЬОПАНОМУ ФЛАКОНІ", ""),
    ("КОЛИ В ГОЛОВІ КРУТИТЬСЯ ТІЛЬКИ «БЛЯХА, НАВІЩО Я ЦЕ СКАЗАВ?»", ""),
    ("ЕТАЛОННИЙ ПРИКЛАД ТОГО, ЯК НЕ ТРЕБА РОБИТИ З ПЕРШОГО РАЗУ", ""),
    ("ДИВИТЬСЯ ТАК, НІБИ ЩОЙНО ЗДАВ ОСТАННІЙ БАСТІОН ЗДОРОВОГО ГЛУЗДУ", ""),
    ("ПОГЛЯД «МЕНІ ПОХУЙ, Я В КАСЦІ», ХОЧА КАСКИ НА ГОЛОВІ НЕМАЄ", ""),
    ("КОЛИ ВЕЧІР ПІШОВ НЕ ЗА ПЛАНОМ, А ПЛАНУ ВЗАГАЛІ І НЕ БУЛО", ""),
    ("ПОГЛЯД ЛЮДИНИ, ЯКА ЗНОВУ ПЕРЕПЛУТАЛА СМІЛИВІСТЬ ЗІ СЛАБОУМСТВОМ", ""),
    ("ЕТАЛОННИЙ ПОРТРЕТ ФРАЗИ «ТАМ УСЕ ПІД КОНТРОЛЕМ» ПЕРЕД КАТАСТРОФОЮ", ""),
    ("ДИВИТЬСЯ ТАК, НІБИ ЩОЙНО ПОБАЧИВ СВІЙ КРЕДИТНИЙ РЕЙТИНГ І ПОСИВІВ", ""),
    ("КОЛИ В ГОЛОВІ ОДИН СІРНИК І ЦІЛА КАСКАДА ПОРОХОВИХ БОЧОК", ""),
    ("ВИРАЗ ЛИЦЯ «Я ЗНАЮ, ЩО РОБЛЮ» ВІД ЯКОГО ПЛАЧЕ НАВІТЬ СТАТИСТИКА", ""),
    ("ДИВИТЬСЯ ТАК, НІБИ ЩОЙНО ПОНЯВ, ЩО ВЕЧІРКА ВЖЕ ДАВНО ЗАКІНЧИЛАСЬ", ""),
    ("ПОВНЕ ВПЕВНЕНЕ ЇБАЛО НА ПОРОЖНЬОМУ МІСЦІ БЕЗ ЖОДНОЇ ПРИЧИНИ", ""),
    ("КОЛИ ХОТІВ ЗРОБИТИ «ПО КРАСОТІ», АЛЕ РУКИ РОСТУТЬ ІЗ ДУПИ", ""),
    ("ГОНОРУ — ЯК У ЦАРЯ ГОРИ, ККД — ЯК У МОКРОГО СІРНИКА", ""),
]

_deck: list[tuple[str, str]] = []
_recent_texts: list[str] = []


def _refill_deck() -> None:
    global _deck
    _deck = list(ROAST_CAPTIONS)
    random.shuffle(_deck)


def _clean_caption_text(text: str) -> str:
    cleaned = re.sub(r"\s+", " ", (text or "").strip())
    cleaned = re.sub(r"([!?.,…])\1{1,}", r"\1", cleaned)
    return cleaned.strip(" \t\r\n\"'`")


def _merge_single_caption(top: str, bottom: str) -> str:
    t = _clean_caption_text(top)
    b = _clean_caption_text(bottom)
    if t and b:
        if t.rstrip(".!?…").upper() == b.rstrip(".!?…").upper():
            return t
        sep = " " if t[-1] in ".!?…" else ". "
        return _clean_caption_text(f"{t}{sep}{b}")
    return t or b


def _is_clean_ukrainian_caption(text: str) -> bool:
    if not text or len(text) < 4:
        return False
    if LATIN_WORD_RE.search(text):
        return False
    if not ALLOWED_CAPTION_RE.fullmatch(text):
        return False
    cyrillic_letters = re.findall(r"[А-Яа-яІіЇїЄєҐґ]", text)
    if len(cyrillic_letters) < 3:
        return False
    return True


def _remember_caption(top: str, bottom: str) -> None:
    combined = _merge_single_caption(top, bottom).upper()
    if combined and combined not in _recent_texts:
        _recent_texts.append(combined)
        if len(_recent_texts) > 30:
            _recent_texts.pop(0)


def pick_roast() -> tuple[str, str]:
    if not _deck:
        _refill_deck()
    chosen = _deck.pop()
    single = _merge_single_caption(chosen[0], chosen[1])
    _remember_caption(single, "")
    return single, ""


def _decode_base64_image(data_url_or_b64: str) -> bytes:
    raw = data_url_or_b64.split(",", 1)[1] if "," in data_url_or_b64 else data_url_or_b64
    try:
        return base64.b64decode(raw, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise HTTPException(status_code=400, detail="Некоректне зображення") from exc


class ImagePayload(BaseModel):
    image_base64: str
    mode: str = "hard"


class MemeSavePayload(BaseModel):
    image_base64: str
    top_text: str = ""
    bottom_text: str = ""


def _call_gemini_roast(image_base64: str, api_key: str, mode: str) -> tuple[str, str] | None:
    img_bytes = _decode_base64_image(image_base64)
    image = Image.open(BytesIO(img_bytes))
    client = genai.Client(api_key=api_key)
    style_instruction = MODE_PROMPTS.get(mode, MODE_PROMPTS["hard"])

    for attempt in range(MAX_GEMINI_RETRIES):
        avoid_list = "\n".join(f"- {item}" for item in _recent_texts[-15:])
        strict_lang_note = (
            " УВАГА: попередній варіант містив сторонні символи або латиницю. "
            "Пиши ВИКЛЮЧНО українською кирилицею без жодної англійської літери чи дивного символу."
            if attempt > 0
            else ""
        )
        prompt = (
            "Подивися на це фото людини та її вираз обличчя. "
            f"{style_instruction} "
            "Напиши ТІЛЬКИ ОДИН цілісний мемний підпис (6-12 слів) чистою, грамотною природною українською мовою "
            "без орфографічних помилок, без друкарських помилок і без вставки англійських чи інших слів."
            f"{strict_lang_note} "
            "Не діли фразу на два окремі блоки. "
            "НЕ ПОВТОРЮЙ і не перефразовуй ці вже використані підписи:\n"
            f"{avoid_list}\n"
            'Відповідай СТРОГО JSON: {"top": "...", "bottom": ""}'
        )
        resp = client.models.generate_content(
            model="gemini-3.5-flash-lite",
            contents=[image, prompt],
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                temperature=0.85,
            ),
        )
        parsed = json.loads(resp.text)
        single_text = _merge_single_caption(str(parsed.get("top", "")), str(parsed.get("bottom", "")))
        if not _is_clean_ukrainian_caption(single_text):
            print(f"Gemini спроба {attempt + 1}: підпис відхилено фільтром мови/символів: {single_text!r}")
            continue
        combined = single_text.upper()
        if combined not in _recent_texts:
            _remember_caption(single_text, "")
            return single_text, ""
    return None


def generate_roast_caption(image_base64: str, mode: str = "hard") -> tuple[str, str, str]:
    top, bot = pick_roast()

    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if api_key:
        future = GEMINI_EXECUTOR.submit(_call_gemini_roast, image_base64, api_key, mode)
        try:
            ai_result = future.result(timeout=GEMINI_TIMEOUT_SEC)
            if ai_result:
                single_ai = _merge_single_caption(ai_result[0], ai_result[1])
                if single_ai and _is_clean_ukrainian_caption(single_ai):
                    return single_ai, "", "ai"
        except FutureTimeoutError:
            future.cancel()
            print(f"Gemini не встиг за {GEMINI_TIMEOUT_SEC}с, віддаємо жорсткий підпис з колоди")
        except Exception as e:
            print("Gemini помилка, беремо жорсткий підпис з колоди:", repr(e))

    return top, bot, "deck"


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
    top, bottom, source = generate_roast_caption(payload.image_base64, payload.mode)
    return {"top": top, "bottom": bottom, "source": source}


@app.post("/api/memes")
def save_meme(data: MemeSavePayload):
    img_bytes = _decode_base64_image(data.image_base64)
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


@app.get("/health")
def health_check():
    return {"status": "ok"}
