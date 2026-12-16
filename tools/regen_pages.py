#!/usr/bin/env python3
"""Extract scan images from bookscan.pdf, deskew + crop to the paper, write full / web / instagram versions.
Usage: python3 regen_pages.py bookscan.pdf OUT_DIR   (needs: pip install pymupdf opencv-python-headless numpy pillow)"""
import sys, os, statistics
import fitz, cv2, numpy as np
from PIL import Image
pdf, out = sys.argv[1], sys.argv[2]
FW, FH = 2332, 3308
for d in ('full', 'reader/pages', 'instagram-4x5'):
    os.makedirs(os.path.join(out, d), exist_ok=True)
doc = fitz.open(pdf)
for i, page in enumerate(doc, 1):
    xref = page.get_images(full=True)[0][0]
    img = cv2.imdecode(np.frombuffer(doc.extract_image(xref)['image'], np.uint8), cv2.IMREAD_COLOR)
    g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    s = 1000 / max(g.shape)
    sm = cv2.GaussianBlur(cv2.resize(g, None, fx=s, fy=s, interpolation=cv2.INTER_AREA), (5, 5), 0)
    mask = (sm < 253).astype(np.uint8) * 255      # scanner background is pure white, paper ~246
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((25, 25), np.uint8))
    cs, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    c = max(cs, key=cv2.contourArea)
    (cx, cy), (w, h), ang = cv2.minAreaRect(cv2.convexHull(c))
    if w > h: w, h = h, w; ang += 90
    cx, cy, w, h = cx / s, cy / s, w / s, h / s
    ih, iw = g.shape
    rot = cv2.warpAffine(img, cv2.getRotationMatrix2D((cx, cy), ang, 1.0), (iw, ih), flags=cv2.INTER_CUBIC, borderValue=(255, 255, 255))
    k = 0.012
    x0, x1 = max(int(cx - w/2 + w*k), 0), min(int(cx + w/2 - w*k), iw)
    y0, y1 = max(int(cy - h/2 + h*k), 0), min(int(cy + h/2 - h*k), ih)
    crop = rot[y0:y1, x0:x1]
    crop = cv2.resize(crop, (FW, FH), interpolation=cv2.INTER_AREA if crop.shape[1] > FW else cv2.INTER_CUBIC)
    im = Image.fromarray(cv2.cvtColor(crop, cv2.COLOR_BGR2RGB))
    n = f'page-{i:03d}.jpg'
    im.save(f'{out}/full/{n}', quality=90)
    wb = im.copy(); wb.thumbnail((1200, 1700), Image.LANCZOS); wb.save(f'{out}/reader/pages/{n}', quality=85, optimize=True)
    px = [im.getpixel((x, y)) for x in range(20, im.width - 20, 200) for y in (15, im.height - 15)]
    bg = tuple(int(statistics.median(q[ch] for q in px)) for ch in range(3))
    sq = im.copy(); sq.thumbnail((1080, 1350), Image.LANCZOS)
    cv = Image.new('RGB', (1080, 1350), bg); cv.paste(sq, ((1080 - sq.width) // 2, 0))
    cv.save(f'{out}/instagram-4x5/{n}', quality=90, optimize=True)
    print(n, round(ang, 1))
