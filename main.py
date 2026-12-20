import base64
import io
import os
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

try:
    from PIL import Image, ImageDraw, ImageFilter
except ImportError:
    Image = None

try:
    from rembg import remove as rembg_remove
except ImportError:
    rembg_remove = None

BASE_DIR = Path(__file__).resolve().parent
TEMPLATES_DIR = BASE_DIR / "templates"

app = FastAPI(title="Мемогенератор")

if TEMPLATES_DIR.exists():
    app.mount("/templates", StaticFiles(directory=str(TEMPLATES_DIR)), name="templates")


class CutoutRequest(BaseModel):
    image_base64: str


def _fallback_oval_cutout(img: "Image.Image") -> "Image.Image":
    rgba = img.convert("RGBA")
    w, h = rgba.size
    mask = Image.new("L", (w, h), 0)
    draw = ImageDraw.Draw(mask)
    pad_x = int(w * 0.14)
    pad_y = int(h * 0.08)
    draw.ellipse((pad_x, pad_y, w - pad_x, h - pad_y), fill=255)
    mask = mask.filter(ImageFilter.GaussianBlur(radius=max(6, int(min(w, h) * 0.05))))
    rgba.putalpha(mask)
    return rgba


def _decode_data_url(raw: str) -> bytes:
    if not raw:
        raise ValueError("Empty image_base64")
    payload = raw.split(",", 1)[1] if "," in raw else raw
    return base64.b64decode(payload)


@app.get("/health")
def health():
    return {
        "status": "ok",
        "rembg_available": bool(rembg_remove and Image),
        "pil_available": bool(Image),
    }


@app.get('/api/templates')
def get_templates():
    return {'templates': []}

def get_templates():
    import json
    tpl_json = TEMPLATES_DIR / 'templates.json'
    items = []
    if tpl_json.exists():
        raw_list = json.loads(tpl_json.read_text(encoding='utf-8-sig'))
        for idx, entry in enumerate(raw_list):
            if not isinstance(entry, dict): continue
            fname = entry.get('file') or entry.get('filename') or ''
            if not fname: continue
            items.append({'id': entry.get('id') or f'tpl_{idx}', 'name': entry.get('name') or fname, 'url': f'/templates/{fname}', 'x': entry.get('x', 0.34), 'y': entry.get('y', 0.14), 'w': entry.get('w', 0.26), 'h': entry.get('h', 0.26), 'shape': entry.get('shape', 'circle'), 'overlay_on_top': entry.get('overlay_on_top', False), 'caption': entry.get('caption', '')})
    return {'templates': items}
@app.post("/api/cutout-face")
def cutout_face(req: CutoutRequest):
    if Image is None:
        raise HTTPException(status_code=500, detail="Pillow is not installed on server")
    try:
        img_bytes = _decode_data_url(req.image_base64)
        pil_img = Image.open(io.BytesIO(img_bytes))
        pil_img.load()
        max_side = 768
        if max(pil_img.size) > max_side:
            pil_img.thumbnail((max_side, max_side))

        if rembg_remove is not None:
            out_bytes = rembg_remove(img_bytes if max(pil_img.size) <= max_side else _pil_to_jpeg_bytes(pil_img))
            result_img = Image.open(io.BytesIO(out_bytes)).convert("RGBA")
        else:
            result_img = _fallback_oval_cutout(pil_img)

        buf = io.BytesIO()
        result_img.save(buf, format="PNG")
        return Response(content=buf.getvalue(), media_type="image/png")
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Cutout failed: {exc}")


@app.post("/api/suggest-text")
async def suggest_text(payload: dict):
    import asyncio, os, random
    template_name = str(payload.get("template_name") or payload.get("template") or payload.get("mode") or "").strip() or "універсальний мем"
    recent = [str(x).strip() for x in (payload.get("recent") or []) if str(x).strip()]
    api_key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY") or ""
    fallbacks = [
        'Коли план був ідеальний, а потім почалася реальність.',
        'Я просто хотів швидко на 5 хвилин і піти спати.',
        'Усе під контролем. Але це не точно.',
        'Знову роблю вигляд, що так і було задумано.',
        'План Б — це просто ще один спосіб понервуватись.',
        'Коли зробив усе правильно, але результат усе одно смішний.',
        'Це не баг, це фіча мого характеру.',
        'Мозок вийшов з чату, залишився тільки автопілот.',
        'Я не прокрастиную, я стратегічно відкладаю неминуче.',
        'Коли легких шляхів не шукаєш, бо нудно.',
        'Дорослішання — це коли радий новій губці для посуду.',
        'Звучало як геніальна ідея рівно три секунди.',
        'Очікування: легенда. Реальність: мем на вечір.',
        'Тримаюся на каві, сарказмі та чесному слові.',
        'Спокійно, я бачив таке на ютубі.',
        'Зробив усе, що міг. Тепер хай всесвіт думає.',
        'Не сьогодні, гравітаціє, не сьогодні.',
        'Навіть мій будильник втратив у мене віру.',
        'Ідеальний баланс між «пофіг» і «паніка».',
        'Хто вигадав ранок — тому окремий котел.',
    ]
    def _pack(txt: str, source: str):
        return {"text": txt, "caption": txt, "top": txt, "bottom": "", "source": source}
    def _call_ai() -> str:
        from google import genai
        client = genai.Client(api_key=api_key)
        avoid = ", ".join(recent[-10:]) if recent else "немає"
        mode_key = str(payload.get("mode") or template_name).strip().lower()
        style_map = {
        "hard": "Жорстка прожарка (розйоб): уважно зчитай міміку, погляд, позу і фон на фото. Бей прямо в те, як людина виглядає прямо зараз (втомлена, пафосна, розгублена, самовдоволена). Жива українська, жорсткий сарказм, сленг і доречний мат, без моралі.",
        "face": "Максимум акценту на міміці: опиши і обіграй саме вираз обличчя, очі, брови, рот або дивну посмішку. Зроби коротку смішну думку, ніби людина прямо зараз намагається це приховати або саме про це думає.",
        "absurd": "Божевільний абсурд і сюрреалізм, відштовхуючись від виразу обличчя на фото: уяви максимально дурну, нереальну або неочікувану ситуацію, яка б пояснювала саме таку міміку. Телеграм-мем стайл, сміливо й без рамок.",
        "dark": "Цинічний чорний гумор і похмура іронія: відштовхуйся від погляду, емоції або втоми на фото. Зроби жорсткий, короткий жарт на межі фолу про життя, вигоряння, приреченість або підставу — без моралі й вибачень.",
    }
        style_hint = style_map.get(mode_key, "Жорсткий, смішний і зухвалий мемний підпис живою українською з доречним сленгом і матом.")
        prompt = (
            f"Напиши один короткий мемний підпис українською (до 10 слів). "
            f"Стиль: {style_hint} Контекст: {template_name}. "
            f"Не повторюй: {avoid}. Тільки сам текст без лапок."
        )
        cfg = None
        try:
            from google.genai import types
            cfg = types.GenerateContentConfig(
                temperature=1.25,
                safety_settings=[
                    types.SafetySetting(category="HARM_CATEGORY_HARASSMENT", threshold="BLOCK_NONE"),
                    types.SafetySetting(category="HARM_CATEGORY_HATE_SPEECH", threshold="BLOCK_NONE"),
                    types.SafetySetting(category="HARM_CATEGORY_SEXUALLY_EXPLICIT", threshold="BLOCK_NONE"),
                    types.SafetySetting(category="HARM_CATEGORY_DANGEROUS_CONTENT", threshold="BLOCK_NONE"),
                ],
            )
        except Exception:
            cfg = None
        for model_name in ("gemini-3.5-flash-lite", "gemini-flash-latest"):
            try:
                resp = client.models.generate_content(model=model_name, contents=prompt, config=cfg) if cfg else client.models.generate_content(model=model_name, contents=prompt)
                txt = (getattr(resp, "text", "") or "").strip().strip(chr(34)).strip(chr(39))
                if txt:
                    return txt
            except Exception as exc:
                print("SUGGEST_MODEL_ERR:", model_name, exc)
        return ""
    if api_key:
        try:
            txt = await asyncio.wait_for(asyncio.to_thread(_call_ai), timeout=5.0)
            if txt:
                return _pack(txt, "ai")
        except asyncio.TimeoutError:
            print("SUGGEST_TEXT_TIMEOUT: falling back to deck")
        except Exception as exc:
            print("SUGGEST_TEXT_ERR:", exc)
    pool = [x for x in fallbacks if x not in recent] or fallbacks
    chosen = random.choice(pool)
    return _pack(chosen, "fallback")
def _pil_to_jpeg_bytes(img: "Image.Image") -> bytes:
    buf = io.BytesIO()
    img.convert("RGB").save(buf, format="JPEG", quality=85)
    return buf.getvalue()


@app.get("/")
def index():
    index_path = BASE_DIR / "index.html"
    if not index_path.exists():
        return JSONResponse({"error": "index.html not found"}, status_code=404)
    return FileResponse(str(index_path), media_type="text/html; charset=utf-8")


@app.get("/{file_path:path}")
def static_fallback(file_path: str):
    candidate = (BASE_DIR / file_path).resolve()
    if BASE_DIR in candidate.parents and candidate.is_file():
        return FileResponse(str(candidate))
    return JSONResponse({"error": "Not found"}, status_code=404)
