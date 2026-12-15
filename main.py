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


@app.get("/api/templates")
def get_templates():
    tpl_json = TEMPLATES_DIR / "templates.json"
    items = []
    if tpl_json.exists():
        import json
        try:
            raw_list = json.loads(tpl_json.read_text(encoding="utf-8"))
            if isinstance(raw_list, list):
                for idx, entry in enumerate(raw_list):
                    fname = entry.get("file") or entry.get("filename") or ""
                    if not fname:
                        continue
                    items.append({
                        "id": entry.get("id") or f"tpl_{idx}",
                        "name": entry.get("name") or fname,
                        "url": f"/templates/{fname}",
                        "x": entry.get("x", 0.34),
                        "y": entry.get("y", 0.14),
                        "w": entry.get("w", 0.26),
                        "h": entry.get("h", 0.26),
                        "shape": entry.get("shape", "circle"),
                        "overlay_on_top": bool(entry.get("overlay_on_top", False)),
                        "caption": entry.get("caption", ""),
                    })
        except Exception:
            pass
    return {"templates": items}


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
