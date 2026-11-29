import os
import re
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

# કડક 200/200 ક્વોલિટી ગેટ સેટિંગ્સ (1 સંપૂર્ણ મેગા-આર્ટિકલ)
REQUIRED_TOTAL_SCORE = 200   # 100 (Python Hard Gate) + 100 (Chief Editor Audit) = 200/200 ફરજિયાત
MAX_AUDIT_FIX_ROUNDS = 3
MIN_ENGLISH_WORDS = 650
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

# AI ક્લિશે અને AdSense/SEBI પોલિસી વિરુદ્ધના શબ્દો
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

# દરેક આર્ટિકલ માટે અલગ-અલગ 6 પ્રીમિયમ સ્ટુડિયો થમ્બનેલ થીમ્સ
THUMB_THEMES = [
    {"bg1": (10, 22, 46), "bg2": (24, 58, 108), "accent": (250, 204, 21), "accent_txt": (15, 23, 42), "badge": (15, 118, 110), "glow": (56, 189, 248), "chart": (34, 197, 94)},
    {"bg1": (8, 34, 34), "bg2": (16, 86, 80), "accent": (253, 224, 71), "accent_txt": (15, 23, 42), "badge": (234, 88, 12), "glow": (45, 212, 191), "chart": (74, 222, 128)},
    {"bg1": (26, 14, 48), "bg2": (68, 28, 118), "accent": (251, 191, 36), "accent_txt": (15, 23, 42), "badge": (225, 29, 72), "glow": (192, 132, 252), "chart": (56, 189, 248)},
    {"bg1": (20, 24, 34), "bg2": (48, 58, 82), "accent": (56, 189, 248), "accent_txt": (15, 23, 42), "badge": (22, 163, 74), "glow": (250, 204, 21), "chart": (52, 211, 153)},
    {"bg1": (36, 14, 20), "bg2": (98, 26, 40), "accent": (250, 204, 21), "accent_txt": (15, 23, 42), "badge": (14, 116, 144), "glow": (251, 146, 60), "chart": (250, 204, 21)},
    {"bg1": (12, 32, 22), "bg2": (24, 78, 52), "accent": (253, 224, 71), "accent_txt": (15, 23, 42), "badge": (37, 99, 235), "glow": (74, 222, 128), "chart": (134, 239, 172)},
]


# ==========================================
# 2. CORE HELPERS & SQLITE HISTORY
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
            CREATE TABLE IF NOT EXISTS debtfree_single_posts (
                post_key TEXT PRIMARY KEY,
                title TEXT,
                blog_url TEXT,
                posted_at TEXT
            )
        """)
        conn.commit()


def is_posted_today(post_key):
    with sqlite3.connect(DB_PATH) as conn:
        row = conn.execute("SELECT 1 FROM debtfree_single_posts WHERE post_key = ?", (post_key,)).fetchone()
        return row is not None


def get_total_posted_count():
    with sqlite3.connect(DB_PATH) as conn:
        row = conn.execute("SELECT COUNT(*) FROM debtfree_single_posts").fetchone()
        return int(row[0]) if row else 0


def save_posted_record(post_key, title, blog_url):
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            "INSERT OR IGNORE INTO debtfree_single_posts(post_key, title, blog_url, posted_at) VALUES(?, ?, ?, ?)",
            (post_key, title, blog_url, get_ist_now().isoformat()),
        )
        conn.commit()


# ==========================================
# 3. BAD NEWS SAFETY FILTER (INTERNAL REJECT ONLY)
# ==========================================
def has_bad_news_risk(comp_name):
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
    print("⚠️ Author photo not found in repo root; generating clean editorial thumbnail.")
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
    f_main, main_lines = fit_text_box(draw, clean_main, MAX_W - 28, start_sz=56, min_sz=34, max_lines=2)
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

    filename = f"thumb_top10_{slug_id}.jpg"
    out_path = os.path.join(THUMBNAIL_DIR, filename)
    canvas.convert("RGB").save(out_path, "JPEG", quality=92, optimize=True)
    print(f"🖼️ Generated unique thumbnail: {out_path}")

    if GITHUB_REPO:
        try:
            subprocess.run(["git", "config", "--local", "user.email", "action@github.com"], check=False)
            subprocess.run(["git", "config", "--local", "user.name", "MarketMunafa Bot"], check=False)
            subprocess.run(["git", "add", out_path], check=True)
            subprocess.run(["git", "commit", "-m", f"Add Top 10 thumbnail {filename}"], check=False)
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

        if de_ratio is None:
            borrowings, equity = 0.0, 0.0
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
            "face_value": round(face_val, 1),
            "promoter_holding": round(promoter_holding, 2),
            "sector": sector,
            "about_short": about_short,
            "high_52w": round(high_52w, 2),
            "low_52w": round(low_52w, 2),
            "pct_below_high": pct_below_high,
            "q_rev_curr": round(q_rev_curr, 2),
            "q_rev_growth": q_rev_growth,
            "q_ebitda_curr": round(q_ebitda_curr, 2),
            "q_ebitda_growth": q_ebitda_growth,
            "q_np_curr": round(q_np_curr, 2),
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

    return top_5_q, top_5_y, top_5_nm


# ==========================================
# 6. GEMINI 3.5 FLASH-LITE & STRICT 200/200 GATE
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


def flatten_mega_pack(pack):
    parts = [str(pack.get("lead", ""))]
    parts.extend(str(x) for x in (pack.get("highlights") or []))
    for k in ("q_stock_notes", "y_stock_notes", "nm_stock_notes"):
        for item in (pack.get(k) or []):
            if isinstance(item, dict):
                parts.append(str(item.get("analysis", "")))
            else:
                parts.append(str(item))
    for sec in (pack.get("sections") or []):
        parts.append(str(sec.get("heading", "")))
        parts.append(str(sec.get("body", "")))
    for fq in (pack.get("faqs") or []):
        parts.append(str(fq.get("q", "")))
        parts.append(str(fq.get("a", "")))
    return " ".join(parts)


def run_hard_python_gate(bundle, expected_counts):
    """100 પોઈન્ટનો કડક Python હાર્ડ ગેટ — એક પણ ભૂલ હશે તો 100/100 નહીં મળે."""
    failures = []
    packs = bundle.get("lang_packs") or {}
    q_cnt, y_cnt, nm_cnt = expected_counts

    # 1) અંગ્રેજી પેક
    en_pack = packs.get("en") or {}
    en_flat = flatten_mega_pack(en_pack)
    en_words = len(re.findall(r"[A-Za-z0-9]+", en_flat))
    if en_words < MIN_ENGLISH_WORDS:
        failures.append(f"English report too short ({en_words} words; minimum {MIN_ENGLISH_WORDS} required).")
    if len(en_pack.get("q_stock_notes") or []) < q_cnt:
        failures.append(f"en_pack.q_stock_notes must have {q_cnt} stock analyses.")
    if len(en_pack.get("y_stock_notes") or []) < y_cnt:
        failures.append(f"en_pack.y_stock_notes must have {y_cnt} stock analyses.")
    if len(en_pack.get("nm_stock_notes") or []) < nm_cnt:
        failures.append(f"en_pack.nm_stock_notes must have {nm_cnt} bonus stock analyses.")
    if len(en_pack.get("sections") or []) < 2 or len(en_pack.get("faqs") or []) < 3:
        failures.append("English pack must have at least 2 editorial sections and 3 FAQs.")
    if re.search(r"[\u0900-\u0D7F]", en_flat):
        failures.append("English pack contains non-English Indic characters.")

    # 2) ગુજરાતી પેક (લિપિ શુદ્ધતા અને બધા સ્ટોક નોટ્સ)
    gu_pack = packs.get("gu") or {}
    gu_lead_c, gu_lead_r = script_stats(gu_pack.get("lead", ""), r"\u0A80-\u0AFF")
    if gu_lead_c < 35 or gu_lead_r < 0.35:
        failures.append(f"Gujarati lead is not in natural Gujarati script (gu_chars={gu_lead_c}, ratio={gu_lead_r:.2f}).")
    for idx, item in enumerate((gu_pack.get("highlights") or [])[:4], 1):
        c, r = script_stats(item, r"\u0A80-\u0AFF")
        if c < 14 or r < 0.25:
            failures.append(f"Gujarati highlight #{idx} leaked into English.")
    for list_k, exp_n in (("q_stock_notes", q_cnt), ("y_stock_notes", y_cnt), ("nm_stock_notes", nm_cnt)):
        arr = gu_pack.get(list_k) or []
        if len(arr) < exp_n:
            failures.append(f"gu.{list_k} missing items (expected {exp_n}, got {len(arr)}).")
        for idx, item in enumerate(arr[:exp_n], 1):
            txt = item.get("analysis", "") if isinstance(item, dict) else str(item)
            c, r = script_stats(txt, r"\u0A80-\u0AFF")
            if c < 20 or r < 0.22:
                failures.append(f"gu.{list_k}[{idx}] leaked into English.")
    gu_all_c, gu_all_r = script_stats(flatten_mega_pack(gu_pack), r"\u0A80-\u0AFF")
    if gu_all_c < 1400 or gu_all_r < 0.42:
        failures.append(f"Gujarati full article too short or too much English (gu_chars={gu_all_c}, ratio={gu_all_r:.2f}).")

    # 3) હિન્દી પેક (લિપિ શુદ્ધતા અને બધા સ્ટોક નોટ્સ)
    hi_pack = packs.get("hi") or {}
    hi_lead_c, hi_lead_r = script_stats(hi_pack.get("lead", ""), r"\u0900-\u097F")
    if hi_lead_c < 35 or hi_lead_r < 0.35:
        failures.append(f"Hindi lead is not in natural Devanagari Hindi script (hi_chars={hi_lead_c}, ratio={hi_lead_r:.2f}).")
    for idx, item in enumerate((hi_pack.get("highlights") or [])[:4], 1):
        c, r = script_stats(item, r"\u0900-\u097F")
        if c < 14 or r < 0.25:
            failures.append(f"Hindi highlight #{idx} leaked into English.")
    for list_k, exp_n in (("q_stock_notes", q_cnt), ("y_stock_notes", y_cnt), ("nm_stock_notes", nm_cnt)):
        arr = hi_pack.get(list_k) or []
        if len(arr) < exp_n:
            failures.append(f"hi.{list_k} missing items (expected {exp_n}, got {len(arr)}).")
        for idx, item in enumerate(arr[:exp_n], 1):
            txt = item.get("analysis", "") if isinstance(item, dict) else str(item)
            c, r = script_stats(txt, r"\u0900-\u097F")
            if c < 20 or r < 0.22:
                failures.append(f"hi.{list_k}[{idx}] leaked into English.")
    hi_all_c, hi_all_r = script_stats(flatten_mega_pack(hi_pack), r"\u0900-\u097F")
    if hi_all_c < 1400 or hi_all_r < 0.42:
        failures.append(f"Hindi full article too short or too much English (hi_chars={hi_all_c}, ratio={hi_all_r:.2f}).")

    # 4) Markdown લીક + AI ક્લિશે અને પોલિસી ચેક
    all_text = " ".join([en_flat, flatten_mega_pack(gu_pack), flatten_mega_pack(hi_pack), str(bundle.get("seo_title", ""))])
    if "**" in all_text or "##" in all_text:
        failures.append("Raw markdown (** or ##) found. Remove all markdown symbols.")
    low_all = all_text.lower()
    banned_hits = [p for p in BANNED_AI_AND_POLICY_PHRASES if p in low_all]
    if banned_hits:
        failures.append(f"Robotic AI or policy-violating phrases found: {banned_hits}. Rewrite calmly and naturally.")

    # 5) SEO ટાઇટલ અને થમ્બનેલ હેડલાઇન
    seo_t = str(bundle.get("seo_title", "")).strip()
    if len(seo_t) < 42 or len(seo_t) > 90:
        failures.append(f"seo_title length ({len(seo_t)}) must be 45-84 chars.")
    th_hl = str(bundle.get("thumb_headline", "")).strip()
    if not th_hl or len(th_hl.split()) > 8:
        failures.append("thumb_headline must be a crisp 3-7 word English headline.")

    py_score = 100 if not failures else max(0, 100 - len(failures) * 15)
    return py_score, failures


def compact_stock_record(s):
    return {
        "name": s["name"],
        "cap": s["cap_label"],
        "sector": s["sector"],
        "about": s["about_short"][:140],
        "cmp": s["price"],
        "mkt_cap_cr": s["mkt_cap"],
        "pe": s["pe"],
        "ind_pe": s["ind_pe"],
        "pb": s["pb"],
        "book_value": s["book_value"],
        "roe_pct": s["roe"],
        "roce_pct": s["roce"],
        "eps": s["eps"],
        "div_yield_pct": s["div_yield"],
        "de_ratio": s["de_ratio"],
        "promoter_pct": s["promoter_holding"],
        "high_52w": s["high_52w"],
        "pct_below_high": s["pct_below_high"],
        "q_rev_cr": s["q_rev_curr"],
        "q_rev_yoy_pct": s["q_rev_growth"],
        "q_ebitda_cr": s["q_ebitda_curr"],
        "q_ebitda_yoy_pct": s["q_ebitda_growth"],
        "q_pat_cr": s["q_np_curr"],
        "q_pat_yoy_pct": s["q_np_growth"],
        "annual_pat_yoy_pct": s["y_np_growth"],
    }


def step1_draft_organic_english_mega(top_5_q, top_5_y, top_5_nm, date_only_str):
    payload = {
        "date": date_only_str,
        "part1_quarterly_stars": [compact_stock_record(s) for s in top_5_q],
        "part2_annual_stars": [compact_stock_record(s) for s in top_5_y],
        "part3_bonus_below_52w_high": [compact_stock_record(s) for s in top_5_nm],
    }
    ctx_json = json.dumps(payload, ensure_ascii=False)
    top3_names = ", ".join(s["name"] for s in (top_5_q[:2] + top_5_y[:1]))

    prompt = f"""
You are a senior Mumbai Chartered Accountant and financial journalist writing in the crisp, calm, authentic human newspaper voice of Mint or Business Standard for 'Market Munafa'.
Write ONE comprehensive, 100% ORIGINAL, deeply detailed fundamental research article covering all three verified lists below (Part 1: {len(top_5_q)} Quarterly Result Stars, Part 2: {len(top_5_y)} Annual Profit Leaders, Part 3: {len(top_5_nm)} Bonus Low-Debt Stocks Trading Below 52-Week High) for {date_only_str}.

STRICT JOURNALISTIC, GOOGLE NEWS & ADSENSE RULES:
1. HUMAN ORGANIC WRITING: Write like an experienced Indian equity editor—direct, specific, natural prose. Zero hype, zero robotic AI clichés ('delve', 'tapestry', 'in conclusion', 'game-changer', 'ever-evolving', 'rollercoaster', 'it is worth noting'). Zero markdown (** or ##).
2. ZERO BUY/SELL TIPS OR FAKE PRICE TARGETS: Never give buy/sell calls, never promise returns, and never invent target prices. Keep every stock note balanced (covering earnings growth, Debt-to-Equity, ROE, Stock P/E vs Industry P/E, and valuation/sector caution).
3. EXACT NUMBER ACCURACY: Every single number MUST match the Verified Screener Data below 100%.
4. COMPLETE STOCK COVERAGE:
   - `q_stock_notes`: EXACTLY {len(top_5_q)} objects in the EXACT same order as `part1_quarterly_stars`, each with 45-65 words of sharp, natural fundamental commentary.
   - `y_stock_notes`: EXACTLY {len(top_5_y)} objects in the EXACT same order as `part2_annual_stars`, each with 45-65 words of sharp, natural fundamental commentary.
   - `nm_stock_notes`: EXACTLY {len(top_5_nm)} objects in the EXACT same order as `part3_bonus_below_52w_high`, each with 50-70 words explaining why the stock is trading below its 52-week high despite low debt and strong earnings, and what metrics investors track next.

VERIFIED SCREENER DATA:
{ctx_json}

Return ONLY valid JSON:
{{
  "seo_title": "Keyword-first 56-78 char natural English Google News headline for {date_only_str} featuring {top3_names}",
  "meta_description": "142-152 char crisp factual English meta summary naming {top3_names} and low-debt profit growth",
  "thumb_headline": "Crisp 3-6 word English punchline for thumbnail (e.g., 'DEBT-FREE BEST RESULT STOCKS')",
  "en_pack": {{
    "lead": "70-85 word sharp newspaper lead introducing today's screen (Market Cap >= ₹500 Cr, Low Debt-to-Equity, ROE >= 12%) and top performers.",
    "highlights": [
      "Highlight 1 summarizing the screening filter (Market Cap >= ₹500 Cr, Low D/E, Quarterly PAT >= ₹10 Cr).",
      "Highlight 2 spotlighting top Quarterly Profit Growth leaders with exact YoY %.",
      "Highlight 3 spotlighting top Annual Profit Growth & high-ROE companies.",
      "Highlight 4 explaining the Bonus 5 Low-Debt stocks trading at a discount to 52-Week High."
    ],
    "q_stock_notes": [
      {{"name": "Exact Stock Name", "analysis": "45-65 word organic fundamental commentary with exact verified figures."}}
    ],
    "y_stock_notes": [
      {{"name": "Exact Stock Name", "analysis": "45-65 word organic fundamental commentary with exact verified figures."}}
    ],
    "nm_stock_notes": [
      {{"name": "Exact Stock Name", "analysis": "50-70 word organic commentary on 52W discount, low debt, and what to track."}}
    ],
    "sections": [
      {{"heading": "Why Low Debt and High ROE Matter in Today's Market", "body": "140-165 words of clear, human fundamental insight on interest coverage, balance sheet safety, and earnings consistency."}},
      {{"heading": "Valuation Discipline & Key Risks for Watchlists", "body": "140-165 words discussing P/E vs Industry P/E, cyclicality, and margin risks neutrally without buy/sell advice."}}
    ],
    "faqs": [
      {{"q": "Which low-debt stocks reported strong quarterly profit growth on {date_only_str}?", "a": "Direct 2-sentence factual answer naming the top Quarterly Stars and their verified metrics."}},
      {{"q": "Why do strong fundamental stocks sometimes trade below their 52-week high?", "a": "Direct 2-sentence factual answer citing sector rotation, valuation cooling, and broader consolidation."}},
      {{"q": "What financial ratios are used to screen these debt-free and low-debt companies?", "a": "Direct 2-sentence factual answer citing Market Cap >= ₹500 Cr, Debt-to-Equity <= 0.55, ROE >= 12%, and YoY profit growth."}}
    ]
  }}
}}
"""
    raw = call_gemini_json(prompt, temperature=0.3)
    return parse_json_safely(raw)


def step2_write_native_indic_mega(en_pack, lang_code, lang_name):
    """Google Translate વગર સીધું કુદરતી અખબારી ગુજરાતી કે હિન્દીમાં આખો મેગા-આર્ટિકલ લખે છે."""
    style = (
        "Divya Bhaskar Business / Gujarat Samachar Business (natural everyday Gujarati used by Gujarati investors today, never stiff or textbook)"
        if lang_code == "gu"
        else "Mint Hindi / Economic Times Hindi (fluent contemporary Hindi used by Indian investors today, never awkward literal translation)"
    )
    en_json = json.dumps(en_pack, ensure_ascii=False)

    prompt = f"""
You are a veteran native {lang_name} stock market journalist writing in the crisp, human newspaper style of {style}.
Rewrite the complete verified English fundamental report below into 100% authentic, natural {lang_name}.

NON-NEGOTIABLE RULES:
1. WRITE EVERY SINGLE SENTENCE IN {lang_name} SCRIPT: `lead`, EVERY bullet in `highlights`, EVERY `analysis` in `q_stock_notes`, `y_stock_notes`, and `nm_stock_notes`, EVERY section `heading` & `body`, and EVERY FAQ `q` & `a` MUST be in fluent {lang_name} script — NEVER leave full sentences in English!
2. PRESERVE ENGLISH DIGITS (0-9) & COMPANY/FINANCIAL TERMS ONLY:
   - Keep ALL numbers in English Arabic digits (`0-9`, e.g., `₹1,250 Cr`, `+34.2%`, `0.05`, `52W`).
   - Keep `"name"` fields, stock names, and standard market acronyms strictly in English (`NSE`, `BSE`, `P/E`, `ROE`, `ROCE`, `EPS`, `P/B`, `EBITDA`, `PAT`, `Debt-to-Equity`, `CMP`).
3. KEEP EXACT ARRAY LENGTHS & 100% OF FACTS: Do not drop any stock note or change any number. Zero markdown (`**`, `##`).

VERIFIED ENGLISH REPORT:
{en_json}

Return ONLY valid JSON with exact same structure inside `"pack"`:
{{
  "pack": {{
    "lead": "...",
    "highlights": ["...", "...", "...", "..."],
    "q_stock_notes": [{{"name": "Exact English Name", "analysis": "Natural {lang_name} commentary"}}],
    "y_stock_notes": [{{"name": "Exact English Name", "analysis": "Natural {lang_name} commentary"}}],
    "nm_stock_notes": [{{"name": "Exact English Name", "analysis": "Natural {lang_name} commentary"}}],
    "sections": [{{"heading": "...", "body": "..."}}],
    "faqs": [{{"q": "...", "a": "..."}}]
  }}
}}
"""
    raw = call_gemini_json(prompt, temperature=0.3)
    parsed = parse_json_safely(raw)
    return enforce_english_digits(parsed) if parsed else None


def step3_chief_editor_audit_and_fix(bundle, raw_payload, py_failures):
    alerts = (
        "CRITICAL HARD ERRORS FROM PYTHON GATE (MUST FIX 100% OF THESE):\n- " + "\n- ".join(py_failures)
        if py_failures else "Automated Python Gate passed 100/100! Perform a final ruthless factual, arithmetic, grammar, and human-readability audit."
    )
    ctx_json = json.dumps(raw_payload, ensure_ascii=False)
    bundle_json = json.dumps(bundle, ensure_ascii=False)

    prompt = f"""
You are the Ruthless Chief Editor, Chartered Accountant, and Google News SEO Auditor of 'Market Munafa'.
Audit this complete trilingual Top-10 Debt-Free Stocks mega-report JSON against the Verified Screener Data and FIX EVERY SINGLE ERROR.

{alerts}

MANDATORY 100-POINT AUDIT CHECKLIST:
1. 100% FACT & NUMBER ACCURACY: Verify every CMP, Market Cap, P/E, Industry P/E, ROE, Debt-to-Equity, Quarterly/Annual Profit Growth, and 52W discount across EN, GU, and HI matches the Verified Screener Data. Fix any mismatch immediately.
2. NATURAL HUMAN JOURNALISM (ZERO BOT FEEL): Ensure EN, GU, and HI read smoothly like an authentic human business newspaper. Remove any stiff or robotic phrasing.
3. STRICT SCRIPT PURITY:
   - `lang_packs.gu` MUST be 100% Gujarati script (only stock names, financial acronyms & 0-9 digits in English).
   - `lang_packs.hi` MUST be 100% Devanagari Hindi script (only stock names, financial acronyms & 0-9 digits in English).
   - `lang_packs.en` MUST be crisp Indian English (>= {MIN_ENGLISH_WORDS} words).
4. GOOGLE NEWS & ADSENSE SAFETY: Zero buy/sell tips, zero fake price targets, zero markdown (`**`, `##`).
5. HONEST SCORING: Give `"editor_score": 100` ONLY IF every single check above is genuinely 100% flawless AFTER your fixes.

VERIFIED SCREENER DATA:
{ctx_json}

CURRENT BUNDLE TO AUDIT & FIX:
{bundle_json}

Return ONLY valid JSON containing ALL original keys of the bundle PLUS `"editor_score"` (int 0-100) and `"issues_found"` (list of strings).
"""
    raw = call_gemini_json(prompt, temperature=0.1)
    parsed = parse_json_safely(raw)
    return enforce_english_digits(parsed) if parsed else None


def generate_and_verify_200_mega_article(top_5_q, top_5_y, top_5_nm, date_only_str):
    raw_payload = {
        "date": date_only_str,
        "part1_quarterly_stars": [compact_stock_record(s) for s in top_5_q],
        "part2_annual_stars": [compact_stock_record(s) for s in top_5_y],
        "part3_bonus_below_52w_high": [compact_stock_record(s) for s in top_5_nm],
    }
    expected_counts = (len(top_5_q), len(top_5_y), len(top_5_nm))

    print("✍️ Step 1/3: Drafting complete organic English mega-article...")
    en_base = step1_draft_organic_english_mega(top_5_q, top_5_y, top_5_nm, date_only_str)
    if not en_base or not en_base.get("en_pack"):
        return None
    en_pack = en_base.pop("en_pack")
    time.sleep(2)

    print("✍️ Step 2/3: Writing native Gujarati mega-article...")
    gu_res = step2_write_native_indic_mega(en_pack, "gu", "Gujarati")
    if not gu_res or not gu_res.get("pack"):
        return None
    time.sleep(2)

    print("✍️ Step 3/3: Writing native Hindi mega-article...")
    hi_res = step2_write_native_indic_mega(en_pack, "hi", "Hindi")
    if not hi_res or not hi_res.get("pack"):
        return None
    time.sleep(2)

    bundle = dict(en_base)
    bundle["lang_packs"] = {"gu": gu_res["pack"], "hi": hi_res["pack"], "en": en_pack}
    bundle = enforce_english_digits(bundle)

    for rnd in range(1, MAX_AUDIT_FIX_ROUNDS + 1):
        pre_py_score, pre_py_failures = run_hard_python_gate(bundle, expected_counts)
        print(f"🔎 Audit Round {rnd}/{MAX_AUDIT_FIX_ROUNDS} | Pre-Fix Python Gate: {pre_py_score}/100 | Failures: {len(pre_py_failures)}")

        audited = step3_chief_editor_audit_and_fix(bundle, raw_payload, pre_py_failures)
        if not audited:
            time.sleep(2)
            continue

        editor_score = int(audited.get("editor_score", 0))
        issues = audited.get("issues_found") or []

        post_py_score, post_py_failures = run_hard_python_gate(audited, expected_counts)
        total_score = post_py_score + editor_score
        print(f"📊 Round {rnd} Result -> Python: {post_py_score}/100 + Editor: {editor_score}/100 = {total_score}/200")
        if post_py_failures:
            print(f"   ❌ Remaining Python Errors: {post_py_failures[:4]}")
        if issues:
            print(f"   📝 Editor Notes: {issues[:4]}")

        if total_score >= REQUIRED_TOTAL_SCORE and post_py_score == 100 and editor_score == 100 and not post_py_failures:
            print("✅ PASSED 200/200 ZERO-ERROR ORGANIC QUALITY GATE!")
            return audited

        bundle = {k: v for k, v in audited.items() if k not in ("editor_score", "issues_found")}
        time.sleep(3)

    print(f"❌ REJECTED: Failed to achieve strict {REQUIRED_TOTAL_SCORE}/200 score after {MAX_AUDIT_FIX_ROUNDS} rounds.")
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


# ==========================================
# 8. SINGLE MEGA-ARTICLE HTML BUILDER (3 LANGUAGES + TOC COMPATIBLE)
# ==========================================
def render_stock_cards_with_notes(stocks, notes_list, start_num=1, is_bonus=False):
    out = ""
    for idx, s in enumerate(stocks):
        num = start_num + idx
        note_txt = ""
        if idx < len(notes_list):
            item = notes_list[idx]
            note_txt = item.get("analysis", "") if isinstance(item, dict) else str(item)

        esc_n = html.escape(s["name"])
        esc_cap = html.escape(s["cap_label"])
        esc_sec = html.escape(s["sector"])
        ind_pe_str = str(s["ind_pe"]) if s["ind_pe"] > 0 else "N/A"
        prom_str = f"{s['promoter_holding']}%" if s["promoter_holding"] > 0 else "N/A"
        q_rev_g = fmt_pct(s["q_rev_growth"])
        q_eb_g = fmt_pct(s["q_ebitda_growth"])
        q_np_g = fmt_pct(s["q_np_growth"])
        y_np_g = fmt_pct(s["y_np_growth"])
        border_col = "#d97706" if is_bonus else "#0f766e"

        out += f"""
        <section style="background:#ffffff; border:1px solid #cbd5e1; border-top:4px solid {border_col}; border-radius:10px; padding:16px; margin-bottom:20px;">
          <h3 style="margin:0 0 10px 0; font-size:17px; color:#0f172a;">
            {num}. {esc_n} <span style="font-size:13px; color:#64748b; font-weight:600;">({esc_cap} | {esc_sec})</span>
          </h3>
          <div style="width:100%; overflow-x:auto; margin-bottom:12px;">
            <table style="width:100%; border-collapse:collapse; font-size:13px;">
              <tbody>
                <tr style="border-bottom:1px solid #e2e8f0;">
                  <td style="padding:7px 5px; color:#64748b;">CMP / 52W High</td><td style="padding:7px 5px; text-align:right; font-weight:700; color:#0f172a;">₹{s['price']} / ₹{s['high_52w']}</td>
                  <td style="padding:7px 5px; color:#64748b; border-left:1px solid #e2e8f0;">Market Cap</td><td style="padding:7px 5px; text-align:right; font-weight:600;">₹{s['mkt_cap']} Cr</td>
                </tr>
                <tr style="border-bottom:1px solid #e2e8f0; background:#f8fafc;">
                  <td style="padding:7px 5px; color:#64748b;">P/E vs Ind P/E</td><td style="padding:7px 5px; text-align:right; font-weight:600;">{s['pe']} vs {ind_pe_str}</td>
                  <td style="padding:7px 5px; color:#64748b; border-left:1px solid #e2e8f0;">ROE / Debt-Equity</td><td style="padding:7px 5px; text-align:right; font-weight:700; color:#0f766e;">{s['roe']}% / {s['de_ratio']}</td>
                </tr>
                <tr style="border-bottom:1px solid #e2e8f0;">
                  <td style="padding:7px 5px; color:#64748b;">Qtr Rev / EBITDA</td><td style="padding:7px 5px; text-align:right; font-weight:600;">₹{s['q_rev_curr']} Cr ({q_rev_g}) / {q_eb_g}</td>
                  <td style="padding:7px 5px; color:#64748b; border-left:1px solid #e2e8f0;">Qtr PAT / Annual</td><td style="padding:7px 5px; text-align:right; font-weight:700; color:#1d4ed8;">₹{s['q_np_curr']} Cr ({q_np_g}) / {y_np_g}</td>
                </tr>
                <tr style="background:#f8fafc;">
                  <td style="padding:7px 5px; color:#64748b;">EPS / P/B / Div</td><td style="padding:7px 5px; text-align:right; font-weight:600;">₹{s['eps']} / {s['pb']}x / {s['div_yield']}%</td>
                  <td style="padding:7px 5px; color:#64748b; border-left:1px solid #e2e8f0;">Promoter / Below 52W</td><td style="padding:7px 5px; text-align:right; font-weight:600;">{prom_str} / -{s['pct_below_high']}%</td>
                </tr>
              </tbody>
            </table>
          </div>
          <p style="margin:0; font-size:15px; line-height:1.8; color:#1e293b;">{html.escape(note_txt)}</p>
        </section>
        """
    return out


def render_language_mega_pane(lang_code, is_default, pack, top_5_q, top_5_y, top_5_nm, q_chart, y_chart, nm_chart, snapshot_html):
    labels_map = {
        "gu": {
            "summary": "મુખ્ય સારાંશ",
            "highlights": "આ રિપોર્ટની મુખ્ય બાબતો",
            "part1": "ભાગ 1: ત્રિમાસિક (Quarterly) શ્રેષ્ઠ પરિણામ ધરાવતા ટોપ 5 શેર્સ",
            "part2": "ભાગ 2: વાર્ષિક (Annual) નફા વૃદ્ધિમાં અગ્રેસર ટોપ 5 શેર્સ",
            "part3": "ભાગ 3 (બોનસ): ઓછા દેવા છતાં 52-Week High થી નીચે ટ્રેડ થતા 5 શેર્સ",
            "faq": "રોકાણકારોના વારંવાર પૂછાતા પ્રશ્નો (FAQs)",
        },
        "hi": {
            "summary": "मुख्य सारांश",
            "highlights": "इस रिपोर्ट की प्रमुख बातें",
            "part1": "भाग 1: तिमाही (Quarterly) बेहतरीन नतीजों वाले टॉप 5 शेयर",
            "part2": "भाग 2: सालाना (Annual) मुनाफा वृद्धि में आगे टॉप 5 शेयर",
            "part3": "भाग 3 (बोनस): कम कर्ज के बावजूद 52-Week High से नीचे ट्रेड कर रहे 5 शेयर",
            "faq": "निवेशकों के अक्सर पूछे जाने वाले प्रश्न (FAQs)",
        },
        "en": {
            "summary": "Executive Summary",
            "highlights": "Key Screening Highlights",
            "part1": "Part 1: Top 5 Quarterly Best Result Stocks (Low Debt)",
            "part2": "Part 2: Top 5 Annual Profit Growth Leaders",
            "part3": "Part 3 (Bonus): 5 Low-Debt Stocks Trading Below 52-Week High",
            "faq": "Frequently Asked Questions (FAQs)",
        },
    }
    lbl = labels_map[lang_code]
    disp = "block" if is_default else "none"
    hid = "" if is_default else ' hidden="hidden"'

    hi_li = "".join(f"<li style='margin-bottom:8px; line-height:1.7;'>{html.escape(str(x))}</li>" for x in (pack.get("highlights") or []))

    q_cards = render_stock_cards_with_notes(top_5_q, pack.get("q_stock_notes") or [], start_num=1, is_bonus=False)
    y_cards = render_stock_cards_with_notes(top_5_y, pack.get("y_stock_notes") or [], start_num=len(top_5_q) + 1, is_bonus=False)
    nm_cards = render_stock_cards_with_notes(top_5_nm, pack.get("nm_stock_notes") or [], start_num=1, is_bonus=True)

    sec_html = ""
    for sec in (pack.get("sections") or []):
        if sec.get("body"):
            sec_html += (
                f"<h2 style='font-size:19px; color:#0f172a; margin:26px 0 10px 0; border-left:4px solid #1d4ed8; padding-left:10px;'>{html.escape(str(sec.get('heading', '')))}</h2>"
                f"<p style='font-size:15.5px; line-height:1.85; color:#1e293b; margin-bottom:14px;'>{html.escape(str(sec.get('body', '')))}</p>"
            )

    faq_html = ""
    for fq in (pack.get("faqs") or []):
        if fq.get("q") and fq.get("a"):
            faq_html += (
                f"<div style='background:#f8fafc; border:1px solid #e2e8f0; border-radius:8px; padding:13px 15px; margin-bottom:11px;'>"
                f"<h3 style='margin:0 0 6px 0; font-size:15.5px; font-weight:700; color:#0f172a;'>Q: {html.escape(str(fq['q']))}</h3>"
                f"<p style='margin:0; font-size:14.5px; line-height:1.7; color:#334155;'>{html.escape(str(fq['a']))}</p>"
                f"</div>"
            )

    q_chart_html = f'<div style="text-align:center; margin:12px 0 18px 0;"><img src="{q_chart}" alt="Top 5 Quarterly Profit Growth" width="750" height="370" loading="lazy" style="max-width:100%; height:auto; border-radius:8px; border:1px solid #e2e8f0;" /></div>' if q_chart else ""
    y_chart_html = f'<div style="text-align:center; margin:12px 0 18px 0;"><img src="{y_chart}" alt="Top 5 Annual Profit Growth" width="750" height="370" loading="lazy" style="max-width:100%; height:auto; border-radius:8px; border:1px solid #e2e8f0;" /></div>' if y_chart else ""
    nm_chart_html = f'<div style="text-align:center; margin:12px 0 18px 0;"><img src="{nm_chart}" alt="Low-Debt Stocks Below 52W High" width="750" height="370" loading="lazy" style="max-width:100%; height:auto; border-radius:8px; border:1px solid #e2e8f0;" /></div>' if nm_chart else ""

    return f"""
    <div class="mm-lang-pane" data-lang="{lang_code}" lang="{lang_code}" style="display:{disp};"{hid}>
      <p style="font-size:16px; line-height:1.85; color:#0f172a; background:#f8fafc; padding:15px 18px; border-radius:8px; border:1px solid #e2e8f0; border-left:4px solid #1d4ed8; margin-bottom:18px;">
        <strong>{html.escape(lbl['summary'])}:</strong> {html.escape(str(pack.get('lead', '')))}
      </p>

      <div style="background:#ffffff; border:1px solid #e2e8f0; border-left:4px solid #0f766e; border-radius:8px; padding:15px 18px; margin-bottom:20px;">
        <h2 style="margin:0 0 10px 0; font-size:18px; color:#0f172a;">{html.escape(lbl['highlights'])}</h2>
        <ul style="margin:0; padding-left:20px; font-size:15px; color:#1e293b;">{hi_li}</ul>
      </div>

      {snapshot_html}

      <h2 style="font-size:19px; color:#0f172a; margin:26px 0 12px 0; background:#f8fafc; padding:10px 14px; border-left:4px solid #1d4ed8; border-radius:6px;">
        {html.escape(lbl['part1'])}
      </h2>
      {q_chart_html}
      {q_cards}

      <h2 style="font-size:19px; color:#0f172a; margin:28px 0 12px 0; background:#f8fafc; padding:10px 14px; border-left:4px solid #0f766e; border-radius:6px;">
        {html.escape(lbl['part2'])}
      </h2>
      {y_chart_html}
      {y_cards}

      <h2 style="font-size:19px; color:#0f172a; margin:28px 0 12px 0; background:#f8fafc; padding:10px 14px; border-left:4px solid #d97706; border-radius:6px;">
        {html.escape(lbl['part3'])}
      </h2>
      {nm_chart_html}
      {nm_cards}

      {sec_html}

      <div style="margin:24px 0;">
        <h2 style="font-size:19px; color:#0f172a; margin-bottom:12px; border-left:4px solid #0f766e; padding-left:10px;">{html.escape(lbl['faq'])}</h2>
        {faq_html}
      </div>
    </div>
    """


def build_complete_single_article_html(verified_data, top_5_q, top_5_y, top_5_nm, q_chart, y_chart, nm_chart, thumb_url, related_posts):
    ist_now = get_ist_now()
    iso_date = ist_now.strftime("%Y-%m-%dT%H:%M:%S+05:30")
    display_time = ist_now.strftime("%B %d, %Y, %I:%M %p IST")

    post_title = verified_data["seo_title"]
    meta_desc = verified_data.get("meta_description") or (verified_data["lang_packs"]["en"].get("lead", ""))[:152]
    uid = hashlib.md5(f"{post_title}|{iso_date}".encode("utf-8")).hexdigest()[:8]

    # હોરિઝોન્ટલ સ્નેપશોટ કાર્ડ્સ (ટોપ 10 શેર્સની ઝડપી ઝલક)
    slides = ""
    for idx, s in enumerate(top_5_q + top_5_y, 1):
        tag_lbl = "QUARTERLY" if idx <= len(top_5_q) else "ANNUAL"
        slides += f"""
        <div style="min-width:225px; background:#0f172a; color:#ffffff; border-radius:10px; padding:14px; scroll-snap-align:start; border-top:3px solid #facc15;">
          <div style="font-size:11px; color:#facc15; font-weight:700; letter-spacing:0.4px;">#{idx} • {tag_lbl} • {html.escape(s['cap_label']).upper()}</div>
          <div style="margin:6px 0 8px 0; font-size:15.5px; font-weight:800; color:#ffffff;">{html.escape(s['name'])}</div>
          <div style="font-size:13px; color:#cbd5e1; line-height:1.6;">
            CMP: <strong style="color:#ffffff;">₹{s['price']}</strong> | Mkt Cap: ₹{s['mkt_cap']} Cr<br/>
            Q-PAT: <strong style="color:#4ade80;">{fmt_pct(s['q_np_growth'])}</strong> | ROE: {s['roe']}%<br/>
            Debt/Equity: <strong style="color:#38bdf8;">{s['de_ratio']}</strong> | P/E: {s['pe']}
          </div>
        </div>
        """
    snapshot_html = f"""
    <div style="display:flex; gap:12px; overflow-x:auto; padding:6px 2px 16px 2px; margin-bottom:10px; scroll-snap-type:x mandatory;">
      {slides}
    </div>
    """

    lp = verified_data["lang_packs"]
    pane_gu = render_language_mega_pane("gu", True, lp["gu"], top_5_q, top_5_y, top_5_nm, q_chart, y_chart, nm_chart, snapshot_html)
    pane_hi = render_language_mega_pane("hi", False, lp["hi"], top_5_q, top_5_y, top_5_nm, q_chart, y_chart, nm_chart, snapshot_html)
    pane_en = render_language_mega_pane("en", False, lp["en"], top_5_q, top_5_y, top_5_nm, q_chart, y_chart, nm_chart, snapshot_html)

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
        <li style="margin-bottom:6px;"><a href="{BLOG_BASE_URL}/search/label/DEBT%20FREE%2010%20STOCKS" style="color:#1d4ed8; font-weight:600; text-decoration:none;">Debt-Free &amp; Low-Debt 10 Stocks in India</a></li>
        <li><a href="{BLOG_BASE_URL}/search/label/STOCKS%20RESULT" style="color:#1d4ed8; font-weight:600; text-decoration:none;">Latest Quarterly Stocks Results &amp; Analysis</a></li>
      </ul>
    </div>
    """

    faq_schema_list = [
        {"@type": "Question", "name": clean_md(f["q"]), "acceptedAnswer": {"@type": "Answer", "text": clean_md(f["a"])}}
        for f in (lp["en"].get("faqs") or [])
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
    <article id="mm-post-{uid}" style="font-family: 'Noto Sans Gujarati', 'Noto Sans Devanagari', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Arial, sans-serif; max-width: 840px; margin: 0 auto; color: #1e293b; line-height: 1.8; box-sizing: border-box;">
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
        <button type="button" class="mm-lbtn active" onclick="mmSwitchTop10Lang('{uid}','gu',this)">ગુજરાતી</button>
        <button type="button" class="mm-lbtn" onclick="mmSwitchTop10Lang('{uid}','hi',this)">हिन्दी</button>
        <button type="button" class="mm-lbtn" onclick="mmSwitchTop10Lang('{uid}','en',this)">English</button>
      </div>

      <!--more-->

      {pane_gu}
      {pane_hi}
      {pane_en}

      {internal_links}

      <script type="application/ld+json">{schema_json}</script>
      <script>
        function mmSwitchTop10Lang(uid, code, btn) {{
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
        <strong>Disclaimer:</strong> This independent equity research compilation on Market Munafa is prepared strictly from publicly disclosed financial results and balance sheet ratios for educational and informational purposes only. It is not investment advice; please consult a SEBI-registered financial advisor before investing.
      </p>
    </article>
    """
    return full_html, meta_desc


# ==========================================
# 9. BLOGGER PUBLISHER (UNIQUE TITLE PROTECTION)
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


def fetch_recent_blog_posts(access_token, max_results=40):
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


def ensure_unique_title(proposed_title, recent_posts, stock_names, date_only_str):
    existing_norms = [" ".join(re.findall(r"[a-z0-9]+", p["title"].lower())) for p in recent_posts]

    def _is_sim(cand):
        cn = " ".join(re.findall(r"[a-z0-9]+", cand.lower()))
        return any(en and difflib.SequenceMatcher(None, cn, en).ratio() >= 0.68 for en in existing_norms)

    if not _is_sim(proposed_title):
        return proposed_title

    s1 = stock_names[0] if len(stock_names) > 0 else "Low-Debt Leaders"
    s2 = stock_names[1] if len(stock_names) > 1 else "High ROE Stocks"
    s3 = stock_names[2] if len(stock_names) > 2 else "Strong Earnings Picks"
    candidates = [
        f"Top 10 Low-Debt Profit Growth Stocks ({date_only_str}): {s1}, {s2} & {s3}",
        f"{s1}, {s2} Lead Debt-Free Quarterly & Annual Result Screen ({date_only_str})",
        f"High ROE & Low-Debt Fundamental Stocks Watchlist ({date_only_str}): {s1}, {s3}",
    ]
    for cand in candidates:
        if not _is_sim(cand):
            return cand[:105]
    return f"{proposed_title[:85]} ({get_ist_now().strftime('%d %b')})"


def publish_to_blogger(access_token, title, html_content, labels, meta_desc):
    clean_labels = [lb for lb in labels if lb in APPROVED_LABELS][:3] or ["TOP 10 STOCKS", "DEBT FREE 10 STOCKS", "STOCKS RESULT"]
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
    res = requests.post(api_url, json=post_data, headers=headers, timeout=30)
    if res.status_code == 400 and "customMetaData" in res.text:
        post_data.pop("customMetaData", None)
        res = requests.post(api_url, json=post_data, headers=headers, timeout=30)

    if res.status_code in (200, 201):
        return res.json().get("url", "")
    print(f"❌ Blogger Post Error ({res.status_code}): {res.text[:200]}")
    return ""


# ==========================================
# 9. WEBSITE PUBLISHER (CLOUDFLARE + GITHUB)
# ==========================================
from web_publisher import fetch_existing_posts, publish_to_website


def ensure_unique_title(proposed_title, recent_posts, stock_names, date_only_str):
    existing_norms = [" ".join(re.findall(r"[a-z0-9]+", p.get("title", "").lower())) for p in recent_posts]

    def _is_sim(cand):
        cn = " ".join(re.findall(r"[a-z0-9]+", cand.lower()))
        return any(en and difflib.SequenceMatcher(None, cn, en).ratio() >= 0.68 for en in existing_norms)

    if not _is_sim(proposed_title):
        return proposed_title

    s1 = stock_names[0] if len(stock_names) > 0 else "Low-Debt Leaders"
    s2 = stock_names[1] if len(stock_names) > 1 else "High ROE Stocks"
    s3 = stock_names[2] if len(stock_names) > 2 else "Strong Earnings Picks"
    candidates = [
        f"Top 10 Low-Debt Profit Growth Stocks ({date_only_str}): {s1}, {s2} & {s3}",
        f"{s1}, {s2} Lead Debt-Free Quarterly & Annual Result Screen ({date_only_str})",
        f"High ROE & Low-Debt Fundamental Stocks Watchlist ({date_only_str}): {s1}, {s3}",
    ]
    for cand in candidates:
        if not _is_sim(cand):
            return cand[:105]
    return f"{proposed_title[:85]} ({get_ist_now().strftime('%d %b')})"


# ==========================================
# 10. MAIN EXECUTION (1 COMPLETE 200/200 MEGA ARTICLE)
# ==========================================
def main():
    init_db()
    ist_now = get_ist_now()
    date_only_str = ist_now.strftime("%d %b %Y")
    today_key = f"{ist_now.strftime('%Y-%m-%d')}|top10_debtfree_single_article"

    if is_posted_today(today_key):
        print(f"⏭️ આજનો ({date_only_str}) Top 10 Debt-Free આર્ટિકલ પહેલેથી પબ્લિશ થઈ ચૂક્યો છે — ડુપ્લીકેટ ટાળવા સ્કિપ કર્યું.")
        return

    recent_posts = fetch_existing_posts(limit=40)

    print("🔍 1. ₹500 Cr+ હાઈ-ક્વોલિટી Debt-Free & Low-Debt સ્ટોક્સનું લાઈવ સ્કેનિંગ શરૂ...")
    top_5_q, top_5_y, top_5_nm = scan_best_stocks()

    if not top_5_q and not top_5_y:
        print("⚠️ હાલ કડક ફિલ્ટર મુજબના શેર્સ મળ્યા નથી.")
        return

    print(f"✅ {len(top_5_q)} Quarterly, {len(top_5_y)} Annual, અને {len(top_5_nm)} Bonus શેર્સ મળ્યા. કડક 200/200 વેરિફિકેશન શરૂ...")
    verified = generate_and_verify_200_mega_article(top_5_q, top_5_y, top_5_nm, date_only_str)
    if not verified:
        print("🚫 200/200 સ્કોર પાસ ન થવાથી આર્ટિકલ પબ્લિશ કર્યો નથી.")
        return

    all_names = [s["name"] for s in (top_5_q + top_5_y)]
    final_title = ensure_unique_title(verified["seo_title"], recent_posts, all_names, date_only_str)
    verified["seo_title"] = final_title

    print("🎨 2. અલગ સ્ટુડિયો થીમ સાથે ઓટો-થમ્બનેલ અને 3 બાર-ચાર્ટ બની રહ્યા છે...")
    theme_idx = get_total_posted_count()
    slug_id = hashlib.md5(f"{today_key}|{final_title}".encode()).hexdigest()[:10]
    lead_names = " | ".join(s["name"][:12] for s in (top_5_q[:2] + top_5_y[:1]))

    thumb_url = create_and_push_unique_thumbnail(
        main_label="TOP 10 DEBT-FREE",
        thumb_headline=verified.get("thumb_headline", "BEST QUARTERLY & ANNUAL STOCKS"),
        badge_text="200/200 VERIFIED SCREEN",
        sub_info=f"FEATURING: {lead_names}",
        slug_id=slug_id,
        theme_index=theme_idx,
    )
    local_thumb_path = os.path.join(THUMBNAIL_DIR, f"thumb_top10_{slug_id}.jpg")

    q_chart = generate_quickchart_bar_url(top_5_q, "Top 5 Quarterly Profit Growth (%)", "q_np_growth", "Quarterly Growth (%)", "#1d4ed8")
    y_chart = generate_quickchart_bar_url(top_5_y, "Top 5 Annual Profit Growth (%)", "y_np_growth", "Annual Growth (%)", "#0f766e")
    nm_chart = generate_quickchart_bar_url(top_5_nm, "Bonus 5 Low-Debt Stocks: Below 52W High (%)", "pct_below_high", "Below 52W High (%)", "#d97706")

    full_html, meta_desc = build_complete_single_article_html(
        verified, top_5_q, top_5_y, top_5_nm, q_chart, y_chart, nm_chart, thumb_url, recent_posts
    )

    print("🚀 3. નવી વેબસાઈટ (Market Munafa Web) પર સંપૂર્ણ 3-ભાષાની પોસ્ટ પબ્લિશ થઈ રહી છે...")
    labels = ["TOP 10 STOCKS", "DEBT FREE 10 STOCKS", "STOCKS RESULT"]
    live_url = publish_to_website(
        title=final_title,
        article_html=full_html,
        labels=labels,
        meta_desc=meta_desc,
        thumb_url=thumb_url,
        local_thumb_path=local_thumb_path,
    )
    if live_url:
        save_posted_record(today_key, final_title, live_url)
        print(f"✅ Published 1 Complete 200/200 Verified Article on New Website: {live_url}")


if __name__ == "__main__":
    main()
