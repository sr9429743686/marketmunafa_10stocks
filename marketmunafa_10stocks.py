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
import urllib.parse
import xml.etree.ElementTree as ET
from collections import deque
from datetime import datetime, timedelta, timezone

# ==========================================
# 0. STRICT DOMAIN LOCK (ONLY marketmunafa.com — NEVER workers.dev)
# ==========================================
CANONICAL_DOMAIN = "https://marketmunafa.com"

for _env_key in ("SITE_BASE_URL", "BLOG_BASE_URL", "SITE_URL", "BASE_URL", "PUBLIC_URL"):
    os.environ[_env_key] = CANONICAL_DOMAIN

import requests
import numpy as np
from bs4 import BeautifulSoup
from curl_cffi import requests as c_requests
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageEnhance
from google import genai
from google.genai import types
from playwright.sync_api import sync_playwright

from web_publisher import fetch_existing_posts, publish_to_website

# ==========================================
# 1. CONFIGURATION & CREDENTIALS (GITHUB SECRETS)
# ==========================================
IST_TZ = timezone(timedelta(hours=5, minutes=30))

BLOG_BASE_URL = CANONICAL_DOMAIN
SITE_LOGO_URL = f"{BLOG_BASE_URL}/assets/logo.png"
AUTHOR_NAME = os.environ.get("AUTHOR_NAME", "Sachin Patel").strip('"\' ')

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
GEMINI_FALLBACK_MODELS = [GEMINI_MODEL, "gemini-2.5-flash"]

GEMINI_MAX_PER_MINUTE = int(os.environ.get("GEMINI_MAX_PER_MINUTE", "14"))
GEMINI_MAX_PER_DAY = int(os.environ.get("GEMINI_MAX_PER_DAY", "499"))
GEMINI_STATE_FILE = ".gemini_quota_state.json"

THUMBNAIL_DIR = "thumbnails"
os.makedirs(THUMBNAIL_DIR, exist_ok=True)
AUTHOR_PHOTO_CANDIDATES = [
    "author_photo.png",
    "1001185905_2.png",
    "author.png",
    "1001185905.png",
    "author.jpg",
]

# કડક 200/200 ક્વોલિટી ગેટ સેટિંગ્સ
REQUIRED_TOTAL_SCORE = 200
MAX_AUDIT_FIX_ROUNDS = 3
MIN_ENGLISH_WORDS = 680
DB_PATH = os.environ.get("DEBTFREE_DB_PATH", "debtfree_seen.sqlite3")

# Debt-to-Equity સરખામણી સચોટ રહે તે માટે બેંક/NBFC/ઇન્શ્યોરન્સ બાકાત
EXCLUDED_DEBT_SECTORS = [
    "bank", "banking", "nbfc", "finance", "financial services",
    "housing finance", "microfinance", "insurance", "brokerage",
]

# ખરાબ સમાચાર ધરાવતા શેર્સ રિજેક્ટ કરવા માટે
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
    "workers.dev",
    "विकास ऑर्डर", "यह ध्यान देने योग्य है", "निष्कर्ष के तौर पर",
    "અંતમાં કહીએ તો", "એ નોંધવું મહત્વપૂર્ણ છે", "ગેરંટીડ નફો",
]

DAILY_EDITORIAL_ANGLES = [
    "All-Green Fundamental Scorecard & Low-Debt Earnings Leaders",
    "High-ROE, Low-P/E & Debt-Light Profit Compounders Screen",
    "Zero-Red-Flag Fundamental Stocks & Quarterly PAT Growth Tracker",
    "All-Green Balance Sheet Strength & Quarterly Results Data Desk",
    "Fundamental Checklist Leaders: Low Debt, High Promoter & Profit Growth",
    "Cash-Disciplined All-Green Indian Equities & 52-Week Pullback Watch",
    "Verified Fundamental Scorecard: Top All-Green & Quarterly Result Leaders",
]

INDIC_DIGIT_TRANS = str.maketrans({
    chr(base + d): str(d)
    for base in [0x0966, 0x0AE6]
    for d in range(10)
})

THUMB_THEMES = [
    {"bg1": (10, 22, 46), "bg2": (24, 58, 108), "accent": (250, 204, 21), "accent_txt": (15, 23, 42), "badge": (15, 118, 110), "glow": (56, 189, 248), "chart": (34, 197, 94)},
    {"bg1": (8, 34, 34), "bg2": (16, 86, 80), "accent": (253, 224, 71), "accent_txt": (15, 23, 42), "badge": (234, 88, 12), "glow": (45, 212, 191), "chart": (74, 222, 128)},
    {"bg1": (26, 14, 48), "bg2": (68, 28, 118), "accent": (251, 191, 36), "accent_txt": (15, 23, 42), "badge": (225, 29, 72), "glow": (192, 132, 252), "chart": (56, 189, 248)},
    {"bg1": (20, 24, 34), "bg2": (48, 58, 82), "accent": (56, 189, 248), "accent_txt": (15, 23, 42), "badge": (22, 163, 74), "glow": (250, 204, 21), "chart": (52, 211, 153)},
    {"bg1": (36, 14, 20), "bg2": (98, 26, 40), "accent": (250, 204, 21), "accent_txt": (15, 23, 42), "badge": (14, 116, 144), "glow": (251, 146, 60), "chart": (250, 204, 21)},
    {"bg1": (12, 32, 22), "bg2": (24, 78, 52), "accent": (253, 224, 71), "accent_txt": (15, 23, 42), "badge": (37, 99, 235), "glow": (74, 222, 128), "chart": (134, 239, 172)},
]


# ==========================================
# 2. GEMINI RATE LIMITER (14/MIN, 499/DAY)
# ==========================================
class GeminiRateLimiter:
    def __init__(self, max_per_minute=14, max_per_day=499, state_file=".gemini_quota_state.json"):
        self.max_per_minute = max_per_minute
        self.max_per_day = max_per_day
        self.state_file = state_file
        self.minute_timestamps = deque()
        self.state = self._load_state()

    def _today_str(self):
        return datetime.now(IST_TZ).strftime("%Y-%m-%d")

    def _load_state(self):
        today = self._today_str()
        if os.path.exists(self.state_file):
            try:
                with open(self.state_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if data.get("date") == today:
                    return {"date": today, "count": int(data.get("count", 0))}
            except Exception:
                pass
        return {"date": today, "count": 0}

    def _save_state(self):
        try:
            with open(self.state_file, "w", encoding="utf-8") as f:
                json.dump(self.state, f)
        except Exception:
            pass

    def remaining_today(self):
        if self.state.get("date") != self._today_str():
            self.state = {"date": self._today_str(), "count": 0}
            self._save_state()
        return max(0, self.max_per_day - int(self.state.get("count", 0)))

    def can_call(self):
        return self.remaining_today() > 0

    def wait_and_record(self):
        if not self.can_call():
            return False

        now = time.monotonic()
        while self.minute_timestamps and (now - self.minute_timestamps[0]) >= 60.0:
            self.minute_timestamps.popleft()

        if len(self.minute_timestamps) >= self.max_per_minute:
            sleep_for = 60.0 - (now - self.minute_timestamps[0]) + 0.3
            if sleep_for > 0:
                print(f"⏳ Gemini rate limit ({self.max_per_minute}/min) reached. Sleeping {sleep_for:.1f}s...")
                time.sleep(sleep_for)

        self.minute_timestamps.append(time.monotonic())
        self.state["count"] = int(self.state.get("count", 0)) + 1
        self._save_state()
        return True


GEMINI_LIMITER = GeminiRateLimiter(
    max_per_minute=GEMINI_MAX_PER_MINUTE,
    max_per_day=GEMINI_MAX_PER_DAY,
    state_file=GEMINI_STATE_FILE,
)


class DailyGeminiQuotaExhausted(RuntimeError):
    pass


# ==========================================
# 3. CORE HELPERS, URL SANITIZER & SQLITE HISTORY
# ==========================================
def get_ist_now():
    return datetime.now(IST_TZ)


def normalize_marketmunafa_url(raw_url):
    """કોઈપણ URL માં workers.dev હોય કે .html બાકી હોય તો તેને marketmunafa.com પર ઠીક કરે છે."""
    if not raw_url:
        return ""
    u = str(raw_url).strip()
    if u.startswith("/"):
        path = u
    else:
        parsed = urllib.parse.urlparse(u)
        if parsed.netloc and ("workers.dev" in parsed.netloc.lower() or "marketmunafa" in parsed.netloc.lower()):
            path = parsed.path or "/"
        elif parsed.netloc:
            return u
        else:
            path = "/" + u.lstrip("/")

    if path.startswith("/posts/") and not path.endswith(".html"):
        path = path.rstrip("/") + ".html"
    return f"{CANONICAL_DOMAIN}{path}"


def fmt_pct(val):
    try:
        return f"{float(val):+.1f}%"
    except Exception:
        return "0.0%"


def fmt_num(val, decimals=1):
    try:
        return f"{float(val):,.{decimals}f}"
    except Exception:
        return "0"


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


def get_recent_db_titles(limit=30):
    with sqlite3.connect(DB_PATH) as conn:
        rows = conn.execute(
            "SELECT title FROM debtfree_single_posts ORDER BY posted_at DESC LIMIT ?",
            (limit,),
        ).fetchall()
        return [r[0] for r in rows if r and r[0]]


def save_posted_record(post_key, title, blog_url):
    clean_url = normalize_marketmunafa_url(blog_url)
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            "INSERT OR IGNORE INTO debtfree_single_posts(post_key, title, blog_url, posted_at) VALUES(?, ?, ?, ?)",
            (post_key, title, clean_url, get_ist_now().isoformat()),
        )
        conn.commit()


# ==========================================
# 4. BAD NEWS SAFETY FILTER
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
# 5. CUSTOM UNIQUE AUTO-THUMBNAIL ENGINE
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


def create_local_unique_thumbnail(main_label, thumb_headline, badge_text, sub_info, slug_id, theme_index=0):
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

    clean_badge = re.sub(r"[^A-Za-z0-9\s\-&|/]", "", str(badge_text or "ALL-GREEN SCREEN")).strip().upper()[:30]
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
    draw.text((350, bar_y + 23), f"ALL-GREEN DATA   •   {date_str}", font=f_meta, fill=(226, 232, 240, 255))

    filename = f"thumb_top10_{slug_id}.jpg"
    out_path = os.path.join(THUMBNAIL_DIR, filename)
    canvas.convert("RGB").save(out_path, "JPEG", quality=90, optimize=True)
    print(f"🖼️ Generated unique thumbnail: {out_path}")
    return out_path


# ==========================================
# 6. VERIFIED SCREENER FUNDAMENTALS SCRAPER + ALL-GREEN CHECKER
# ==========================================
def parse_period_header(hdr_text):
    m = re.search(r"\b(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\s+(\d{4})\b", str(hdr_text), re.I)
    if not m:
        return None
    return m.group(1).title(), int(m.group(2))


def parse_clean_float(cell_text):
    txt = str(cell_text or "").replace(",", "").replace("%", "").replace("+", "").strip()
    if not txt or txt in ("-", "--", "N/A"):
        return None
    try:
        return float(txt)
    except Exception:
        return None


def is_same_company_name(query_name, official_name):
    def _norm(s):
        s = re.sub(r"\b(ltd|limited|india|ind|industries|corpn|corp|enterprises|technologies|tech|private|pvt)\b", "", s.lower())
        return " ".join(re.findall(r"[a-z0-9]+", s))

    n1, n2 = _norm(query_name), _norm(official_name)
    if not n1 or not n2:
        return False
    if n1 in n2 or n2 in n1:
        return True
    t1, t2 = set(n1.split()), set(n2.split())
    if t1 and t2 and (len(t1 & t2) / min(len(t1), len(t2))) >= 0.6:
        return True
    return difflib.SequenceMatcher(None, n1, n2).ratio() >= 0.58


def is_all_green_fundamental(s, max_pb=3.5, min_mkt_cap=20000.0):
    """
    તમારા ફંડામેન્ટલ ટૂલ મુજબ ૧૦૦% બધા પેરામીટર 🟢 ગ્રીન હોય તો જ True આપે છે:
    - Revenue YoY > 0%, EBITDA YoY > 0%, Qtr Net Profit YoY > 0%, Annual Profit Growth > 0%
    - Market Cap >= min_mkt_cap (Large-Cap ₹20,000 Cr+ પ્રથમ પ્રાધાન્ય)
    - P/E Ratio: 0 < P/E < 30
    - ROE >= 15%
    - EPS (TTM) >= ₹15
    - P/B Ratio: 0 < P/B <= max_pb (ક્યારેય 6 થી ઉપર નહીં)
    - Debt to Equity < 0.5
    - Promoter Holding >= 50%
    - Dividend Yield > 0%
    - Face Value >= ₹1
    """
    return (
        s["q_rev_growth"] > 0
        and s["q_ebitda_growth"] > 0
        and s["q_np_growth"] > 0
        and s["y_np_growth"] > 0
        and s["mkt_cap"] >= min_mkt_cap
        and 0 < s["pe"] < 30.0
        and s["roe"] >= 15.0
        and s["eps"] >= 15.0
        and 0 < s["pb"] <= max_pb
        and s["de_ratio"] < 0.5
        and s["promoter_holding"] >= 50.0
        and s["div_yield"] > 0.0
        and s["face_value"] >= 1.0
    )


def select_top5_all_green(all_scanned):
    """એક પણ લાલ (🔴) બટન વગરના ૧૦૦% ગ્રીન (🟢) ટોપ 5 શેર્સ પસંદ કરે છે."""
    def _green_score(x):
        cap_bonus = 25.0 if x["mkt_cap"] >= 20000 else (12.0 if x["mkt_cap"] >= 5000 else 0.0)
        pb_bonus = 10.0 if x["pb"] <= 3.0 else 0.0
        return (
            cap_bonus
            + pb_bonus
            + x["roe"] * 0.8
            + min(x["q_np_growth"], 150) * 0.35
            + min(x["y_np_growth"], 120) * 0.35
            + x["div_yield"] * 4.0
            - x["pe"] * 0.6
            - x["de_ratio"] * 25.0
        )

    picked = []
    picked_names = set()

    # Tier 1: Large-Cap (>= 20,000 Cr) + P/B <= 3.5 + બધા પેરામીટર 🟢
    # Tier 2: Mid/Large-Cap (>= 5,000 Cr) + P/B < 6.0 + બધા પેરામીટર 🟢
    # Tier 3: All >= 500 Cr + P/B < 6.0 + બધા પેરામીટર 🟢 (ઝીરો રેડ ફ્લેગ)
    tiers = [
        (20000.0, 3.5),
        (20000.0, 5.99),
        (5000.0, 3.5),
        (5000.0, 5.99),
        (500.0, 5.99),
    ]
    for min_cap, max_pb in tiers:
        if len(picked) >= 5:
            break
        cands = [
            s for s in all_scanned
            if s["name"] not in picked_names and is_all_green_fundamental(s, max_pb=max_pb, min_mkt_cap=min_cap)
        ]
        cands.sort(key=_green_score, reverse=True)
        for s in cands:
            if len(picked) >= 5:
                break
            picked.append(s)
            picked_names.add(s["name"])

    return picked[:5]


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
        pe_idx = next((i for i, h in enumerate(headers) if "p/e" in h), -1)
        if pe_idx == -1:
            return 0.0

        pe_vals = []
        for tr in psoup.select("table tbody tr, table tfoot tr"):
            cols = [c.get_text(strip=True).replace(",", "") for c in tr.find_all(["td", "th"])]
            if len(cols) > pe_idx:
                val = parse_clean_float(cols[pe_idx])
                if val is None or val <= 0:
                    continue
                if "median" in cols[0].lower():
                    return round(val, 2)
                if val < 200:
                    pe_vals.append(val)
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
            matched = None
            for cand in res.json()[:4]:
                if is_same_company_name(comp_name, cand.get("name", "")):
                    matched = cand
                    break
            if not matched:
                return None
            comp_url = base_screener + matched["url"]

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

        h1_el = soup.select_one("h1")
        official_name = h1_el.get_text(" ", strip=True) if h1_el else comp_name
        if not comp_url_path and not is_same_company_name(comp_name, official_name):
            return None

        sector_links = [a.get_text(strip=True) for a in soup.select("#peers p.sub a")]
        sector = " / ".join(sector_links[:2]) if sector_links else "Indian Equity"
        sec_low = sector.lower()
        if any(ex in sec_low for ex in EXCLUDED_DEBT_SECTORS):
            return None

        exchange_symbol = ""
        for a_el in soup.select(".company-links a"):
            t = a_el.get_text(" ", strip=True)
            m_nse = re.search(r"NSE:\s*([A-Z0-9&-]+)", t)
            if m_nse:
                exchange_symbol = m_nse.group(1)
                break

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
        current_price = get_ratio_val("Current Price")
        pe = get_ratio_val("Stock P/E")
        book_val = get_ratio_val("Book Value")
        div_yield = get_ratio_val("Dividend Yield")
        roe = get_ratio_val("ROE")
        roce = get_ratio_val("ROCE")
        face_val = get_ratio_val("Face Value", 10.0)

        if mkt_cap < 500 or current_price <= 0 or pe <= 0:
            return None

        high_52w, low_52w = current_price, current_price
        for k, v in ratios.items():
            if "high / low" in k.lower():
                nums = re.findall(r"\d[\d,]*\.?\d*", v.replace(k, ""))
                if len(nums) >= 2:
                    high_52w = float(nums[0].replace(",", ""))
                    low_52w = float(nums[1].replace(",", ""))
        if high_52w <= 0 or high_52w < current_price * 0.98:
            high_52w = max(high_52w, current_price)
        pct_below_high = round(max(0.0, ((high_52w - current_price) / high_52w) * 100), 1)

        de_ratio = None
        for li in soup.find_all("li"):
            txt = li.get_text(" ", strip=True)
            if "debt to equity" in txt.lower():
                m = re.search(r"debt to equity\s*([0-9.]+)", txt, re.I)
                if m:
                    de_ratio = float(m.group(1))
                    break

        if de_ratio is None:
            borrowings, equity = None, 0.0
            found_eq = False
            bs_sec = soup.find("section", id="balance-sheet")
            if bs_sec:
                for tr in bs_sec.find_all("tr"):
                    cols = [c.get_text(strip=True) for c in tr.find_all(["td", "th"])]
                    if len(cols) >= 2:
                        t_low = cols[0].lower()
                        val = parse_clean_float(cols[-1])
                        if val is None:
                            continue
                        if "borrowings" in t_low:
                            borrowings = val
                        elif "equity capital" in t_low or "share capital" in t_low or "reserves" in t_low:
                            equity += val
                            found_eq = True
            if borrowings is not None and found_eq and equity > 0:
                de_ratio = round(max(0.0, borrowings) / equity, 2)
            else:
                return None

        ind_pe = fetch_real_industry_pe(soup, base_screener)
        about_el = soup.select_one(".company-profile .about p")
        about_short = about_el.get_text(" ", strip=True)[:220] if about_el else ""

        promoter_holding = 0.0
        sh_sec = soup.find("section", id="shareholding")
        if sh_sec:
            for tr in sh_sec.find_all("tr"):
                cols = [c.get_text(strip=True) for c in tr.find_all(["td", "th"])]
                if len(cols) >= 2 and "promoters" in cols[0].lower():
                    val = parse_clean_float(cols[-1])
                    if val is not None:
                        promoter_holding = val

        pb = round(current_price / book_val, 2) if book_val > 0 else 0.0
        eps = round(current_price / pe, 2) if pe > 0 else 0.0

        # 1) ત્રિમાસિક પરિણામ: અસલી તારીખ હેડર મેચ કરીને જ YoY ગણતરી
        q_rev_curr = q_rev_prev = None
        q_ebitda_curr = q_ebitda_prev = None
        q_np_curr = q_np_prev = None
        q_period_label = "Latest Quarter YoY"

        q_sec = soup.find("section", id="quarters")
        if q_sec:
            q_headers = [th.get_text(" ", strip=True) for th in q_sec.select("table thead tr th")]
            parsed_q = [(i, parse_period_header(h), h) for i, h in enumerate(q_headers)]
            valid_q = [(i, p, h) for i, p, h in parsed_q if p is not None]
            if len(valid_q) >= 5:
                curr_idx, (c_mon, c_yr), c_lbl = valid_q[-1]
                yoy_match = next(((i, h) for i, (m, y), h in valid_q if m == c_mon and y == c_yr - 1), None)
                if yoy_match is not None:
                    yoy_idx, y_lbl = yoy_match
                    q_period_label = f"{c_lbl} vs {y_lbl}"
                    for tr in q_sec.select("table tbody tr"):
                        cols = [c.get_text(strip=True) for c in tr.find_all(["td", "th"])]
                        if len(cols) > max(curr_idx, yoy_idx):
                            t_low = cols[0].lower()
                            cv = parse_clean_float(cols[curr_idx])
                            yv = parse_clean_float(cols[yoy_idx])
                            if cv is None or yv is None:
                                continue
                            if "sales" in t_low or "revenue" in t_low:
                                q_rev_curr, q_rev_prev = cv, yv
                            elif "operating profit" in t_low or "ebitda" in t_low:
                                q_ebitda_curr, q_ebitda_prev = cv, yv
                            elif "net profit" in t_low:
                                q_np_curr, q_np_prev = cv, yv

        if (
            q_rev_curr is None or q_rev_prev is None
            or q_np_curr is None or q_np_prev is None
            or q_np_curr < 10.0 or q_rev_curr < 50.0 or q_np_prev < 2.0
        ):
            return None

        q_rev_growth = round(((q_rev_curr - q_rev_prev) / abs(q_rev_prev)) * 100, 1) if q_rev_prev > 0 else 0.0
        q_ebitda_curr = q_ebitda_curr if q_ebitda_curr is not None else 0.0
        q_ebitda_prev = q_ebitda_prev if q_ebitda_prev is not None else 0.0
        q_ebitda_growth = round(((q_ebitda_curr - q_ebitda_prev) / abs(q_ebitda_prev)) * 100, 1) if q_ebitda_prev > 0 else 0.0
        q_np_growth = round(((q_np_curr - q_np_prev) / abs(q_np_prev)) * 100, 1)

        if q_np_growth > 400 or q_np_growth < 0:
            return None

        # 2) વાર્ષિક પરિણામ: TTM છોડીને છેલ્લા બે સત્તાવાર FY હેડર મેચ કરીને YoY ગણતરી
        y_sales_curr = y_sales_prev = 0.0
        y_np_curr = y_np_prev = 0.0
        fy_period_label = "Latest FY YoY"

        pnl_sec = soup.find("section", id="profit-loss")
        if pnl_sec:
            p_headers = [th.get_text(" ", strip=True) for th in pnl_sec.select("table thead tr th")]
            fy_cols = [(i, h) for i, h in enumerate(p_headers) if parse_period_header(h) is not None]
            if len(fy_cols) >= 2:
                fy_curr_idx, fy_curr_lbl = fy_cols[-1]
                fy_prev_idx, fy_prev_lbl = fy_cols[-2]
                fy_period_label = f"{fy_curr_lbl} vs {fy_prev_lbl}"
                for tr in pnl_sec.select("table tbody tr"):
                    cols = [c.get_text(strip=True) for c in tr.find_all(["td", "th"])]
                    if len(cols) > max(fy_curr_idx, fy_prev_idx):
                        t_low = cols[0].lower()
                        cv = parse_clean_float(cols[fy_curr_idx])
                        pv = parse_clean_float(cols[fy_prev_idx])
                        if cv is None or pv is None:
                            continue
                        if "sales" in t_low or "revenue" in t_low:
                            y_sales_curr, y_sales_prev = cv, pv
                        elif "net profit" in t_low:
                            y_np_curr, y_np_prev = cv, pv

        y_np_growth = round(((y_np_curr - y_np_prev) / abs(y_np_prev)) * 100, 1) if y_np_prev > 5 else 0.0
        y_sales_growth = round(((y_sales_curr - y_sales_prev) / abs(y_sales_prev)) * 100, 1) if y_sales_prev > 10 else 0.0
        if y_np_growth > 350:
            return None

        return {
            "name": official_name,
            "symbol": exchange_symbol,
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
            "q_period": q_period_label,
            "q_rev_curr": round(q_rev_curr, 2),
            "q_rev_prev": round(q_rev_prev, 2),
            "q_rev_growth": q_rev_growth,
            "q_ebitda_curr": round(q_ebitda_curr, 2),
            "q_ebitda_growth": q_ebitda_growth,
            "q_np_curr": round(q_np_curr, 2),
            "q_np_prev": round(q_np_prev, 2),
            "q_np_growth": q_np_growth,
            "fy_period": fy_period_label,
            "y_sales_curr": round(y_sales_curr, 2),
            "y_sales_growth": y_sales_growth,
            "y_np_curr": round(y_np_curr, 2),
            "y_np_prev": round(y_np_prev, 2),
            "y_np_growth": y_np_growth,
        }
    except Exception:
        return None


def scan_best_stocks():
    all_scanned, seen_names = [], set()

    mc_url = build_url(["www", "moneycontrol", "com"], "/markets/earnings/latest-results/")
    screener_urls = [
        # All-Green (Low P/E, High ROE, Low Debt, High Promoter) માટે મજબૂત સ્ક્રીન્સ
        build_url(["www", "screener", "in"], "/screens/59/magic-formula/"),
        build_url(["www", "screener", "in"], "/screens/59/magic-formula/?page=2"),
        build_url(["www", "screener", "in"], "/screens/41/growth-stocks/"),
        build_url(["www", "screener", "in"], "/screens/343/debt-free-companies/"),
        # Quarterly & Annual Earnings સ્ક્રીન્સ
        build_url(["www", "screener", "in"], "/screens/1/the-bull-cartel/"),
        build_url(["www", "screener", "in"], "/screens/71064/best-quarterly-results/"),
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
                if not comp_name:
                    continue

                fund = fetch_screener_full_fundamentals(comp_name, pw_page=detail_page)
                if not fund:
                    continue
                key_name = fund["name"].lower()
                if key_name in seen_names:
                    continue
                seen_names.add(key_name)

                if fund["de_ratio"] <= 0.50 and fund["roe"] >= 12.0 and 0 < fund["pe"] <= 80:
                    if has_bad_news_risk(fund["name"]):
                        continue
                    all_scanned.append(fund)
                if len(all_scanned) >= 18:
                    break
        except Exception as e:
            print(f"⚠️ Earnings Scan Info: {str(e)[:100]}")

        for s_url in screener_urls:
            try:
                page.goto(s_url, wait_until="domcontentloaded", timeout=30000)
                page.wait_for_timeout(2000)
                soup = BeautifulSoup(page.content(), "html.parser")
                links = soup.select('table.data-table tbody tr td a[href^="/company/"]')
                print(f"📊 Screener પેજ પર {len(links)} કંપનીઓ સ્કેન થઈ રહી છે...")
                for a_tag in links:
                    comp_name = a_tag.get_text(strip=True)
                    comp_href = a_tag.get("href")
                    if not comp_name:
                        continue

                    fund = fetch_screener_full_fundamentals(comp_name, comp_url_path=comp_href, pw_page=detail_page)
                    if not fund:
                        continue
                    key_name = fund["name"].lower()
                    if key_name in seen_names:
                        continue
                    seen_names.add(key_name)

                    if fund["de_ratio"] <= 0.50 and fund["roe"] >= 12.0 and 0 < fund["pe"] <= 80:
                        if has_bad_news_risk(fund["name"]):
                            continue
                        all_scanned.append(fund)
                    if len(all_scanned) >= 48:
                        break
            except Exception as e:
                print(f"⚠️ Screener Info: {str(e)[:100]}")
            green_now = select_top5_all_green(all_scanned)
            if len(all_scanned) >= 42 and len(green_now) >= 5:
                break

        browser.close()

    # 1) Top 5 All-Green Best Fundamental Stocks (બધા પેરામીટર 🟢 ગ્રીન)
    top_5_green = select_top5_all_green(all_scanned)
    green_names = {s["name"] for s in top_5_green}
    print(f"🟢 કુલ {len(all_scanned)} સ્કેન શેર્સમાંથી {len(top_5_green)} શેર્સ ૧૦૦% ALL-GREEN (🟢) પાસ થયા.")

    # 2) Top 5 Quarterly Best Result Stocks (All-Green થી અલગ શેર્સને પ્રાધાન્ય)
    q_pool = [s for s in all_scanned if s["name"] not in green_names and s["q_np_growth"] >= 12]
    if len(q_pool) < 5:
        q_pool = [s for s in all_scanned if s["q_np_growth"] >= 12] or all_scanned
    top_5_q = sorted(
        q_pool,
        key=lambda x: (x["q_np_growth"] * 0.5 + x["roe"] * 0.8 - x["de_ratio"] * 25),
        reverse=True,
    )[:5]
    q_names = {s["name"] for s in top_5_q}

    # 3) Top 5 Annual Profit Growth Leaders
    y_pool = [s for s in all_scanned if s["name"] not in (green_names | q_names) and s["y_np_growth"] >= 10]
    if len(y_pool) < 5:
        y_pool = [s for s in all_scanned if s["name"] not in q_names and s["y_np_growth"] >= 10] or [
            s for s in all_scanned if s["name"] not in q_names
        ]
    top_5_y = sorted(
        y_pool,
        key=lambda x: (x["y_np_growth"] * 0.5 + x["roe"] * 0.8 - x["de_ratio"] * 20),
        reverse=True,
    )[:5]
    used_names = green_names | q_names | {s["name"] for s in top_5_y}

    # 4) Bonus: 52W High થી નીચે ટ્રેડ થતા Low-Debt શેર્સ
    nm_fresh = [
        s for s in all_scanned
        if s["name"] not in used_names and s["de_ratio"] <= 0.30 and s["pct_below_high"] >= 8.0 and (s["q_np_growth"] > 5 or s["y_np_growth"] > 5)
    ]
    if len(nm_fresh) < 5:
        nm_extra = [
            s for s in all_scanned
            if s["de_ratio"] <= 0.35 and s["pct_below_high"] >= 5.0 and s not in nm_fresh and (s["q_np_growth"] > 5 or s["y_np_growth"] > 5)
        ]
        nm_fresh.extend(nm_extra)
    top_5_nm = sorted(nm_fresh, key=lambda x: x["pct_below_high"], reverse=True)[:5]

    return top_5_green, top_5_q, top_5_y, top_5_nm


# ==========================================
# 7. GEMINI CALLER & 200/200 STRICT QUALITY GATE
# ==========================================
def call_gemini_json(prompt, temperature=0.25):
    if not GEMINI_LIMITER.wait_and_record():
        raise DailyGeminiQuotaExhausted(
            f"Daily Gemini limit ({GEMINI_MAX_PER_DAY}/day) reached for {GEMINI_LIMITER._today_str()}."
        )

    if not GEMINI_KEYS:
        raise ValueError("No GEMINI_API_KEY found in GitHub Secrets.")

    last_err = None
    models_to_try = list(dict.fromkeys(GEMINI_FALLBACK_MODELS))
    for model_name in models_to_try:
        for idx, key in enumerate(GEMINI_KEYS, 1):
            try:
                client = genai.Client(api_key=key)
                resp = client.models.generate_content(
                    model=model_name,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        response_mime_type="application/json",
                        temperature=temperature,
                        max_output_tokens=16384,
                    ),
                )
                if resp and getattr(resp, "text", None):
                    return resp.text.strip()
            except Exception as e:
                err_str = str(e)
                print(f"⚠️ Gemini ({model_name}) Key #{idx} warning: {err_str[:120]}")
                last_err = e
                if "404" in err_str or "not found" in err_str.lower():
                    break
                time.sleep(2)
    raise RuntimeError(f"All Gemini keys/models failed: {last_err}")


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
    for k in ("all_green_stock_notes", "q_stock_notes", "y_stock_notes", "nm_stock_notes"):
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


def run_hard_python_gate(bundle, expected_counts, expected_names):
    """100 પોઈન્ટનો કડક Python હાર્ડ ગેટ."""
    failures = []
    packs = bundle.get("lang_packs") or {}
    g_cnt, q_cnt, y_cnt, nm_cnt = expected_counts
    g_names, q_names, y_names, nm_names = expected_names

    # 1) અંગ્રેજી પેક
    en_pack = packs.get("en") or {}
    en_flat = flatten_mega_pack(en_pack)
    en_words = len(re.findall(r"[A-Za-z0-9]+", en_flat))
    if en_words < MIN_ENGLISH_WORDS:
        failures.append(f"English report too short ({en_words} words; minimum {MIN_ENGLISH_WORDS} required).")

    for list_k, exp_n, exp_list in (
        ("all_green_stock_notes", g_cnt, g_names),
        ("q_stock_notes", q_cnt, q_names),
        ("y_stock_notes", y_cnt, y_names),
        ("nm_stock_notes", nm_cnt, nm_names),
    ):
        arr = en_pack.get(list_k) or []
        if len(arr) < exp_n:
            failures.append(f"en_pack.{list_k} must have {exp_n} stock analyses.")
        for idx, exp_nm in enumerate(exp_list):
            if idx < len(arr):
                item_nm = (arr[idx].get("name", "") if isinstance(arr[idx], dict) else "").lower()
                if exp_nm.lower().split()[0] not in item_nm:
                    failures.append(f"en.{list_k}[{idx}] mismatch: expected '{exp_nm}', got '{item_nm}'.")

    if len(en_pack.get("sections") or []) < 2 or len(en_pack.get("faqs") or []) < 3:
        failures.append("English pack must have at least 2 editorial sections and 3 FAQs.")
    if re.search(r"[\u0900-\u0D7F]", en_flat):
        failures.append("English pack contains non-English Indic characters.")

    # 2) ગુજરાતી પેક
    gu_pack = packs.get("gu") or {}
    gu_lead_c, gu_lead_r = script_stats(gu_pack.get("lead", ""), r"\u0A80-\u0AFF")
    if gu_lead_c < 35 or gu_lead_r < 0.35:
        failures.append(f"Gujarati lead is not in natural Gujarati script (gu_chars={gu_lead_c}, ratio={gu_lead_r:.2f}).")
    for idx, item in enumerate((gu_pack.get("highlights") or [])[:4], 1):
        c, r = script_stats(item, r"\u0A80-\u0AFF")
        if c < 14 or r < 0.25:
            failures.append(f"Gujarati highlight #{idx} leaked into English.")
    for list_k, exp_n in (("all_green_stock_notes", g_cnt), ("q_stock_notes", q_cnt), ("y_stock_notes", y_cnt), ("nm_stock_notes", nm_cnt)):
        arr = gu_pack.get(list_k) or []
        if len(arr) < exp_n:
            failures.append(f"gu.{list_k} missing items (expected {exp_n}, got {len(arr)}).")
        for idx, item in enumerate(arr[:exp_n], 1):
            txt = item.get("analysis", "") if isinstance(item, dict) else str(item)
            c, r = script_stats(txt, r"\u0A80-\u0AFF")
            if c < 18 or r < 0.22:
                failures.append(f"gu.{list_k}[{idx}] leaked into English.")
    gu_all_c, gu_all_r = script_stats(flatten_mega_pack(gu_pack), r"\u0A80-\u0AFF")
    if gu_all_c < 1500 or gu_all_r < 0.42:
        failures.append(f"Gujarati full article too short or too much English (gu_chars={gu_all_c}, ratio={gu_all_r:.2f}).")

    # 3) હિન્દી પેક
    hi_pack = packs.get("hi") or {}
    hi_lead_c, hi_lead_r = script_stats(hi_pack.get("lead", ""), r"\u0900-\u097F")
    if hi_lead_c < 35 or hi_lead_r < 0.35:
        failures.append(f"Hindi lead is not in natural Devanagari Hindi script (hi_chars={hi_lead_c}, ratio={hi_lead_r:.2f}).")
    for idx, item in enumerate((hi_pack.get("highlights") or [])[:4], 1):
        c, r = script_stats(item, r"\u0900-\u097F")
        if c < 14 or r < 0.25:
            failures.append(f"Hindi highlight #{idx} leaked into English.")
    for list_k, exp_n in (("all_green_stock_notes", g_cnt), ("q_stock_notes", q_cnt), ("y_stock_notes", y_cnt), ("nm_stock_notes", nm_cnt)):
        arr = hi_pack.get(list_k) or []
        if len(arr) < exp_n:
            failures.append(f"hi.{list_k} missing items (expected {exp_n}, got {len(arr)}).")
        for idx, item in enumerate(arr[:exp_n], 1):
            txt = item.get("analysis", "") if isinstance(item, dict) else str(item)
            c, r = script_stats(txt, r"\u0900-\u097F")
            if c < 18 or r < 0.22:
                failures.append(f"hi.{list_k}[{idx}] leaked into English.")
    hi_all_c, hi_all_r = script_stats(flatten_mega_pack(hi_pack), r"\u0900-\u097F")
    if hi_all_c < 1500 or hi_all_r < 0.42:
        failures.append(f"Hindi full article too short or too much English (hi_chars={hi_all_c}, ratio={hi_all_r:.2f}).")

    # 4) Markdown લીક + AI ક્લિશે + પોલિસી + workers.dev ચેક
    all_text = " ".join([
        en_flat,
        flatten_mega_pack(gu_pack),
        flatten_mega_pack(hi_pack),
        str(bundle.get("seo_title", "")),
        str(bundle.get("meta_description", "")),
    ])
    if "**" in all_text or "##" in all_text:
        failures.append("Raw markdown (** or ##) found. Remove all markdown symbols.")
    low_all = all_text.lower()
    banned_hits = [p for p in BANNED_AI_AND_POLICY_PHRASES if p in low_all]
    if banned_hits:
        failures.append(f"Robotic AI or policy-violating phrases found: {banned_hits}. Rewrite neutrally.")

    # 5) SEO ટાઇટલ અને થમ્બનેલ હેડલાઇન
    seo_t = str(bundle.get("seo_title", "")).strip()
    if len(seo_t) < 42 or len(seo_t) > 92:
        failures.append(f"seo_title length ({len(seo_t)}) must be 45-86 chars.")
    th_hl = str(bundle.get("thumb_headline", "")).strip()
    if not th_hl or len(th_hl.split()) > 8:
        failures.append("thumb_headline must be a crisp 3-7 word English headline.")

    py_score = 100 if not failures else max(0, 100 - len(failures) * 15)
    return py_score, failures


def compact_stock_record(s):
    return {
        "name": s["name"],
        "symbol": s.get("symbol", ""),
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
        "face_value": s["face_value"],
        "promoter_pct": s["promoter_holding"],
        "high_52w": s["high_52w"],
        "pct_below_high": s["pct_below_high"],
        "q_period": s["q_period"],
        "q_rev_cr": s["q_rev_curr"],
        "q_rev_yoy_pct": s["q_rev_growth"],
        "q_ebitda_cr": s["q_ebitda_curr"],
        "q_ebitda_yoy_pct": s["q_ebitda_growth"],
        "q_pat_cr": s["q_np_curr"],
        "q_pat_yoy_pct": s["q_np_growth"],
        "fy_period": s["fy_period"],
        "annual_pat_yoy_pct": s["y_np_growth"],
    }


def step1_draft_organic_english_mega(top_5_green, top_5_q, top_5_y, top_5_nm, date_only_str, recent_titles, daily_angle):
    payload = {
        "date": date_only_str,
        "daily_editorial_angle": daily_angle,
        "part1_all_green_best_fundamentals": [compact_stock_record(s) for s in top_5_green],
        "part2_quarterly_stars": [compact_stock_record(s) for s in top_5_q],
        "part3_annual_stars": [compact_stock_record(s) for s in top_5_y],
        "part4_bonus_below_52w_high": [compact_stock_record(s) for s in top_5_nm],
    }
    ctx_json = json.dumps(payload, ensure_ascii=False)
    lead_pool = (top_5_green[:2] + top_5_q[:1]) if top_5_green else (top_5_q[:2] + top_5_y[:1])
    top3_names = ", ".join(s["name"] for s in lead_pool)
    avoid_titles_str = "\n".join(f"- {t}" for t in recent_titles[:15]) or "- None"

    prompt = f"""
You are a senior Mumbai Chartered Accountant and financial journalist writing in the crisp, calm, authentic human newspaper voice of Mint or Business Standard for 'Market Munafa'.
Write ONE comprehensive, 100% ORIGINAL fundamental data report covering all four verified lists below for {date_only_str}:
- Part 1: {len(top_5_green)} All-Green Best Fundamental Stocks (every single checklist metric green: positive Revenue/EBITDA/PAT/Annual growth, P/E < 30, P/B < 6, ROE >= 15%, EPS >= ₹15, D/E < 0.5, Promoter >= 50%, positive Dividend Yield)
- Part 2: {len(top_5_q)} Quarterly Result Leaders
- Part 3: {len(top_5_y)} Annual Profit Leaders
- Part 4: {len(top_5_nm)} Low-Debt Stocks Trading Below 52-Week High
Today's unique editorial angle: {daily_angle}.

STRICT JOURNALISTIC, GOOGLE NEWS #1 SEO, SEBI-NEUTRAL & ADSENSE RULES:
1. UNIQUE GOOGLE NEWS HEADLINE: Your `seo_title` MUST be fresh, specific, keyword-first (54-80 chars), feature {top3_names}, and MUST NOT closely resemble ANY of these previously published headlines:
{avoid_titles_str}
2. HUMAN ORGANIC WRITING: Crisp, natural newspaper prose. Zero clickbait, zero robotic AI clichés ('delve', 'tapestry', 'in conclusion', 'game-changer', 'ever-evolving', 'rollercoaster', 'it is worth noting'). Zero markdown (** or ##).
3. ZERO BUY/SELL TIPS, ZERO INVESTMENT CONCLUSION, ZERO PRICE TARGETS: Present strictly factual, balanced financial data only.
4. 100% EXACT NUMBER & PERIOD ACCURACY: Every number and period (`q_period`, `fy_period`) MUST match the Verified Screener Data 100%.
5. COMPLETE STOCK COVERAGE (keep each note concise, 40-55 words):
   - `all_green_stock_notes`: EXACTLY {len(top_5_green)} objects matching `part1_all_green_best_fundamentals` in order. Highlight why all scorecard checks are green (P/E < 30, P/B < 6, ROE >= 15%, EPS >= ₹15, D/E < 0.5, Promoter >= 50%, positive growth & dividend).
   - `q_stock_notes`: EXACTLY {len(top_5_q)} objects matching `part2_quarterly_stars` in order.
   - `y_stock_notes`: EXACTLY {len(top_5_y)} objects matching `part3_annual_stars` in order.
   - `nm_stock_notes`: EXACTLY {len(top_5_nm)} objects matching `part4_bonus_below_52w_high` in order.

VERIFIED SCREENER DATA:
{ctx_json}

Return ONLY valid JSON:
{{
  "seo_title": "Fresh, unique 54-80 char factual English Google News headline for {date_only_str} featuring {top3_names}",
  "meta_description": "142-154 char crisp factual English meta summary naming {top3_names}, {date_only_str}, and all-green fundamental metrics",
  "thumb_headline": "Crisp 3-6 word factual English headline for thumbnail",
  "en_pack": {{
    "lead": "65-80 word sharp newspaper lead introducing today's All-Green Fundamental Scorecard (P/E < 30, P/B < 6, ROE >= 15%, D/E < 0.5, Promoter >= 50%) and quarterly leaders.",
    "highlights": [
      "Highlight 1 spotlighting the Top {len(top_5_green)} All-Green Best Fundamental Stocks passing every checklist metric without a single red flag.",
      "Highlight 2 summarizing top Quarterly PAT YoY growth leaders with exact figures and reporting period.",
      "Highlight 3 spotlighting Annual Profit Growth & high-ROE companies.",
      "Highlight 4 summarizing the 5 Low-Debt stocks trading below their 52-Week High."
    ],
    "all_green_stock_notes": [
      {{"name": "Exact Stock Name", "analysis": "40-55 word neutral fundamental commentary with exact verified figures."}}
    ],
    "q_stock_notes": [
      {{"name": "Exact Stock Name", "analysis": "40-55 word neutral fundamental commentary with exact verified figures."}}
    ],
    "y_stock_notes": [
      {{"name": "Exact Stock Name", "analysis": "40-55 word neutral fundamental commentary with exact verified figures."}}
    ],
    "nm_stock_notes": [
      {{"name": "Exact Stock Name", "analysis": "40-55 word neutral commentary on 52W discount, low debt, and ratios."}}
    ],
    "sections": [
      {{"heading": "What Makes a Stock Pass All-Green Fundamental Checks?", "body": "130-155 words explaining how combining P/E < 30, P/B < 6, ROE >= 15%, EPS >= ₹15, D/E < 0.5, and Promoter Holding >= 50% filters for balance sheet discipline."}},
      {{"heading": "Valuation Ratios & Key Financial Risks to Monitor", "body": "130-155 words discussing cyclical earnings, sector headwinds, P/E vs Industry P/E, and margin risks neutrally without investment advice."}}
    ],
    "faqs": [
      {{"q": "Which Indian stocks passed all green fundamental checks as of {date_only_str}?", "a": "Direct 2-sentence factual answer naming the All-Green companies and their verified ROE, P/E, and D/E ratios."}},
      {{"q": "What exact rules define an All-Green fundamental stock on Market Munafa?", "a": "Direct 2-sentence factual answer citing positive Revenue, EBITDA, Quarterly & Annual Profit growth, P/E below 30, P/B below 6, ROE 15%+, EPS ₹15+, D/E below 0.5, Promoter 50%+, and positive dividend yield."}},
      {{"q": "Why are banks and NBFCs excluded from this low-debt fundamental screen?", "a": "Direct 2-sentence factual answer explaining that lending institutions use borrowings as raw material, making standard D/E ratios non-comparable."}},
      {{"q": "Why do low-debt profitable stocks sometimes trade below their 52-week high?", "a": "Direct 2-sentence factual answer citing sector rotation, valuation normalization, and broader market consolidation."}}
    ]
  }}
}}
"""
    raw = call_gemini_json(prompt, temperature=0.3)
    return parse_json_safely(raw)


def step2_write_native_indic_mega(en_pack, lang_code, lang_name):
    style = (
        "Divya Bhaskar Business / Gujarat Samachar Business (natural everyday Gujarati used by Gujarati readers today, never stiff or textbook)"
        if lang_code == "gu"
        else "Mint Hindi / Economic Times Hindi (fluent contemporary Hindi used by Indian market readers today)"
    )
    en_json = json.dumps(en_pack, ensure_ascii=False)

    prompt = f"""
You are a veteran native {lang_name} stock market journalist writing in the crisp, neutral newspaper style of {style}.
Rewrite the complete verified English fundamental report below into 100% authentic, natural {lang_name}.

NON-NEGOTIABLE RULES:
1. WRITE EVERY SINGLE SENTENCE IN {lang_name} SCRIPT: `lead`, EVERY bullet in `highlights`, EVERY `analysis` in `all_green_stock_notes`, `q_stock_notes`, `y_stock_notes`, and `nm_stock_notes`, EVERY section `heading` & `body`, and EVERY FAQ `q` & `a` MUST be in fluent {lang_name} script.
2. PRESERVE ENGLISH DIGITS (0-9) & COMPANY/FINANCIAL TERMS ONLY:
   - Keep ALL numbers in English Arabic digits (`0-9`, e.g., `₹1,250 Cr`, `+34.2%`, `0.05`, `52W`).
   - Keep `"name"` fields, stock names, quarter labels (`Sep 2026`), and standard market acronyms strictly in English (`NSE`, `BSE`, `P/E`, `ROE`, `ROCE`, `EPS`, `P/B`, `EBITDA`, `PAT`, `Debt-to-Equity`, `CMP`).
3. KEEP EXACT ARRAY LENGTHS, 100% OF FACTS & STRICT SEBI NEUTRALITY: Never add buy/sell advice or investment conclusions. Zero markdown (`**`, `##`).

VERIFIED ENGLISH REPORT:
{en_json}

Return ONLY valid JSON with exact same structure inside `"pack"`:
{{
  "pack": {{
    "lead": "...",
    "highlights": ["...", "...", "...", "..."],
    "all_green_stock_notes": [{{"name": "Exact English Name", "analysis": "Natural {lang_name} commentary"}}],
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
        if py_failures else "Automated Python Gate passed 100/100! Perform a final ruthless factual, arithmetic, SEBI-neutrality, and readability audit."
    )
    ctx_json = json.dumps(raw_payload, ensure_ascii=False)
    bundle_json = json.dumps(bundle, ensure_ascii=False)

    prompt = f"""
You are the Ruthless Chief Editor, Chartered Accountant, and Google News SEO Auditor of 'Market Munafa'.
Audit this complete trilingual All-Green & Low-Debt Stocks fundamental report JSON against the Verified Screener Data and FIX EVERY SINGLE ERROR.

{alerts}

MANDATORY 100-POINT AUDIT CHECKLIST:
1. 100% FACT & NUMBER ACCURACY: Verify every CMP, Market Cap, P/E, P/B, ROE, EPS, Debt-to-Equity, Promoter Holding, Dividend Yield, and Growth % across EN, GU, and HI matches the Verified Screener Data exactly.
2. NATURAL HUMAN JOURNALISM: Ensure EN, GU, and HI read smoothly like an authentic human business newspaper.
3. STRICT SCRIPT PURITY:
   - `lang_packs.gu` MUST be 100% Gujarati script (only stock names, period labels, financial acronyms & 0-9 digits in English).
   - `lang_packs.hi` MUST be 100% Devanagari Hindi script (only stock names, period labels, financial acronyms & 0-9 digits in English).
   - `lang_packs.en` MUST be crisp Indian English (>= {MIN_ENGLISH_WORDS} words).
4. GOOGLE NEWS, SEBI & ADSENSE SAFETY: Strictly neutral reporting, ZERO buy/sell/hold advice, ZERO investment conclusions, ZERO fake price targets, ZERO markdown (`**`, `##`), ZERO `workers.dev`.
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


def generate_and_verify_200_mega_article(top_5_green, top_5_q, top_5_y, top_5_nm, date_only_str, recent_titles, daily_angle):
    raw_payload = {
        "date": date_only_str,
        "daily_editorial_angle": daily_angle,
        "part1_all_green_best_fundamentals": [compact_stock_record(s) for s in top_5_green],
        "part2_quarterly_stars": [compact_stock_record(s) for s in top_5_q],
        "part3_annual_stars": [compact_stock_record(s) for s in top_5_y],
        "part4_bonus_below_52w_high": [compact_stock_record(s) for s in top_5_nm],
    }
    expected_counts = (len(top_5_green), len(top_5_q), len(top_5_y), len(top_5_nm))
    expected_names = (
        [s["name"] for s in top_5_green],
        [s["name"] for s in top_5_q],
        [s["name"] for s in top_5_y],
        [s["name"] for s in top_5_nm],
    )

    print("✍️ Step 1/3: Drafting complete organic English mega-article...")
    en_base = step1_draft_organic_english_mega(top_5_green, top_5_q, top_5_y, top_5_nm, date_only_str, recent_titles, daily_angle)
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
    bundle["lang_packs"] = {"en": en_pack, "gu": gu_res["pack"], "hi": hi_res["pack"]}
    bundle = enforce_english_digits(bundle)

    for rnd in range(1, MAX_AUDIT_FIX_ROUNDS + 1):
        pre_py_score, pre_py_failures = run_hard_python_gate(bundle, expected_counts, expected_names)
        print(f"🔎 Audit Round {rnd}/{MAX_AUDIT_FIX_ROUNDS} | Pre-Fix Python Gate: {pre_py_score}/100 | Failures: {len(pre_py_failures)}")

        audited = step3_chief_editor_audit_and_fix(bundle, raw_payload, pre_py_failures)
        if not audited:
            time.sleep(2)
            continue

        editor_score = int(audited.get("editor_score", 0))
        issues = audited.get("issues_found") or []

        post_py_score, post_py_failures = run_hard_python_gate(audited, expected_counts, expected_names)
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
# 8. DYNAMIC BAR CHARTS
# ==========================================
def generate_quickchart_bar_url(stocks, title_text, metric_key, label_text, bar_color):
    if not stocks:
        return ""
    labels = [s["name"][:14] for s in stocks]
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
# 9. GOOGLE NEWS & ALL-GREEN SCORECARD HTML BUILDER
# ==========================================
def render_comparison_table_html(top_5_green, top_5_q, top_5_y):
    rows_html = ""
    combined = (
        [(s, "ALL-GREEN 🟢") for s in top_5_green]
        + [(s, "Quarterly") for s in top_5_q]
        + [(s, "Annual") for s in top_5_y]
    )
    for idx, (s, cat) in enumerate(combined, 1):
        is_g = "ALL-GREEN" in cat
        bg = "#f0fdf4" if is_g else ("#f8fafc" if idx % 2 == 0 else "#ffffff")
        cat_col = "#15803d" if is_g else "#475569"
        rows_html += f"""
        <tr style="background:{bg}; border-bottom:1px solid #e2e8f0;">
          <td style="padding:8px 6px; font-weight:700; color:#0f172a;">{idx}. {html.escape(s['name'])}</td>
          <td style="padding:8px 6px; font-weight:700; color:{cat_col};">{cat}</td>
          <td style="padding:8px 6px; text-align:right; font-weight:600;">₹{fmt_num(s['price'], 2)}</td>
          <td style="padding:8px 6px; text-align:right;">{s['pe']} / {s['pb']}</td>
          <td style="padding:8px 6px; text-align:right; font-weight:700; color:#0f766e;">{s['de_ratio']}</td>
          <td style="padding:8px 6px; text-align:right; font-weight:600;">{s['roe']}%</td>
          <td style="padding:8px 6px; text-align:right; font-weight:700; color:#1d4ed8;">{fmt_pct(s['q_np_growth'])}</td>
          <td style="padding:8px 6px; text-align:right;">{s['promoter_holding']}%</td>
        </tr>
        """
    return f"""
    <div style="width:100%; overflow-x:auto; margin:16px 0 22px 0; border:1px solid #cbd5e1; border-radius:10px;">
      <table style="width:100%; border-collapse:collapse; font-size:13px; min-width:640px;">
        <thead>
          <tr style="background:#0f172a; color:#ffffff; text-align:left;">
            <th style="padding:9px 6px;">Company</th>
            <th style="padding:9px 6px;">Screen</th>
            <th style="padding:9px 6px; text-align:right;">CMP</th>
            <th style="padding:9px 6px; text-align:right;">P/E / P/B</th>
            <th style="padding:9px 6px; text-align:right;">D/E</th>
            <th style="padding:9px 6px; text-align:right;">ROE</th>
            <th style="padding:9px 6px; text-align:right;">Qtr PAT YoY</th>
            <th style="padding:9px 6px; text-align:right;">Promoter</th>
          </tr>
        </thead>
        <tbody>{rows_html}</tbody>
      </table>
    </div>
    """


def render_all_green_cards_html(stocks, notes_list, lang_code, use_semantic_h=True):
    """તમારા ટૂલ જેવું જ બધા 🟢 ગ્રીન બટન સાથેનું All-Green Fundamental Scorecard."""
    if not stocks:
        return ""
    h_tag = "h3" if use_semantic_h else "div"
    tmap = {
        "en": {
            "biz": "Business & Sector",
            "fin": "Financial Results",
            "pe_ok": "P/E below 30",
            "roe_ok": "ROE 15%+",
            "eps_ok": "EPS ₹15+",
            "pb_ok": "P/B below 6",
            "de_ok": "Debt/Equity below 0.5",
            "prom_ok": "Promoter Holding 50%+",
            "div_ok": "Dividend Yield",
            "fv_ok": "Face Value",
            "legend": "Indicator: 🟢 Favorable / Passed All Fundamental Checks (Zero Red Flags)",
        },
        "gu": {
            "biz": "બિઝનેસ અને સેક્ટર",
            "fin": "નાણાકીય પરિણામ",
            "pe_ok": "P/E 30 થી નીચે",
            "roe_ok": "ROE 15%+",
            "eps_ok": "EPS ₹15+",
            "pb_ok": "P/B 6 થી નીચે",
            "de_ok": "Debt/Equity 0.5 થી નીચે",
            "prom_ok": "પ્રમોટર હોલ્ડિંગ 50%+",
            "div_ok": "ડિવિડન્ડ યીલ્ડ",
            "fv_ok": "ફેસ વેલ્યુ",
            "legend": "નિશાન: 🟢 સારું / અનુકૂળ (તમામ ફંડામેન્ટલ પેરામીટર ગ્રીન પાસ)",
        },
        "hi": {
            "biz": "बिजनेस और सेक्टर",
            "fin": "वित्तीय परिणाम",
            "pe_ok": "P/E 30 से नीचे",
            "roe_ok": "ROE 15%+",
            "eps_ok": "EPS ₹15+",
            "pb_ok": "P/B 6 से नीचे",
            "de_ok": "Debt/Equity 0.5 से नीचे",
            "prom_ok": "प्रमोटर होल्डिंग 50%+",
            "div_ok": "डिविडेंड यील्ड",
            "fv_ok": "फेस वैल्यू",
            "legend": "संकेत: 🟢 अनुकूल / मजबूत (सभी फंडामेंटल पैरामीटर ग्रीन पास)",
        },
    }
    t = tmap[lang_code]
    out = ""
    for idx, s in enumerate(stocks, 1):
        note_txt = ""
        if idx - 1 < len(notes_list):
            item = notes_list[idx - 1]
            note_txt = item.get("analysis", "") if isinstance(item, dict) else str(item)

        esc_n = html.escape(s["name"])
        sym_badge = f" [{html.escape(s['symbol'])}]" if s.get("symbol") else ""
        esc_sec = html.escape(s["sector"])
        esc_about = html.escape(s["about_short"][:190]) if s.get("about_short") else ""
        cap_desc = f"{s['cap_label']} (₹20,000 Cr+)" if s["mkt_cap"] >= 20000 else (f"{s['cap_label']} (₹5,000 Cr+)" if s["mkt_cap"] >= 5000 else s["cap_label"])

        out += f"""
        <section style="background:#ffffff; border:1px solid #86efac; border-top:4px solid #16a34a; border-radius:10px; padding:16px 18px; margin-bottom:20px; box-shadow:0 2px 10px rgba(22,163,74,0.06);">
          <{h_tag} style="margin:0 0 8px 0; font-size:17.5px; font-weight:800; color:#0f172a; border-bottom:2px solid #0284c7; padding-bottom:8px;">
            {idx}. {esc_n}{sym_badge} <span style="font-size:14px; font-weight:700; color:#15803d;">(CMP: ₹{fmt_num(s['price'], 2)} | 52W High: ₹{fmt_num(s['high_52w'], 2)})</span>
          </{h_tag}>
          <ul style="margin:10px 0 12px 0; padding-left:18px; font-size:14.2px; line-height:1.85; color:#1e293b;">
            <li><strong>{t['biz']}:</strong> {esc_sec}{(' — ' + esc_about) if esc_about else ''}</li>
            <li><strong>{t['fin']} ({html.escape(s['q_period'])}):</strong> Revenue: ₹{fmt_num(s['q_rev_curr'], 1)} Cr ({fmt_pct(s['q_rev_growth'])} 🟢) | EBITDA: ₹{fmt_num(s['q_ebitda_curr'], 1)} Cr ({fmt_pct(s['q_ebitda_growth'])} 🟢) | Net Profit: ₹{fmt_num(s['q_np_curr'], 1)} Cr ({fmt_pct(s['q_np_growth'])} 🟢) | Annual Profit Growth ({html.escape(s['fy_period'])}): {fmt_pct(s['y_np_growth'])} 🟢</li>
            <li><strong>Mkt Cap:</strong> ₹{fmt_num(s['mkt_cap'], 0)} Cr — {html.escape(cap_desc)} 🟢</li>
            <li><strong>P/E Ratio (TTM):</strong> {s['pe']} — {t['pe_ok']} 🟢</li>
            <li><strong>ROE:</strong> {s['roe']}% — {t['roe_ok']} 🟢</li>
            <li><strong>EPS (TTM):</strong> ₹{s['eps']} — {t['eps_ok']} 🟢</li>
            <li><strong>P/B Ratio:</strong> {s['pb']} | <strong>Book Value:</strong> ₹{s['book_value']} — {t['pb_ok']} 🟢</li>
            <li><strong>Debt to Equity:</strong> {s['de_ratio']} — {t['de_ok']} 🟢</li>
            <li><strong>Promoter Holding:</strong> {s['promoter_holding']}% — {t['prom_ok']} 🟢</li>
            <li><strong>Div Yield:</strong> {s['div_yield']}% — {t['div_ok']} {s['div_yield']}% 🟢</li>
            <li><strong>Face Value:</strong> ₹{s['face_value']} — {t['fv_ok']} ₹{s['face_value']} 🟢</li>
          </ul>
          <p style="margin:0; font-size:14.8px; line-height:1.8; color:#1e293b; background:#f0fdf4; padding:11px 14px; border-radius:8px; border-left:3px solid #16a34a;">
            {html.escape(note_txt)}
          </p>
        </section>
        """

    out += f"""
    <div style="font-size:12.5px; color:#166534; background:#f0fdf4; border:1px solid #bbf7d0; border-radius:8px; padding:9px 14px; margin-bottom:20px; text-align:center;">
      {html.escape(t['legend'])}
    </div>
    """
    return out


def render_stock_cards_with_notes(stocks, notes_list, start_num=1, is_bonus=False, use_semantic_h=True):
    out = ""
    h_tag = "h3" if use_semantic_h else "div"
    for idx, s in enumerate(stocks):
        num = start_num + idx
        note_txt = ""
        if idx < len(notes_list):
            item = notes_list[idx]
            note_txt = item.get("analysis", "") if isinstance(item, dict) else str(item)

        esc_n = html.escape(s["name"])
        sym_badge = f" [{html.escape(s['symbol'])}]" if s.get("symbol") else ""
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
          <{h_tag} style="margin:0 0 6px 0; font-size:17px; font-weight:700; color:#0f172a;">
            {num}. {esc_n}{sym_badge} <span style="font-size:13px; color:#64748b; font-weight:600;">({esc_cap} | {esc_sec})</span>
          </{h_tag}>
          <div style="font-size:12px; color:#64748b; margin-bottom:10px;">
            Verified Periods: Quarter ({html.escape(s['q_period'])}) &nbsp;|&nbsp; Annual ({html.escape(s['fy_period'])})
          </div>
          <div style="width:100%; overflow-x:auto; margin-bottom:12px;">
            <table style="width:100%; border-collapse:collapse; font-size:13px;">
              <tbody>
                <tr style="border-bottom:1px solid #e2e8f0;">
                  <td style="padding:7px 5px; color:#64748b;">CMP / 52W High</td><td style="padding:7px 5px; text-align:right; font-weight:700; color:#0f172a;">₹{fmt_num(s['price'], 2)} / ₹{fmt_num(s['high_52w'], 2)}</td>
                  <td style="padding:7px 5px; color:#64748b; border-left:1px solid #e2e8f0;">Market Cap</td><td style="padding:7px 5px; text-align:right; font-weight:600;">₹{fmt_num(s['mkt_cap'], 1)} Cr</td>
                </tr>
                <tr style="border-bottom:1px solid #e2e8f0; background:#f8fafc;">
                  <td style="padding:7px 5px; color:#64748b;">P/E vs Ind P/E</td><td style="padding:7px 5px; text-align:right; font-weight:600;">{s['pe']} vs {ind_pe_str}</td>
                  <td style="padding:7px 5px; color:#64748b; border-left:1px solid #e2e8f0;">ROE / ROCE / D/E</td><td style="padding:7px 5px; text-align:right; font-weight:700; color:#0f766e;">{s['roe']}% / {s['roce']}% / {s['de_ratio']}</td>
                </tr>
                <tr style="border-bottom:1px solid #e2e8f0;">
                  <td style="padding:7px 5px; color:#64748b;">Qtr Rev / EBITDA</td><td style="padding:7px 5px; text-align:right; font-weight:600;">₹{fmt_num(s['q_rev_curr'], 1)} Cr ({q_rev_g}) / {q_eb_g}</td>
                  <td style="padding:7px 5px; color:#64748b; border-left:1px solid #e2e8f0;">Qtr PAT / Annual</td><td style="padding:7px 5px; text-align:right; font-weight:700; color:#1d4ed8;">₹{fmt_num(s['q_np_curr'], 1)} Cr ({q_np_g}) / {y_np_g}</td>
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


def render_language_mega_pane(
    lang_code, is_default, pack, top_5_green, top_5_q, top_5_y, top_5_nm,
    green_chart, q_chart, y_chart, nm_chart, snapshot_html, comp_table_html, date_only_str
):
    labels_map = {
        "en": {
            "summary": "Executive Summary",
            "toc": "In This Report",
            "highlights": "Key Screening Highlights",
            "table_title": f"At-a-Glance Comparison: All-Green & Low-Debt Leaders ({date_only_str})",
            "part_green": f"Part 1 (Featured): Top {len(top_5_green)} All-Green Best Fundamental Stocks (🟢 Zero Red Flags)",
            "part1": "Part 2: Top 5 Quarterly Best Result Stocks (Low Debt)",
            "part2": "Part 3: Top 5 Annual Profit Growth Leaders",
            "part3": "Part 4 (Bonus): 5 Low-Debt Stocks Trading Below 52-Week High",
            "method_title": "All-Green Screening Methodology & Data Verification",
            "method_body": f"Compiled on {date_only_str} from publicly disclosed exchange financial filings. All-Green stocks pass EVERY strict parameter: Positive Revenue, EBITDA, Quarterly & Annual Profit growth, P/E < 30, P/B < 6, ROE ≥ 15%, EPS ≥ ₹15, Debt-to-Equity < 0.5, Promoter Holding ≥ 50%, and positive Dividend Yield. Banks, NBFCs, and Insurance companies are excluded.",
            "faq": "Frequently Asked Questions (FAQs)",
        },
        "gu": {
            "summary": "મુખ્ય સારાંશ",
            "toc": "આ રિપોર્ટમાં શું છે?",
            "highlights": "આ રિપોર્ટની મુખ્ય બાબતો",
            "table_title": f"એક નજરે સરખામણી: ઓલ-ગ્રીન અને ઓછા દેવાવાળા શેર્સ ({date_only_str})",
            "part_green": f"ભાગ 1 (ખાસ): ટોપ {len(top_5_green)} ઓલ-ગ્રીન (🟢) બેસ્ટ ફંડામેન્ટલ સ્ટોક્સ (ઝીરો રેડ ફ્લેગ)",
            "part1": "ભાગ 2: ત્રિમાસિક (Quarterly) શ્રેષ્ઠ પરિણામ ધરાવતા ટોપ 5 શેર્સ",
            "part2": "ભાગ 3: વાર્ષિક (Annual) નફા વૃદ્ધિમાં અગ્રેસર ટોપ 5 શેર્સ",
            "part3": "ભાગ 4 (બોનસ): ઓછા દેવા છતાં 52-Week High થી નીચે ટ્રેડ થતા 5 શેર્સ",
            "method_title": "ઓલ-ગ્રીન ડેટા વેરિફિકેશન અને સ્ક્રીનિંગ પદ્ધતિ",
            "method_body": f"આ રિપોર્ટ {date_only_str} ના રોજ જાહેર ફાઈનાન્શિયલ ફાઈલિંગ્સના આધારે તૈયાર કર્યો છે. ઓલ-ગ્રીન (🟢) શેર્સમાં Revenue, EBITDA, ત્રિમાસિક અને વાર્ષિક નફો પોઝિટિવ, P/E < 30, P/B < 6, ROE ≥ 15%, EPS ≥ ₹15, Debt/Equity < 0.5, પ્રમોટર હોલ્ડિંગ ≥ 50% અને ડિવિડન્ડ યીલ્ડ > 0% ફરજિયાત રાખ્યું છે. બેંક અને NBFC બાકાત છે.",
            "faq": "રોકાણકારોના વારંવાર પૂછાતા પ્રશ્નો (FAQs)",
        },
        "hi": {
            "summary": "मुख्य सारांश",
            "toc": "इस रिपोर्ट के मुख्य हिस्से",
            "highlights": "इस रिपोर्ट की प्रमुख बातें",
            "table_title": f"एक नज़र में तुलना: ऑल-ग्रीन और कम कर्ज वाले शेयर ({date_only_str})",
            "part_green": f"भाग 1 (खास): टॉप {len(top_5_green)} ऑल-ग्रीन (🟢) बेस्ट फंडामेंटल स्टॉक्स (जीरो रेड फ्लैग)",
            "part1": "भाग 2: तिमाही (Quarterly) बेहतरीन नतीजों वाले टॉप 5 शेयर",
            "part2": "भाग 3: सालाना (Annual) मुनाफा वृद्धि में आगे टॉप 5 शेयर",
            "part3": "भाग 4 (बोनस): कम कर्ज के बावजूद 52-Week High से नीचे ट्रेड कर रहे 5 शेयर",
            "method_title": "ऑल-ग्रीन डेटा सत्यापन और स्क्रीनिंग नियम",
            "method_body": f"यह डेटा रिपोर्ट {date_only_str} को सार्वजनिक वित्तीय परिणामों के आधार पर तैयार की गई है। ऑल-ग्रीन (🟢) शेयरों के लिए पॉजिटिव Revenue, EBITDA, तिमाही और सालाना मुनाफा, P/E < 30, P/B < 6, ROE ≥ 15%, EPS ≥ ₹15, Debt/Equity < 0.5, प्रमोटर होल्डिंग ≥ 50% और पॉजिटिव डिविडेंड यील्ड अनिवार्य है। बैंक और NBFC बाहर रखे गए हैं।",
            "faq": "निवेशकों के अक्सर पूछे जाने वाले प्रश्न (FAQs)",
        },
    }
    lbl = labels_map[lang_code]
    disp = "block" if is_default else "none"
    hid = "" if is_default else ' hidden="hidden"'
    h2_tag = "h2" if is_default else "div"
    h3_tag = "h3" if is_default else "div"
    id_prefix = "" if is_default else f"{lang_code}-"

    hi_li = "".join(f"<li style='margin-bottom:8px; line-height:1.7;'>{html.escape(str(x))}</li>" for x in (pack.get("highlights") or []))

    green_cards = render_all_green_cards_html(top_5_green, pack.get("all_green_stock_notes") or [], lang_code, use_semantic_h=is_default)
    q_cards = render_stock_cards_with_notes(top_5_q, pack.get("q_stock_notes") or [], start_num=1, is_bonus=False, use_semantic_h=is_default)
    y_cards = render_stock_cards_with_notes(top_5_y, pack.get("y_stock_notes") or [], start_num=len(top_5_q) + 1, is_bonus=False, use_semantic_h=is_default)
    nm_cards = render_stock_cards_with_notes(top_5_nm, pack.get("nm_stock_notes") or [], start_num=1, is_bonus=True, use_semantic_h=is_default)

    sec_html = ""
    for sec in (pack.get("sections") or []):
        if sec.get("body"):
            sec_html += (
                f"<{h2_tag} style='font-size:19px; font-weight:800; color:#0f172a; margin:26px 0 10px 0; border-left:4px solid #1d4ed8; padding-left:10px;'>{html.escape(str(sec.get('heading', '')))}</{h2_tag}>"
                f"<p style='font-size:15.5px; line-height:1.85; color:#1e293b; margin-bottom:14px;'>{html.escape(str(sec.get('body', '')))}</p>"
            )

    faq_html = ""
    for fq in (pack.get("faqs") or []):
        if fq.get("q") and fq.get("a"):
            faq_html += (
                f"<div style='background:#f8fafc; border:1px solid #e2e8f0; border-radius:8px; padding:13px 15px; margin-bottom:11px;'>"
                f"<{h3_tag} style='margin:0 0 6px 0; font-size:15.5px; font-weight:700; color:#0f172a;'>Q: {html.escape(str(fq['q']))}</{h3_tag}>"
                f"<p style='margin:0; font-size:14.5px; line-height:1.7; color:#334155;'>{html.escape(str(fq['a']))}</p>"
                f"</div>"
            )

    green_chart_html = f'<div style="text-align:center; margin:12px 0 18px 0;"><img src="{green_chart}" alt="Top All-Green Fundamental Stocks ROE Chart ({date_only_str})" width="750" height="370" loading="lazy" style="max-width:100%; height:auto; border-radius:8px; border:1px solid #bbf7d0;" /></div>' if green_chart else ""
    q_chart_html = f'<div style="text-align:center; margin:12px 0 18px 0;"><img src="{q_chart}" alt="Top 5 Quarterly Profit Growth Chart ({date_only_str})" width="750" height="370" loading="lazy" style="max-width:100%; height:auto; border-radius:8px; border:1px solid #e2e8f0;" /></div>' if q_chart else ""
    y_chart_html = f'<div style="text-align:center; margin:12px 0 18px 0;"><img src="{y_chart}" alt="Top 5 Annual Profit Growth Chart ({date_only_str})" width="750" height="370" loading="lazy" style="max-width:100%; height:auto; border-radius:8px; border:1px solid #e2e8f0;" /></div>' if y_chart else ""
    nm_chart_html = f'<div style="text-align:center; margin:12px 0 18px 0;"><img src="{nm_chart}" alt="Low-Debt Stocks Below 52-Week High Chart ({date_only_str})" width="750" height="370" loading="lazy" style="max-width:100%; height:auto; border-radius:8px; border:1px solid #e2e8f0;" /></div>' if nm_chart else ""

    green_section_block = ""
    if top_5_green:
        green_section_block = f"""
      <{h2_tag} id="{id_prefix}part-all-green" style="font-size:19.5px; font-weight:800; color:#14532d; margin:26px 0 12px 0; background:#f0fdf4; padding:11px 14px; border-left:5px solid #16a34a; border-radius:6px;">
        {html.escape(lbl['part_green'])}
      </{h2_tag}>
      {green_chart_html}
      {green_cards}
        """

    toc_html = f"""
    <nav aria-label="Table of Contents" style="background:#f1f5f9; border:1px solid #cbd5e1; border-radius:8px; padding:12px 16px; margin-bottom:18px; font-size:14px;">
      <strong style="color:#0f172a;">{html.escape(lbl['toc'])}:</strong>
      <div style="display:flex; flex-wrap:wrap; gap:10px 16px; margin-top:6px;">
        <a href="#{id_prefix}comparison-table" style="color:#1d4ed8; text-decoration:none; font-weight:600;">1. Summary Table</a>
        {f'<a href="#{id_prefix}part-all-green" style="color:#15803d; text-decoration:none; font-weight:700;">2. Top {len(top_5_green)} All-Green 🟢</a>' if top_5_green else ''}
        <a href="#{id_prefix}part1-quarterly" style="color:#1d4ed8; text-decoration:none; font-weight:600;">3. Quarterly Top 5</a>
        <a href="#{id_prefix}part2-annual" style="color:#1d4ed8; text-decoration:none; font-weight:600;">4. Annual Top 5</a>
        <a href="#{id_prefix}part3-52w-bonus" style="color:#1d4ed8; text-decoration:none; font-weight:600;">5. Below 52W High</a>
        <a href="#{id_prefix}faqs-section" style="color:#1d4ed8; text-decoration:none; font-weight:600;">6. FAQs</a>
      </div>
    </nav>
    """

    return f"""
    <div class="mm-lang-pane" data-lang="{lang_code}" lang="{lang_code}" style="display:{disp};"{hid}>
      <p style="font-size:16px; line-height:1.85; color:#0f172a; background:#f8fafc; padding:15px 18px; border-radius:8px; border:1px solid #e2e8f0; border-left:4px solid #1d4ed8; margin-bottom:16px;">
        <strong>{html.escape(lbl['summary'])}:</strong> {html.escape(str(pack.get('lead', '')))}
      </p>

      {toc_html}

      <div style="background:#ffffff; border:1px solid #e2e8f0; border-left:4px solid #0f766e; border-radius:8px; padding:15px 18px; margin-bottom:20px;">
        <{h2_tag} style="margin:0 0 10px 0; font-size:18px; font-weight:800; color:#0f172a;">{html.escape(lbl['highlights'])}</{h2_tag}>
        <ul style="margin:0; padding-left:20px; font-size:15px; color:#1e293b;">{hi_li}</ul>
      </div>

      <{h2_tag} id="{id_prefix}comparison-table" style="font-size:18.5px; font-weight:800; color:#0f172a; margin:22px 0 8px 0;">
        {html.escape(lbl['table_title'])}
      </{h2_tag}>
      {comp_table_html}

      {snapshot_html}

      {green_section_block}

      <{h2_tag} id="{id_prefix}part1-quarterly" style="font-size:19px; font-weight:800; color:#0f172a; margin:26px 0 12px 0; background:#f8fafc; padding:10px 14px; border-left:4px solid #1d4ed8; border-radius:6px;">
        {html.escape(lbl['part1'])}
      </{h2_tag}>
      {q_chart_html}
      {q_cards}

      <{h2_tag} id="{id_prefix}part2-annual" style="font-size:19px; font-weight:800; color:#0f172a; margin:28px 0 12px 0; background:#f8fafc; padding:10px 14px; border-left:4px solid #0f766e; border-radius:6px;">
        {html.escape(lbl['part2'])}
      </{h2_tag}>
      {y_chart_html}
      {y_cards}

      <{h2_tag} id="{id_prefix}part3-52w-bonus" style="font-size:19px; font-weight:800; color:#0f172a; margin:28px 0 12px 0; background:#f8fafc; padding:10px 14px; border-left:4px solid #d97706; border-radius:6px;">
        {html.escape(lbl['part3'])}
      </{h2_tag}>
      {nm_chart_html}
      {nm_cards}

      {sec_html}

      <div style="background:#f8fafc; border:1px solid #cbd5e1; border-radius:8px; padding:14px 16px; margin:22px 0;">
        <{h3_tag} style="margin:0 0 6px 0; font-size:15.5px; font-weight:800; color:#0f172a;">{html.escape(lbl['method_title'])}</{h3_tag}>
        <p style="margin:0; font-size:14px; line-height:1.7; color:#334155;">{html.escape(lbl['method_body'])}</p>
      </div>

      <div id="{id_prefix}faqs-section" style="margin:24px 0;">
        <{h2_tag} style="font-size:19px; font-weight:800; color:#0f172a; margin-bottom:12px; border-left:4px solid #0f766e; padding-left:10px;">{html.escape(lbl['faq'])}</{h2_tag}>
        {faq_html}
      </div>
    </div>
    """


def build_complete_single_article_html(
    verified_data, top_5_green, top_5_q, top_5_y, top_5_nm,
    green_chart, q_chart, y_chart, nm_chart, related_posts, date_only_str
):
    ist_now = get_ist_now()
    iso_date = ist_now.isoformat(timespec="seconds")
    display_time = ist_now.strftime("%B %d, %Y, %I:%M %p IST")

    post_title = verified_data["seo_title"]
    meta_desc = verified_data.get("meta_description") or (verified_data["lang_packs"]["en"].get("lead", ""))[:154]
    uid = hashlib.md5(f"{post_title}|{iso_date}".encode("utf-8")).hexdigest()[:8]

    hero_placeholder = "__MM_THUMB_URL__"

    slides = ""
    slide_items = ([(s, "ALL-GREEN 🟢") for s in top_5_green] + [(s, "QUARTERLY") for s in top_5_q] + [(s, "ANNUAL") for s in top_5_y])
    for idx, (s, tag_lbl) in enumerate(slide_items, 1):
        top_border = "#22c55e" if "ALL-GREEN" in tag_lbl else "#facc15"
        slides += f"""
        <div style="min-width:225px; background:#0f172a; color:#ffffff; border-radius:10px; padding:14px; scroll-snap-align:start; border-top:3px solid {top_border};">
          <div style="font-size:11px; color:{top_border}; font-weight:700; letter-spacing:0.4px;">#{idx} • {tag_lbl} • {html.escape(s['cap_label']).upper()}</div>
          <div style="margin:6px 0 8px 0; font-size:15.5px; font-weight:800; color:#ffffff;">{html.escape(s['name'])}</div>
          <div style="font-size:13px; color:#cbd5e1; line-height:1.6;">
            CMP: <strong style="color:#ffffff;">₹{fmt_num(s['price'], 2)}</strong> | P/E: {s['pe']} | P/B: {s['pb']}<br/>
            Q-PAT: <strong style="color:#4ade80;">{fmt_pct(s['q_np_growth'])}</strong> | ROE: {s['roe']}%<br/>
            D/E: <strong style="color:#38bdf8;">{s['de_ratio']}</strong> | Prom: {s['promoter_holding']}%
          </div>
        </div>
        """
    snapshot_html = f"""
    <div style="display:flex; gap:12px; overflow-x:auto; padding:6px 2px 16px 2px; margin-bottom:10px; scroll-snap-type:x mandatory;">
      {slides}
    </div>
    """

    comp_table_html = render_comparison_table_html(top_5_green, top_5_q, top_5_y)

    lp = verified_data["lang_packs"]
    pane_en = render_language_mega_pane("en", True, lp["en"], top_5_green, top_5_q, top_5_y, top_5_nm, green_chart, q_chart, y_chart, nm_chart, snapshot_html, comp_table_html, date_only_str)
    pane_gu = render_language_mega_pane("gu", False, lp["gu"], top_5_green, top_5_q, top_5_y, top_5_nm, green_chart, q_chart, y_chart, nm_chart, snapshot_html, comp_table_html, date_only_str)
    pane_hi = render_language_mega_pane("hi", False, lp["hi"], top_5_green, top_5_q, top_5_y, top_5_nm, green_chart, q_chart, y_chart, nm_chart, snapshot_html, comp_table_html, date_only_str)

    esc_title_attr = html.escape(post_title, quote=True)
    esc_title_txt = html.escape(post_title)

    rel_li = ""
    for rp in (related_posts or [])[:4]:
        rp_url = normalize_marketmunafa_url(rp.get("url", ""))
        if rp_url and rp.get("title"):
            rel_li += f"<li style='margin-bottom:7px;'><a href='{html.escape(rp_url, quote=True)}' style='color:#1d4ed8; font-weight:600; text-decoration:none;'>{html.escape(rp['title'])}</a></li>"

    internal_links = f"""
    <div style="background:#f8fafc; border:1px solid #cbd5e1; border-radius:8px; padding:15px 18px; margin:22px 0; font-size:14.5px; color:#0f172a;">
      <strong>Also Read on Market Munafa</strong>
      <ul style="margin:8px 0 0 0; padding-left:20px; line-height:1.75;">
        {rel_li}
        <li style="margin-bottom:6px;"><a href="{BLOG_BASE_URL}/tools.html#research" style="color:#0f766e; font-weight:700; text-decoration:none;">Free Stock Research Tool &amp; Live Fundamental Data</a></li>
        <li><a href="{BLOG_BASE_URL}/tools.html" style="color:#1d4ed8; font-weight:600; text-decoration:none;">Fundamental Scorecard, Stock Average, Pivot Point &amp; SIP Calculators</a></li>
      </ul>
    </div>
    """

    keyword_list = list(dict.fromkeys(
        [s["name"] for s in (top_5_green[:3] + top_5_q[:2] + top_5_y[:2])]
        + ["Best Fundamental Stocks India", "All Green Fundamental Stocks", "Low Debt Stocks India", "High ROE Low PE Stocks", "Quarterly Results India"]
    ))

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
                "inLanguage": "en-IN",
                "isAccessibleForFree": True,
                "keywords": ", ".join(keyword_list),
                "image": {
                    "@type": "ImageObject",
                    "url": hero_placeholder,
                    "width": 1280,
                    "height": 720,
                },
                "datePublished": iso_date,
                "dateModified": iso_date,
                "author": {
                    "@type": "Person",
                    "name": AUTHOR_NAME,
                    "url": f"{BLOG_BASE_URL}/about.html",
                    "jobTitle": "Founder & Financial Editor, Market Munafa",
                },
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
        <img src="{hero_placeholder}" alt="{esc_title_attr}" title="{esc_title_attr}" width="1280" height="720" loading="eager" fetchpriority="high" style="width:100%; height:auto; border-radius:12px; box-shadow:0 4px 16px rgba(15,23,42,0.12);" />
        <figcaption style="font-size: 12.5px; color: #64748b; margin-top: 6px;">{esc_title_txt} | Market Munafa</figcaption>
      </figure>

      <div style="font-size: 13px; color: #64748b; text-align: center; margin-bottom: 14px;">
        Published: <time datetime="{iso_date}">{display_time}</time> &nbsp;|&nbsp; By <a href="{BLOG_BASE_URL}/about.html" style="color:#0f172a; font-weight:600; text-decoration:none;">{html.escape(AUTHOR_NAME)}</a> (Market Munafa Desk)
      </div>

      <div class="mm-langbar">
        <button type="button" class="mm-lbtn active" onclick="mmSwitchTop10Lang('{uid}','en',this)">English</button>
        <button type="button" class="mm-lbtn" onclick="mmSwitchTop10Lang('{uid}','gu',this)">ગુજરાતી</button>
        <button type="button" class="mm-lbtn" onclick="mmSwitchTop10Lang('{uid}','hi',this)">हिन्दी</button>
      </div>

      {pane_en}
      {pane_gu}
      {pane_hi}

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
        <strong>Disclaimer:</strong> This fundamental data compilation on Market Munafa is prepared strictly from publicly disclosed financial results and balance sheet ratios for educational and informational purposes only. It is not SEBI-registered investment advice; please consult a SEBI-registered financial advisor before making any investment decision.
      </p>
    </article>
    """
    return full_html, meta_desc


def ensure_unique_title(proposed_title, recent_titles, top_5_green, top_5_q, top_5_y, date_only_str):
    existing_norms = [" ".join(re.findall(r"[a-z0-9]+", t.lower())) for t in recent_titles if t]

    def _is_sim(cand):
        cn = " ".join(re.findall(r"[a-z0-9]+", cand.lower()))
        return any(en and difflib.SequenceMatcher(None, cn, en).ratio() >= 0.58 for en in existing_norms)

    cleaned = clean_md(proposed_title)
    if cleaned and 42 <= len(cleaned) <= 95 and not _is_sim(cleaned):
        return cleaned

    primary = top_5_green if top_5_green else top_5_q
    s1 = primary[0]["name"] if len(primary) > 0 else "Low-Debt Leaders"
    s2 = primary[1]["name"] if len(primary) > 1 else (top_5_q[0]["name"] if top_5_q else "High ROE Stocks")
    s3 = top_5_y[0]["name"] if len(top_5_y) > 0 else "Profit Compounders"

    candidates = [
        f"Top 5 All-Green Fundamental Stocks ({date_only_str}): {s1}, {s2} & {s3} Lead",
        f"{s1}, {s2} Pass All Fundamental Checks in Low-Debt Screen ({date_only_str})",
        f"Zero-Red-Flag High-ROE Stocks ({date_only_str}): {s1}, {s2} & Quarterly Leaders",
        f"Best Fundamental Low-Debt Stocks ({date_only_str}): {s1}, {s3} Top Data Screen",
        f"All-Green Balance Sheet & PAT Growth Leaders ({date_only_str}): {s1}, {s2}",
        f"{s1} & {s2} Lead India's All-Green Low-P/E, High-ROE Stock Screen ({date_only_str})",
        f"Fundamental Scorecard ({date_only_str}): {s1}, {s2} & Low-Debt Earnings Stars",
    ]
    day_offset = get_ist_now().timetuple().tm_yday % len(candidates)
    rotated = candidates[day_offset:] + candidates[:day_offset]
    for cand in rotated:
        if not _is_sim(cand):
            return cand[:95]
    return f"{s1}, {s2} Lead All-Green Fundamental Screen — {get_ist_now().strftime('%d %b %Y')}"[:95]


# ==========================================
# 10. MAIN EXECUTION
# ==========================================
def main():
    init_db()
    ist_now = get_ist_now()
    date_only_str = ist_now.strftime("%d %b %Y")
    today_key = f"{ist_now.strftime('%Y-%m-%d')}|top10_debtfree_single_article"
    daily_angle = DAILY_EDITORIAL_ANGLES[ist_now.timetuple().tm_yday % len(DAILY_EDITORIAL_ANGLES)]

    print(f"🌐 Active Canonical Domain: {BLOG_BASE_URL}")
    print(f"⏱️ Gemini Quota Remaining Today: {GEMINI_LIMITER.remaining_today()}/{GEMINI_MAX_PER_DAY} (Cap: {GEMINI_MAX_PER_MINUTE}/min)")

    if is_posted_today(today_key):
        print(f"⏭️ આજનો ({date_only_str}) Top 10 All-Green આર્ટિકલ પહેલેથી પબ્લિશ થઈ ચૂક્યો છે — ડુપ્લીકેટ ટાળવા સ્કિપ કર્યું.")
        return

    if not GEMINI_LIMITER.can_call():
        print(f"🛑 Daily Gemini limit ({GEMINI_MAX_PER_DAY}/day) reached. Stopping cleanly.")
        return

    recent_posts = fetch_existing_posts(limit=50) or []
    recent_titles = list(dict.fromkeys(
        [p.get("title", "").strip() for p in recent_posts if p.get("title")] + get_recent_db_titles(limit=30)
    ))

    print("🔍 1. Top 5 All-Green (🟢) અને Low-Debt સ્ટોક્સનું લાઈવ સ્કેનિંગ શરૂ...")
    top_5_green, top_5_q, top_5_y, top_5_nm = scan_best_stocks()

    if not top_5_green and not top_5_q and not top_5_y:
        print("⚠️ હાલ કડક ફિલ્ટર મુજબના શેર્સ મળ્યા નથી.")
        return

    print(f"✅ {len(top_5_green)} All-Green (🟢), {len(top_5_q)} Quarterly, {len(top_5_y)} Annual, અને {len(top_5_nm)} Bonus શેર્સ મળ્યા. કડક 200/200 વેરિફિકેશન શરૂ...")
    try:
        verified = generate_and_verify_200_mega_article(
            top_5_green, top_5_q, top_5_y, top_5_nm, date_only_str, recent_titles, daily_angle
        )
    except DailyGeminiQuotaExhausted as qe:
        print(f"🛑 {qe}")
        return

    if not verified:
        print("🚫 200/200 સ્કોર પાસ ન થવાથી આર્ટિકલ પબ્લિશ કર્યો નથી.")
        return

    final_title = ensure_unique_title(verified["seo_title"], recent_titles, top_5_green, top_5_q, top_5_y, date_only_str)
    verified["seo_title"] = final_title

    print("🎨 2. અલગ સ્ટુડિયો થીમ સાથે ઓટો-થમ્બનેલ અને 4 બાર-ચાર્ટ બની રહ્યા છે...")
    theme_idx = get_total_posted_count()
    slug_id = hashlib.md5(f"{today_key}|{final_title}".encode()).hexdigest()[:10]
    lead_src = top_5_green[:3] if top_5_green else (top_5_q[:2] + top_5_y[:1])
    lead_names = " | ".join(s["name"][:12] for s in lead_src)

    local_thumb_path = create_local_unique_thumbnail(
        main_label="TOP 5 ALL-GREEN" if top_5_green else "TOP 10 LOW-DEBT",
        thumb_headline=verified.get("thumb_headline", "BEST FUNDAMENTAL STOCKS SCREEN"),
        badge_text="ALL-GREEN FUNDAMENTALS",
        sub_info=f"FEATURING: {lead_names}",
        slug_id=slug_id,
        theme_index=theme_idx,
    )

    green_chart = generate_quickchart_bar_url(top_5_green, "Top All-Green Fundamental Stocks: ROE (%)", "roe", "ROE (%)", "#16a34a")
    q_chart = generate_quickchart_bar_url(top_5_q, "Top 5 Quarterly Profit Growth (%)", "q_np_growth", "Quarterly Growth (%)", "#1d4ed8")
    y_chart = generate_quickchart_bar_url(top_5_y, "Top 5 Annual Profit Growth (%)", "y_np_growth", "Annual Growth (%)", "#0f766e")
    nm_chart = generate_quickchart_bar_url(top_5_nm, "Bonus 5 Low-Debt Stocks: Below 52W High (%)", "pct_below_high", "Below 52W High (%)", "#d97706")

    full_html, meta_desc = build_complete_single_article_html(
        verified, top_5_green, top_5_q, top_5_y, top_5_nm,
        green_chart, q_chart, y_chart, nm_chart, recent_posts, date_only_str
    )

    print("🚀 3. marketmunafa.com પર સંપૂર્ણ 3-ભાષાની પોસ્ટ પબ્લિશ થઈ રહી છે...")
    labels = ["TOP 5 ALL GREEN STOCKS", "TOP 10 STOCKS", "DEBT FREE 10 STOCKS", "STOCKS RESULT"]
    live_url = publish_to_website(
        title=final_title,
        article_html=full_html,
        labels=labels,
        meta_desc=meta_desc,
        thumb_url="",
        local_thumb_path=local_thumb_path,
    )
    if live_url:
        final_live_url = normalize_marketmunafa_url(live_url)
        if "workers.dev" in str(live_url).lower():
            print(f"⚠️ Warning: web_publisher returned workers.dev URL ({live_url}). Check web_publisher.py!")
        save_posted_record(today_key, final_title, final_live_url)
        print(f"✅ Published 1 Complete 200/200 Verified Article on marketmunafa.com: {final_live_url}")


if __name__ == "__main__":
    main()
