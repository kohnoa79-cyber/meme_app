import base64
import binascii
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeoutError
from io import BytesIO
import json
import os
from pathlib import Path
import random
import re
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, JSONResponse
from google import genai
from google.genai import types
from PIL import Image
from pydantic import BaseModel

app = FastAPI()

BASE_DIR = Path(__file__).resolve().parent
TEMPLATES_DIR = BASE_DIR / "templates"
ALLOWED_IMG_EXTS = {".png", ".jpg", ".jpeg", ".webp"}

GEMINI_EXECUTOR = ThreadPoolExecutor(max_workers=2)
GEMINI_TIMEOUT_SEC = 7.5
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

ROAST_CAPTIONS = [
    ("ХУЙНЯ СТАЄТЬСЯ, ЗВИКАЙ", ""),
    ("ОСТАННЄ ПОПЕРЕДЖЕННЯ — ДАЛІ ПОХУЙ", ""),
    ("МЕНШЕ СЛІВ, БІЛЬШЕ ДІЛА НАХУЙ", ""),
    ("ПОХУЙ НА ДУМКУ, ГОЛОВНЕ РЕЗУЛЬТАТ", ""),
    ("НЕ ПОДОБАЄТЬСЯ? ВІД’ЄБИСЬ", ""),
    ("ПРАВДА В ОЧІ: БОЛЯЧЕ, АЛЕ ЧЕСНО", ""),
    ("ЗАЙВІ ПИТАННЯ ЙДУТЬ НАХУЙ", ""),
    ("ОЧІКУВАННЯ ЗДОХЛИ, ЗАЛИШИВСЯ ПІЗДЕЦЬ", ""),
    ("РОЗМОВА ЗАКІНЧЕНА, ЩО НЕ ЯСНО?", ""),
    ("ПОЗИЦІЯ ЧІТКА, БЕЗ КОМПРОМІСІВ", ""),
    ("НЕ ЗЛАМАТИ, НАВІТЬ НЕ НАМАГАЙСЯ", ""),
    ("ХАРАКТЕР ВАЖКИЙ, НЕ ДЛЯ ВСІХ", ""),
    ("КРАПКА ПОСТАВЛЕНА, ДАЛІ САМ", ""),
    ("ЇБАЛО ЛЮДИНИ, ЯКУ НАВІТЬ ПЕКЛО ВІДМОВИЛОСЬ ПРИЙНЯТИ БЕЗ ДОПЛАТИ", ""),
    ("ПОГЛЯД «МЕНІ ВЖЕ ПОХУЙ», АЛЕ КАРМА ВСЕ ОДНО ДОЖЕРАЄ НАЖИВЦЯ", ""),
    ("ШІ ПОДИВИВСЯ НА ЦЕ ЛИЦЕ І ПОПРОСИВ ВИДАЛИТИ ЙОГО З БАЗИ", ""),
    ("РЕЖИМ «Я НЕ В КУРСІ, ВОНО САМО» ВКЛЮЧАЄТЬСЯ ЗА 0.1 СЕК ДО ПОВНОГО ПИЗДЕЦЮ", ""),
    ("ОБЛИЧЧЯ «ХТО ЦЕ ЗРОБИВ?», ХОЧА ТИ САМ УСЕ ПІДПАЛИВ", ""),
    ("КОЛИ В ГОЛОВІ КРУТИТЬСЯ ОДНА ДУМКА: «БЛЯ, А ШО Я ВЗАГАЛІ ТУТ ЗАБУВ?»", ""),
    ("ЗАЙОБАНЕ ЇБАЛО ЕКСПЕРТА З УСІХ ПИТАНЬ", ""),
    ("ШЕДЕВР У СТИЛІ «НУ Й ХУЙНЯ ВИЙШЛА»", ""),
    ("ДИВИТЬСЯ ТАК, НІБИ ЩОЙНО ПРОДАВ СВОЮ СОВІСТЬ ЗА ПАЧКУ СУХАРИКІВ", ""),
    ("ЇБАЛО «ТА Я Ж НЕ ВИНЕН» НА НАСТУПНИЙ ДЕНЬ ПІСЛЯ ТРЕШУ", ""),
    ("ЧЕРГОВИЙ ШЕДЕВР З СЕРІЇ «НУ А ШО МОГЛО ПІТИ НЕ ТАК?»", ""),
    ("КОЛИ НА ЛИЦІ НАПИСАНО: «НЕ ЧІПАЙ, ВОНО І ТАК ЛЕДЬ ТРИМАЄТЬСЯ»", ""),
    ("ВИРАЗ ОБЛИЧЧЯ «Я ЗАРАЗ УСЕ ПОРІШАЮ» ЗА П’ЯТЬ ХВИЛИН ДО ПОВНОГО ПРОВАЛУ", ""),
    ("ДИВИТЬСЯ ТАК, НІБИ ЩОЙНО ПОБАЧИВ СВІЙ ІСТОРИЧНИЙ ПРОЙОБ У ПРЯМОМУ ЕФІРІ", ""),
    ("ПОГЛЯД «МЕНІ ПОХУЙ, Я В КАСЦІ», ХОЧА КАСКИ НА ГОЛОВІ НЕМАЄ", ""),
    ("ПОГЛЯД ЛЮДИНИ, ЯКА ЗНОВУ ПЕРЕПЛУТАЛА СМІЛИВІСТЬ ЗІ СЛАБОУМСТВОМ", ""),
    ("ЕТАЛОННИЙ ПОРТРЕТ ФРАЗИ «ТАМ УСЕ ПІД КОНТРОЛЕМ» ПЕРЕД КАТАСТРОФОЮ", ""),
    ("ПОВНЕ ВПЕВНЕНЕ ЇБАЛО НА ПОРОЖНЬОМУ МІСЦІ БЕЗ ЖОДНОЇ ПРИЧИНИ", ""),
    ("КОЛИ ХОТІВ ЗРОБИТИ «ПО КРАСОТІ», АЛЕ РУКИ РОСТУТЬ ІЗ ДУПИ", ""),
    ("КОЛИ НА ЛИЦІ ЧИТАЄТЬСЯ: «ТА ІДІТЬ ВИ ВСІ НАХУЙ»", ""),
    ("МАКСИМАЛЬНИЙ ПОФІГ НА РІВНІ «ХУЙ З НИМ, ПЕРЕЖИВУ»", ""),
    ("КОЛИ ХОТІВ ЗРОБИТИ РИВОК, А ВИЙШОВ ТІЛЬКИ ПУК У КАЛЮЖУ", ""),
    ("ЇБАЛО З ВИРАЗОМ «Я ТУТ ПРОСТО ПОСТОЯВ, НІЧОГО НЕ ЧІПАВ»", ""),
    ("РЕЖИМ «МЕНІ ПІЗДА, АЛЕ ВИД ТРИМАЮ» НА МАКСИМАЛКАХ", ""),
    ("ОБЛИЧЧЯ ЛЮДИНИ, ЯКА ЗАРАЗ ПРИЙМЕ ШЕДЕВРАЛЬНО ТУПЕ РІШЕННЯ", ""),
    ("ПОГЛЯД «Я ВСЕ БАЧУ, АЛЕ МЕНІ ВЖЕ ПОХУЙ»", ""),
    ("КОЛИ ПЛАН БУВ ГЕНІАЛЬНИЙ, АЛЕ ЩОСЬ ПІШЛО ПО ПИЗДІ", ""),
    ("ВИРАЗ ОБЛИЧЧЯ «ХТО ПУСТИВ ЦЬОГО КЛОУНА НА КАМЕРУ?»", ""),
    ("ПОГЛЯД «Я НЕ ЗНАЮ, ЯК ВОНО ДОЖИЛО ДО ЦЬОГО МОМЕНТУ»", ""),
    ("КОЛИ В ГОЛОВІ ПОРОЖНЕЧА, А АМБІЦІЙ НА ТРИ РАЙОНИ", ""),
    ("ВИРАЗ ОБЛИЧЧЯ «ХТО ЗАМОВЛЯВ ЦЕЙ ПИЗДЕЦЬ, БО Я НЕ ПІДПИСУВАВ»", ""),
    ("МАКСИМАЛЬНА ВПЕВНЕНІСТЬ ЛЮДИНИ, ЯКА ЗНОВУ ВИГАДАЛА НОВИЙ ПРОЙОБ", ""),
    ("КОЛИ НА ЛИЦІ НАПИСАНО: «ЩОЙНО ЗГАДАВ, ЩО ЗАБУВ ВИМКНУТИ ПРАСКУ»", ""),
    ("РЕЖИМ «Я ПРОСТО ПОСТОЯВ ПОРУЧ», АЛЕ ВИЙШОВ ГОЛОВНИМ ФІГУРАНТОМ", ""),
    ("ДИВИТЬСЯ ТАК, НІБИ ЩОЙНО ПОБАЧИВ ЦІННИК НА СВОЇ ЖЕ ПОМИЛКИ", ""),
    ("ПОГЛЯД «МЕНІ ВЖЕ ПОХУЙ», АЛЕ ПЛАН ПРОВАЛУ ВЖЕ В ДІЇ", ""),
    ("КОЛИ ХОТІВ ЗРОБИТИ РІЗКИЙ ПОВОРОТ, АЛЕ ЗАЇХАВ У СТОВП", ""),
    ("ВИРАЗ ОБЛИЧЧЯ «ХТО ЗАБРАВ ІНСТРУКЦІЮ ДО ЦЬОГО ЖИТТЯ?»", ""),
    ("ПОГЛЯД «Я НЕ ЗНАЮ, ЯК МИ ДО ЦЬОГО ДОКОТИЛИСЬ, АЛЕ ПРОДОВЖУЄМ»", ""),
    ("КОЛИ В ГОЛОВІ ОДИН ТАРГАН І ТОЙ НА МИЛИЦЯХ", ""),
    ("ВИРАЗ ОБЛИЧЧЯ «ХТО ВИПУСТИВ ЦЕЙ ПИЗДЕЦЬ НА СВОБОДУ»", ""),
    ("МАКСИМАЛЬНИЙ РІВЕНЬ САМООБМАНУ «ЗАРАЗ УСЕ СТАНЕ ЗАШИБІСЬ»", ""),
    ("КОЛИ НА ПИЦІ НАПИСАНО: «НЕ ЧІПАЙ, БО ЗНОВУ БУДЕ КРОВ З ОЧЕЙ»", ""),
    ("РЕЖИМ «Я ПРОСТО ХОТІВ ПОДИВИТИСЬ», АЛЕ ЗЛАМАВ УСЕ", ""),
    ("ДИВИТЬСЯ ТАК, НІБИ ЩОЙНО ПОБАЧИВ СВОЇ ПЕРСПЕКТИВИ НА ПАПЕРІ", ""),
    ("ПОГЛЯД «МЕНІ ПОХУЙ», АЛЕ ПЕЧІНКА ВЖЕ ПИШЕ ЗАЯВУ", ""),
    ("КОЛИ ПЛАНУВАВ ЕПІЧНИЙ ВХІД, А ВИЙШОВ СПОТИКАЧ ОБ ПЛІНТУС", ""),
    ("ПОГЛЯД «Я НЕ ЗЛАМАВ, Я ПРОСТО ПЕРЕВІРИВ НА МІЦНІСТЬ»", ""),
    ("ПОГЛЯД ЛЮДИНИ, ЯКУ ВИГНАЛИ НАВІТЬ ЗІ СПИСКУ БЕЗНАДІЙНИХ", ""),
    ("КОЛИ В ГОЛОВІ ПРОТЯГ, А В КАРМАНІ ТІЛЬКИ ПОВІТРЯ І ПИЗДЬОЖ", ""),
    ("ВИРАЗ ОБЛИЧЧЯ «Я ПРОСРАВ УСЕ, ЩО МОЖНА БУЛО ПРОСРАТИ, І ЩЕ ЗАЙНЯВ»", ""),
    ("МАКСИМАЛЬНА ВПЕВНЕНІСТЬ ПРИ ПОФІКСЕНОМУ МІЗКУ І НУЛЬОВОМУ ККД", ""),
    ("КОЛИ НА ЛИЦІ ЧИТАЄТЬСЯ: «МЕНІ ПІЗДА, АЛЕ ВИ ПЕРШІ»", ""),
    ("РЕЖИМ «Я НЕ ПРИ ДІЛАХ», КОЛИ ВЕСЬ ТРЕШ — ТВОЯ РУЧНА РОБОТА", ""),
    ("ДИВИТЬСЯ ТАК, НІБИ ЩОЙНО ПОБАЧИВ СВОЄ МАЙБУТНЄ БЕЗ ПІДПІРКИ", ""),
    ("ПОГЛЯД «СПОКІЙНИЙ ЯК УДАВ», А ВСЕРЕДИНІ ВЖЕ ПОЖЕЖА", ""),
    ("КОЛИ ХОТІВ ЗРОБИТИ РІЗКИЙ ВИХІД, АЛЕ РОЗМАЗАВСЯ ПО СТІНІ", ""),
    ("ОБЛИЧЧЯ «А ЩО, ТАК МОЖНА БУЛО НЕ РОБИТИ?»", ""),
    ("ПОГЛЯД ЛЮДИНИ, ЯКІЙ ВЖЕ НАВІТЬ ПРОБЛЕМИ СПІВЧУВАЮТЬ", ""),
    ("КОЛИ В ГОЛОВІ ПУСТЕЛЯ, А САМООЦІНКА НА РІВНІ КОСМІЧНОГО СМІТТЯ", ""),
    ("ВИРАЗ ОБЛИЧЧЯ «Я ЗРОБИВ ХУЙНЮ, АЛЕ ВІДПОВІДАЛЬНІСТЬ ПЕРЕКЛАВ НА ВІТЕР»", ""),
    ("ЕТАЛОННЕ ЇБАЛО З СЕРІЇ «МЕНІ ПОХУЙ, Я ВЖЕ ЗДОХ ВНУТРІ»", ""),
    ("КОЛИ НА ЛИЦІ НАПИСАНО: «ЗАРАЗ ВИБУХНЕ, АЛЕ Я РОБЛЮ ВИГЛЯД, ЩО ВСЕ ОКЕЙ»", ""),
    ("РЕЖИМ «Я ПРОСТО СПОСТЕРІГАЧ», КОЛИ ПІД ТВОЇМИ НОГАМИ ГОРИТЬ ПІДЛОГА", ""),
    ("ДИВИТЬСЯ ТАК, НІБИ ЩОЙНО ПОБАЧИВ РЕАЛЬНУ ЦІНУ СВОЇХ ПОНТІВ", ""),
    ("ПОГЛЯД «ТРИМАЮ УДАР», ХОЧА НЕРВОВА СИСТЕМА ВЖЕ В РЕАНІМАЦІЇ", ""),
    ("КОЛИ ХОТІВ ЗРОБИТИ ПРАВИЛЬНИЙ ВИБІР, АЛЕ ОБРАВ ПОВНИЙ ТРЕШ", ""),
    ("РЕЖИМ «Я ДИВЛЮСЯ В МАЙБУТНЄ, А ТАМ ТЕМРЯВА»", ""),
    ("ПОГЛЯД «УСЕ ПІД КОНТРОЛЕМ», АЛЕ ТАЙМЕР ДО ВИБУХУ ВЖЕ ЦОКАЄ", ""),
    ("КОЛИ В ГОЛОВІ ВІТЕР ГУЛЯЄ, А САМООЦІНКА КРИЧИТЬ «Я ЦАР»", ""),
    ("ВИРАЗ ОБЛИЧЧЯ «Я ЗНОВУ ПЕРЕПЛУТАВ РОЗУМ ЗІ СПОНТАННІСТЮ»", ""),
    ("МАКСИМАЛЬНИЙ ПОФІГ ЛЮДИНИ, ЯКА ВЖЕ ПРОСРАЛА НАВІТЬ РЕЗЕРВ", ""),
    ("КОЛИ НА ЛИЦІ НАПИСАНО: «МЕНІ ВЖЕ СТРАШНО ВІД ВЛАСНИХ ІДЕЙ»", ""),
    ("РЕЖИМ «Я НЕ ПРИ ДІЛАХ», ХОЧА ПОЖЕЖУ РОЗДУВАВ САМ", ""),
    ("ДИВИТЬСЯ ТАК, НІБИ ЩОЙНО ПОБАЧИВ СВОЇ МАРНІ НАДІЇ", ""),
    ("ПОГЛЯД «Я ВСЕ РОЗУМІЮ», АЛЕ РОБЛЮ РОВНО НАВПАКИ", ""),
    ("КОЛИ ХОТІВ ЗРОБИТИ РІЗКИЙ СТАРТ, АЛЕ ЗАГЛУХ НА МІСЦІ", ""),
    ("ПОГЛЯД «Я НЕ ЗЛАМАВ, Я ПРОСТО ПЕРЕВІРИВ МЕЖУ ТЕРПІННЯ»", ""),
    ("ЇБАЛО «Я ПРОСТО ПОДИВИВСЯ», А ТЕПЕР ПЛАЧУ ЗА ВСІХ", ""),
    ("КОЛИ ПІШОВ ПО ХЛІБ, А ПОВЕРНУВСЯ З ПОВНИМ ПИЗДЕЦЕМ У ГОЛОВІ", ""),
    ("ВИРАЗ ОБЛИЧЧЯ «МОЇ ОЧІ КРОВОТОЧАТЬ, АЛЕ Я ДОДИВЛЮСЬ ЦЕЙ ЦИРК»", ""),
    ("ПОГЛЯД «МЕНІ ПОХУЙ НА ГРАФІК», ЯКЩО ПЛАН УЖЕ В ДУПІ", ""),
    ("КОЛИ ХОТІВ ЗРОБИТИ ТИХО І ЧІТКО, А ВИЙШЛО ГУЧНО І ПО ДУРНОМУ", ""),
    ("ОБЛИЧЧЯ «Я НЕ ЗНАЮ ХТО ЦЕ, АЛЕ ВІН МЕНІ ВЖЕ НАДОВБОЮЄ»", ""),
    ("РЕЖИМ «ГОЛОВА ВІДКЛЮЧИЛАСЬ, АЛЕ РОТ ПРОДОВЖУЄ ПИЗДІТИ»", ""),
    ("ДИВИТЬСЯ ТАК, НІБИ ЩОЙНО ЗРОЗУМІВ, ЩО ІНСТРУКЦІЯ ЗГОРІЛА ПЕРШОЮ", ""),
    ("ПОГЛЯД «Я ВЖЕ НАВІТЬ НЕ ДИВУЮСЬ», БО ПИЗДЕЦЬ СТАВ ПОСТІЙНИМ МЕШКАНЦЕМ", ""),
    ("КОЛИ ЗРОБИВ ОДИН КРОК УПЕРЕД І ТРИ У ПРІРВУ З ПОСМІШКОЮ", ""),
]

FACE_INDICES = {
    13, 14, 15, 17, 19, 21, 22, 24, 25, 26, 27, 28, 30, 32, 35, 37, 38, 40,
    41, 43, 45, 47, 48, 50, 51, 53, 55, 57, 58, 60, 61, 63, 65, 67, 68, 70,
    71, 73, 75, 77, 78, 80, 81, 83, 85, 87, 88, 90, 91, 93, 94, 96, 98, 99,
}
ABSURD_INDICES = {
    15, 16, 18, 21, 27, 34, 39, 40, 42, 46, 49, 51, 52, 54, 56, 59, 60, 61,
    62, 64, 66, 69, 70, 71, 72, 74, 76, 79, 80, 81, 82, 84, 86, 89, 90, 92,
    95, 97, 98, 100,
}


def _build_mode_decks() -> dict[str, list[tuple[str, str]]]:
    hard_pool = list(ROAST_CAPTIONS)
    face_pool = [ROAST_CAPTIONS[i] for i in sorted(FACE_INDICES) if i < len(ROAST_CAPTIONS)]
    absurd_pool = [ROAST_CAPTIONS[i] for i in sorted(ABSURD_INDICES) if i < len(ROAST_CAPTIONS)]
    return {
        "hard": hard_pool or list(ROAST_CAPTIONS),
        "face": face_pool or list(ROAST_CAPTIONS),
        "absurd": absurd_pool or list(ROAST_CAPTIONS),
    }


MODE_POOLS = _build_mode_decks()
_decks: dict[str, list[tuple[str, str]]] = {"hard": [], "face": [], "absurd": []}
_recent_texts: list[str] = []


def _refill_mode_deck(mode: str) -> None:
    key = mode if mode in MODE_POOLS else "hard"
    pool = list(MODE_POOLS[key])
    random.shuffle(pool)
    _decks[key] = pool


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


def _get_avoid_list(extra_recent: list[str] | None = None) -> list[str]:
    merged: list[str] = []
    for item in (extra_recent or [])[-15:]:
        cleaned = _clean_caption_text(item).upper()
        if cleaned and cleaned not in merged:
            merged.append(cleaned)
    for item in _recent_texts[-15:]:
        if item and item not in merged:
            merged.append(item)
    return merged[-15:]


def pick_roast(mode: str = "hard", extra_recent: list[str] | None = None) -> tuple[str, str]:
    key = mode if mode in _decks else "hard"
    avoid_set = {x.upper() for x in (extra_recent or []) if x}
    if not _decks[key]:
        _refill_mode_deck(key)

    chosen = None
    for idx in range(len(_decks[key]) - 1, -1, -1):
        candidate_text = _merge_single_caption(_decks[key][idx][0], _decks[key][idx][1]).upper()
        if candidate_text not in avoid_set and candidate_text not in _recent_texts[-10:]:
            chosen = _decks[key].pop(idx)
            break

    if chosen is None:
        if not _decks[key]:
            _refill_mode_deck(key)
        chosen = _decks[key].pop()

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
    recent: list[str] = []


def _call_gemini_roast(
    image_base64: str,
    api_key: str,
    mode: str,
    extra_recent: list[str] | None = None,
) -> tuple[str, str] | None:
    img_bytes = _decode_base64_image(image_base64)
    image = Image.open(BytesIO(img_bytes))
    client = genai.Client(api_key=api_key)
    style_instruction = MODE_PROMPTS.get(mode, MODE_PROMPTS["hard"])
    avoid_items = _get_avoid_list(extra_recent)

    for attempt in range(MAX_GEMINI_RETRIES):
        avoid_list = "\n".join(f"- {item}" for item in avoid_items)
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
        if combined not in avoid_items:
            _remember_caption(single_text, "")
            return single_text, ""
    return None


def generate_roast_caption(
    image_base64: str,
    mode: str = "hard",
    extra_recent: list[str] | None = None,
) -> tuple[str, str, str]:
    top, bot = pick_roast(mode, extra_recent)

    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if api_key:
        future = GEMINI_EXECUTOR.submit(_call_gemini_roast, image_base64, api_key, mode, extra_recent)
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


def _load_image_templates() -> list[dict]:
    if not TEMPLATES_DIR.exists():
        return []

    cfg_path = TEMPLATES_DIR / "templates.json"
    configured: dict[str, dict] = {}
    if cfg_path.exists():
        try:
            raw_list = json.loads(cfg_path.read_text(encoding="utf-8"))
            if isinstance(raw_list, list):
                for entry in raw_list:
                    if isinstance(entry, dict) and entry.get("file"):
                        configured[str(entry["file"])] = entry
        except Exception:
            pass

    items: list[dict] = []
    for file_path in sorted(TEMPLATES_DIR.iterdir(), key=lambda p: p.name.lower()):
        if not file_path.is_file() or file_path.suffix.lower() not in ALLOWED_IMG_EXTS:
            continue
        meta = configured.get(file_path.name, {})
        items.append({
            "id": str(meta.get("id") or file_path.stem),
            "name": str(meta.get("name") or file_path.stem),
            "url": f"/templates/{file_path.name}",
            "x": float(meta.get("x", 0.3)),
            "y": float(meta.get("y", 0.2)),
            "w": float(meta.get("w", 0.4)),
            "h": float(meta.get("h", 0.4)),
            "shape": str(meta.get("shape", "circle")),
            "overlay_on_top": bool(meta.get("overlay_on_top", False)),
        })
    return items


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


@app.get("/api/templates")
def get_templates():
    return JSONResponse({"templates": _load_image_templates()})


@app.get("/templates/{filename}")
def serve_template_image(filename: str):
    safe_name = Path(filename).name
    if safe_name != filename:
        raise HTTPException(status_code=400, detail="Некоректне ім'я файлу")
    target = TEMPLATES_DIR / safe_name
    if not target.exists() or not target.is_file() or target.suffix.lower() not in ALLOWED_IMG_EXTS:
        raise HTTPException(status_code=404, detail="Шаблон не знайдено")
    return FileResponse(target)


@app.post("/api/suggest-text")
def suggest_text(payload: ImagePayload):
    top, bottom, source = generate_roast_caption(payload.image_base64, payload.mode, payload.recent)
    print(f"[MEME] mode={payload.mode} source={source} text={top!r}", flush=True)
    return {"top": top, "bottom": bottom, "source": source}


@app.get("/health")
def health_check():
    return {"status": "ok"}
