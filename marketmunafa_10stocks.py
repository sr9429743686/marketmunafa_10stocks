import os
import re
import io
import html
import json
import time
import random
import difflib
import hashlib
import sqlite3
import statistics
import subprocess
import urllib.parse
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone

import requests
import numpy as np
from bs4 import BeautifulSoup
from curl_cffi import requests as c_requests
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageEnhance
from google import genai
from google.genai import types
from playwright.sync_api import sync_playwright

# ==========================================
# 1. CONFIGURATION & CREDENTIALS (GITHUB SECRETS)
# ==========================================
IST_TZ = timezone(timedelta(hours=5, minutes=30))

CLIENT_ID = (os.environ.get("CLIENT_ID") or os.environ.get("GOOGLE_CLIENT_ID") or "").strip('"\' ')
CLIENT_SECRET = (os.environ.get("CLIENT_SECRET") or os.environ.get("GOOGLE_CLIENT_SECRET") or "").strip('"\' ')
REFRESH_TOKEN = (os.environ.get("REFRESH_TOKEN") or os.environ.get("GOOGLE_REFRESH_TOKEN") or "").strip('"\' ')
BLOG_ID = os.environ.get("BLOG_ID", "6996150531679127159").strip('"\' ')
BLOG_BASE_URL = os.environ.get("BLOG_BASE_URL", "https://marketmunafa.blogspot.com").strip('"\' ').rstrip("/")
SITE_LOGO_URL = os.environ.get(
    "SITE_LOGO_URL",
    "https://blogger.googleusercontent.com/img/b/R29vZ2xl/AVvXsEgXG-GojgyTIZWy4ftRRsgpLsDMxrAEKCRb_BnZsfVTKT0_T9IELdKQYKgACOQkhus69xfx_xg-iVyLvP2-RAki8voVBwja88Dfsg_tQRQR7JvgegMGFfEQfm73oO00WeTo1vPUHghTXmXd_by6k0C-m3Y_5JhoYEjUF8Y8V3KKTbGnUn53dUY-6AN32_A/s1254/1001173067.png",
).strip('"\' ')

RAW_GEMINI = " ".join([
    os.environ.get("GEMINI_API_KEY_1", ""),
    os.environ.get("GEMINI_API_KEY_2", ""),
    os.environ.get("GEMINI_API_KEY", ""),
    os.environ.get("GEMINI_API_KEYS", ""),
])
GEMINI_KEYS = list(dict.fromkeys([
    k.strip('"\' ') for k in re.split(r"[,\s;]+", RAW_GEMINI) if len(k.strip('"\' ')) > 10
]))
GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite").strip('"\' ')

GITHUB_REPO = (os.environ.get("GITHUB_REPO") or os.environ.get("GITHUB_REPOSITORY") or "").strip('"\' ')
GITHUB_BRANCH = os.environ.get("GITHUB_BRANCH", "main").strip('"\' ')
THUMBNAIL_DIR = "thumbnails"
os.makedirs(THUMBNAIL_DIR, exist_ok=True)
AUTHOR_PHOTO_CANDIDATES = [
    "author_photo.png",
    "1001185905_2.png",
    "author.png",
    "1001185905.png",
    "author.jpg",
]

# કડક 200/200 ક્વોલિટી ગેટ અને મલ્ટી-પોસ્ટ સેટિંગ્સ
MAX_POSTS_PER_RUN = int(os.environ.get("MAX_POSTS_PER_RUN", "10"))
REQUIRED_TOTAL_SCORE = 200   # 100 (Python Hard Gate) + 100 (Chief Editor Audit) = 200/200 ફરજિયાત
MAX_AUDIT_FIX_ROUNDS = 3
MIN_ENGLISH_WORDS = 480
DB_PATH = os.environ.get("DEBTFREE_DB_PATH", "debtfree_seen.sqlite3")

APPROVED_LABELS = [
    "STOCKS RESULT",
    "MARKET NEWS",
    "IPO",
    "INTRADAY",
    "TOP 10 STOCKS",
    "DEBT FREE 10 STOCKS",
    "GOLD",
    "SILVER",
]

# ખરાબ સમાચાર ધરાવતા શેર્સ રિજેક્ટ કરવા માટે (આર્ટિકલમાં કોઈ થર્ડ-પાર્ટી ન્યૂઝ કોપી નહીં થાય)
BAD_NEWS_KEYWORDS = [
    "fraud", "scam", "sebi ban", "sebi action", "ed raid", "income tax raid",
    "default", "bankruptcy", "insolvency", "nclt", "arrest", "penalty",
    "pledge", "crash", "downgrade", "fir ", "investigation", "delist", "raid",
]

# AI ક્લિશે અને AdSense/SEBI પોલિસી વિરુદ્ધના શબ્દો (Python ગેટ બ્લોક કરશે)
BANNED_AI_AND_POLICY_PHRASES = [
    "delve into", "tapestry", "in conclusion", "game-changer", "testament to",
    "ever-evolving", "rollercoaster", "pivotal moment", "underscores the importance",
    "double-edged sword", "landscape of", "in today's fast-paced", "it is worth noting",
    "all eyes are on", "only time will tell", "guaranteed return", "guaranteed profit",
    "sure shot multibagger", "strong buy recommendation", "buy now", "sell now",
    "target price 2027", "target price 2028", "target price 2030",
    "विकास ऑर्डर", "यह ध्यान देने योग्य है", "निष्कर्ष के तौर पर",
    "અંતમાં કહીએ તો", "એ નોંધવું મહત્વપૂર્ણ છે", "ગેરંટીડ નફો",
]

INDIC_DIGIT_TRANS = str.maketrans({
    chr(base + d): str(d)
    for base in [0x0966, 0x0AE6]
    for d in range(10)
})

# દરેક પોસ્ટ માટે અલગ-અલગ 6 પ્રીમિયમ સ્ટુડિયો થમ્બનેલ થીમ્સ
THUMB_THEMES = [
    {"bg1": (10, 22, 46), "bg2": (24, 58, 108), "accent": (250, 204, 21), "accent_txt": (15, 23, 42), "badge": (15, 118, 110), "glow": (56, 189, 248), "chart": (34, 197, 94)},
    {"bg1": (8, 34, 34), "bg2": (16, 86, 80), "accent": (253, 224, 71), "accent_txt": (15, 23, 42), "badge": (234, 88, 12), "glow": (45, 212, 191), "chart": (74, 222, 128)},
    {"bg1": (26, 14, 48), "bg2": (68, 28, 118), "accent": (251, 191, 36), "accent_txt": (15, 23, 42), "badge": (225, 29, 72), "glow": (192, 132, 252), "chart": (56, 189, 248)},
    {"bg1": (20, 24, 34), "bg2": (48, 58, 82), "accent": (56, 189, 248), "accent_txt": (15, 23, 42), "badge": (22, 163, 74), "glow": (250, 204, 21), "chart": (52, 211, 153)},
    {"bg1": (36, 14, 20), "bg2": (98, 26, 40), "accent": (250, 204, 21), "accent_txt": (15, 23, 42), "badge": (14, 116, 144), "glow": (251, 146, 60), "chart": (250, 204, 21)},
    {"bg1": (12, 32, 22), "bg2": (24, 78, 52), "accent": (253, 224, 71), "accent_txt": (15, 23, 42), "badge": (37, 99, 235), "glow": (74, 222, 128), "chart": (134, 239, 172)},
]


# ==========================================
# 2. CORE HELPERS & SQLITE DUPLICATE LOCK
# ==========================================
def get_ist_now():
    return datetime.now(IST_TZ)


def fmt_pct(val):
    try:
        return f"{float(val):+.1f}%"
    except Exception:
        return "0.0%"


def clean_md(text):
    if not text:
        return ""
    return html.unescape(str(text)).replace("**", "").replace("##", "").replace("`", "").strip()


def enforce_english_digits(obj):
    if isinstance(obj, str):
        return obj.translate(INDIC_DIGIT_TRANS)
    if isinstance(obj, list):
        return [enforce_english_digits(x) for x in obj]
    if isinstance(obj, dict):
        return {k: enforce_english_digits(v) for k, v in obj.items()}
    return obj


def build_url(domain_parts, path=""):
    return "https://" + ".".join(domain_parts) + path


def classify_cap(mkt_cap):
    if mkt_cap >= 20000:
        return "Large Cap"
    if mkt_cap >= 5000:
        return "Mid Cap"
    return "Small Cap"


def init_db():
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS debtfree_posted (
                post_key TEXT PRIMARY KEY,
                stock_name TEXT,
                title TEXT,
                blog_url TEXT,
                posted_at TEXT
            )
        """)
        conn.commit()


def is_recently_posted_in_db(post_key, stock_name="", days_cooldown=14):
    with sqlite3.connect(DB_PATH) as conn:
        row = conn.execute("SELECT 1 FROM debtfree_posted WHERE post_key = ?", (post_key,)).fetchone()
        if row:
            return True
        if stock_name:
            cutoff = (get_ist_now() - timedelta(days=days_cooldown)).isoformat()
            row2 = conn.execute(
                "SELECT 1 FROM debtfree_posted WHERE LOWER(stock_name) = ? AND posted_at >= ?",
                (stock_name.lower().strip(), cutoff),
            ).fetchone()
            if row2:
                return True
    return False


def save_in_db(post_key, stock_name, title, blog_url):
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            "INSERT OR IGNORE INTO debtfree_posted(post_key, stock_name, title, blog_url, posted_at) VALUES(?, ?, ?, ?, ?)",
            (post_key, stock_name.strip(), title, blog_url, get_ist_now().isoformat()),
        )
        conn.commit()


# ==========================================
# 3. BAD NEWS SAFETY FILTER (INTERNAL REJECT ONLY)
# ==========================================
def has_bad_news_risk(comp_name):
    """માત્ર ફ્રોડ, સ્કેમ, ED/IT રેઈડ કે SEBI બેન વાળા શેર રિજેક્ટ કરવા માટેનું સેફ્ટી ચેક."""
    try:
        q = urllib.parse.quote(f"{comp_name} share India")
        rss_url = build_url(["news", "google", "com"], f"/rss/search?q={q}&hl=en-IN&gl=IN&ceid=IN:en")
        res = requests.get(rss_url, headers={"User-Agent": "Mozilla/5.0"}, timeout=10)
        if res.status_code != 200:
            return False
        root = ET.fromstring(res.content)
        for item in root.findall(".//item")[:8]:
            t_el = item.find("title")
            title = (t_el.text or "").strip() if t_el is not None else ""
            if any(bad in title.lower() for bad in BAD_NEWS_KEYWORDS):
                print(f"🚫 ખરાબ સમાચારના કારણે {comp_name} રિજેક્ટ: {title[:65]}")
                return True
        return False
    except Exception:
        return False


# ==========================================
# 4. CUSTOM UNIQUE AUTO-THUMBNAIL ENGINE (PIL + GITHUB PUSH)
# ==========================================
def load_author_photo():
    for fname in AUTHOR_PHOTO_CANDIDATES:
        if os.path.exists(fname):
            print(f"📸 Author photo loaded: {fname}")
            return Image.open(fname).convert("RGBA")
    for fname in sorted(os.listdir(".")):
        if fname.lower().endswith((".png", ".jpg", ".jpeg", ".webp")) and not fname.startswith("thumb_"):
            print(f"📸 Auto-detected author photo: {fname}")
            return Image.open(fname).convert("RGBA")
    print("⚠️ Author photo not found in repo root; generating clean editorial thumbnail without cutout.")
    return None


def remove_white_bg_numpy(img_rgba, threshold=236):
    data = np.array(img_rgba)
    r, g, b, a = data[:, :, 0], data[:, :, 1], data[:, :, 2], data[:, :, 3]
    white_mask = (r >= threshold) & (g >= threshold) & (b >= threshold)
    data[white_mask, 3] = 0
    near_white = (~white_mask) & (r >= threshold - 20) & (g >= threshold - 20) & (b >= threshold - 20) & (a > 0)
    avg = ((r[near_white].astype(np.int32) + g[near_white].astype(np.int32) + b[near_white].astype(np.int32)) // 3)
    data[near_white, 3] = np.clip((threshold - avg) * 12, 0, 255).astype(np.uint8)
    return Image.fromarray(data)


def load_thumb_font(size, bold=True):
    candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        "/usr/share/fonts/truetype/freefont/FreeSansBold.ttf",
        "arialbd.ttf",
        "arial.ttf",
    ]
    for p in candidates:
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, size)
            except Exception:
                pass
    return ImageFont.load_default()


def wrap_lines_to_px(draw, text, font, max_w):
    words = text.split()
    lines, cur = [], ""
    for w in words:
        test = f"{cur} {w}".strip()
        bbox = draw.textbbox((0, 0), test, font=font)
        if (bbox[2] - bbox[0]) <= max_w:
            cur = test
        else:
            if cur:
                lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def fit_text_box(draw, text, max_w, start_sz=54, min_sz=28, max_lines=2):
    for sz in range(start_sz, min_sz - 1, -2):
        fnt = load_thumb_font(sz, bold=True)
        lines = wrap_lines_to_px(draw, text, fnt, max_w)
        if len(lines) <= max_lines and all((draw.textbbox((0, 0), l, font=fnt)[2] - draw.textbbox((0, 0), l, font=fnt)[0]) <= max_w for l in lines):
            return fnt, lines
    fnt = load_thumb_font(min_sz, bold=True)
    return fnt, wrap_lines_to_px(draw, text, fnt, max_w)[:max_lines]


def draw_market_chart_bg(canvas, th, seed_str):
    W, H = canvas.size
    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    odraw = ImageDraw.Draw(overlay)

    for x in range(0, W, 64):
        odraw.line([(x, 0), (x, H)], fill=(255, 255, 255, 13), width=1)
    for y in range(0, H, 64):
        odraw.line([(0, y), (W, y)], fill=(255, 255, 255, 13), width=1)

    rng = random.Random(seed_str)
    pts = []
    base_y = 560
    for i in range(18):
        cx = 45 + i * 44
        base_y = max(210, min(585, base_y + rng.randint(-38, 18)))
        body_h = rng.randint(24, 68)
        is_green = rng.random() > 0.28
        col = (34, 197, 94, 48) if is_green else (239, 68, 68, 34)
        odraw.line([(cx, max(150, base_y - body_h // 2 - 22)), (cx, min(635, base_y + body_h // 2 + 22))], fill=col, width=3)
        odraw.rounded_rectangle([cx - 8, base_y - body_h // 2, cx + 8, base_y + body_h // 2], radius=3, fill=col)
        pts.append((cx, base_y - 18))

    if len(pts) >= 2:
        glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        ImageDraw.Draw(glow).line(pts, fill=(*th["chart"], 130), width=7)
        glow = glow.filter(ImageFilter.GaussianBlur(radius=6))
        overlay = Image.alpha_composite(overlay, glow)
        ImageDraw.Draw(overlay).line(pts, fill=(*th["chart"], 195), width=3)

    return Image.alpha_composite(canvas, overlay)


def create_and_push_unique_thumbnail(main_label, thumb_headline, badge_text, sub_info, slug_id, theme_index=0):
    """1280x720 દરેક પોસ્ટ માટે અલગ પ્રીમિયમ થીમ અને તમારા ફોટા સાથેનું ક્લીન થમ્બનેલ."""
    W, H = 1280, 720
    th = THUMB_THEMES[theme_index % len(THUMB_THEMES)]

    canvas = Image.new("RGBA", (W, H), (*th["bg1"], 255))
    draw = ImageDraw.Draw(canvas)
    for y in range(H):
        t = y / H
        r = int(th["bg1"][0] + (th["bg2"][0] - th["bg1"][0]) * t)
        g = int(th["bg1"][1] + (th["bg2"][1] - th["bg1"][1]) * t)
        b = int(th["bg1"][2] + (th["bg2"][2] - th["bg1"][2]) * t)
        draw.line([(0, y), (W, y)], fill=(r, g, b, 255))

    canvas = draw_market_chart_bg(canvas, th, slug_id)

    lights = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ldraw = ImageDraw.Draw(lights)
    ldraw.ellipse([710, 30, 1310, 650], fill=(*th["glow"], 95))
    ldraw.ellipse([800, 110, 1220, 560], fill=(*th["accent"], 75))
    ldraw.ellipse([-120, -80, 780, 740], fill=(4, 10, 22, 145))
    lights = lights.filter(ImageFilter.GaussianBlur(radius=45))
    canvas = Image.alpha_composite(canvas, lights)

    author = load_author_photo()
    if author is not None:
        try:
            w_a, h_a = author.size
            corners = [author.getpixel((2, 2)), author.getpixel((w_a - 3, 2)), author.getpixel((2, h_a - 3)), author.getpixel((w_a - 3, h_a - 3))]
            if sum(1 for r, g, b, a in corners if a > 220 and r > 230 and g > 230 and b > 230) >= 2:
                author = remove_white_bg_numpy(author)
            bbox = author.getbbox()
            if bbox:
                author = author.crop(bbox)

            rgb_p = author.convert("RGB")
            rgb_p = ImageEnhance.Contrast(rgb_p).enhance(1.07)
            rgb_p = ImageEnhance.Color(rgb_p).enhance(1.06)
            rgb_p = ImageEnhance.Sharpness(rgb_p).enhance(1.16)
            author_enh = rgb_p.convert("RGBA")
            author_enh.putalpha(author.getchannel("A"))
            author = author_enh

            target_h = 610
            ratio = target_h / author.height
            target_w = int(author.width * ratio)
            if target_w > 540:
                scale = 540 / target_w
                target_w = 540
                target_h = int(target_h * scale)

            author = author.resize((target_w, target_h), Image.Resampling.LANCZOS)
            paste_x = W - target_w - 16
            paste_y = H - target_h - 44

            rim_layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            rim_fill = Image.new("RGBA", author.size, (*th["accent"], 210))
            rim_fill.putalpha(author.getchannel("A"))
            rim_layer.paste(rim_fill, (paste_x - 6, paste_y - 4))
            rim_layer = rim_layer.filter(ImageFilter.GaussianBlur(radius=18))
            canvas = Image.alpha_composite(canvas, rim_layer)
            canvas.paste(author, (paste_x, paste_y), author)
        except Exception as exc:
            print(f"⚠️ Thumbnail author photo warning: {exc}")

    draw = ImageDraw.Draw(canvas)
    draw.rectangle([0, 0, W, 9], fill=(*th["accent"], 255))

    TEXT_X = 56
    MAX_W = 660

    clean_badge = re.sub(r"[^A-Za-z0-9\s\-&|]", "", str(badge_text or "DEBT-FREE STOCKS")).strip().upper()[:30]
    f_badge = load_thumb_font(24, bold=True)
    tb = draw.textbbox((0, 0), clean_badge, font=f_badge)
    bw = min(MAX_W, (tb[2] - tb[0]) + 56)
    draw.rounded_rectangle([TEXT_X, 46, TEXT_X + bw, 98], radius=10, fill=(*th["badge"], 255))
    draw.text((TEXT_X + 28, 57), clean_badge, font=f_badge, fill=(255, 255, 255, 255))

    clean_main = " ".join(re.sub(r"[^\x20-\x7E&]", "", str(main_label)).split()).upper()[:26]
    f_main, main_lines = fit_text_box(draw, clean_main, MAX_W - 28, start_sz=54, min_sz=34, max_lines=2)
    y_cur = 128
    for idx, line in enumerate(main_lines):
        lb = draw.textbbox((0, 0), line, font=f_main)
        lw, lh = lb[2] - lb[0], lb[3] - lb[1]
        if idx == 0:
            draw.rounded_rectangle([TEXT_X - 6, y_cur - 6, TEXT_X + lw + 26, y_cur + lh + 18], radius=10, fill=(*th["accent"], 255))
            draw.text((TEXT_X + 10, y_cur), line, font=f_main, fill=(*th["accent_txt"], 255))
            y_cur += lh + 32
        else:
            draw.text((TEXT_X + 4, y_cur + 4), line, font=f_main, fill=(0, 0, 0, 220))
            draw.text((TEXT_X, y_cur), line, font=f_main, fill=(255, 255, 255, 255))
            y_cur += lh + 22

    clean_hl = " ".join(re.sub(r"[^\x20-\x7E₹%+.-]", "", str(thumb_headline)).split()).upper()
    f_hl, hl_lines = fit_text_box(draw, clean_hl, MAX_W, start_sz=44, min_sz=28, max_lines=3)
    y_cur += 10
    for line in hl_lines:
        lb = draw.textbbox((0, 0), line, font=f_hl)
        lh = lb[3] - lb[1]
        draw.text((TEXT_X + 4, y_cur + 4), line, font=f_hl, fill=(0, 0, 0, 230))
        draw.text((TEXT_X, y_cur), line, font=f_hl, fill=(255, 255, 255, 255), stroke_width=2, stroke_fill=(0, 0, 0, 220))
        y_cur += lh + 20

    clean_sub = re.sub(r"[^\x20-\x7E₹,.%|•\-:/]", "", str(sub_info)).strip().upper()
    if clean_sub:
        f_sub = load_thumb_font(23, bold=True)
        draw.text((TEXT_X, min(H - 122, y_cur + 14)), clean_sub[:46], font=f_sub, fill=(203, 213, 225, 255))

    bar_y = H - 72
    draw.rectangle([0, bar_y, W, H], fill=(10, 15, 28, 248))
    draw.rectangle([0, bar_y, W, bar_y + 4], fill=(*th["accent"], 255))

    f_brand = load_thumb_font(27, bold=True)
    f_meta = load_thumb_font(23, bold=False)
    draw.rounded_rectangle([46, bar_y + 14, 326, H - 12], radius=7, fill=(*th["accent"], 255))
    draw.text((64, bar_y + 21), "MARKET MUNAFA", font=f_brand, fill=(15, 23, 42, 255))

    date_str = get_ist_now().strftime("%d %b %Y").upper()
    draw.text((350, bar_y + 23), f"FUNDAMENTAL RESEARCH   •   {date_str}", font=f_meta, fill=(226, 232, 240, 255))

    filename = f"thumb_df_{slug_id}.jpg"
    out_path = os.path.join(THUMBNAIL_DIR, filename)
    canvas.convert("RGB").save(out_path, "JPEG", quality=92, optimize=True)
    print(f"🖼️ Generated unique thumbnail: {out_path}")

    if GITHUB_REPO:
        try:
            subprocess.run(["git", "config", "--local", "user.email", "action@github.com"], check=False)
            subprocess.run(["git", "config", "--local", "user.name", "MarketMunafa Bot"], check=False)
            subprocess.run(["git", "add", out_path], check=True)
            subprocess.run(["git", "commit", "-m", f"Add fundamental thumbnail {filename}"], check=False)
            push_res = subprocess.run(["git", "push"], capture_output=True, text=True)
            if push_res.returncode != 0:
                print(f"⚠️ Git push warning: {push_res.stderr.strip()}")
            time.sleep(2)
        except Exception as exc:
            print(f"⚠️ Thumbnail git push warning: {exc}")
        return f"https://raw.githubusercontent.com/{GITHUB_REPO}/{GITHUB_BRANCH}/{THUMBNAIL_DIR}/{filename}"

    return ""


# ==========================================
# 5. SCREENER REAL FUNDAMENTALS SCRAPER
# ==========================================
def fetch_real_industry_pe(soup, base_screener):
    try:
        comp_info = soup.find(attrs={"data-warehouse-id": True})
        if not comp_info:
            return 0.0
        wid = comp_info.get("data-warehouse-id")
        peers_url = base_screener + f"/api/company/{wid}/peers/"
        res = c_requests.get(peers_url, impersonate="chrome120", timeout=10)
        if res.status_code != 200:
            return 0.0
        psoup = BeautifulSoup(res.text, "html.parser")

        headers = [th.get_text(" ", strip=True).lower() for th in psoup.select("table thead th")]
        pe_idx = -1
        for i, h in enumerate(headers):
            if "p/e" in h:
                pe_idx = i
                break
        if pe_idx == -1:
            return 0.0

        pe_vals = []
        for tr in psoup.select("table tbody tr, table tfoot tr"):
            cols = [c.get_text(strip=True).replace(",", "") for c in tr.find_all(["td", "th"])]
            if len(cols) > pe_idx:
                if "median" in cols[0].lower():
                    try:
                        val = float(cols[pe_idx])
                        if val > 0:
                            return round(val, 2)
                    except Exception:
                        pass
                else:
                    try:
                        val = float(cols[pe_idx])
                        if 0 < val < 200:
                            pe_vals.append(val)
                    except Exception:
                        pass
        if pe_vals:
            return round(statistics.median(pe_vals), 2)
    except Exception:
        pass
    return 0.0


def fetch_screener_full_fundamentals(comp_name, comp_url_path=None, pw_page=None):
    base_screener = build_url(["www", "screener", "in"])
    try:
        if comp_url_path:
            comp_url = base_screener + comp_url_path
        else:
            clean_q = re.sub(r"\b(ltd|limited|ind|industries|corpn|corp)\b", "", comp_name, flags=re.I).strip()
            search_url = base_screener + f"/api/company/search/?q={urllib.parse.quote(clean_q)}"
            res = c_requests.get(search_url, impersonate="chrome120", timeout=12)
            if res.status_code != 200 or not res.json():
                return None
            comp_url = base_screener + res.json()[0]["url"]

        html_content = None
        try:
            c_res = c_requests.get(comp_url, impersonate="chrome120", timeout=15)
            if c_res.status_code == 200 and "top-ratios" in c_res.text:
                html_content = c_res.text
        except Exception:
            pass

        if not html_content and pw_page is not None:
            try:
                pw_page.goto(comp_url, wait_until="domcontentloaded", timeout=25000)
                pw_page.wait_for_timeout(1500)
                html_content = pw_page.content()
            except Exception:
                return None

        if not html_content:
            return None

        soup = BeautifulSoup(html_content, "html.parser")
        ratios = {}
        for li in soup.select("#top-ratios li"):
            name_el = li.find("span", class_="name")
            val_el = li.find("span", class_="number")
            if name_el and val_el:
                ratios[name_el.get_text(strip=True)] = li.get_text(" ", strip=True)

        def extract_num(text, default=0.0):
            m = re.search(r"[-+]?\d[\d,]*\.?\d*", str(text))
            if m:
                try:
                    return float(m.group(0).replace(",", ""))
                except Exception:
                    pass
            return default

        def get_ratio_val(key, default=0.0):
            for k, v in ratios.items():
                if key.lower() in k.lower():
                    return extract_num(v.replace(k, ""), default)
            return default

        mkt_cap = get_ratio_val("Market Cap")
        if mkt_cap < 500:
            return None

        current_price = get_ratio_val("Current Price")
        pe = get_ratio_val("Stock P/E")
        book_val = get_ratio_val("Book Value")
        div_yield = get_ratio_val("Dividend Yield")
        roe = get_ratio_val("ROE")
        roce = get_ratio_val("ROCE")
        face_val = get_ratio_val("Face Value", 10.0)

        high_52w, low_52w = current_price, current_price
        for k, v in ratios.items():
            if "high / low" in k.lower():
                nums = re.findall(r"\d[\d,]*\.?\d*", v.replace(k, ""))
                if len(nums) >= 2:
                    high_52w = float(nums[0].replace(",", ""))
                    low_52w = float(nums[1].replace(",", ""))

        pct_below_high = round(((high_52w - current_price) / high_52w) * 100, 1) if high_52w > 0 else 0.0

        de_ratio = None
        for li in soup.find_all("li"):
            txt = li.get_text(" ", strip=True)
            if "Debt to equity" in txt:
                m = re.search(r"Debt to equity\s*([0-9.]+)", txt, re.I)
                if m:
                    de_ratio = float(m.group(1))
                    break

        borrowings = 0.0
        if de_ratio is None:
            equity = 0.0
            bs_sec = soup.find("section", id="balance-sheet")
            if bs_sec:
                for tr in bs_sec.find_all("tr"):
                    cols = [c.get_text(strip=True).replace(",", "").replace("+", "") for c in tr.find_all(["td", "th"])]
                    if len(cols) >= 2:
                        t_low = cols[0].lower()
                        try:
                            v = float(cols[-1])
                            if "borrowings" in t_low:
                                borrowings = v
                            elif "equity capital" in t_low or "reserves" in t_low:
                                equity += v
                        except Exception:
                            pass
            de_ratio = round(borrowings / equity, 2) if equity > 0 else 0.0

        ind_pe = fetch_real_industry_pe(soup, base_screener)

        about_el = soup.select_one(".company-profile .about p")
        about_short = about_el.get_text(" ", strip=True)[:220] if about_el else ""
        sector_links = [a.get_text(strip=True) for a in soup.select("#peers p.sub a")]
        sector = " / ".join(sector_links[:2]) if sector_links else "Indian Equity"

        promoter_holding = 0.0
        sh_sec = soup.find("section", id="shareholding")
        if sh_sec:
            for tr in sh_sec.find_all("tr"):
                cols = [c.get_text(strip=True).replace("%", "").replace(",", "") for c in tr.find_all(["td", "th"])]
                if len(cols) >= 2 and "promoters" in cols[0].lower():
                    try:
                        promoter_holding = float(cols[-1])
                    except Exception:
                        pass

        pb = round(current_price / book_val, 2) if book_val > 0 else 0.0
        eps = round(current_price / pe, 2) if pe > 0 else 0.0

        q_rev_curr, q_rev_prev = 0.0, 0.0
        q_ebitda_curr, q_ebitda_prev = 0.0, 0.0
        q_np_curr, q_np_prev = 0.0, 0.0

        q_sec = soup.find("section", id="quarters")
        if q_sec:
            for tr in q_sec.find_all("tr"):
                cols = [c.get_text(strip=True).replace(",", "") for c in tr.find_all(["td", "th"])]
                if len(cols) >= 6:
                    title_low = cols[0].lower()
                    try:
                        curr_v = float(cols[-1])
                        yoy_v = float(cols[-5])
                        if "sales" in title_low or "revenue" in title_low:
                            q_rev_curr, q_rev_prev = curr_v, yoy_v
                        elif "operating profit" in title_low or "ebitda" in title_low:
                            q_ebitda_curr, q_ebitda_prev = curr_v, yoy_v
                        elif "net profit" in title_low:
                            q_np_curr, q_np_prev = curr_v, yoy_v
                    except Exception:
                        pass

        if q_np_curr < 10.0 or q_rev_curr < 50.0 or q_np_prev < 2.0:
            return None

        q_rev_growth = round(((q_rev_curr - q_rev_prev) / abs(q_rev_prev)) * 100, 1) if q_rev_prev > 0 else 0.0
        q_ebitda_growth = round(((q_ebitda_curr - q_ebitda_prev) / abs(q_ebitda_prev)) * 100, 1) if q_ebitda_prev > 0 else 0.0
        q_np_growth = round(((q_np_curr - q_np_prev) / abs(q_np_prev)) * 100, 1) if q_np_prev > 0 else 0.0

        if q_np_growth > 400 or q_np_growth < 0:
            return None

        y_sales_curr, y_sales_prev, y_np_curr, y_np_prev = 0.0, 0.0, 0.0, 0.0
        pnl_sec = soup.find("section", id="profit-loss")
        if pnl_sec:
            for tr in pnl_sec.find_all("tr"):
                cols = [c.get_text(strip=True).replace(",", "") for c in tr.find_all(["td", "th"])]
                if len(cols) >= 4:
                    c1, c2 = cols[-2], cols[-3]
                    if "Sales" in cols[0] or "Revenue" in cols[0]:
                        try:
                            y_sales_curr, y_sales_prev = float(c1), float(c2)
                        except Exception:
                            pass
                    elif "Net Profit" in cols[0]:
                        try:
                            y_np_curr, y_np_prev = float(c1), float(c2)
                        except Exception:
                            pass

        y_np_growth = round(((y_np_curr - y_np_prev) / abs(y_np_prev)) * 100, 1) if y_np_prev > 5 else 0.0
        y_sales_growth = round(((y_sales_curr - y_sales_prev) / abs(y_sales_prev)) * 100, 1) if y_sales_prev > 10 else 0.0
        if y_np_growth > 350:
            y_np_growth = 350.0

        return {
            "mkt_cap": round(mkt_cap, 1),
            "cap_label": classify_cap(mkt_cap),
            "price": round(current_price, 2),
            "pe": round(pe, 2),
            "ind_pe": round(ind_pe, 2),
            "pb": pb,
            "book_value": round(book_val, 2),
            "roe": round(roe, 2),
            "roce": round(roce, 2),
            "eps": eps,
            "div_yield": round(div_yield, 2),
            "de_ratio": round(de_ratio, 2),
            "borrowings_cr": round(borrowings, 1),
            "face_value": round(face_val, 1),
            "promoter_holding": round(promoter_holding, 2),
            "sector": sector,
            "about_short": about_short,
            "high_52w": round(high_52w, 2),
            "low_52w": round(low_52w, 2),
            "pct_below_high": pct_below_high,
            "q_rev_curr": round(q_rev_curr, 2),
            "q_rev_prev": round(q_rev_prev, 2),
            "q_rev_growth": q_rev_growth,
            "q_ebitda_curr": round(q_ebitda_curr, 2),
            "q_ebitda_growth": q_ebitda_growth,
            "q_np_curr": round(q_np_curr, 2),
            "q_np_prev": round(q_np_prev, 2),
            "q_np_growth": q_np_growth,
            "y_sales_growth": y_sales_growth,
            "y_np_growth": y_np_growth,
        }
    except Exception:
        return None


def scan_best_stocks():
    all_scanned, seen = [], set()

    mc_url = build_url(["www", "moneycontrol", "com"], "/markets/earnings/latest-results/")
    screener_urls = [
        build_url(["www", "screener", "in"], "/screens/1/the-bull-cartel/"),
        build_url(["www", "screener", "in"], "/screens/1/the-bull-cartel/?page=2"),
        build_url(["www", "screener", "in"], "/screens/71064/best-quarterly-results/"),
        build_url(["www", "screener", "in"], "/screens/71064/best-quarterly-results/?page=2"),
        build_url(["www", "screener", "in"], "/screens/357649/quarterly-results/"),
        build_url(["www", "screener", "in"], "/screens/357649/quarterly-results/?page=2"),
    ]

    with sync_playwright() as p:
        print("🌐 Chromium બ્રાઉઝર દ્વારા લાઈવ સ્કેનિંગ શરૂ...")
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36",
            viewport={"width": 1920, "height": 1080},
        )
        page = context.new_page()
        detail_page = context.new_page()

        try:
            page.goto(mc_url, wait_until="domcontentloaded", timeout=30000)
            page.wait_for_timeout(3500)
            page.mouse.wheel(0, 1200)
            page.wait_for_timeout(1800)
            soup = BeautifulSoup(page.content(), "html.parser")
            for table in soup.find_all("table"):
                if "Revenue" not in table.get_text() or "Net Profit" not in table.get_text():
                    continue
                card = table.parent
                comp_name = ""
                for tag in card.find_all(["a", "h2", "h3", "strong"]):
                    if not tag.find_parent("table"):
                        txt = tag.get_text(strip=True)
                        if 2 < len(txt) < 40 and "Rs.Cr" not in txt:
                            comp_name = txt
                            break
                if not comp_name or comp_name in seen:
                    continue
                seen.add(comp_name)

                fund = fetch_screener_full_fundamentals(comp_name, pw_page=detail_page)
                if not fund:
                    continue
                if fund["de_ratio"] <= 0.55 and fund["roe"] >= 12.0 and 0 < fund["pe"] <= 80:
                    if has_bad_news_risk(comp_name):
                        continue
                    all_scanned.append({"name": comp_name, **fund})
                if len(all_scanned) >= 22:
                    break
        except Exception as e:
            print(f"⚠️ Earnings Scan Info: {str(e)[:100]}")

        if len(all_scanned) < 22:
            for s_url in screener_urls:
                try:
                    page.goto(s_url, wait_until="domcontentloaded", timeout=30000)
                    page.wait_for_timeout(2200)
                    soup = BeautifulSoup(page.content(), "html.parser")
                    links = soup.select('table.data-table tbody tr td a[href^="/company/"]')
                    print(f"📊 Screener પેજ પર {len(links)} કંપનીઓ સ્કેન થઈ રહી છે...")
                    for a_tag in links:
                        comp_name = a_tag.get_text(strip=True)
                        comp_href = a_tag.get("href")
                        if not comp_name or comp_name in seen:
                            continue
                        seen.add(comp_name)

                        fund = fetch_screener_full_fundamentals(comp_name, comp_url_path=comp_href, pw_page=detail_page)
                        if not fund:
                            continue
                        if fund["de_ratio"] <= 0.55 and fund["roe"] >= 12.0 and 0 < fund["pe"] <= 80:
                            if has_bad_news_risk(comp_name):
                                continue
                            all_scanned.append({"name": comp_name, **fund})
                        if len(all_scanned) >= 30:
                            break
                except Exception as e:
                    print(f"⚠️ Screener Info: {str(e)[:100]}")
                if len(all_scanned) >= 26:
                    break

        browser.close()

    print(f"🎯 કુલ {len(all_scanned)} હાઈ-ક્વોલિટી Low-Debt શેર્સ સ્કેન પાસ થયા.")

    q_candidates = [s for s in all_scanned if s["q_np_growth"] >= 12] or all_scanned
    top_5_q = sorted(q_candidates, key=lambda x: (x["q_np_growth"] * 0.5 + x["roe"] * 0.8 - x["de_ratio"] * 25), reverse=True)[:5]
    q_names = {s["name"] for s in top_5_q}

    y_candidates = [s for s in all_scanned if s["name"] not in q_names and s["y_np_growth"] >= 10] or [s for s in all_scanned if s["name"] not in q_names]
    top_5_y = sorted(y_candidates, key=lambda x: (x["y_np_growth"] * 0.5 + x["roe"] * 0.8), reverse=True)[:5]

    no_move_candidates = [s for s in all_scanned if s["de_ratio"] <= 0.30 and (s["q_np_growth"] > 5 or s["y_np_growth"] > 5)]
    top_5_nm = sorted(no_move_candidates, key=lambda x: x["pct_below_high"], reverse=True)[:5]

    return all_scanned, top_5_q, top_5_y, top_5_nm


# ==========================================
# 6. GEMINI 3.5 FLASH-LITE JSON CALLER & 200/200 GATE
# ==========================================
def call_gemini_json(prompt, temperature=0.25):
    if not GEMINI_KEYS:
        raise ValueError("No GEMINI_API_KEY found in GitHub Secrets.")
    last_err = None
    for idx, key in enumerate(GEMINI_KEYS, 1):
        try:
            client = genai.Client(api_key=key)
            resp = client.models.generate_content(
                model=GEMINI_MODEL,
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    temperature=temperature,
                ),
            )
            if resp and getattr(resp, "text", None):
                return resp.text.strip()
        except Exception as e:
            print(f"⚠️ Gemini Key #{idx} warning: {str(e)[:120]}")
            last_err = e
            time.sleep(2)
    raise RuntimeError(f"All Gemini keys failed: {last_err}")


def parse_json_safely(raw_text):
    if not raw_text:
        return None
    s = re.sub(r"^```json\s*|\s*```$", "", raw_text.strip(), flags=re.I).strip()
    m = re.search(r"\{.*\}", s, flags=re.DOTALL)
    if not m:
        return None
    try:
        return json.loads(m.group(0))
    except Exception:
        return None


def script_stats(text, unicode_range):
    plain = re.sub(r"<[^>]+>", " ", str(text or ""))
    target_chars = len(re.findall(f"[{unicode_range}]", plain))
    latin_chars = len(re.findall(r"[A-Za-z]", plain))
    total = target_chars + latin_chars
    return target_chars, (target_chars / total if total > 0 else 0.0)


def flatten_lang_pack(pack):
    parts = [str(pack.get("lead", ""))]
    parts.extend(str(x) for x in (pack.get("highlights") or []))
    parts.extend(str(x) for x in (pack.get("hooks") or []))
    for sec in (pack.get("sections") or []):
        parts.append(str(sec.get("heading", "")))
        parts.append(str(sec.get("body", "")))
    for fq in (pack.get("faqs") or []):
        parts.append(str(fq.get("q", "")))
        parts.append(str(fq.get("a", "")))
    return " ".join(parts)


def run_hard_python_gate(bundle):
    """100 પોઈન્ટનો કડક Python ગેટ: એક પણ ભૂલ હશે તો 100/100 નહીં મળે."""
    failures = []
    packs = bundle.get("lang_packs") or {}

    en_pack = packs.get("en") or {}
    en_flat = flatten_lang_pack(en_pack)
    en_words = len(re.findall(r"[A-Za-z0-9]+", en_flat))
    if en_words < MIN_ENGLISH_WORDS:
        failures.append(f"English article too short ({en_words} words; minimum {MIN_ENGLISH_WORDS} required for Google News & AdSense).")
    if len(en_pack.get("sections") or []) < 3:
        failures.append("English pack must have 3 complete analysis sections.")
    if len(en_pack.get("faqs") or []) < 3:
        failures.append("English pack must have 3 complete FAQs.")
    if re.search(r"[\u0900-\u0D7F]", en_flat):
        failures.append("English pack contains non-English Indic characters.")

    gu_pack = packs.get("gu") or {}
    gu_lead_c, gu_lead_r = script_stats(gu_pack.get("lead", ""), r"\u0A80-\u0AFF")
    if gu_lead_c < 35 or gu_lead_r < 0.35:
        failures.append(f"Gujarati lead is not in natural Gujarati script (gu_chars={gu_lead_c}, ratio={gu_lead_r:.2f}).")
    for idx, item in enumerate((gu_pack.get("highlights") or [])[:4], 1):
        c, r = script_stats(item, r"\u0A80-\u0AFF")
        if c < 14 or r < 0.25:
            failures.append(f"Gujarati highlight #{idx} leaked into English.")
    for idx, item in enumerate((gu_pack.get("hooks") or [])[:4], 1):
        c, r = script_stats(item, r"\u0A80-\u0AFF")
        if c < 14 or r < 0.25:
            failures.append(f"Gujarati takeaway #{idx} leaked into English.")
    gu_all_c, gu_all_r = script_stats(flatten_lang_pack(gu_pack), r"\u0A80-\u0AFF")
    if gu_all_c < 900 or gu_all_r < 0.45:
        failures.append(f"Gujarati full article too short or too much English (gu_chars={gu_all_c}, ratio={gu_all_r:.2f}).")

    hi_pack = packs.get("hi") or {}
    hi_lead_c, hi_lead_r = script_stats(hi_pack.get("lead", ""), r"\u0900-\u097F")
    if hi_lead_c < 35 or hi_lead_r < 0.35:
        failures.append(f"Hindi lead is not in natural Devanagari Hindi script (hi_chars={hi_lead_c}, ratio={hi_lead_r:.2f}).")
    for idx, item in enumerate((hi_pack.get("highlights") or [])[:4], 1):
        c, r = script_stats(item, r"\u0900-\u097F")
        if c < 14 or r < 0.25:
            failures.append(f"Hindi highlight #{idx} leaked into English.")
    hi_all_c, hi_all_r = script_stats(flatten_lang_pack(hi_pack), r"\u0900-\u097F")
    if hi_all_c < 900 or hi_all_r < 0.45:
        failures.append(f"Hindi full article too short or too much English (hi_chars={hi_all_c}, ratio={hi_all_r:.2f}).")

    all_text = " ".join([en_flat, flatten_lang_pack(gu_pack), flatten_lang_pack(hi_pack), str(bundle.get("seo_title", ""))])
    if "**" in all_text or "##" in all_text:
        failures.append("Raw markdown (** or ##) found. Remove all markdown symbols.")
    low_all = all_text.lower()
    banned_hits = [p for p in BANNED_AI_AND_POLICY_PHRASES if p in low_all]
    if banned_hits:
        failures.append(f"Robotic AI or policy-violating phrases found: {banned_hits}. Rewrite calmly and naturally.")

    seo_t = str(bundle.get("seo_title", "")).strip()
    if len(seo_t) < 42 or len(seo_t) > 90:
        failures.append(f"seo_title length ({len(seo_t)}) must be between 45 and 84 characters.")
    th_hl = str(bundle.get("thumb_headline", "")).strip()
    if not th_hl or len(th_hl.split()) > 8:
        failures.append("thumb_headline must be a crisp 3-7 word English punchline.")

    py_score = 100 if not failures else max(0, 100 - len(failures) * 15)
    return py_score, failures


def step1_draft_organic_english(topic_label, context_data, date_only_str):
    ctx_json = json.dumps(context_data, ensure_ascii=False)
    prompt = f"""
You are a senior Mumbai Chartered Accountant and equity journalist (writing in the calm, natural, human editorial style of Mint or Business Standard) for 'Market Munafa'.
Write a 100% ORIGINAL, deeply detailed, error-free fundamental research article for {date_only_str} based STRICTLY on the verified Screener financial data below.

STRICT EDITORIAL, GOOGLE NEWS & ADSENSE RULES:
1. HUMAN ORGANIC JOURNALISM: Write like a real Indian equity editor—direct, factual, crisp prose. Zero hype, zero robotic AI clichés ('delve', 'tapestry', 'in conclusion', 'game-changer', 'ever-evolving', 'rollercoaster', 'it is worth noting'). Zero markdown (** or ##).
2. ZERO BUY/SELL TIPS OR FAKE PRICE TARGETS: Never give buy/sell calls, never promise returns, and never invent future target prices. Keep analysis 100% educational and balanced (mentioning both strengths and valuation/sector risks).
3. GOOGLE NEWS & ADSENSE WORD COUNT: Write 580 to 740 words of genuine analytical substance across the English lead, highlights, 3 sections, and 3 FAQs.
4. 100% NUMBER ACCURACY: Every single figure (CMP, Market Cap, P/E, Industry P/E, ROE, ROCE, Debt-to-Equity, Quarterly & Annual Profit Growth, 52W High/Low, Promoter Holding) MUST match the verified data below exactly.

VERIFIED FUNDAMENTAL DATA ({topic_label}):
{ctx_json}

Return ONLY valid JSON:
{{
  "seo_title": "Keyword-first 54-78 char natural English Google News headline for {date_only_str}",
  "meta_description": "140-152 char factual English meta description with key verified figures",
  "thumb_headline": "Crisp 3-6 word English headline for thumbnail (e.g., 'PAT +38% YoY | ROE 24% | LOW DEBT')",
  "thumb_badge": "2-3 word English badge (e.g., 'DEBT-FREE STOCK' or 'TOP 10 STOCKS')",
  "en_pack": {{
    "lead": "65-80 word crisp news lead summarizing the exact financial metrics, profit growth, Debt-to-Equity, and ROE.",
    "highlights": [
      "Factual highlight 1 with exact verified Profit/Revenue growth figures.",
      "Factual highlight 2 covering Balance Sheet strength (Debt-to-Equity, Market Cap, Promoter Holding).",
      "Factual highlight 3 comparing Stock P/E vs Industry P/E, P/B, and ROE.",
      "Factual highlight 4 noting 52-Week High/Low positioning and key operational context."
    ],
    "hooks": [
      "Sharp takeaway 1 with exact verified figure.",
      "Sharp takeaway 2 on earnings quality and operating margins.",
      "Sharp takeaway 3 on valuation comparison against sector peers.",
      "Sharp takeaway 4 on balanced risks to monitor ahead."
    ],
    "sections": [
      {{"heading": "Earnings Performance & Financial Growth Breakdown", "body": "160-185 words examining exact quarterly/annual Revenue, EBITDA, and Net Profit growth and business context."}},
      {{"heading": "Balance Sheet Resilience, Debt Profile & Valuation Check", "body": "160-185 words objectively comparing Debt-to-Equity, ROE, EPS, Book Value, Stock P/E vs Industry P/E, and 52W range."}},
      {{"heading": "Key Opportunities & Risk Factors for Long-Term Watchlists", "body": "135-160 words discussing margin sustainability, valuation comfort, and sector headwinds neutrally without buy/sell tips."}}
    ],
    "faqs": [
      {{"q": "Natural Google search question 1 about {topic_label} financials?", "a": "Direct 2-sentence factual answer with exact verified figures."}},
      {{"q": "Natural Google search question 2 about Debt-to-Equity and ROE?", "a": "Direct 2-sentence factual answer."}},
      {{"q": "Natural Google search question 3 about valuation vs industry peers?", "a": "Direct 2-sentence factual answer."}}
    ]
  }}
}}
"""
    raw = call_gemini_json(prompt, temperature=0.3)
    return parse_json_safely(raw)


def step2_write_native_indic_pack(en_pack, topic_label, lang_code, lang_name):
    """Google Translate વગર સીધું કુદરતી અખબારી ગુજરાતી કે હિન્દીમાં લખે છે."""
    style = (
        "Divya Bhaskar Business / Gujarat Samachar Business (natural everyday Gujarati spoken by Gujarati investors today, never stiff or textbook)"
        if lang_code == "gu"
        else "Mint Hindi / Economic Times Hindi (fluent modern Hindi used by Indian investors today, never awkward literal translation)"
    )
    en_json = json.dumps(en_pack, ensure_ascii=False)

    prompt = f"""
You are a veteran native {lang_name} stock market journalist writing in the warm, crisp, natural newspaper style of {style}.
Rewrite the verified English fundamental report below into 100% authentic, human-sounding {lang_name}.

NON-NEGOTIABLE RULES:
1. WRITE EVERY SINGLE SENTENCE IN {lang_name} SCRIPT: `lead`, EVERY bullet in `highlights` and `hooks`, EVERY section `heading` & `body`, and EVERY FAQ `q` & `a` MUST be in fluent {lang_name} script — NEVER leave English sentences!
2. PRESERVE ENGLISH DIGITS (0-9) & COMPANY/FINANCIAL TERMS ONLY:
   - Keep ALL numbers in English Arabic digits (`0-9`, e.g., `₹1,250 Cr`, `+28.4%`, `0.05`, `52W`).
   - Keep company/stock names and standard market acronyms in English (`{topic_label}`, `NSE`, `BSE`, `SEBI`, `P/E`, `ROE`, `ROCE`, `EPS`, `P/B`, `EBITDA`, `PAT`, `Debt-to-Equity`, `CMP`).
3. KEEP 100% OF FACTS & LENGTH: Do not shorten paragraphs or change any number. Zero markdown (`**`, `##`).

VERIFIED ENGLISH REPORT:
{en_json}

Return ONLY valid JSON:
{{
  "pack": {{
    "lead": "Natural {lang_name} lead paragraph",
    "highlights": ["Highlight 1", "Highlight 2", "Highlight 3", "Highlight 4"],
    "hooks": ["Takeaway 1", "Takeaway 2", "Takeaway 3", "Takeaway 4"],
    "sections": [
      {{"heading": "Heading 1", "body": "Full natural {lang_name} paragraph"}},
      {{"heading": "Heading 2", "body": "Full natural {lang_name} paragraph"}},
      {{"heading": "Heading 3", "body": "Full natural {lang_name} paragraph"}}
    ],
    "faqs": [
      {{"q": "Question 1?", "a": "Answer 1"}},
      {{"q": "Question 2?", "a": "Answer 2"}},
      {{"q": "Question 3?", "a": "Answer 3"}}
    ]
  }}
}}
"""
    raw = call_gemini_json(prompt, temperature=0.3)
    parsed = parse_json_safely(raw)
    return enforce_english_digits(parsed) if parsed else None


def step3_chief_editor_audit_and_fix(bundle, context_data, py_failures):
    alerts = (
        "CRITICAL HARD ERRORS FROM PYTHON GATE (MUST FIX 100% OF THESE):\n- " + "\n- ".join(py_failures)
        if py_failures else "Automated Python Gate passed 100/100! Perform a final ruthless factual, arithmetic, grammar, and human-readability audit."
    )
    ctx_json = json.dumps(context_data, ensure_ascii=False)
    bundle_json = json.dumps(bundle, ensure_ascii=False)

    prompt = f"""
You are the Ruthless Chief Editor, Chartered Accountant, and Google News SEO Auditor of 'Market Munafa'.
Inspect this complete trilingual fundamental research report JSON against the Verified Screener Data and FIX EVERY SINGLE ERROR.

{alerts}

MANDATORY 100-POINT AUDIT CHECKLIST:
1. 100% FACT & NUMBER ACCURACY: Verify every CMP, Market Cap, P/E, Industry P/E, ROE, Debt-to-Equity, Quarterly/Annual Profit Growth, and 52W High/Low across EN, GU, and HI matches the Verified Data below. Fix any mismatch immediately.
2. NATURAL HUMAN JOURNALISM (ZERO BOT FEEL): Ensure EN, GU, and HI read smoothly like an authentic human business journalist. Remove any stiff or robotic phrasing.
3. STRICT SCRIPT PURITY:
   - `lang_packs.gu` MUST be 100% Gujarati script (only stock names, acronyms & 0-9 digits in English).
   - `lang_packs.hi` MUST be 100% Devanagari Hindi script (only stock names, acronyms & 0-9 digits in English).
   - `lang_packs.en` MUST be crisp Indian English (>= 480 words).
4. GOOGLE NEWS & ADSENSE SAFETY: Zero buy/sell recommendations, zero fake targets, zero markdown (`**`, `##`).
5. HONEST SCORING: Give `"editor_score": 100` ONLY IF every single criterion above is genuinely 100% flawless AFTER your fixes.

VERIFIED FUNDAMENTAL DATA:
{ctx_json}

CURRENT BUNDLE TO AUDIT & FIX:
{bundle_json}

Return ONLY valid JSON containing ALL original keys of the bundle PLUS `"editor_score"` (int 0-100) and `"issues_found"` (list of strings).
"""
    raw = call_gemini_json(prompt, temperature=0.1)
    parsed = parse_json_safely(raw)
    return enforce_english_digits(parsed) if parsed else None


def generate_and_verify_200_of_200(topic_label, context_data, date_only_str):
    """સીધી પોસ્ટ બંધ — Python 100/100 + Chief Editor 100/100 = 200/200 પાસ થાય તો જ પબ્લિશ થશે."""
    print(f"   ✍️ Step 1/3: Drafting organic English fundamental report for {topic_label}...")
    en_base = step1_draft_organic_english(topic_label, context_data, date_only_str)
    if not en_base or not en_base.get("en_pack"):
        return None
    en_pack = en_base.pop("en_pack")
    time.sleep(1.5)

    print(f"   ✍️ Step 2/3: Writing native Gujarati editorial report for {topic_label}...")
    gu_res = step2_write_native_indic_pack(en_pack, topic_label, "gu", "Gujarati")
    if not gu_res or not gu_res.get("pack"):
        return None
    time.sleep(1.5)

    print(f"   ✍️ Step 3/3: Writing native Hindi editorial report for {topic_label}...")
    hi_res = step2_write_native_indic_pack(en_pack, topic_label, "hi", "Hindi")
    if not hi_res or not hi_res.get("pack"):
        return None
    time.sleep(1.5)

    bundle = dict(en_base)
    bundle["lang_packs"] = {"gu": gu_res["pack"], "hi": hi_res["pack"], "en": en_pack}
    bundle = enforce_english_digits(bundle)

    for rnd in range(1, MAX_AUDIT_FIX_ROUNDS + 1):
        pre_py_score, pre_py_failures = run_hard_python_gate(bundle)
        print(f"   🔎 Audit Round {rnd}/{MAX_AUDIT_FIX_ROUNDS} [{topic_label}] | Pre-Fix Python Gate: {pre_py_score}/100 | Failures: {len(pre_py_failures)}")

        audited = step3_chief_editor_audit_and_fix(bundle, context_data, pre_py_failures)
        if not audited:
            time.sleep(2)
            continue

        editor_score = int(audited.get("editor_score", 0))
        issues = audited.get("issues_found") or []

        post_py_score, post_py_failures = run_hard_python_gate(audited)
        total_score = post_py_score + editor_score
        print(f"   📊 Round {rnd} Score [{topic_label}] -> Python: {post_py_score}/100 + Editor: {editor_score}/100 = {total_score}/200")
        if post_py_failures:
            print(f"      ❌ Remaining Python Errors: {post_py_failures[:3]}")
        if issues:
            print(f"      📝 Editor Notes: {issues[:3]}")

        if total_score >= REQUIRED_TOTAL_SCORE and post_py_score == 100 and editor_score == 100 and not post_py_failures:
            print(f"   ✅ PASSED 200/200 ZERO-ERROR ORGANIC QUALITY GATE for {topic_label}!")
            return audited

        bundle = {k: v for k, v in audited.items() if k not in ("editor_score", "issues_found")}
        time.sleep(2.5)

    print(f"   ❌ REJECTED '{topic_label}': Did not achieve strict 200/200 score after {MAX_AUDIT_FIX_ROUNDS} rounds.")
    return None


# ==========================================
# 7. DYNAMIC BAR CHARTS
# ==========================================
def generate_quickchart_bar_url(stocks, title_text, metric_key, label_text, bar_color):
    if not stocks:
        return ""
    labels = [s["name"][:13] for s in stocks]
    values = [round(max(s[metric_key], 0), 1) for s in stocks]
    max_val = max(values) if values else 100
    y_max = round(max_val * 1.22)

    chart_config = {
        "type": "bar",
        "data": {
            "labels": labels,
            "datasets": [{"label": label_text, "data": values, "backgroundColor": bar_color, "borderRadius": 6}],
        },
        "options": {
            "plugins": {
                "title": {"display": True, "text": title_text, "font": {"size": 15}},
                "datalabels": {"display": True, "anchor": "end", "align": "top", "color": "#0f172a", "font": {"weight": "bold"}},
            },
            "scales": {"y": {"beginAtZero": True, "suggestedMax": y_max}},
        },
    }
    encoded = urllib.parse.quote(json.dumps(chart_config))
    return build_url(["quickchart", "io"], f"/chart?width=750&height=370&backgroundColor=white&c={encoded}")


def generate_single_stock_chart(s):
    labels = ["Q-Rev YoY%", "Q-EBITDA YoY%", "Q-PAT YoY%", "Annual PAT%", "ROE %"]
    vals = [
        round(s["q_rev_growth"], 1),
        round(s["q_ebitda_growth"], 1),
        round(s["q_np_growth"], 1),
        round(s["y_np_growth"], 1),
        round(s["roe"], 1),
    ]
    colors = ["#1d4ed8", "#0284c7", "#0f766e", "#16a34a", "#7c3aed"]
    chart_config = {
        "type": "bar",
        "data": {"labels": labels, "datasets": [{"label": f"{s['name']} Growth & Profitability (%)", "data": vals, "backgroundColor": colors, "borderRadius": 6}]},
        "options": {
            "plugins": {
                "title": {"display": True, "text": f"{s['name']} - Key Growth & ROE Metrics (%)", "font": {"size": 15}},
                "legend": {"display": False},
                "datalabels": {"display": True, "anchor": "end", "align": "top", "color": "#0f172a", "font": {"weight": "bold"}},
            },
            "scales": {"y": {"beginAtZero": True}},
        },
    }
    encoded = urllib.parse.quote(json.dumps(chart_config))
    return build_url(["quickchart", "io"], f"/chart?width=750&height=370&backgroundColor=white&c={encoded}")


# ==========================================
# 8. CLEAN NEWSPAPER-STYLE HTML BUILDER (TOC COMPATIBLE)
# ==========================================
def _render_top_intro_panel_html(lang_code, is_default, summary_label, highlight_label, badge_title, lead_txt, high_list, hooks_list):
    disp = "block" if is_default else "none"
    hid = "" if is_default else ' hidden="hidden"'
    high_li = "".join(f"<li style='margin-bottom:8px; color:#1e293b; line-height:1.7;'>{html.escape(str(k))}</li>" for k in high_list if k)
    hook_li = "".join(f"<li style='margin-bottom:8px; color:#1e293b; line-height:1.7;'>{html.escape(str(h))}</li>" for h in hooks_list if h)

    return f"""
    <div class="mm-lang-pane" data-lang="{lang_code}" lang="{lang_code}" style="display:{disp};"{hid}>
      <p style="font-size: 16px; line-height: 1.85; color: #0f172a; background: #f8fafc; padding: 15px 18px; border-radius: 8px; border: 1px solid #e2e8f0; border-left: 4px solid #1d4ed8; margin-bottom: 18px;">
        <strong>{html.escape(summary_label)}:</strong> {html.escape(str(lead_txt))}
      </p>
      <div style="background: #ffffff; border: 1px solid #e2e8f0; border-left: 4px solid #0f766e; border-radius: 8px; padding: 15px 18px; margin-bottom: 18px;">
        <h2 style="margin: 0 0 10px 0; font-size: 18px; color: #0f172a;">{html.escape(highlight_label)}</h2>
        <ul style="margin: 0; padding-left: 20px; font-size: 15px;">{high_li}</ul>
      </div>
      <div style="background: #f8fafc; border: 1px solid #cbd5e1; border-radius: 8px; padding: 15px 18px; margin-bottom: 20px;">
        <div style="margin: 0 0 10px 0; font-size: 16.5px; font-weight: 800; color: #0f172a; border-bottom: 1px solid #cbd5e1; padding-bottom: 6px;">{html.escape(badge_title)}</div>
        <ul style="margin: 0; padding-left: 20px; font-size: 14.5px;">{hook_li}</ul>
      </div>
    </div>
    """


def _render_bottom_analysis_panel_html(lang_code, is_default, faq_label, sections_list, faqs_list):
    disp = "block" if is_default else "none"
    hid = "" if is_default else ' hidden="hidden"'
    sec_html = ""
    for s in sections_list:
        if s.get("body"):
            sec_html += (
                f"<h2 style='font-size:19px; color:#0f172a; margin:24px 0 10px 0; border-left:4px solid #1d4ed8; padding-left:10px; line-height:1.4;'>{html.escape(str(s.get('heading', '')))}</h2>"
                f"<p style='color:#1e293b; font-size:15.5px; line-height:1.85; margin-bottom:14px;'>{html.escape(str(s.get('body', '')))}</p>"
            )

    faq_html = ""
    for f_item in faqs_list:
        if f_item.get("q") and f_item.get("a"):
            faq_html += (
                f"<div style='background:#f8fafc; border:1px solid #e2e8f0; border-radius:8px; padding:13px 15px; margin-bottom:11px;'>"
                f"<h3 style='margin:0 0 6px 0; font-size:15.5px; font-weight:700; color:#0f172a;'>Q: {html.escape(str(f_item['q']))}</h3>"
                f"<p style='margin:0; color:#334155; font-size:14.5px; line-height:1.7;'>{html.escape(str(f_item['a']))}</p>"
                f"</div>"
            )

    return f"""
    <div class="mm-lang-pane" data-lang="{lang_code}" lang="{lang_code}" style="display:{disp};"{hid}>
      {sec_html}
      <div style="margin: 24px 0;">
        <h2 style="font-size: 19px; color: #0f172a; margin-bottom: 12px; border-left:4px solid #0f766e; padding-left:10px;">{html.escape(faq_label)}</h2>
        {faq_html}
      </div>
    </div>
    """


def build_overview_stocks_table(heading, stocks_list, chart_url):
    if not stocks_list:
        return ""
    rows = ""
    for idx, s in enumerate(stocks_list, 1):
        esc_n = html.escape(s["name"])
        esc_cap = html.escape(s["cap_label"])
        q_g = fmt_pct(s["q_np_growth"])
        y_g = fmt_pct(s["y_np_growth"])
        rows += f"""
        <tr style="border-bottom:1px solid #e2e8f0;">
          <td style="padding:9px 6px; font-weight:700; color:#0f172a; text-align:left; white-space:nowrap;">{idx}. {esc_n} <span style="font-size:11.5px; color:#64748b;">({esc_cap})</span></td>
          <td style="padding:9px 6px; text-align:right; font-weight:600; white-space:nowrap;">₹{s['price']}</td>
          <td style="padding:9px 6px; text-align:right; white-space:nowrap;">₹{s['mkt_cap']} Cr</td>
          <td style="padding:9px 6px; text-align:right; color:#0f766e; font-weight:700; white-space:nowrap;">{q_g}</td>
          <td style="padding:9px 6px; text-align:right; color:#1d4ed8; font-weight:600; white-space:nowrap;">{y_g}</td>
          <td style="padding:9px 6px; text-align:right; white-space:nowrap;">{s['roe']}%</td>
          <td style="padding:9px 6px; text-align:right; font-weight:600; white-space:nowrap;">{s['de_ratio']}</td>
          <td style="padding:9px 6px; text-align:right; white-space:nowrap;">{s['pe']}</td>
        </tr>
        """
    esc_h = html.escape(heading)
    chart_part = ""
    if chart_url:
        chart_part = f'<div style="text-align:center; margin:12px 0 16px 0;"><img src="{chart_url}" alt="{esc_h}" width="750" height="370" loading="lazy" style="max-width:100%; height:auto; border-radius:8px; border:1px solid #e2e8f0;" /></div>'

    return f"""
    <div style="background:#ffffff; border:1px solid #cbd5e1; border-radius:10px; padding:16px; margin-bottom:24px;">
      <h2 style="margin:0 0 12px 0; font-size:18px; color:#0f172a; border-left:4px solid #0f766e; padding-left:10px;">{esc_h}</h2>
      {chart_part}
      <div style="width:100%; overflow-x:auto;">
        <table style="width:100%; border-collapse:collapse; font-size:12.8px;">
          <thead>
            <tr style="background:#f8fafc; border-bottom:2px solid #cbd5e1; color:#0f172a;">
              <th style="padding:8px 6px; text-align:left; white-space:nowrap;">Company</th>
              <th style="padding:8px 6px; text-align:right; white-space:nowrap;">CMP</th>
              <th style="padding:8px 6px; text-align:right; white-space:nowrap;">Mkt Cap</th>
              <th style="padding:8px 6px; text-align:right; white-space:nowrap;">Q-PAT YoY</th>
              <th style="padding:8px 6px; text-align:right; white-space:nowrap;">Yr PAT</th>
              <th style="padding:8px 6px; text-align:right; white-space:nowrap;">ROE</th>
              <th style="padding:8px 6px; text-align:right; white-space:nowrap;">D/E</th>
              <th style="padding:8px 6px; text-align:right; white-space:nowrap;">P/E</th>
            </tr>
          </thead>
          <tbody>{rows}</tbody>
        </table>
      </div>
    </div>
    """


def build_single_stock_fundamentals_table(s, chart_url):
    esc_n = html.escape(s["name"])
    esc_sec = html.escape(s["sector"])
    esc_cap = html.escape(s["cap_label"])
    ind_pe_str = str(s["ind_pe"]) if s["ind_pe"] > 0 else "N/A"
    prom_str = f"{s['promoter_holding']}%" if s["promoter_holding"] > 0 else "N/A"
    q_rev_g = fmt_pct(s["q_rev_growth"])
    q_eb_g = fmt_pct(s["q_ebitda_growth"])
    q_np_g = fmt_pct(s["q_np_growth"])
    y_np_g = fmt_pct(s["y_np_growth"])

    chart_part = ""
    if chart_url:
        chart_part = f"""
        <div style="background:#ffffff; border:1px solid #e2e8f0; border-radius:10px; padding:14px; margin-bottom:22px; text-align:center;">
          <h3 style="margin:0 0 10px 0; font-size:16.5px; color:#0f172a;">{esc_n} Growth &amp; Profitability Snapshot</h3>
          <img src="{chart_url}" alt="{esc_n} Financial Growth Chart" width="750" height="370" loading="lazy" style="max-width:100%; height:auto; border-radius:8px;" />
        </div>
        """

    return f"""
    <div style="background:#ffffff; border:1px solid #cbd5e1; border-radius:10px; padding:16px; margin-bottom:22px;">
      <h2 style="margin:0 0 12px 0; font-size:18px; color:#0f172a; border-left:4px solid #0f766e; padding-left:10px;">{esc_n} Key Financial Ratios &amp; Earnings Summary</h2>
      <div style="width:100%; overflow-x:auto;">
        <table style="width:100%; border-collapse:collapse; font-size:13.5px;">
          <tbody>
            <tr style="border-bottom:1px solid #e2e8f0;"><td style="padding:8px 6px; color:#64748b;">Current Price (CMP)</td><td style="padding:8px 6px; text-align:right; font-weight:700; color:#0f172a;">₹{s['price']}</td><td style="padding:8px 6px; color:#64748b; border-left:1px solid #e2e8f0;">Market Cap</td><td style="padding:8px 6px; text-align:right; font-weight:600;">₹{s['mkt_cap']} Cr ({esc_cap})</td></tr>
            <tr style="border-bottom:1px solid #e2e8f0; background:#f8fafc;"><td style="padding:8px 6px; color:#64748b;">52W High / Low</td><td style="padding:8px 6px; text-align:right; font-weight:600;">₹{s['high_52w']} / ₹{s['low_52w']}</td><td style="padding:8px 6px; color:#64748b; border-left:1px solid #e2e8f0;">Below 52W High</td><td style="padding:8px 6px; text-align:right; font-weight:600;">{s['pct_below_high']}%</td></tr>
            <tr style="border-bottom:1px solid #e2e8f0;"><td style="padding:8px 6px; color:#64748b;">Stock P/E / Industry P/E</td><td style="padding:8px 6px; text-align:right; font-weight:600;">{s['pe']} / {ind_pe_str}</td><td style="padding:8px 6px; color:#64748b; border-left:1px solid #e2e8f0;">ROE / ROCE</td><td style="padding:8px 6px; text-align:right; font-weight:700; color:#0f766e;">{s['roe']}% / {s['roce']}%</td></tr>
            <tr style="border-bottom:1px solid #e2e8f0; background:#f8fafc;"><td style="padding:8px 6px; color:#64748b;">Debt-to-Equity</td><td style="padding:8px 6px; text-align:right; font-weight:700; color:#0f766e;">{s['de_ratio']}</td><td style="padding:8px 6px; color:#64748b; border-left:1px solid #e2e8f0;">Promoter Holding</td><td style="padding:8px 6px; text-align:right; font-weight:600;">{prom_str}</td></tr>
            <tr style="border-bottom:1px solid #e2e8f0;"><td style="padding:8px 6px; color:#64748b;">Qtr Revenue (YoY)</td><td style="padding:8px 6px; text-align:right; font-weight:600;">₹{s['q_rev_curr']} Cr ({q_rev_g})</td><td style="padding:8px 6px; color:#64748b; border-left:1px solid #e2e8f0;">Qtr EBITDA (YoY)</td><td style="padding:8px 6px; text-align:right; font-weight:600;">₹{s['q_ebitda_curr']} Cr ({q_eb_g})</td></tr>
            <tr style="border-bottom:1px solid #e2e8f0; background:#f8fafc;"><td style="padding:8px 6px; color:#64748b;">Qtr Net Profit (YoY)</td><td style="padding:8px 6px; text-align:right; font-weight:700; color:#0f766e;">₹{s['q_np_curr']} Cr ({q_np_g})</td><td style="padding:8px 6px; color:#64748b; border-left:1px solid #e2e8f0;">Annual Profit Growth</td><td style="padding:8px 6px; text-align:right; font-weight:700; color:#1d4ed8;">{y_np_g}</td></tr>
            <tr><td style="padding:8px 6px; color:#64748b;">EPS / Book Value</td><td style="padding:8px 6px; text-align:right; font-weight:600;">₹{s['eps']} / ₹{s['book_value']} ({s['pb']}x)</td><td style="padding:8px 6px; color:#64748b; border-left:1px solid #e2e8f0;">Sector</td><td style="padding:8px 6px; text-align:right; font-weight:600;">{esc_sec}</td></tr>
          </tbody>
        </table>
      </div>
    </div>
    {chart_part}
    """


def build_complete_article_html(verified_data, middle_data_html, thumb_url, related_posts, topic_label):
    ist_now = get_ist_now()
    iso_date = ist_now.strftime("%Y-%m-%dT%H:%M:%S+05:30")
    display_time = ist_now.strftime("%B %d, %Y, %I:%M %p IST")

    post_title = verified_data["seo_title"]
    meta_desc = verified_data.get("meta_description") or (verified_data["lang_packs"]["en"].get("lead", ""))[:152]
    uid = hashlib.md5(f"{post_title}|{iso_date}".encode("utf-8")).hexdigest()[:8]

    lp = verified_data["lang_packs"]
    gu_p, hi_p, en_p = lp["gu"], lp["hi"], lp["en"]

    top_gu = _render_top_intro_panel_html("gu", True, "મુખ્ય સારાંશ", "રોકાણકારો માટે મહત્વના ફંડામેન્ટલ મુદ્દા", f"{topic_label} એક નજરમાં", gu_p["lead"], gu_p["highlights"], gu_p["hooks"])
    top_hi = _render_top_intro_panel_html("hi", False, "मुख्य सारांश", "निवेशकों के लिए प्रमुख फंडामेंटल बिंदु", f"{topic_label} एक नज़र में", hi_p["lead"], hi_p["highlights"], hi_p["hooks"])
    top_en = _render_top_intro_panel_html("en", False, "Executive Summary", "Key Fundamental Highlights", f"{topic_label} at a Glance", en_p["lead"], en_p["highlights"], en_p["hooks"])

    bot_gu = _render_bottom_analysis_panel_html("gu", True, f"{topic_label} વિશે વારંવાર પૂછાતા પ્રશ્નો (FAQs)", gu_p["sections"], gu_p["faqs"])
    bot_hi = _render_bottom_analysis_panel_html("hi", False, f"{topic_label} से जुड़े मुख्य प्रश्न (FAQs)", hi_p["sections"], hi_p["faqs"])
    bot_en = _render_bottom_analysis_panel_html("en", False, f"Frequently Asked Questions ({topic_label})", en_p["sections"], en_p["faqs"])

    hero_img = thumb_url or SITE_LOGO_URL
    esc_title_attr = html.escape(post_title, quote=True)
    esc_title_txt = html.escape(post_title)

    rel_li = "".join(
        f"<li style='margin-bottom:7px;'><a href='{html.escape(rp['url'], quote=True)}' style='color:#1d4ed8; font-weight:600; text-decoration:none;'>{html.escape(rp['title'])}</a></li>"
        for rp in (related_posts or [])[:3]
    )
    internal_links = f"""
    <div style="background:#f8fafc; border:1px solid #cbd5e1; border-radius:8px; padding:15px 18px; margin:22px 0; font-size:14.5px; color:#0f172a;">
      <strong>Also Read on Market Munafa</strong>
      <ul style="margin:8px 0 0 0; padding-left:20px; line-height:1.75;">
        {rel_li}
        <li style="margin-bottom:6px;"><a href="{BLOG_BASE_URL}/search/label/DEBT%20FREE%2010%20STOCKS" style="color:#1d4ed8; font-weight:600; text-decoration:none;">Debt-Free &amp; Low-Debt Stocks in India</a></li>
        <li><a href="{BLOG_BASE_URL}/search/label/STOCKS%20RESULT" style="color:#1d4ed8; font-weight:600; text-decoration:none;">Latest Quarterly Stocks Results &amp; Analysis</a></li>
      </ul>
    </div>
    """

    faq_schema_list = [
        {"@type": "Question", "name": clean_md(f["q"]), "acceptedAnswer": {"@type": "Answer", "text": clean_md(f["a"])}}
        for f in (en_p.get("faqs") or [])
    ]
    schema_json = json.dumps(
        [
            {
                "@context": "https://schema.org",
                "@type": "NewsArticle",
                "headline": post_title,
                "description": clean_md(meta_desc)[:155],
                "articleSection": "Indian Stock Market",
                "image": [hero_img],
                "datePublished": iso_date,
                "dateModified": iso_date,
                "author": {"@type": "Organization", "name": "Market Munafa Equity Research Desk", "url": BLOG_BASE_URL},
                "publisher": {
                    "@type": "Organization",
                    "name": "Market Munafa",
                    "url": BLOG_BASE_URL,
                    "logo": {"@type": "ImageObject", "url": SITE_LOGO_URL},
                },
            },
            {"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": faq_schema_list},
        ],
        ensure_ascii=False,
    )

    full_html = f"""
    <article id="mm-post-{uid}" style="font-family: 'Noto Sans Gujarati', 'Noto Sans Devanagari', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Arial, sans-serif; max-width: 820px; margin: 0 auto; color: #1e293b; line-height: 1.8; box-sizing: border-box;">
      <style>
        #mm-post-{uid} .mm-langbar {{
          display: flex; flex-wrap: wrap; gap: 8px; align-items: center; justify-content: center;
          background: #f8fafc; padding: 10px 12px; border-radius: 8px;
          border: 1px solid #e2e8f0; margin-bottom: 18px;
        }}
        #mm-post-{uid} .mm-lbtn {{
          cursor: pointer; padding: 8px 20px; border-radius: 6px; font-size: 14px; font-weight: 700;
          background: #ffffff; color: #0f172a; border: 1px solid #cbd5e1; transition: 0.2s;
        }}
        #mm-post-{uid} .mm-lbtn.active, #mm-post-{uid} .mm-lbtn:hover {{
          background: #0f172a; color: #ffffff; border-color: #0f172a;
        }}
      </style>

      <figure style="text-align:center; margin: 0 0 18px 0;">
        <img src="{hero_img}" alt="{esc_title_attr}" title="{esc_title_attr}" width="1280" height="720" fetchpriority="high" style="width:100%; height:auto; border-radius:12px; box-shadow:0 4px 16px rgba(15,23,42,0.12);" />
        <figcaption style="font-size: 12.5px; color: #64748b; margin-top: 6px;">{esc_title_txt} | Market Munafa</figcaption>
      </figure>

      <div style="font-size: 13px; color: #64748b; text-align: center; margin-bottom: 14px;">
        Published: <time datetime="{iso_date}">{display_time}</time> &nbsp;|&nbsp; Market Munafa Equity Research Desk
      </div>

      <div class="mm-langbar">
        <button type="button" class="mm-lbtn active" onclick="mmSwitchDfLang('{uid}','gu',this)">ગુજરાતી</button>
        <button type="button" class="mm-lbtn" onclick="mmSwitchDfLang('{uid}','hi',this)">हिन्दी</button>
        <button type="button" class="mm-lbtn" onclick="mmSwitchDfLang('{uid}','en',this)">English</button>
      </div>

      {top_gu}
      {top_hi}
      {top_en}

      <!--more-->

      {middle_data_html}

      {bot_gu}
      {bot_hi}
      {bot_en}

      {internal_links}

      <script type="application/ld+json">{schema_json}</script>
      <script>
        function mmSwitchDfLang(uid, code, btn) {{
          var root = document.getElementById("mm-post-" + uid);
          if (!root) return;
          root.querySelectorAll(".mm-lang-pane").forEach(function(sec) {{
            var match = sec.getAttribute("data-lang") === code;
            sec.style.display = match ? "block" : "none";
            sec.hidden = !match;
          }});
          root.querySelectorAll(".mm-lbtn").forEach(function(b) {{ b.classList.remove("active"); }});
          if (btn) btn.classList.add("active");
        }}
      </script>

      <hr style="border: none; border-top: 1px solid #e2e8f0; margin: 22px 0;" />
      <p style="font-size: 12.5px; color: #64748b; line-height: 1.65;">
        <strong>Disclaimer:</strong> This independent fundamental research report on Market Munafa is prepared using publicly available corporate financial data strictly for educational and informational purposes. We are not SEBI-registered investment advisors; please consult a certified financial planner before making any investment decision.
      </p>
    </article>
    """
    return full_html, meta_desc


# ==========================================
# 9. BLOGGER PUBLISHER (DEDUP + SAFE QUOTA)
# ==========================================
def get_blogger_access_token():
    if not all([CLIENT_ID, CLIENT_SECRET, REFRESH_TOKEN]):
        raise RuntimeError("GitHub Secrets માં CLIENT_ID, CLIENT_SECRET કે REFRESH_TOKEN સેટ નથી!")
    token_url = build_url(["oauth2", "googleapis", "com"], "/token")
    res = requests.post(
        token_url,
        data={
            "client_id": CLIENT_ID,
            "client_secret": CLIENT_SECRET,
            "refresh_token": REFRESH_TOKEN,
            "grant_type": "refresh_token",
        },
        timeout=15,
    )
    res.raise_for_status()
    return res.json()["access_token"]


def fetch_recent_blog_posts(access_token, max_results=50):
    try:
        url = build_url(
            ["www", "googleapis", "com"],
            f"/blogger/v3/blogs/{BLOG_ID}/posts?maxResults={max_results}&fetchBodies=false",
        )
        res = requests.get(url, headers={"Authorization": f"Bearer {access_token}"}, timeout=15)
        if res.status_code == 200:
            return [
                {
                    "title": it.get("title", ""),
                    "url": it.get("url", ""),
                    "labels": it.get("labels", []),
                    "published": it.get("published", ""),
                }
                for it in res.json().get("items", [])
                if it.get("title") and it.get("url")
            ]
    except Exception:
        pass
    return []


def is_duplicate_on_blog(proposed_title, stock_name, recent_posts):
    new_norm = " ".join(re.findall(r"[a-z0-9]+", proposed_title.lower()))
    stock_words = [w for w in re.findall(r"[a-z0-9]+", stock_name.lower()) if len(w) > 2][:2]
    for rp in recent_posts:
        old_norm = " ".join(re.findall(r"[a-z0-9]+", rp["title"].lower()))
        if old_norm and difflib.SequenceMatcher(None, new_norm, old_norm).ratio() >= 0.62:
            return True
        if stock_words and all(w in old_norm for w in stock_words):
            return True
    return False


def publish_to_blogger(access_token, title, html_content, labels, meta_desc):
    clean_labels = [lb for lb in labels if lb in APPROVED_LABELS][:3] or ["DEBT FREE 10 STOCKS", "TOP 10 STOCKS"]
    clean_meta = re.sub(r"\s+", " ", html.unescape(meta_desc or "")).strip()
    if len(clean_meta) > 152:
        clean_meta = clean_meta[:149].rsplit(" ", 1)[0] + "..."

    api_url = build_url(["www", "googleapis", "com"], f"/blogger/v3/blogs/{BLOG_ID}/posts/")
    headers = {"Authorization": f"Bearer {access_token}", "Content-Type": "application/json"}
    post_data = {
        "title": title[:112],
        "content": html_content,
        "labels": clean_labels,
        "customMetaData": clean_meta,
    }

    for attempt in range(2):
        res = requests.post(api_url, json=post_data, headers=headers, timeout=30)
        if res.status_code == 400 and "customMetaData" in res.text:
            post_data.pop("customMetaData", None)
            res = requests.post(api_url, json=post_data, headers=headers, timeout=30)
        if res.status_code == 429:
            if attempt == 0:
                time.sleep(25)
                continue
            print("⚠️ Blogger Daily Post Limit (429) reached.")
            return None
        if res.status_code in (200, 201):
            return res.json().get("url", "")
        print(f"❌ Blogger Post Error ({res.status_code}): {res.text[:200]}")
        return ""
    return ""


# ==========================================
# 10. MAIN EXECUTION (UP TO 10 VERIFIED 200/200 POSTS)
# ==========================================
def main():
    init_db()
    ist_now = get_ist_now()
    date_only_str = ist_now.strftime("%d %b %Y")
    today_key = ist_now.strftime("%Y-%m-%d")

    access_token = get_blogger_access_token()
    recent_posts = fetch_recent_blog_posts(access_token, max_results=50)

    print("🔍 1. ₹500 Cr+ હાઈ-ક્વોલિટી Debt-Free & Low-Debt સ્ટોક્સનું લાઈવ સ્કેનિંગ શરૂ...")
    all_scanned, top_5_q, top_5_y, top_5_nm = scan_best_stocks()

    if not top_5_q and not top_5_y:
        print("⚠️ હાલ કડક ફિલ્ટર મુજબના શેર્સ મળ્યા નથી.")
        return

    published_count = 0

    # ---------------------------------------------------------
    # POST 1: TOP 10 DEBT-FREE & LOW-DEBT BEST RESULT OVERVIEW
    # ---------------------------------------------------------
    overview_key = f"{today_key}|top10_debtfree_overview"
    if (
        published_count < MAX_POSTS_PER_RUN
        and not is_recently_posted_in_db(overview_key, days_cooldown=1)
        and not is_duplicate_on_blog(f"Top 10 Debt-Free Low-Debt Stocks {date_only_str}", "Debt-Free Low-Debt", recent_posts)
    ):
        print("\n📌 Preparing Post #1: Top 10 Debt-Free & Low-Debt Stocks Overview...")
        overview_ctx = {
            "report_type": "Top 10 Debt-Free & Low-Debt Best Result Stocks Overview",
            "date": date_only_str,
            "top_5_quarterly_stars": [
                {"name": s["name"], "cap": s["cap_label"], "cmp": s["price"], "mkt_cap_cr": s["mkt_cap"], "q_pat_growth_pct": s["q_np_growth"], "roe_pct": s["roe"], "de_ratio": s["de_ratio"], "pe": s["pe"]}
                for s in top_5_q
            ],
            "top_5_annual_stars": [
                {"name": s["name"], "cap": s["cap_label"], "cmp": s["price"], "mkt_cap_cr": s["mkt_cap"], "y_pat_growth_pct": s["y_np_growth"], "roe_pct": s["roe"], "de_ratio": s["de_ratio"], "pe": s["pe"]}
                for s in top_5_y
            ],
            "bonus_below_52w_high": [
                {"name": s["name"], "cmp": s["price"], "high_52w": s["high_52w"], "pct_below_high": s["pct_below_high"], "de_ratio": s["de_ratio"], "roe_pct": s["roe"]}
                for s in top_5_nm
            ],
        }

        verified = generate_and_verify_200_of_200("Top 10 Debt-Free Stocks", overview_ctx, date_only_str)
        if verified:
            slug_id = hashlib.md5(overview_key.encode()).hexdigest()[:10]
            lead_names = " | ".join(s["name"][:12] for s in (top_5_q[:2] + top_5_y[:1]))
            thumb_url = create_and_push_unique_thumbnail(
                main_label="TOP 10 DEBT-FREE",
                thumb_headline=verified.get("thumb_headline", "BEST QUARTERLY & ANNUAL STOCKS"),
                badge_text="VERIFIED EQUITY SCREEN",
                sub_info=f"FEATURING: {lead_names}",
                slug_id=slug_id,
                theme_index=published_count,
            )

            q_chart = generate_quickchart_bar_url(top_5_q, "Top 5 Quarterly Profit Growth (%)", "q_np_growth", "Quarterly Growth (%)", "#1d4ed8")
            y_chart = generate_quickchart_bar_url(top_5_y, "Top 5 Annual Profit Growth (%)", "y_np_growth", "Annual Growth (%)", "#0f766e")
            nm_chart = generate_quickchart_bar_url(top_5_nm, "Bonus 5 Low-Debt Stocks: Below 52W High (%)", "pct_below_high", "Below 52W High (%)", "#d97706")

            middle_html = (
                build_overview_stocks_table("Part 1: Top 5 Quarterly Best Result Stocks (Low Debt)", top_5_q, q_chart)
                + build_overview_stocks_table("Part 2: Top 5 Annual Profit Growth Leaders", top_5_y, y_chart)
                + build_overview_stocks_table("Part 3: Bonus 5 Low-Debt Stocks Trading Below 52-Week High", top_5_nm, nm_chart)
            )

            full_html, meta_desc = build_complete_article_html(
                verified, middle_html, thumb_url, recent_posts, "Top 10 Debt-Free Stocks"
            )
            labels = ["TOP 10 STOCKS", "DEBT FREE 10 STOCKS", "STOCKS RESULT"]
            blog_url = publish_to_blogger(access_token, verified["seo_title"], full_html, labels, meta_desc)
            if blog_url is None:
                return
            if blog_url:
                save_in_db(overview_key, "TOP10_OVERVIEW", verified["seo_title"], blog_url)
                recent_posts.insert(0, {"title": verified["seo_title"], "url": blog_url, "labels": labels, "published": ist_now.isoformat()})
                published_count += 1
                print(f"✅ Published Post #{published_count}/{MAX_POSTS_PER_RUN} (200/200 Verified): {blog_url}")
                time.sleep(8)

    # ---------------------------------------------------------
    # POSTS 2 TO 10: INDIVIDUAL DEEP-DIVE FUNDAMENTAL REPORTS
    # ---------------------------------------------------------
    stock_queue = []
    seen_q_names = set()
    for s in (top_5_q + top_5_y + top_5_nm + all_scanned):
        if s["name"] not in seen_q_names:
            seen_q_names.add(s["name"])
            stock_queue.append(s)

    for s in stock_queue:
        if published_count >= MAX_POSTS_PER_RUN:
            print(f"ℹ️ Reached MAX_POSTS_PER_RUN ({MAX_POSTS_PER_RUN}). Stopping cleanly.")
            break

        comp_name = s["name"]
        clean_slug = re.sub(r"[^a-z0-9]", "", comp_name.lower())
        s_key = f"{today_key}|stock|{clean_slug}"

        if is_recently_posted_in_db(s_key, stock_name=comp_name, days_cooldown=14):
            print(f"⏭️ Skipping recently covered stock (cooldown DB): {comp_name}")
            continue
        if is_duplicate_on_blog(f"{comp_name} Fundamental Analysis", comp_name, recent_posts):
            print(f"⏭️ Skipping already live on Blogger: {comp_name}")
            save_in_db(s_key, comp_name, f"{comp_name} existing", "")
            continue

        print(f"\n📌 Processing Stock #{published_count + 1}/{MAX_POSTS_PER_RUN}: {comp_name} (Mkt Cap: ₹{s['mkt_cap']} Cr | D/E: {s['de_ratio']} | ROE: {s['roe']}%)")
        verified = generate_and_verify_200_of_200(comp_name, s, date_only_str)
        if not verified:
            continue

        slug_id = hashlib.md5(s_key.encode()).hexdigest()[:10]
        badge_lbl = "DEBT-FREE STOCK" if s["de_ratio"] <= 0.10 else f"LOW DEBT | {s['cap_label']}"
        sub_line = f"CMP ₹{s['price']} | ROE {s['roe']}% | D/E {s['de_ratio']} | P/E {s['pe']}"

        thumb_url = create_and_push_unique_thumbnail(
            main_label=comp_name,
            thumb_headline=verified.get("thumb_headline", f"Q-PAT {fmt_pct(s['q_np_growth'])} | ROE {s['roe']}%"),
            badge_text=badge_lbl,
            sub_info=sub_line,
            slug_id=slug_id,
            theme_index=published_count,
        )
        stock_chart = generate_single_stock_chart(s)
        middle_html = build_single_stock_fundamentals_table(s, stock_chart)

        full_html, meta_desc = build_complete_article_html(
            verified, middle_html, thumb_url, recent_posts, comp_name
        )

        labels = ["DEBT FREE 10 STOCKS", "STOCKS RESULT", "TOP 10 STOCKS"]
        blog_url = publish_to_blogger(access_token, verified["seo_title"], full_html, labels, meta_desc)
        if blog_url is None:
            break
        if blog_url:
            save_in_db(s_key, comp_name, verified["seo_title"], blog_url)
            recent_posts.insert(0, {"title": verified["seo_title"], "url": blog_url, "labels": labels, "published": ist_now.isoformat()})
            published_count += 1
            print(f"✅ Published Post #{published_count}/{MAX_POSTS_PER_RUN} (200/200 Verified): {blog_url}")
            time.sleep(10)

    print(f"\n🎉 Done! Total 200/200 verified posts published in this run: {published_count}")


if __name__ == "__main__":
    main()
