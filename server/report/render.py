import io
from PIL import Image, ImageDraw, ImageFont

def render_page(doc, n, width=900, boxes=None):
    """PNG bytes of a page with evidence boxes. boxes: list of {'box':[x0,y0,x1,y1], 'role':'target'|'reference'} in PDF points."""
    if doc["kind"] != "pdf":
        img = Image.new("RGB", (width, int(width * 0.6)), (22, 28, 44)); d = ImageDraw.Draw(img)
        txt = "\n".join(l["t"][:110] for l in doc["pages"][n - 1]["lines"][:24])
        d.multiline_text((24, 20), f"{doc['name']} – {doc['pages'][n-1].get('label') or n}\n\n{txt}", fill=(200, 210, 230), spacing=4)
        b = io.BytesIO(); img.save(b, "PNG"); return b.getvalue()
    import pypdfium2 as pdfium
    pdf = pdfium.PdfDocument(doc["path"])
    page = pdf[n - 1]
    w, h = page.get_size()
    scale = width / w
    img = page.render(scale=scale).to_pil().convert("RGB")
    d = ImageDraw.Draw(img, "RGBA")
    for b in boxes or []:
        x0, y0, x1, y1 = [v * scale for v in b["box"]]
        col = {"reference": (31, 123, 216), "support": (18, 163, 107)}.get(b.get("role"), (229, 56, 77))
        pad = 4
        d.rectangle([x0 - pad, y0 - pad, x1 + pad, y1 + pad], fill=col + (60,), outline=col + (255,), width=3)
    buf = io.BytesIO(); img.save(buf, "PNG", optimize=True)
    return buf.getvalue()
