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

from web_publisher import fetch_existing_posts, publish_multilingual_to_website

# ==========================================
# 1. CONFIGURATION & CREDENTIALS
# ==========================================
IST_TZ = timezone(timedelta(hours=5, minutes=30))

BLOG_BASE_URL = CANONICAL_DOMAIN
SITE_LOGO_URL = os.environ.get("SITE_LOGO_URL", f"{BLOG_BASE_URL}/logo.png").strip('"\' ')
AUTHOR_NAME = os.environ.get("AUTHOR_NAME", "Sachin Patel").strip('"\' ')
USE_CLEAN_URLS = os.environ.get("CLEAN_POST_URLS", "1").strip().lower() not in ("0", "false", "no")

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
DRAFT_CACHE_FILE = os.environ.get("TOP10_DRAFT_CACHE", ".top10_draft_cache.json")

THUMBNAIL_DIR = "thumbnails"
os.makedirs(THUMBNAIL_DIR, exist_ok=True)
AUTHOR_PHOTO_CANDIDATES = [
    "author_photo.png",
    "1001185905_2.png",
    "author.png",
    "1001185905.png",
    "author.jpg",
]

REQUIRED_TOTAL_SCORE = 200
MAX_AUDIT_FIX_ROUNDS = 4
MIN_ENGLISH_WORDS = 560
DB_PATH = os.environ.get("DEBTFREE_DB_PATH", "debtfree_seen.sqlite3")

ALL_SUPPORTED_LANGS = ("en", "gu", "hi", "ta", "te")
_env_langs = [x.strip().lower() for x in os.environ.get("PUBLISH_LANGS", "en,gu,hi,ta,te").split(",") if x.strip()]
ACTIVE_LANGS = tuple(lc for lc in ALL_SUPPORTED_LANGS if lc in _env_langs) or ALL_SUPPORTED_LANGS
if "en" not in ACTIVE_LANGS:
    ACTIVE_LANGS = ("en",) + ACTIVE_LANGS

SCRIPT_RANGES = {
    "gu": r"\u0A80-\u0AFF",
    "hi": r"\u0900-\u097F",
    "ta": r"\u0B80-\u0BFF",
    "te": r"\u0C00-\u0C7F",
}

# ભારતીય ભાષાઓના સ્ક્રિપ્ટ-રેશિયો ચેકમાં સ્ટાન્ડર્ડ ફાઈનાન્સ શબ્દોને ખોટી ભૂલ ન ગણવા માટે
ALLOWED_MARKET_LATIN_RE = re.compile(
    r"\b(nse|bse|sebi|pat|ebitda|ebit|pbt|yoy|qoq|roe|roce|eps|cmp|pe|pb|fv|ttm|bps|opm|npm|"
    r"fy\d{2}|q1|q2|q3|q4|h1|h2|9m|cr|rs|inr|usd|mn|bn|ist|div|yield|book|value|debt|equity|"
    r"free|low|high|large|mid|small|cap|all|green|red|flag|scorecard|fundamental|fundamentals|"
    r"promoter|holding|quarterly|annual|results?|profit|revenue|margin|ratio|ratios|stock|stocks|"
    r"market|share|price|nbfc|nbfcs|bank|banks|52w|week|faq|faqs|limited|ltd|india|industries|"
    r"infra|infrastructure|enterprises|technologies|solutions|systems|power|energy|pharma|"
    r"chemicals|steel|motors|jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec|top|bonus)\b",
    flags=re.I,
)

EXCLUDED_DEBT_SECTORS = [
    "bank", "banking", "nbfc", "finance", "financial services",
    "housing finance", "microfinance", "insurance", "brokerage",
]

BAD_NEWS_KEYWORDS = [
    "fraud", "scam", "sebi ban", "sebi action", "ed raid", "income tax raid",
    "default", "bankruptcy", "insolvency", "nclt", "arrest", "penalty",
    "pledge", "crash", "downgrade", "fir ", "investigation", "delist", "raid",
]

BANNED_AI_AND_POLICY_PHRASES = [
    "delve into", "tapestry", "in conclusion", "in summary", "game-changer", "testament to",
    "ever-evolving", "rollercoaster", "pivotal moment", "underscores the importance",
    "in a significant development", "in a major development", "further cementing",
    "marks a major milestone", "marks a significant milestone", "serving as a catalyst",
    "as the company moves forward", "looking ahead,", "poised to benefit",
    "bolsters the company's", "reinforcing its footprint", "steady operational visibility",
    "double-edged sword", "landscape of", "in today's fast-paced", "it is worth noting",
    "it is crucial to note", "paving the way", "all eyes are on", "only time will tell",
    "market participants tracking the counter", "remains to be seen",
    "guaranteed return", "guaranteed profit", "sure shot multibagger",
    "strong buy recommendation", "buy now", "sell now", "must buy", "should buy",
    "target price", "price target", "multibagger", "will surge", "will rally",
    "workers.dev",
    "ટાર્ગેટ પ્રાઇસ", "શેર વધશે", "મલ્ટીબેગર", "ખરીદી કરો",
    "टारगेट प्राइस", "शेयर भागेगा", "मल्टीबैगर", "खरीदारी करें",
    "विकास ऑर्डर", "बाजार आदेश", "यह ध्यान देने योग्य है", "निष्कर्ष के तौर पर",
    "इस काउंटर पर नजर रखने वाले", "तार्किक चुनौती",
    "અંતમાં કહીએ તો", "એ નોંધવું મહત્વપૂર્ણ છે", "ગેરંટીડ નફો",
    "આ કાઉન્ટર પર નજર રાખતા", "બૌર્સીસ", "formal ઘોષણા",
    "முடிவாக கூறினால்", "குறிப்பிடத்தக்கது என்னவென்றால்",
    "ముగింపులో", "గమనించదగిన విషయం ఏమిటంటే",
]

AUTO_REPLACE_CLICHES = [
    (r"\btestament to\b", "reflection of"),
    (r"\bpaving the way for\b", "opening room for"),
    (r"\bgame-changer\b", "key catalyst"),
    (r"\bdelve into\b", "look at"),
    (r"\bin a significant development,?\s*", ""),
    (r"\bin a major development,?\s*", ""),
    (r"\bit is worth noting that\b", ""),
    (r"\bit is crucial to note that\b", ""),
    (r"\bin conclusion,?\s*", ""),
    (r"\bin summary,?\s*", ""),
    (r"\blooking ahead,?\s*", ""),
    (r"\ball eyes are on\b", "investors are watching"),
    (r"\bonly time will tell\b", "upcoming quarters will clarify"),
    (r"\blandscape of\b", "sector of"),
]

ARABIC_URDU_RE = re.compile(r"[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF\uFB50-\uFDFF\uFE70-\uFEFF]")
UNSUPPORTED_SCRIPT_RE = re.compile(r"[\u0980-\u0A7F\u0B00-\u0B7F\u0C80-\u0D7F\u0400-\u04FF\u4E00-\u9FFF]")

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
    for base in [0x0966, 0x0AE6, 0x0BE6, 0x0C66]
    for d in range(10)
})

LANG_UI = {
    "en": {
        "name": "English", "btn": "English", "in_lang": "en-IN",
        "font_css": "'Inter', 'Segoe UI', Roboto, Arial, sans-serif",
        "pub_lbl": "Published", "by_lbl": "By",
        "summary": "Executive Summary", "toc": "In This Report",
        "toc_items": ("1. Summary Table", "2. Top {n} All-Green 🟢", "3. Quarterly Top 5", "4. Annual Top 5", "5. Below 52W High", "6. FAQs"),
        "highlights": "Key Screening Highlights",
        "table_title": "At-a-Glance Comparison: All-Green & Low-Debt Leaders ({dt})",
        "th_comp": ("Company", "Screen", "CMP", "P/E / P/B", "D/E", "ROE", "Qtr PAT YoY", "Promoter"),
        "part_green": "Part 1 (Featured): Top {n} All-Green Best Fundamental Stocks (🟢 Zero Red Flags)",
        "part1": "Part 2: Top 5 Quarterly Best Result Stocks (Low Debt)",
        "part2": "Part 3: Top 5 Annual Profit Growth Leaders",
        "part3": "Part 4 (Bonus): 5 Low-Debt Stocks Trading Below 52-Week High",
        "method_title": "All-Green Screening Methodology & Data Verification",
        "method_body": "Compiled on {dt} from publicly disclosed exchange financial filings. All-Green stocks pass EVERY strict parameter: Positive Revenue, EBITDA, Quarterly & Annual Profit growth, P/E < 30, P/B < 6, ROE ≥ 15%, EPS ≥ ₹15, Debt-to-Equity < 0.5, Promoter Holding ≥ 50%, and positive Dividend Yield. Banks, NBFCs, and Insurance companies are excluded.",
        "faq": "Frequently Asked Questions (FAQs)", "q_prefix": "Q:",
        "also_read": "Also Read on Market Munafa",
        "res_dash": "Live Quarterly Financial Results Dashboard (YoY, QoQ & Debt-Free)",
        "ord_dash": "Corporate Order Wins Tracker (1M, 3M, 6M & 1Y)",
        "research_link": "Free Stock Research Tool & Live Fundamental Data",
        "calc_link": "Fundamental Scorecard, Stock Average, Pivot Point & SIP Calculators",
        "disclaimer_lbl": "Disclaimer",
        "disclaimer_txt": "This fundamental data compilation on Market Munafa is prepared strictly from publicly disclosed financial results and balance sheet ratios for educational and informational purposes only. It is not SEBI-registered investment advice; please consult a SEBI-registered financial advisor before making any investment decision.",
        "green_card": {
            "biz": "Business & Sector", "fin": "Financial Results",
            "pe_ok": "P/E below 30", "roe_ok": "ROE 15%+", "eps_ok": "EPS ₹15+",
            "pb_ok": "P/B below 6", "de_ok": "Debt/Equity below 0.5",
            "prom_ok": "Promoter Holding 50%+", "div_ok": "Dividend Yield",
            "fv_ok": "Face Value",
            "legend": "Indicator: 🟢 Favorable / Passed All Fundamental Checks (Zero Red Flags)",
        },
    },
    "gu": {
        "name": "Gujarati", "btn": "ગુજરાતી", "in_lang": "gu-IN",
        "font_css": "'Noto Sans Gujarati', 'Inter', 'Segoe UI', Roboto, Arial, sans-serif",
        "pub_lbl": "પ્રકાશિત", "by_lbl": "લેખક",
        "summary": "મુખ્ય સારાંશ", "toc": "આ રિપોર્ટમાં શું છે?",
        "toc_items": ("1. સરખામણી ટેબલ", "2. ટોપ {n} ઓલ-ગ્રીન 🟢", "3. ત્રિમાસિક ટોપ 5", "4. વાર્ષિક ટોપ 5", "5. 52W હાઈ થી નીચે", "6. FAQs"),
        "highlights": "આ રિપોર્ટની મુખ્ય બાબતો",
        "table_title": "એક નજરે સરખામણી: ઓલ-ગ્રીન અને ઓછા દેવાવાળા શેર્સ ({dt})",
        "th_comp": ("કંપની", "કેટેગરી", "ભાવ (CMP)", "P/E / P/B", "D/E", "ROE", "Qtr PAT YoY", "પ્રમોટર"),
        "part_green": "ભાગ 1 (ખાસ): ટોપ {n} ઓલ-ગ્રીન (🟢) બેસ્ટ ફંડામેન્ટલ સ્ટોક્સ (ઝીરો રેડ ફ્લેગ)",
        "part1": "ભાગ 2: ત્રિમાસિક (Quarterly) શ્રેષ્ઠ પરિણામ ધરાવતા ટોપ 5 શેર્સ",
        "part2": "ભાગ 3: વાર્ષિક (Annual) નફા વૃદ્ધિમાં અગ્રેસર ટોપ 5 શેર્સ",
        "part3": "ભાગ 4 (બોનસ): ઓછા દેવા છતાં 52-Week High થી નીચે ટ્રેડ થતા 5 શેર્સ",
        "method_title": "ઓલ-ગ્રીન ડેટા વેરિફિકેશન અને સ્ક્રીનિંગ પદ્ધતિ",
        "method_body": "આ રિપોર્ટ {dt} ના રોજ જાહેર ફાઈનાન્શિયલ ફાઈલિંગ્સના આધારે તૈયાર કર્યો છે. ઓલ-ગ્રીન (🟢) શેર્સમાં Revenue, EBITDA, ત્રિમાસિક અને વાર્ષિક નફો પોઝિટિવ, P/E < 30, P/B < 6, ROE ≥ 15%, EPS ≥ ₹15, Debt/Equity < 0.5, પ્રમોટર હોલ્ડિંગ ≥ 50% અને ડિવિડન્ડ યીલ્ડ > 0% ફરજિયાત રાખ્યું છે. બેંક અને NBFC બાકાત છે.",
        "faq": "રોકાણકારોના વારંવાર પૂછાતા પ્રશ્નો (FAQs)", "q_prefix": "પ્ર:",
        "also_read": "Market Munafa પર વધુ વાંચો",
        "res_dash": "લાઈવ ક્વાર્ટરલી રિઝલ્ટ્સ ડેશબોર્ડ (YoY, QoQ અને દેવામુક્ત કંપનીઓ)",
        "ord_dash": "કોર્પોરેટ ઓર્ડર ટ્રેકર (1M, 3M, 6M અને 1Y)",
        "research_link": "ફ્રી સ્ટોક રિસર્ચ ટૂલ અને લાઈવ ફંડામેન્ટલ ડેટા",
        "calc_link": "ફંડામેન્ટલ સ્કોરકાર્ડ, સ્ટોક એવરેજ, પિવોટ પોઈન્ટ અને SIP કેલ્ક્યુલેટર",
        "disclaimer_lbl": "ડિસ્ક્લેમર",
        "disclaimer_txt": "Market Munafa પરનો આ ફંડામેન્ટલ ડેટા રિપોર્ટ માત્ર શૈક્ષણિક અને માહિતીના હેતુ માટે સત્તાવાર નાણાકીય પરિણામો પર આધારિત છે. આ કોઈ SEBI-રજિસ્ટર્ડ રોકાણ સલાહ નથી.",
        "green_card": {
            "biz": "બિઝનેસ અને સેક્ટર", "fin": "નાણાકીય પરિણામ",
            "pe_ok": "P/E 30 થી નીચે", "roe_ok": "ROE 15%+", "eps_ok": "EPS ₹15+",
            "pb_ok": "P/B 6 થી નીચે", "de_ok": "Debt/Equity 0.5 થી નીચે",
            "prom_ok": "પ્રમોટર હોલ્ડિંગ 50%+", "div_ok": "ડિવિડન્ડ યીલ્ડ",
            "fv_ok": "ફેસ વેલ્યુ",
            "legend": "નિશાન: 🟢 સારું / અનુકૂળ (તમામ ફંડામેન્ટલ પેરામીટર ગ્રીન પાસ)",
        },
    },
    "hi": {
        "name": "Hindi", "btn": "हिन्दी", "in_lang": "hi-IN",
        "font_css": "'Noto Sans Devanagari', 'Inter', 'Segoe UI', Roboto, Arial, sans-serif",
        "pub_lbl": "प्रकाशित", "by_lbl": "लेखक",
        "summary": "मुख्य सारांश", "toc": "इस रिपोर्ट के मुख्य हिस्से",
        "toc_items": ("1. तुलना तालिका", "2. टॉप {n} ऑल-ग्रीन 🟢", "3. तिमाही टॉप 5", "4. सालाना टॉप 5", "5. 52W हाई से नीचे", "6. FAQs"),
        "highlights": "इस रिपोर्ट की प्रमुख बातें",
        "table_title": "एक नज़र में तुलना: ऑल-ग्रीन और कम कर्ज वाले शेयर ({dt})",
        "th_comp": ("कंपनी", "कैटेगरी", "भाव (CMP)", "P/E / P/B", "D/E", "ROE", "Qtr PAT YoY", "प्रमोटर"),
        "part_green": "भाग 1 (खास): टॉप {n} ऑल-ग्रीन (🟢) बेस्ट फंडामेंटल स्टॉक्स (जीरो रेड फ्लैग)",
        "part1": "भाग 2: तिमाही (Quarterly) बेहतरीन नतीजों वाले टॉप 5 शेयर",
        "part2": "भाग 3: सालाना (Annual) मुनाफा वृद्धि में आगे टॉप 5 शेयर",
        "part3": "भाग 4 (बोनस): कम कर्ज के बावजूद 52-Week High से नीचे ट्रेड कर रहे 5 शेयर",
        "method_title": "ऑल-ग्रीन डेटा सत्यापन और स्क्रीनिंग नियम",
        "method_body": "यह डेटा रिपोर्ट {dt} को सार्वजनिक वित्तीय परिणामों के आधार पर तैयार की गई है। ऑल-ग्रीन (🟢) शेयरों के लिए पॉजिटिव Revenue, EBITDA, तिमाही और सालाना मुनाफा, P/E < 30, P/B < 6, ROE ≥ 15%, EPS ≥ ₹15, Debt/Equity < 0.5, प्रमोटर होल्डिंग ≥ 50% और पॉजिटिव डिविडेंड यील्ड अनिवार्य है। बैंक और NBFC बाहर रखे गए हैं।",
        "faq": "निवेशकों के अक्सर पूछे जाने वाले प्रश्न (FAQs)", "q_prefix": "प्र:",
        "also_read": "Market Munafa पर यह भी पढ़ें",
        "res_dash": "लाइव तिमाही नतीजे डैशबोर्ड (YoY, QoQ और कर्ज-मुक्त कंपनियां)",
        "ord_dash": "कॉर्पोरेट ऑर्डर ट्रैकर (1M, 3M, 6M और 1Y)",
        "research_link": "फ्री स्टॉक रिसर्च टूल और लाइव फंडामेंटल डेटा",
        "calc_link": "फंडामेंटल स्कोरकार्ड, स्टॉक एवरेज, पिवट पॉइंट और SIP कैलकुलेटर",
        "disclaimer_lbl": "डिस्क्लेमर",
        "disclaimer_txt": "Market Munafa पर यह फंडामेंटल डेटा रिपोर्ट केवल शैक्षणिक और जानकारी के उद्देश्य से सार्वजनिक वित्तीय आंकड़ों पर आधारित है। यह कोई SEBI-रजिस्टर्ड निवेश सलाह नहीं है।",
        "green_card": {
            "biz": "बिजनेस और सेक्टर", "fin": "वित्तीय परिणाम",
            "pe_ok": "P/E 30 से नीचे", "roe_ok": "ROE 15%+", "eps_ok": "EPS ₹15+",
            "pb_ok": "P/B 6 से नीचे", "de_ok": "Debt/Equity 0.5 से नीचे",
            "prom_ok": "प्रमोटर होल्डिंग 50%+", "div_ok": "डिविडेंड यील्ड",
            "fv_ok": "फेस वैल्यू",
            "legend": "संकेत: 🟢 अनुकूल / मजबूत (सभी फंडामेंटल पैरामीटर ग्रीन पास)",
        },
    },
    "ta": {
        "name": "Tamil", "btn": "தமிழ்", "in_lang": "ta-IN",
        "font_css": "'Noto Sans Tamil', 'Inter', 'Segoe UI', Roboto, Arial, sans-serif",
        "pub_lbl": "வெளியிடப்பட்டது", "by_lbl": "எழுதியவர்",
        "summary": "முக்கிய சுருக்கம்", "toc": "இந்த அறிக்கையில் உள்ளவை",
        "toc_items": ("1. ஒப்பீட்டு அட்டவணை", "2. டாப் {n} ஆல்-கிரீன் 🟢", "3. காலாண்டு டாப் 5", "4. வருடாந்திர டாப் 5", "5. 52W உச்சத்திற்குக் கீழ்", "6. FAQs"),
        "highlights": "முக்கிய தேர்வு அம்சங்கள்",
        "table_title": "ஒரே பார்வையில் ஒப்பீடு: ஆல்-கிரீன் & குறைந்த கடன் பங்குகள் ({dt})",
        "th_comp": ("நிறுவனம்", "பிரிவு", "விலை (CMP)", "P/E / P/B", "D/E", "ROE", "Qtr PAT YoY", "புரொமோட்டர்"),
        "part_green": "பகுதி 1 (சிறப்பு): டாப் {n} ஆல்-கிரீன் (🟢) சிறந்த அடிப்படைப் பங்குகள்",
        "part1": "பகுதி 2: காலாண்டு (Quarterly) சிறந்த முடிவுகள் கொண்ட டாப் 5 பங்குகள்",
        "part2": "பகுதி 3: வருடாந்திர (Annual) லாப வளர்ச்சியில் முன்னிலை வகிக்கும் 5 பங்குகள்",
        "part3": "பகுதி 4 (போனஸ்): குறைந்த கடன் & 52-வார உச்சத்திற்குக் கீழ் வர்த்தகமாகும் 5 பங்குகள்",
        "method_title": "ஆல்-கிரீன் தேர்வு அளவுகோல்கள் & தரவு சரிபார்ப்பு",
        "method_body": "{dt} அன்று பொது நிதித் தரவுகளின் அடிப்படையில் தயாரிக்கப்பட்டது. ஆல்-கிரீன் (🟢) பங்குகள் நேர்மறை வருவாய்/EBITDA/லாப வளர்ச்சி, P/E < 30, P/B < 6, ROE ≥ 15%, EPS ≥ ₹15, Debt/Equity < 0.5, புரொமோட்டர் பங்கு ≥ 50% மற்றும் டிவிடெண்ட் > 0% ஆகிய அனைத்தையும் பூர்த்தி செய்கின்றன. வங்கிகள் மற்றும் NBFC-கள் விலக்கப்பட்டுள்ளன.",
        "faq": "அடிக்கடி கேட்கப்படும் கேள்விகள் (FAQs)", "q_prefix": "கே:",
        "also_read": "Market Munafa-வில் மேலும் படிக்க",
        "res_dash": "நேரடி காலாண்டு முடிவுகள் டாஷ்போர்டு (YoY, QoQ & கடன் இல்லாத பங்குகள்)",
        "ord_dash": "கார்ப்பரேட் ஆர்டர் டிராக்கர் (1M, 3M, 6M & 1Y)",
        "research_link": "இலவச பங்கு ஆராய்ச்சி கருவி & அடிப்படைத் தரவு",
        "calc_link": "பங்கு சராசரி, பிவோட் பாயிண்ட் & SIP கால்குலேட்டர்கள்",
        "disclaimer_lbl": "பொறுப்புத் துறப்பு",
        "disclaimer_txt": "Market Munafa-வின் இந்த அடிப்படைத் தரவு அறிக்கை கல்வி மற்றும் தகவல் நோக்கத்திற்காக மட்டுமே. இது SEBI பதிவு செய்யப்பட்ட முதலீட்டு ஆலோசனை அல்ல.",
        "green_card": {
            "biz": "வணிகம் & துறை", "fin": "நிதி முடிவுகள்",
            "pe_ok": "P/E 30-க்கு கீழ்", "roe_ok": "ROE 15%+", "eps_ok": "EPS ₹15+",
            "pb_ok": "P/B 6-க்கு கீழ்", "de_ok": "கடன்/பங்கு 0.5-க்கு கீழ்",
            "prom_ok": "புரொமோட்டர் பங்கு 50%+", "div_ok": "டிவிடெண்ட்",
            "fv_ok": "முகமதிப்பு",
            "legend": "குறியீடு: 🟢 சாதகமானது (அனைத்து அடிப்படைத் தரவுகளும் பச்சை தேர்ச்சி)",
        },
    },
    "te": {
        "name": "Telugu", "btn": "తెలుగు", "in_lang": "te-IN",
        "font_css": "'Noto Sans Telugu', 'Inter', 'Segoe UI', Roboto, Arial, sans-serif",
        "pub_lbl": "ప్రచురించబడింది", "by_lbl": "రచయిత",
        "summary": "ముఖ్య సారాంశం", "toc": "ఈ నివేదికలో ఉన్నవి",
        "toc_items": ("1. పోలిక పట్టిక", "2. టాప్ {n} ఆల్-గ్రీన్ 🟢", "3. త్రైమాసిక టాప్ 5", "4. వార్షిక టాప్ 5", "5. 52W హై కంటే తక్కువ", "6. FAQs"),
        "highlights": "ప్రధాన స్క్రీనింగ్ అంశాలు",
        "table_title": "ఒక్క చూపులో పోలిక: ఆల్-గ్రీన్ & తక్కువ రుణ షేర్లు ({dt})",
        "th_comp": ("కంపెనీ", "వర్గం", "ధర (CMP)", "P/E / P/B", "D/E", "ROE", "Qtr PAT YoY", "ప్రమోటర్"),
        "part_green": "భాగం 1 (ప్రత్యేకం): టాప్ {n} ఆల్-గ్రీన్ (🟢) ఉత్తమ ఫండమెంటల్ స్టాక్స్",
        "part1": "భాగం 2: త్రైమాసిక (Quarterly) ఉత్తమ ఫలితాల టాప్ 5 షేర్లు",
        "part2": "భాగం 3: వార్షిక (Annual) లాభాల వృద్ధిలో ముందున్న టాప్ 5 షేర్లు",
        "part3": "భాగం 4 (బోనస్): తక్కువ రుణంతో 52-వారాల గరిష్టం కంటే తక్కువగా ఉన్న 5 షేర్లు",
        "method_title": "ఆల్-గ్రీన్ స్క్రీనింగ్ విధానం & డేటా ధృవీకరణ",
        "method_body": "{dt} నాటి పబ్లిక్ ఆర్థిక ఫైలింగ్స్ ఆధారంగా రూపొందించబడింది. ఆల్-గ్రీన్ (🟢) షేర్లు పాజిటివ్ Revenue/EBITDA/PAT వృద్ధి, P/E < 30, P/B < 6, ROE ≥ 15%, EPS ≥ ₹15, Debt/Equity < 0.5, ప్రమోటర్ హోల్డింగ్ ≥ 50% మరియు పాజిటివ్ డివిడెండ్ యీల్డ్ నియమాలను పాటిస్తాయి. బ్యాంకులు, NBFCలు మినహాయించబడ్డాయి.",
        "faq": "తరచుగా అడిగే ప్రశ్నలు (FAQs)", "q_prefix": "ప్ర:",
        "also_read": "Market Munafa లో మరిన్ని వార్తలు",
        "res_dash": "లైవ్ త్రైమాసిక ఫలితాల డాష్‌బోర్డ్ (YoY, QoQ & రుణ రహిత షేర్లు)",
        "ord_dash": "కార్పొరేట్ ఆర్డర్ ట్రాకర్ (1M, 3M, 6M & 1Y)",
        "research_link": "ఉచిత స్టాక్ రీసెర్చ్ టూల్ & లైవ్ ఫండమెంటల్ డేటా",
        "calc_link": "ఫండమెంటల్ స్కోర్‌కార్డ్, స్టాక్ యావరేజ్ & SIP కాలిక్యులేటర్లు",
        "disclaimer_lbl": "గమనిక (Disclaimer)",
        "disclaimer_txt": "Market Munafa లోని ఈ ఫండమెంటల్ డేటా నివేదిక కేవలం సమాచారం మరియు అవగాహన కోసం మాత్రమే. ఇది SEBI-నమోదిత పెట్టుబడి సలహా కాదు.",
        "green_card": {
            "biz": "వ్యాపారం & రంగం", "fin": "ఆర్థిక ఫలితాలు",
            "pe_ok": "P/E 30 కంటే తక్కువ", "roe_ok": "ROE 15%+", "eps_ok": "EPS ₹15+",
            "pb_ok": "P/B 6 కంటే తక్కువ", "de_ok": "డెట్/ఈక్విటీ 0.5 కంటే తక్కువ",
            "prom_ok": "ప్రమోటర్ హోల్డింగ్ 50%+", "div_ok": "డివిడెండ్ యీల్డ్",
            "fv_ok": "ఫేస్ వాల్యూ",
            "legend": "సూచిక: 🟢 అనుకూలం (అన్ని ఫండమెంటల్ పారామీటర్లు గ్రీన్ పాస్)",
        },
    },
}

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

    def can_call(self, min_needed=1):
        return self.remaining_today() >= min_needed

    def wait_and_record(self):
        if not self.can_call(1):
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
# 3. CORE HELPERS, CHECKPOINT CACHE & SQLITE HISTORY
# ==========================================
def get_ist_now():
    return datetime.now(IST_TZ)


def load_draft_cache(today_key_date):
    """આજના સ્કેન થયેલા સ્ટોક્સ અને પાસ થઈ ગયેલી ભાષાઓ કેશમાંથી લોડ કરે છે."""
    fresh = {
        "date": today_key_date,
        "stocks": None,
        "verified_en": None,
        "lang_packs": {},
    }
    if not os.path.exists(DRAFT_CACHE_FILE):
        return fresh
    try:
        with open(DRAFT_CACHE_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict) and data.get("date") == today_key_date:
            data.setdefault("stocks", None)
            data.setdefault("verified_en", None)
            data.setdefault("lang_packs", {})
            return data
    except Exception as exc:
        print(f"⚠️ Draft cache read warning: {exc}")
    return fresh


def save_draft_cache(cache_obj):
    try:
        with open(DRAFT_CACHE_FILE, "w", encoding="utf-8") as f:
            json.dump(cache_obj, f, ensure_ascii=False, indent=2)
    except Exception as exc:
        print(f"⚠️ Draft cache save warning: {exc}")


def clear_draft_cache():
    try:
        with open(DRAFT_CACHE_FILE, "w", encoding="utf-8") as f:
            json.dump({}, f)
    except Exception:
        pass


def normalize_marketmunafa_url(raw_url):
    """workers.dev ને marketmunafa.com પર ફિક્સ કરે છે અને clean URL જાળવી રાખે છે."""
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

    if USE_CLEAN_URLS and path.startswith(("/posts/", "/gu/posts/", "/hi/posts/", "/ta/posts/", "/te/posts/")) and path.endswith(".html"):
        path = path[:-5]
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


def strip_html(html_str):
    txt = re.sub(r"<[^>]+>", " ", str(html_str or ""))
    return " ".join(txt.split())


def enforce_english_digits(obj):
    if isinstance(obj, str):
        return obj.translate(INDIC_DIGIT_TRANS)
    if isinstance(obj, list):
        return [enforce_english_digits(x) for x in obj]
    if isinstance(obj, dict):
        return {k: enforce_english_digits(v) for k, v in obj.items()}
    return obj


def clean_meta_description(text, max_len=155, lang_code="en"):
    s = " ".join(str(text or "").split()).strip()
    end_punct = "।" if lang_code == "hi" else "."
    if len(s) <= max_len:
        if s and s[-1] not in ".!?।":
            s += end_punct
        return s
    cut = s[:max_len].rsplit(" ", 1)[0].rstrip(" ,;:-–—")
    if lang_code == "en":
        dangling = {"for", "of", "the", "a", "an", "to", "in", "on", "at", "by", "from", "with", "and", "or", "worth", "under", "as"}
        parts = cut.split()
        while parts and parts[-1].lower().strip(".,;:") in dangling:
            parts.pop()
        cut = " ".join(parts).rstrip(" ,;:-–—")
    if cut and cut[-1] not in ".!?।":
        cut += end_punct
    return cut


def clean_grammar_typos(obj, lang_hint=""):
    if isinstance(obj, str):
        s = obj
        s = re.sub(r"\ban\s+(Rs\.?|₹)", r"a \1", s)
        s = re.sub(r"\bAn\s+(Rs\.?|₹)", r"A \1", s)
        for pat, rep in AUTO_REPLACE_CLICHES:
            s = re.sub(pat, rep, s, flags=re.IGNORECASE)

        if lang_hint == "hi" or re.search(r"[\u0900-\u097F]", s):
            s = s.replace("त्रैमासिक", "तिमाही")
            s = s.replace("बाजार आदेश", "नया ऑर्डर")
            s = s.replace("तार्किक चुनौती", "लॉजिस्टिक्स से जुड़ी चुनौती")
            s = s.replace("यह ध्यान देने योग्य है कि", "खास बात यह है कि")
            s = s.replace("निष्कर्ष के तौर पर", "संक्षेप में")
            s = re.sub(r"(\d[\d,\.]*)\s+crores?\b", r"\1 करोड़", s, flags=re.IGNORECASE)
            s = re.sub(r"(\d[\d,\.]*)\s+lakhs?\b", r"\1 लाख", s, flags=re.IGNORECASE)

        if lang_hint == "gu" or re.search(r"[\u0A80-\u0AFF]", s):
            s = s.replace("બૌર્સીસ પર", "શેરબજારમાં")
            s = s.replace("બૌર્સીસ", "શેરબજાર")
            s = s.replace("formal ઘોષણા", "સત્તાવાર જાહેરાત")
            s = s.replace("અંતમાં કહીએ તો", "ટૂંકમાં")
            s = s.replace("એ નોંધવું મહત્વપૂર્ણ છે કે", "ખાસ વાત એ છે કે")
            s = re.sub(r"(\d[\d,\.]*)\s+crores?\b", r"\1 કરોડ", s, flags=re.IGNORECASE)
            s = re.sub(r"(\d[\d,\.]*)\s+lakhs?\b", r"\1 લાખ", s, flags=re.IGNORECASE)

        if lang_hint == "ta" or re.search(r"[\u0B80-\u0BFF]", s):
            s = re.sub(r"(\d[\d,\.]*)\s+crores?\b", r"\1 கோடி", s, flags=re.IGNORECASE)
            s = re.sub(r"(\d[\d,\.]*)\s+lakhs?\b", r"\1 லட்சம்", s, flags=re.IGNORECASE)

        if lang_hint == "te" or re.search(r"[\u0C00-\u0C7F]", s):
            s = re.sub(r"(\d[\d,\.]*)\s+crores?\b", r"\1 కోట్లు", s, flags=re.IGNORECASE)
            s = re.sub(r"(\d[\d,\.]*)\s+lakhs?\b", r"\1 లక్షలు", s, flags=re.IGNORECASE)

        return s
    if isinstance(obj, list):
        return [clean_grammar_typos(x, lang_hint=lang_hint) for x in obj]
    if isinstance(obj, dict):
        return {k: clean_grammar_typos(v, lang_hint=lang_hint) for k, v in obj.items()}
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
    words, lines, cur = text.split(), [], ""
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

    rng, pts, base_y = random.Random(seed_str), [], 560
    for i in range(18):
        cx = 45 + i * 44
        base_y = max(210, min(585, base_y + rng.randint(-38, 18)))
        body_h = rng.randint(24, 68)
        col = (34, 197, 94, 48) if rng.random() > 0.28 else (239, 68, 68, 34)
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
    canvas = Image.alpha_composite(canvas, lights.filter(ImageFilter.GaussianBlur(radius=45)))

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

            rgb_p = ImageEnhance.Sharpness(ImageEnhance.Color(ImageEnhance.Contrast(author.convert("RGB")).enhance(1.07)).enhance(1.06)).enhance(1.16)
            author_enh = rgb_p.convert("RGBA")
            author_enh.putalpha(author.getchannel("A"))
            author = author_enh

            target_h = 610
            target_w = int(author.width * (target_h / author.height))
            if target_w > 540:
                target_h = int(target_h * (540 / target_w))
                target_w = 540

            author = author.resize((target_w, target_h), Image.Resampling.LANCZOS)
            paste_x, paste_y = W - target_w - 16, H - target_h - 44

            rim_layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            rim_fill = Image.new("RGBA", author.size, (*th["accent"], 210))
            rim_fill.putalpha(author.getchannel("A"))
            rim_layer.paste(rim_fill, (paste_x - 6, paste_y - 4))
            canvas = Image.alpha_composite(canvas, rim_layer.filter(ImageFilter.GaussianBlur(radius=18)))
            canvas.paste(author, (paste_x, paste_y), author)
        except Exception as exc:
            print(f"⚠️ Thumbnail author photo warning: {exc}")

    draw = ImageDraw.Draw(canvas)
    draw.rectangle([0, 0, W, 9], fill=(*th["accent"], 255))

    TEXT_X, MAX_W = 56, 660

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
        draw.text((TEXT_X + 4, y_cur + 4), line, font=f_hl, fill=(0, 0, 0, 230))
        draw.text((TEXT_X, y_cur), line, font=f_hl, fill=(255, 255, 255, 255), stroke_width=2, stroke_fill=(0, 0, 0, 220))
        y_cur += (lb[3] - lb[1]) + 20

    clean_sub = re.sub(r"[^\x20-\x7E₹,.%|•\-:/]", "", str(sub_info)).strip().upper()
    if clean_sub:
        draw.text((TEXT_X, min(H - 122, y_cur + 14)), clean_sub[:46], font=load_thumb_font(23, bold=True), fill=(203, 213, 225, 255))

    bar_y = H - 72
    draw.rectangle([0, bar_y, W, H], fill=(10, 15, 28, 248))
    draw.rectangle([0, bar_y, W, bar_y + 4], fill=(*th["accent"], 255))
    draw.rounded_rectangle([46, bar_y + 14, 326, H - 12], radius=7, fill=(*th["accent"], 255))
    draw.text((64, bar_y + 21), "MARKET MUNAFA", font=load_thumb_font(27, bold=True), fill=(15, 23, 42, 255))
    draw.text((350, bar_y + 23), f"ALL-GREEN DATA   •   {get_ist_now().strftime('%d %b %Y').upper()}", font=load_thumb_font(23, bold=False), fill=(226, 232, 240, 255))

    out_path = os.path.join(THUMBNAIL_DIR, f"thumb_top10_{slug_id}.jpg")
    canvas.convert("RGB").save(out_path, "JPEG", quality=90, optimize=True)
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
    def _green_score(x):
        cap_bonus = 25.0 if x["mkt_cap"] >= 20000 else (12.0 if x["mkt_cap"] >= 5000 else 0.0)
        pb_bonus = 10.0 if x["pb"] <= 3.0 else 0.0
        return (
            cap_bonus + pb_bonus + x["roe"] * 0.8
            + min(x["q_np_growth"], 150) * 0.35
            + min(x["y_np_growth"], 120) * 0.35
            + x["div_yield"] * 4.0
            - x["pe"] * 0.6 - x["de_ratio"] * 25.0
        )

    picked, picked_names = [], set()
    tiers = [(20000.0, 3.5), (20000.0, 5.99), (5000.0, 3.5), (5000.0, 5.99), (500.0, 5.99)]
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
            matched = next((cand for cand in res.json()[:4] if is_same_company_name(comp_name, cand.get("name", ""))), None)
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
        if any(ex in sector.lower() for ex in EXCLUDED_DEBT_SECTORS):
            return None

        exchange_symbol = ""
        for a_el in soup.select(".company-links a"):
            m_nse = re.search(r"NSE:\s*([A-Z0-9&-]+)", a_el.get_text(" ", strip=True))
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
            borrowings, equity, found_eq = None, 0.0, False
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

        q_rev_curr = q_rev_prev = q_ebitda_curr = q_ebitda_prev = q_np_curr = q_np_prev = None
        q_period_label = "Latest Quarter YoY"

        q_sec = soup.find("section", id="quarters")
        if q_sec:
            q_headers = [th.get_text(" ", strip=True) for th in q_sec.select("table thead tr th")]
            valid_q = [(i, parse_period_header(h), h) for i, h in enumerate(q_headers) if parse_period_header(h) is not None]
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
                            cv, yv = parse_clean_float(cols[curr_idx]), parse_clean_float(cols[yoy_idx])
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

        y_sales_curr = y_sales_prev = y_np_curr = y_np_prev = 0.0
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
                        cv, pv = parse_clean_float(cols[fy_curr_idx]), parse_clean_float(cols[fy_prev_idx])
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
        build_url(["www", "screener", "in"], "/screens/59/magic-formula/"),
        build_url(["www", "screener", "in"], "/screens/59/magic-formula/?page=2"),
        build_url(["www", "screener", "in"], "/screens/41/growth-stocks/"),
        build_url(["www", "screener", "in"], "/screens/343/debt-free-companies/"),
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

    top_5_green = select_top5_all_green(all_scanned)
    green_names = {s["name"] for s in top_5_green}
    print(f"🟢 કુલ {len(all_scanned)} સ્કેન શેર્સમાંથી {len(top_5_green)} શેર્સ ૧૦૦% ALL-GREEN (🟢) પાસ થયા.")

    q_pool = [s for s in all_scanned if s["name"] not in green_names and s["q_np_growth"] >= 12]
    if len(q_pool) < 5:
        q_pool = [s for s in all_scanned if s["q_np_growth"] >= 12] or all_scanned
    top_5_q = sorted(
        q_pool,
        key=lambda x: (x["q_np_growth"] * 0.5 + x["roe"] * 0.8 - x["de_ratio"] * 25),
        reverse=True,
    )[:5]
    q_names = {s["name"] for s in top_5_q}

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
# 7. GEMINI CALLER & RESUMABLE 5-LANGUAGE 200/200 GATE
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
    s = re.sub(r"^```json\s*|\s*```$", "", str(raw_text).strip(), flags=re.I).strip()
    m = re.search(r"\{.*\}", s, flags=re.DOTALL)
    candidate = m.group(0) if m else s
    for strict_mode in (True, False):
        try:
            return json.loads(candidate, strict=strict_mode)
        except Exception:
            pass
    try:
        cleaned = re.sub(r",\s*([}\]])", r"\1", candidate)
        return json.loads(cleaned, strict=False)
    except Exception:
        return None


def call_gemini_parsed_json(prompt, temperature=0.25, max_attempts=3, label="JSON"):
    for attempt in range(1, max_attempts + 1):
        raw = call_gemini_json(prompt, temperature=temperature)
        parsed = parse_json_safely(raw)
        if isinstance(parsed, dict):
            return parsed
        print(f"   ⚠️ [{label}] JSON parse failed (attempt {attempt}/{max_attempts}); retrying...")
        time.sleep(2.0)
    return None


def script_stats(text, unicode_range, allowed_entity_words=None, ignore_market_terms=True):
    plain = strip_html(text)
    target_chars = len(re.findall(f"[{unicode_range}]", plain))
    latin_src = ALLOWED_MARKET_LATIN_RE.sub(" ", plain) if ignore_market_terms else plain
    if allowed_entity_words:
        latin_tokens = [w for w in re.findall(r"[A-Za-z]+", latin_src) if w.lower() not in allowed_entity_words]
        latin_chars = sum(len(w) for w in latin_tokens)
    else:
        latin_chars = len(re.findall(r"[A-Za-z]", latin_src))
    total = target_chars + latin_chars
    return target_chars, (target_chars / total if total > 0 else 0.0)


def check_cross_script_contamination(text, lang_code):
    plain = strip_html(text)
    lname = LANG_UI[lang_code]["name"]
    errs = []
    if ARABIC_URDU_RE.search(plain):
        errs.append(f"{lname} text contains Arabic/Urdu characters ({''.join(ARABIC_URDU_RE.findall(plain)[:5])}).")
    if UNSUPPORTED_SCRIPT_RE.search(plain):
        errs.append(f"{lname} text contains unsupported foreign script characters.")
    if lang_code == "en":
        for other_c, rng in SCRIPT_RANGES.items():
            hits = re.findall(f"[{rng}]+", plain)
            if hits:
                errs.append(f"English text contains non-English ({other_c}) characters: {hits[:4]}.")
    else:
        for other_c, rng in SCRIPT_RANGES.items():
            if other_c == lang_code:
                continue
            hits = re.findall(f"[{rng}]+", plain)
            if hits:
                errs.append(f"{lname} text leaked {LANG_UI[other_c]['name']} script words: {hits[:5]}.")
    return errs


def flatten_mega_pack(pack):
    parts = [str(pack.get("seo_title", "")), str(pack.get("meta_description", "")), str(pack.get("lead", ""))]
    parts.extend(str(x) for x in (pack.get("highlights") or []))
    for k in ("all_green_stock_notes", "q_stock_notes", "y_stock_notes", "nm_stock_notes"):
        for item in (pack.get(k) or []):
            parts.append(str(item.get("analysis", "") if isinstance(item, dict) else item))
    for sec in (pack.get("sections") or []):
        parts.append(str(sec.get("heading", "")))
        parts.append(str(sec.get("body", "")))
    for fq in (pack.get("faqs") or []):
        parts.append(str(fq.get("q", "")))
        parts.append(str(fq.get("a", "")))
    return " ".join(parts)


def run_hard_python_gate_en(en_bundle, expected_counts, expected_names):
    failures = []
    en_pack = en_bundle.get("en_pack") or {}
    g_cnt, q_cnt, y_cnt, nm_cnt = expected_counts
    g_names, q_names, y_names, nm_names = expected_names

    if en_bundle.get("meta_description") and len(str(en_bundle["meta_description"]).strip()) > 155:
        en_bundle["meta_description"] = clean_meta_description(en_bundle["meta_description"], max_len=152, lang_code="en")

    seo_t = str(en_bundle.get("seo_title", "")).strip()
    meta_d = " ".join(str(en_bundle.get("meta_description") or "").split()).strip()
    if len(seo_t) < 40 or len(seo_t) > 88:
        failures.append(f"seo_title length ({len(seo_t)}) must be 45-84 chars.")
    if len(meta_d) < 105 or len(meta_d) > 155 or meta_d[-1] not in ".!?":
        failures.append(f"meta_description ({len(meta_d)} chars) must be a complete 110-152 char sentence ending with a period.")

    th_hl = str(en_bundle.get("thumb_headline", "")).strip()
    if not th_hl or len(th_hl.split()) > 8:
        failures.append("thumb_headline must be a crisp 3-7 word English headline.")

    en_flat = flatten_mega_pack({**en_pack, "seo_title": seo_t, "meta_description": meta_d})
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
            failures.append(f"en_pack.{list_k} must have {exp_n} stock analyses (got {len(arr)}).")
        for idx, exp_nm in enumerate(exp_list):
            if idx < len(arr):
                item_nm = (arr[idx].get("name", "") if isinstance(arr[idx], dict) else "").lower()
                if exp_nm.lower().split()[0] not in item_nm:
                    failures.append(f"en.{list_k}[{idx}] mismatch: expected '{exp_nm}', got '{item_nm}'.")

    if len(en_pack.get("sections") or []) < 2 or len(en_pack.get("faqs") or []) < 3:
        failures.append("English pack must have at least 2 editorial sections and 3 FAQs.")

    failures.extend(check_cross_script_contamination(en_flat, "en"))
    if "**" in en_flat or "##" in en_flat:
        failures.append("Raw markdown (** or ##) found in English report.")
    banned = [p for p in BANNED_AI_AND_POLICY_PHRASES if p in en_flat.lower()]
    if banned:
        failures.append(f"AI clichés or policy-violating phrases in English: {banned}.")

    return (100 if not failures else max(0, 100 - len(failures) * 15)), failures


def run_hard_python_gate_native(pack, lang_code, expected_counts, all_entity_words):
    failures = []
    rng = SCRIPT_RANGES[lang_code]
    lname = LANG_UI[lang_code]["name"]
    g_cnt, q_cnt, y_cnt, nm_cnt = expected_counts

    if pack.get("meta_description") and len(str(pack["meta_description"]).strip()) > 155:
        pack["meta_description"] = clean_meta_description(pack["meta_description"], max_len=152, lang_code=lang_code)

    seo_t = str(pack.get("seo_title") or "").strip()
    meta_d = str(pack.get("meta_description") or "").strip()
    t_c, t_r = script_stats(seo_t, rng, allowed_entity_words=all_entity_words)
    if len(seo_t) < 25 or len(seo_t) > 110 or t_c < 8 or t_r < 0.30:
        failures.append(f"{lname} seo_title ('{seo_t[:45]}') must be 30-100 chars in {lname} script (chars={t_c}, ratio={t_r:.2f}).")

    m_c, m_r = script_stats(meta_d, rng, allowed_entity_words=all_entity_words)
    if len(meta_d) < 70 or len(meta_d) > 160 or m_c < 20 or m_r < 0.40:
        failures.append(f"{lname} meta_description ({len(meta_d)} chars) must be 80-155 chars in {lname} script (chars={m_c}, ratio={m_r:.2f}).")

    lead_c, lead_r = script_stats(pack.get("lead", ""), rng, allowed_entity_words=all_entity_words)
    if lead_c < 25 or lead_r < 0.35:
        failures.append(f"{lname} lead must be written naturally in {lname} script (chars={lead_c}, ratio={lead_r:.2f}).")

    for idx, item in enumerate((pack.get("highlights") or [])[:4], 1):
        c, r = script_stats(item, rng, allowed_entity_words=all_entity_words)
        if c < 10 or r < 0.30:
            failures.append(f"{lname} highlight #{idx} leaked into English (chars={c}, ratio={r:.2f}).")

    for list_k, exp_n in (("all_green_stock_notes", g_cnt), ("q_stock_notes", q_cnt), ("y_stock_notes", y_cnt), ("nm_stock_notes", nm_cnt)):
        arr = pack.get(list_k) or []
        if len(arr) < exp_n:
            failures.append(f"{lname}.{list_k} missing items (expected {exp_n}, got {len(arr)}).")
        for idx, item in enumerate(arr[:exp_n], 1):
            txt = item.get("analysis", "") if isinstance(item, dict) else str(item)
            c, r = script_stats(txt, rng, allowed_entity_words=all_entity_words)
            if c < 15 or r < 0.28:
                failures.append(f"{lname}.{list_k}[{idx}] leaked into English (chars={c}, ratio={r:.2f}).")

    for idx, sec in enumerate(pack.get("sections") or [], 1):
        hc, hr = script_stats(sec.get("heading", ""), rng, allowed_entity_words=all_entity_words)
        if hc < 5 or hr < 0.30:
            failures.append(f"{lname} section #{idx} heading must be in {lname} script.")
        bc, br = script_stats(sec.get("body", ""), rng, allowed_entity_words=all_entity_words)
        if bc < 85 or br < 0.40:
            failures.append(f"{lname} section #{idx} body is too short or leaked into English.")

    if len(pack.get("faqs") or []) < 3:
        failures.append(f"{lname} pack must have at least 3 FAQs.")
    for idx, fq in enumerate(pack.get("faqs") or [], 1):
        fc, fr = script_stats(f"{fq.get('q', '')} {fq.get('a', '')}", rng, allowed_entity_words=all_entity_words)
        if fc < 16 or fr < 0.35:
            failures.append(f"{lname} FAQ #{idx} must be fully in {lname} script.")

    flat = flatten_mega_pack(pack)
    all_c, all_r = script_stats(flat, rng, allowed_entity_words=all_entity_words)
    if all_c < 1100 or all_r < 0.42:
        failures.append(f"{lname} full report too short or too much English (chars={all_c}, ratio={all_r:.2f}).")

    failures.extend(check_cross_script_contamination(flat, lang_code))
    if "**" in flat or "##" in flat:
        failures.append(f"Raw markdown (** or ##) found in {lname} report.")
    banned = [p for p in BANNED_AI_AND_POLICY_PHRASES if p in flat.lower()]
    if banned:
        failures.append(f"Banned AI/policy phrases in {lname}: {banned}.")

    return (100 if not failures else max(0, 100 - len(failures) * 15)), failures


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
You are a veteran Mumbai Chartered Accountant and financial journalist writing in the sharp, calm, 100% HUMAN newspaper voice of Mint or Business Standard for 'Market Munafa'.
Write ONE comprehensive, 100% ORIGINAL fundamental data report covering all four verified lists below for {date_only_str}:
- Part 1: {len(top_5_green)} All-Green Best Fundamental Stocks (every single checklist metric green: positive Revenue/EBITDA/PAT/Annual growth, P/E < 30, P/B < 6, ROE >= 15%, EPS >= ₹15, D/E < 0.5, Promoter >= 50%, positive Dividend Yield)
- Part 2: {len(top_5_q)} Quarterly Result Leaders
- Part 3: {len(top_5_y)} Annual Profit Leaders
- Part 4: {len(top_5_nm)} Low-Debt Stocks Trading Below 52-Week High
Today's unique editorial angle: {daily_angle}.

HOW REAL HUMAN EQUITY REPORTERS WRITE (ZERO AI SIGNATURE):
1. UNIQUE GOOGLE NEWS HEADLINE: Your `seo_title` MUST be fresh, specific, keyword-first (52-78 chars), feature {top3_names}, and MUST NOT closely resemble ANY of these previously published headlines:
{avoid_titles_str}
2. ZERO AI FLUFF: Write crisp, active, plain Indian business English. Short 2-3 sentence paragraphs (use `\\n\\n` between paragraphs in `sections`). NEVER use "in a significant development", "marks a major milestone", "further cementing", "delve into", "tapestry", "in conclusion", "in summary", "looking ahead", "game-changer", "testament to", "it is worth noting", "bolsters", "reinforces", "poised to benefit", "all eyes are on", "only time will tell".
3. STRICT SEBI & ADSENSE SAFETY: ZERO buy/sell/hold tips, ZERO price targets, ZERO multibagger claims, ZERO markdown (`**` or `##`).
4. 100% EXACT NUMBER & PERIOD ACCURACY: Every number and period (`q_period`, `fy_period`) MUST match the Verified Screener Data below 100%.
5. COMPLETE STOCK COVERAGE (keep each note punchy, 38-52 words, varying sentence structure across stocks):
   - `all_green_stock_notes`: EXACTLY {len(top_5_green)} objects matching `part1_all_green_best_fundamentals` in order.
   - `q_stock_notes`: EXACTLY {len(top_5_q)} objects matching `part2_quarterly_stars` in order.
   - `y_stock_notes`: EXACTLY {len(top_5_y)} objects matching `part3_annual_stars` in order.
   - `nm_stock_notes`: EXACTLY {len(top_5_nm)} objects matching `part4_bonus_below_52w_high` in order.

VERIFIED SCREENER DATA:
{ctx_json}

Return ONLY valid JSON:
{{
  "seo_title": "Fresh, unique 52-78 char factual English Google News headline for {date_only_str} featuring {top3_names}",
  "meta_description": "Complete 125-150 char factual English sentence naming {top3_names}, {date_only_str}, and all-green fundamental metrics, ending cleanly with a period.",
  "thumb_headline": "Crisp 3-6 word factual English headline for thumbnail",
  "en_pack": {{
    "lead": "60-78 word sharp newspaper lead introducing today's All-Green Fundamental Scorecard (P/E < 30, P/B < 6, ROE >= 15%, D/E < 0.5, Promoter >= 50%) and quarterly leaders.",
    "highlights": [
      "Highlight 1 spotlighting the Top {len(top_5_green)} All-Green Best Fundamental Stocks passing every checklist metric without a single red flag.",
      "Highlight 2 summarizing top Quarterly PAT YoY growth leaders with exact figures and reporting period.",
      "Highlight 3 spotlighting Annual Profit Growth & high-ROE companies.",
      "Highlight 4 summarizing the 5 Low-Debt stocks trading below their 52-Week High."
    ],
    "all_green_stock_notes": [
      {{"name": "Exact Stock Name", "analysis": "38-52 word neutral human commentary with exact verified figures."}}
    ],
    "q_stock_notes": [
      {{"name": "Exact Stock Name", "analysis": "38-52 word neutral human commentary with exact verified figures."}}
    ],
    "y_stock_notes": [
      {{"name": "Exact Stock Name", "analysis": "38-52 word neutral human commentary with exact verified figures."}}
    ],
    "nm_stock_notes": [
      {{"name": "Exact Stock Name", "analysis": "38-52 word neutral human commentary on 52W discount, low debt, and ratios."}}
    ],
    "sections": [
      {{"heading": "What Makes a Stock Pass All-Green Fundamental Checks?", "body": "130-155 words in crisp 2-3 sentence paragraphs (use \\n\\n)."}},
      {{"heading": "Valuation Ratios & Key Financial Risks to Monitor", "body": "130-155 words in crisp 2-3 sentence paragraphs (use \\n\\n)."}}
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
    parsed = call_gemini_parsed_json(prompt, temperature=0.35, max_attempts=3, label="EN-DRAFT")
    return clean_grammar_typos(enforce_english_digits(parsed), lang_hint="en") if parsed else None


def audit_and_fix_english_mega(en_bundle, raw_payload, py_failures):
    alerts = (
        "CRITICAL HARD ERRORS FROM PYTHON GATE (MUST FIX 100%):\n- " + "\n- ".join(py_failures)
        if py_failures else
        "Automated Python Gate passed 100/100! Perform a ruthless Chief Editor & Human-Voice audit — kill any AI clichés, verify every ratio against Screener data, and confirm strict SEBI neutrality."
    )
    prompt = f"""
You are the Ruthless Chief Editor & Chartered Accountant of 'Market Munafa'.
Audit and polish this English All-Green & Low-Debt fundamental report JSON against the Verified Screener Data.
{alerts}

CHECKLIST:
1. 100% FACT & RATIO ACCURACY against the Verified Screener Data.
2. 100% HUMAN TONE: Eliminate AI clichés ("in a significant development", "bolsters", "reinforces", "looking ahead", "testament to"), keep crisp 2-3 sentence paragraphs, zero markdown (`**`, `##`).
3. STRICT SEBI SAFETY: ZERO buy/sell advice, ZERO price targets, ZERO `workers.dev`.
4. Give `"editor_score": 100` AND `"issues_found": []` ONLY when ZERO errors and ZERO unnatural lines remain.

VERIFIED SCREENER DATA:
{json.dumps(raw_payload, ensure_ascii=False)}

CURRENT ENGLISH JSON:
{json.dumps(en_bundle, ensure_ascii=False)}

Return ONLY valid JSON containing ALL original keys PLUS `"editor_score"` (int 0-100) and `"issues_found"` (list).
"""
    parsed = call_gemini_parsed_json(prompt, temperature=0.12, max_attempts=3, label="EN-AUDIT")
    return clean_grammar_typos(enforce_english_digits(parsed), lang_hint="en") if parsed else None


def _get_native_top10_rules(lang_code):
    if lang_code == "gu":
        return (
            "Divya Bhaskar Business / Gujarat Samachar Business",
            "- PURE GUJARATI SCRIPT ONLY: ZERO Hindi (`कि`), Urdu/Arabic, Tamil, or Telugu characters.\n"
            "- Write warm, crisp everyday Gujarati used by Gujarati stock-market investors — ZERO literal word-for-word translation.\n"
            "- Use natural terms: `શેરબજારમાં` (NOT `બૌર્સીસ`), `દેવામુક્ત`, `આવક`, `ચોખ્ખો નફો`, `કરોડ`."
        )
    if lang_code == "hi":
        return (
            "Economic Times Hindi / Mint Hindi",
            "- PURE HINDI DEVANAGARI SCRIPT ONLY: ZERO Gujarati, Urdu/Arabic, Tamil, or Telugu characters.\n"
            "- Write crisp contemporary Hindi financial journalism — ZERO literal translation.\n"
            "- Use `तिमाही` (NOT `त्रैमासिक`), `कर्ज-मुक्त`, `मुनाफा`, `करोड़`."
        )
    if lang_code == "ta":
        return (
            "Dinamalar Business / Dinamani / Vikatan Business (contemporary Tamil)",
            "- PURE TAMIL SCRIPT ONLY: ZERO Hindi, Gujarati, Telugu, or Urdu/Arabic characters.\n"
            "- Write natural modern Tamil used by Tamil equity readers — avoid archaic bookish Tamil or robotic literal translation.\n"
            "- Use contemporary terms: `பங்குச்சந்தை`, `குறைந்த கடன்`, `வருவாய்`, `நிகர லாபம்`, `கோடி`."
        )
    return (
        "Eenadu Business / Sakshi Business (contemporary Telugu)",
        "- PURE TELUGU SCRIPT ONLY: ZERO Hindi, Gujarati, Tamil, or Urdu/Arabic characters.\n"
        "- Write crisp modern Telugu financial journalism — avoid stiff literal translation.\n"
        "- Use contemporary terms: `స్టాక్ మార్కెట్`, `తక్కువ రుణం`, `ఆదాయం`, `నికర లాభం`, `కోట్లు`."
    )


def write_native_mega_pack(verified_en, lang_code):
    lname = LANG_UI[lang_code]["name"]
    style, rules = _get_native_top10_rules(lang_code)

    prompt = f"""
You are a veteran native {lname} stock-market journalist writing in the authentic human newspaper style of {style}.
Rewrite the complete verified English fundamental report below into 100% fluent, natural, human-written {lname}.

ZERO-ERROR RULES:
1. WRITE EVERY SINGLE FIELD (`seo_title`, `meta_description`, `lead`, EVERY bullet in `highlights`, EVERY `analysis` in `all_green_stock_notes`, `q_stock_notes`, `y_stock_notes`, `nm_stock_notes`, EVERY section `heading` & `body`, and EVERY FAQ `q` & `a`) IN PURE {lname.upper()} SCRIPT.
2. SOUND 100% HUMAN: Express every insight naturally like a native {lname} business editor. Use `\\n\\n` between short paragraphs in `sections`.
{rules}
3. PRESERVE ENGLISH DIGITS (`0-9`) & EXACT STOCK NAMES/ACRONYMS ONLY:
   - Keep `"name"` fields strictly in exact English stock names matching the input.
   - Keep numbers in English digits (`0-9`), period labels (`Sep 2026`), and standard financial acronyms (`NSE`, `BSE`, `P/E`, `P/B`, `ROE`, `ROCE`, `EPS`, `EBITDA`, `PAT`, `D/E`, `CMP`, `52W`) in English.
4. KEEP EXACT ARRAY LENGTHS, 100% OF FACTS & STRICT SEBI NEUTRALITY. Zero markdown (`**`, `##`). Escape quotes properly inside JSON strings.

VERIFIED ENGLISH MASTER REPORT:
{json.dumps({
    "seo_title": verified_en["seo_title"],
    "meta_description": verified_en["meta_description"],
    "en_pack": verified_en["en_pack"],
}, ensure_ascii=False)}

Return ONLY valid JSON inside `"pack"`:
{{
  "pack": {{
    "seo_title": "Crisp high-CTR {lname} Google News headline (35-90 chars) featuring the leading stocks",
    "meta_description": "Complete 95-148 char {lname} meta summary sentence for Google Search",
    "lead": "Natural {lname} lead",
    "highlights": ["H1", "H2", "H3", "H4"],
    "all_green_stock_notes": [{{"name": "Exact English Name", "analysis": "Natural {lname} commentary"}}],
    "q_stock_notes": [{{"name": "Exact English Name", "analysis": "Natural {lname} commentary"}}],
    "y_stock_notes": [{{"name": "Exact English Name", "analysis": "Natural {lname} commentary"}}],
    "nm_stock_notes": [{{"name": "Exact English Name", "analysis": "Natural {lname} commentary"}}],
    "sections": [{{"heading": "Natural {lname} Heading", "body": "Crisp paragraphs (use \\n\\n)"}}],
    "faqs": [{{"q": "Natural {lname} Q?", "a": "Natural {lname} A"}}]
  }}
}}
"""
    parsed = call_gemini_parsed_json(prompt, temperature=0.32, max_attempts=3, label=f"{lang_code.upper()}-DRAFT")
    return clean_grammar_typos(enforce_english_digits(parsed), lang_hint=lang_code) if parsed else None


def audit_and_fix_native_mega(pack_obj, lang_code, verified_en, py_failures):
    lname = LANG_UI[lang_code]["name"]
    style, rules = _get_native_top10_rules(lang_code)
    alerts = (
        "CRITICAL ERRORS TO FIX 100%:\n- " + "\n- ".join(py_failures)
        if py_failures else
        f"Python Gate passed 100/100! Now do a ruthless native {lname} Chief Editor check ({style}) — eliminate any robotic translation, grammar slips, or mixed scripts."
    )
    prompt = f"""
You are the Ruthless Native {lname} Chief Editor of 'Market Munafa'.
Audit and polish this {lname} fundamental report JSON so it reads 100% HUMAN-WRITTEN and preserves exact array lengths and numbers from English.
{alerts}
{rules}
Give `"editor_score": 100` AND `"issues_found": []` ONLY when ZERO errors and ZERO unnatural sentences remain.

VERIFIED ENGLISH TITLE & LEAD REFERENCE:
{json.dumps({"seo_title": verified_en["seo_title"], "lead": verified_en["en_pack"].get("lead")}, ensure_ascii=False)}

CURRENT {lname.upper()} PACK:
{json.dumps(pack_obj, ensure_ascii=False)}

Return ONLY valid JSON containing ALL keys of `pack` PLUS `"editor_score"` (int 0-100) and `"issues_found"` (list).
"""
    parsed = call_gemini_parsed_json(prompt, temperature=0.12, max_attempts=3, label=f"{lang_code.upper()}-AUDIT")
    return clean_grammar_typos(enforce_english_digits(parsed), lang_hint=lang_code) if parsed else None


def generate_and_verify_5_lang_mega_article(top_5_green, top_5_q, top_5_y, top_5_nm, date_only_str, today_key_date, recent_titles, daily_angle):
    """ચેકપોઈન્ટ-રેઝ્યુમેબલ 5-ભાષા જનરેટર (.top10_draft_cache.json)."""
    cache = load_draft_cache(today_key_date)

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
    all_stocks = top_5_green + top_5_q + top_5_y + top_5_nm
    entity_blob = " ".join(f"{s['name']} {s.get('symbol', '')} {s.get('sector', '')}" for s in all_stocks)
    all_entity_words = {w.lower() for w in re.findall(r"[A-Za-z]{2,}", entity_blob)}

    # 1. અંગ્રેજી માસ્ટર (કેશમાં હોય તો સીધું રીયુઝ કરો)
    verified_en = cache.get("verified_en")
    if isinstance(verified_en, dict) and verified_en.get("en_pack") and verified_en.get("seo_title"):
        print("♻️ [EN] Reusing verified 200/200 English mega-draft from checkpoint cache (0 API calls)!")
    else:
        print("✍️ [EN] Drafting complete organic English mega-article...")
        en_bundle = step1_draft_organic_english_mega(top_5_green, top_5_q, top_5_y, top_5_nm, date_only_str, recent_titles, daily_angle)
        if not en_bundle or not en_bundle.get("en_pack"):
            return None
        time.sleep(1.5)

        verified_en = None
        for rnd in range(1, MAX_AUDIT_FIX_ROUNDS + 1):
            _, pre_fails = run_hard_python_gate_en(en_bundle, expected_counts, expected_names)
            audited = audit_and_fix_english_mega(en_bundle, raw_payload, pre_fails)
            if not audited:
                time.sleep(2)
                continue
            ed_score = int(audited.get("editor_score", 0))
            ed_issues = [str(x).strip() for x in (audited.get("issues_found") or []) if str(x).strip()]
            post_py, post_fails = run_hard_python_gate_en(audited, expected_counts, expected_names)
            print(f"📊 [EN] Round {rnd}/{MAX_AUDIT_FIX_ROUNDS} -> Py: {post_py}/100 + Ed: {ed_score}/100 = {post_py + ed_score}/200")
            if post_fails:
                print(f"   ❌ [EN] Py Errors: {post_fails[:3]}")
            if ed_issues:
                print(f"   📝 [EN] Ed Notes: {ed_issues[:3]}")
            if (post_py + ed_score) >= REQUIRED_TOTAL_SCORE and post_py == 100 and ed_score == 100 and not post_fails and not ed_issues:
                verified_en = {k: v for k, v in audited.items() if k not in ("editor_score", "issues_found")}
                break
            en_bundle = {k: v for k, v in audited.items() if k not in ("editor_score", "issues_found")}
            time.sleep(2.0)

        if not verified_en:
            print("❌ [EN] Rejected: did not pass 200/200 gate.")
            return None

        cache["verified_en"] = verified_en
        cache["lang_packs"]["en"] = {
            "seo_title": verified_en["seo_title"],
            "meta_description": verified_en["meta_description"],
            **verified_en["en_pack"],
        }
        save_draft_cache(cache)
        print(f"💾 [EN] Saved 200/200 checkpoint to {DRAFT_CACHE_FILE}.")

    lang_packs = dict(cache.get("lang_packs") or {})
    lang_packs["en"] = {
        "seo_title": verified_en["seo_title"],
        "meta_description": verified_en["meta_description"],
        **verified_en["en_pack"],
    }

    # 2. ગુજરાતી, હિન્દી, તમિલ અને તેલુગુ (કેશમાં હોય તે સીધી રીયુઝ કરો)
    for lc in ACTIVE_LANGS:
        if lc == "en":
            continue
        cached_lp = lang_packs.get(lc)
        if isinstance(cached_lp, dict) and cached_lp.get("seo_title") and cached_lp.get("sections"):
            print(f"♻️ [{lc.upper()}] Reusing verified 200/200 {LANG_UI[lc]['name']} draft from checkpoint cache (0 API calls)!")
            continue

        print(f"✍️ [{lc.upper()}] Writing native {LANG_UI[lc]['name']} mega-article...")
        res = write_native_mega_pack(verified_en, lc)
        if not res or not res.get("pack"):
            print(f"❌ [{lc.upper()}] Native draft generation failed (earlier languages remain saved in cache).")
            return None

        cur_pack = res["pack"]
        time.sleep(1.5)
        verified_native = None
        for rnd in range(1, MAX_AUDIT_FIX_ROUNDS + 1):
            _, pre_fails = run_hard_python_gate_native(cur_pack, lc, expected_counts, all_entity_words)
            audited = audit_and_fix_native_mega(cur_pack, lc, verified_en, pre_fails)
            if not audited:
                time.sleep(2)
                continue
            ed_score = int(audited.get("editor_score", 0))
            ed_issues = [str(x).strip() for x in (audited.get("issues_found") or []) if str(x).strip()]
            post_py, post_fails = run_hard_python_gate_native(audited, lc, expected_counts, all_entity_words)
            print(f"📊 [{lc.upper()}] Round {rnd}/{MAX_AUDIT_FIX_ROUNDS} -> Py: {post_py}/100 + Ed: {ed_score}/100 = {post_py + ed_score}/200")
            if post_fails:
                print(f"   ❌ [{lc.upper()}] Py Errors: {post_fails[:3]}")
            if ed_issues:
                print(f"   📝 [{lc.upper()}] Ed Notes: {ed_issues[:3]}")
            if (post_py + ed_score) >= REQUIRED_TOTAL_SCORE and post_py == 100 and ed_score == 100 and not post_fails and not ed_issues:
                verified_native = {k: v for k, v in audited.items() if k not in ("editor_score", "issues_found")}
                break
            cur_pack = {k: v for k, v in audited.items() if k not in ("editor_score", "issues_found")}
            time.sleep(2.0)

        if not verified_native:
            print(f"❌ [{lc.upper()}] Rejected: did not pass 200/200 gate (earlier languages remain saved in cache).")
            return None

        lang_packs[lc] = verified_native
        cache["lang_packs"][lc] = verified_native
        save_draft_cache(cache)
        print(f"💾 [{lc.upper()}] Saved 200/200 checkpoint to {DRAFT_CACHE_FILE}.")

    print(f"✅ ALL {len(ACTIVE_LANGS)} LANGUAGES PASSED 200/200 ZERO-ERROR ORGANIC QUALITY GATE!")
    return {
        "seo_title": verified_en["seo_title"],
        "meta_description": verified_en["meta_description"],
        "thumb_headline": verified_en.get("thumb_headline", "BEST FUNDAMENTAL STOCKS SCREEN"),
        "lang_packs": lang_packs,
    }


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
# 9. STANDALONE 5-LANGUAGE ALL-GREEN SCORECARD HTML BUILDER
# ==========================================
def _paragraphs_html(body_text):
    chunks = [p.strip() for p in re.split(r"\n\s*\n", str(body_text or "").strip()) if p.strip()]
    return "".join(
        f"<p style='font-size:15.5px; line-height:1.85; color:#1e293b; margin-bottom:14px;'>{html.escape(ch)}</p>"
        for ch in chunks
    )


def render_comparison_table_html(top_5_green, top_5_q, top_5_y, th_cols):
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
            <th style="padding:9px 6px;">{html.escape(th_cols[0])}</th>
            <th style="padding:9px 6px;">{html.escape(th_cols[1])}</th>
            <th style="padding:9px 6px; text-align:right;">{html.escape(th_cols[2])}</th>
            <th style="padding:9px 6px; text-align:right;">{html.escape(th_cols[3])}</th>
            <th style="padding:9px 6px; text-align:right;">{html.escape(th_cols[4])}</th>
            <th style="padding:9px 6px; text-align:right;">{html.escape(th_cols[5])}</th>
            <th style="padding:9px 6px; text-align:right;">{html.escape(th_cols[6])}</th>
            <th style="padding:9px 6px; text-align:right;">{html.escape(th_cols[7])}</th>
          </tr>
        </thead>
        <tbody>{rows_html}</tbody>
      </table>
    </div>
    """


def render_all_green_cards_html(stocks, notes_list, lang_code):
    if not stocks:
        return ""
    t = LANG_UI[lang_code]["green_card"]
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
          <h3 style="margin:0 0 8px 0; font-size:17.5px; font-weight:800; color:#0f172a; border-bottom:2px solid #0284c7; padding-bottom:8px;">
            {idx}. {esc_n}{sym_badge} <span style="font-size:14px; font-weight:700; color:#15803d;">(CMP: ₹{fmt_num(s['price'], 2)} | 52W High: ₹{fmt_num(s['high_52w'], 2)})</span>
          </h3>
          <ul style="margin:10px 0 12px 0; padding-left:18px; font-size:14.2px; line-height:1.85; color:#1e293b;">
            <li><strong>{html.escape(t['biz'])}:</strong> {esc_sec}{(' — ' + esc_about) if esc_about else ''}</li>
            <li><strong>{html.escape(t['fin'])} ({html.escape(s['q_period'])}):</strong> Revenue: ₹{fmt_num(s['q_rev_curr'], 1)} Cr ({fmt_pct(s['q_rev_growth'])} 🟢) | EBITDA: ₹{fmt_num(s['q_ebitda_curr'], 1)} Cr ({fmt_pct(s['q_ebitda_growth'])} 🟢) | Net Profit: ₹{fmt_num(s['q_np_curr'], 1)} Cr ({fmt_pct(s['q_np_growth'])} 🟢) | Annual PAT ({html.escape(s['fy_period'])}): {fmt_pct(s['y_np_growth'])} 🟢</li>
            <li><strong>Mkt Cap:</strong> ₹{fmt_num(s['mkt_cap'], 0)} Cr — {html.escape(cap_desc)} 🟢</li>
            <li><strong>P/E Ratio (TTM):</strong> {s['pe']} — {html.escape(t['pe_ok'])} 🟢</li>
            <li><strong>ROE:</strong> {s['roe']}% — {html.escape(t['roe_ok'])} 🟢</li>
            <li><strong>EPS (TTM):</strong> ₹{s['eps']} — {html.escape(t['eps_ok'])} 🟢</li>
            <li><strong>P/B Ratio:</strong> {s['pb']} | <strong>Book Value:</strong> ₹{s['book_value']} — {html.escape(t['pb_ok'])} 🟢</li>
            <li><strong>Debt to Equity:</strong> {s['de_ratio']} — {html.escape(t['de_ok'])} 🟢</li>
            <li><strong>Promoter Holding:</strong> {s['promoter_holding']}% — {html.escape(t['prom_ok'])} 🟢</li>
            <li><strong>Div Yield:</strong> {s['div_yield']}% — {html.escape(t['div_ok'])} {s['div_yield']}% 🟢</li>
            <li><strong>Face Value:</strong> ₹{s['face_value']} — {html.escape(t['fv_ok'])} ₹{s['face_value']} 🟢</li>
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


def render_stock_cards_with_notes(stocks, notes_list, start_num=1, is_bonus=False):
    out = ""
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
        border_col = "#d97706" if is_bonus else "#0f766e"

        out += f"""
        <section style="background:#ffffff; border:1px solid #cbd5e1; border-top:4px solid {border_col}; border-radius:10px; padding:16px; margin-bottom:20px;">
          <h3 style="margin:0 0 6px 0; font-size:17px; font-weight:700; color:#0f172a;">
            {num}. {esc_n}{sym_badge} <span style="font-size:13px; color:#64748b; font-weight:600;">({esc_cap} | {esc_sec})</span>
          </h3>
          <div style="font-size:12px; color:#64748b; margin-bottom:10px;">
            Periods: Quarter ({html.escape(s['q_period'])}) &nbsp;|&nbsp; Annual ({html.escape(s['fy_period'])})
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
                  <td style="padding:7px 5px; color:#64748b;">Qtr Rev / EBITDA</td><td style="padding:7px 5px; text-align:right; font-weight:600;">₹{fmt_num(s['q_rev_curr'], 1)} Cr ({fmt_pct(s['q_rev_growth'])}) / {fmt_pct(s['q_ebitda_growth'])}</td>
                  <td style="padding:7px 5px; color:#64748b; border-left:1px solid #e2e8f0;">Qtr PAT / Annual</td><td style="padding:7px 5px; text-align:right; font-weight:700; color:#1d4ed8;">₹{fmt_num(s['q_np_curr'], 1)} Cr ({fmt_pct(s['q_np_growth'])}) / {fmt_pct(s['y_np_growth'])}</td>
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


def build_single_lang_mega_html(
    lang_code, pack, top_5_green, top_5_q, top_5_y, top_5_nm,
    green_chart, q_chart, y_chart, nm_chart, related_posts, date_only_str, ist_now
):
    ui = LANG_UI[lang_code]
    iso_date = ist_now.isoformat(timespec="seconds")
    display_time = ist_now.strftime("%B %d, %Y, %I:%M %p IST")

    post_title = str(pack["seo_title"]).strip()
    meta_desc = clean_meta_description(pack.get("meta_description") or pack.get("lead", ""), max_len=155, lang_code=lang_code)
    uid = hashlib.md5(f"{post_title}|{iso_date}|{lang_code}".encode("utf-8")).hexdigest()[:8]
    hero_placeholder = "__MM_THUMB_URL__"

    lang_links = []
    for code in ACTIVE_LANGS:
        lbl = LANG_UI[code]["btn"]
        if code == lang_code:
            lang_links.append(
                f'<span aria-current="page" style="padding:8px 16px; border:1px solid #0f172a; border-radius:6px; background:#0f172a; color:#ffffff; font-weight:700; font-size:14px;">{html.escape(lbl)}</span>'
            )
        else:
            lang_links.append(
                f'<a href="__MM_URL_{code.upper()}__" hreflang="{LANG_UI[code]["in_lang"]}" style="padding:8px 16px; border:1px solid #cbd5e1; border-radius:6px; background:#ffffff; color:#0f172a; font-weight:700; font-size:14px; text-decoration:none;">{html.escape(lbl)}</a>'
            )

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

    comp_table_html = render_comparison_table_html(top_5_green, top_5_q, top_5_y, ui["th_comp"])
    hi_li = "".join(f"<li style='margin-bottom:8px; line-height:1.7;'>{html.escape(str(x))}</li>" for x in (pack.get("highlights") or []))

    green_cards = render_all_green_cards_html(top_5_green, pack.get("all_green_stock_notes") or [], lang_code)
    q_cards = render_stock_cards_with_notes(top_5_q, pack.get("q_stock_notes") or [], start_num=1, is_bonus=False)
    y_cards = render_stock_cards_with_notes(top_5_y, pack.get("y_stock_notes") or [], start_num=len(top_5_q) + 1, is_bonus=False)
    nm_cards = render_stock_cards_with_notes(top_5_nm, pack.get("nm_stock_notes") or [], start_num=1, is_bonus=True)

    sec_html = "".join(
        f"<h2 style='font-size:19px; font-weight:800; color:#0f172a; margin:26px 0 10px 0; border-left:4px solid #1d4ed8; padding-left:10px;'>{html.escape(str(sec.get('heading', '')))}</h2>"
        f"{_paragraphs_html(sec.get('body', ''))}"
        for sec in (pack.get("sections") or []) if sec.get("body")
    )

    faq_html = ""
    faq_schema_list = []
    for fq in (pack.get("faqs") or []):
        q_raw, a_raw = str(fq.get("q", "")).strip(), str(fq.get("a", "")).strip()
        if q_raw and a_raw:
            q_clean = re.sub(r"^(?:Q|પ્ર|प्र|கே|ప్ర)\s*[:：]\s*", "", q_raw, flags=re.I)
            faq_html += (
                f"<div style='background:#f8fafc; border:1px solid #e2e8f0; border-radius:8px; padding:13px 15px; margin-bottom:11px;'>"
                f"<h3 style='margin:0 0 6px 0; font-size:15.5px; font-weight:700; color:#0f172a;'>{ui['q_prefix']} {html.escape(q_clean)}</h3>"
                f"<p style='margin:0; font-size:14.5px; line-height:1.7; color:#334155;'>{html.escape(a_raw)}</p>"
                f"</div>"
            )
            faq_schema_list.append({"@type": "Question", "name": clean_md(q_clean), "acceptedAnswer": {"@type": "Answer", "text": clean_md(a_raw)}})

    green_chart_html = f'<div style="text-align:center; margin:12px 0 18px 0;"><img src="{green_chart}" alt="Top All-Green Fundamental Stocks ROE Chart ({date_only_str})" width="750" height="370" loading="lazy" style="max-width:100%; height:auto; border-radius:8px; border:1px solid #bbf7d0;" /></div>' if green_chart else ""
    q_chart_html = f'<div style="text-align:center; margin:12px 0 18px 0;"><img src="{q_chart}" alt="Top 5 Quarterly Profit Growth Chart ({date_only_str})" width="750" height="370" loading="lazy" style="max-width:100%; height:auto; border-radius:8px; border:1px solid #e2e8f0;" /></div>' if q_chart else ""
    y_chart_html = f'<div style="text-align:center; margin:12px 0 18px 0;"><img src="{y_chart}" alt="Top 5 Annual Profit Growth Chart ({date_only_str})" width="750" height="370" loading="lazy" style="max-width:100%; height:auto; border-radius:8px; border:1px solid #e2e8f0;" /></div>' if y_chart else ""
    nm_chart_html = f'<div style="text-align:center; margin:12px 0 18px 0;"><img src="{nm_chart}" alt="Low-Debt Stocks Below 52-Week High Chart ({date_only_str})" width="750" height="370" loading="lazy" style="max-width:100%; height:auto; border-radius:8px; border:1px solid #e2e8f0;" /></div>' if nm_chart else ""

    toc_i = ui["toc_items"]
    toc_html = f"""
    <nav aria-label="Table of Contents" style="background:#f1f5f9; border:1px solid #cbd5e1; border-radius:8px; padding:12px 16px; margin-bottom:18px; font-size:14px;">
      <strong style="color:#0f172a;">{html.escape(ui['toc'])}:</strong>
      <div style="display:flex; flex-wrap:wrap; gap:10px 16px; margin-top:6px;">
        <a href="#comparison-table" style="color:#1d4ed8; text-decoration:none; font-weight:600;">{html.escape(toc_i[0])}</a>
        {f'<a href="#part-all-green" style="color:#15803d; text-decoration:none; font-weight:700;">{html.escape(toc_i[1].format(n=len(top_5_green)))}</a>' if top_5_green else ''}
        <a href="#part1-quarterly" style="color:#1d4ed8; text-decoration:none; font-weight:600;">{html.escape(toc_i[2])}</a>
        <a href="#part2-annual" style="color:#1d4ed8; text-decoration:none; font-weight:600;">{html.escape(toc_i[3])}</a>
        <a href="#part3-52w-bonus" style="color:#1d4ed8; text-decoration:none; font-weight:600;">{html.escape(toc_i[4])}</a>
        <a href="#faqs-section" style="color:#1d4ed8; text-decoration:none; font-weight:600;">{html.escape(toc_i[5])}</a>
      </div>
    </nav>
    """

    green_section_block = f"""
      <h2 id="part-all-green" style="font-size:19.5px; font-weight:800; color:#14532d; margin:26px 0 12px 0; background:#f0fdf4; padding:11px 14px; border-left:5px solid #16a34a; border-radius:6px;">
        {html.escape(ui['part_green'].format(n=len(top_5_green)))}
      </h2>
      {green_chart_html}
      {green_cards}
    """ if top_5_green else ""

    rel_li = ""
    for rp in (related_posts or [])[:4]:
        rp_langs = rp.get("langs") if isinstance(rp.get("langs"), dict) else {}
        rp_loc = rp_langs.get(lang_code) if isinstance(rp_langs.get(lang_code), dict) else {}
        rp_url = normalize_marketmunafa_url(rp_loc.get("url") or rp.get("url", ""))
        rp_ttl = rp_loc.get("title") or rp.get("title", "")
        if rp_url and rp_ttl:
            rel_li += f"<li style='margin-bottom:7px;'><a href='{html.escape(rp_url, quote=True)}' style='color:#1d4ed8; font-weight:600; text-decoration:none;'>{html.escape(rp_ttl)}</a></li>"

    internal_links = f"""
    <div style="background:#f8fafc; border:1px solid #cbd5e1; border-radius:8px; padding:15px 18px; margin:22px 0; font-size:14.5px; color:#0f172a;">
      <strong>{html.escape(ui['also_read'])}</strong>
      <ul style="margin:8px 0 0 0; padding-left:20px; line-height:1.75;">
        {rel_li}
        <li style="margin-bottom:6px;"><a href="{BLOG_BASE_URL}/results.html" style="color:#0f766e; font-weight:700; text-decoration:none;">{html.escape(ui['res_dash'])}</a></li>
        <li style="margin-bottom:6px;"><a href="{BLOG_BASE_URL}/orders.html" style="color:#1d4ed8; font-weight:700; text-decoration:none;">{html.escape(ui['ord_dash'])}</a></li>
        <li style="margin-bottom:6px;"><a href="{BLOG_BASE_URL}/tools.html#research" style="color:#0f766e; font-weight:700; text-decoration:none;">{html.escape(ui['research_link'])}</a></li>
        <li><a href="{BLOG_BASE_URL}/tools.html" style="color:#1d4ed8; font-weight:600; text-decoration:none;">{html.escape(ui['calc_link'])}</a></li>
      </ul>
    </div>
    """

    keyword_list = list(dict.fromkeys(
        [s["name"] for s in (top_5_green[:3] + top_5_q[:2] + top_5_y[:2])]
        + ["Best Fundamental Stocks India", "All Green Fundamental Stocks", "Low Debt Stocks India", "High ROE Low PE Stocks", "Quarterly Results India"]
    ))

    schema_json = json.dumps(
        [
            {
                "@context": "https://schema.org",
                "@type": "NewsArticle",
                "headline": post_title[:110],
                "description": clean_md(meta_desc)[:155],
                "articleSection": "Indian Stock Market",
                "inLanguage": ui["in_lang"],
                "isAccessibleForFree": True,
                "keywords": ", ".join(keyword_list),
                "image": {"@type": "ImageObject", "url": hero_placeholder, "width": 1280, "height": 720},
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

    esc_title_attr = html.escape(post_title, quote=True)
    esc_title_txt = html.escape(post_title)

    full_html = f"""
    <script type="application/ld+json">{schema_json}</script>
    <article id="mm-post-{uid}" style="font-family: {ui['font_css']}; max-width: 840px; margin: 0 auto; color: #1e293b; line-height: 1.85; box-sizing: border-box;">
      <figure style="text-align:center; margin: 0 0 18px 0;">
        <img src="{hero_placeholder}" alt="{esc_title_attr}" title="{esc_title_attr}" width="1280" height="720" loading="eager" fetchpriority="high" style="width:100%; height:auto; border-radius:12px; box-shadow:0 4px 16px rgba(15,23,42,0.12);" />
        <figcaption style="font-size: 12.5px; color: #64748b; margin-top: 6px;">{esc_title_txt} | Market Munafa</figcaption>
      </figure>

      <div style="font-size: 13px; color: #64748b; text-align: center; margin-bottom: 14px;">
        {html.escape(ui['pub_lbl'])}: <time datetime="{iso_date}">{display_time}</time> &nbsp;|&nbsp; {html.escape(ui['by_lbl'])} <a href="{BLOG_BASE_URL}/about.html" style="color:#0f172a; font-weight:600; text-decoration:none;">{html.escape(AUTHOR_NAME)}</a> (Market Munafa Desk)
      </div>

      <nav class="mm-langbar" aria-label="Language Switcher" style="display:flex; flex-wrap:wrap; gap:8px; align-items:center; justify-content:center; background:#f8fafc; padding:10px 12px; border-radius:8px; border:1px solid #e2e8f0; margin-bottom:18px;">
        {"".join(lang_links)}
      </nav>

      <p style="font-size:16px; line-height:1.85; color:#0f172a; background:#f8fafc; padding:15px 18px; border-radius:8px; border:1px solid #e2e8f0; border-left:4px solid #1d4ed8; margin-bottom:16px;">
        <strong>{html.escape(ui['summary'])}:</strong> {html.escape(str(pack.get('lead', '')))}
      </p>

      {toc_html}

      <div style="background:#ffffff; border:1px solid #e2e8f0; border-left:4px solid #0f766e; border-radius:8px; padding:15px 18px; margin-bottom:20px;">
        <h2 style="margin:0 0 10px 0; font-size:18px; font-weight:800; color:#0f172a;">{html.escape(ui['highlights'])}</h2>
        <ul style="margin:0; padding-left:20px; font-size:15px; color:#1e293b;">{hi_li}</ul>
      </div>

      <h2 id="comparison-table" style="font-size:18.5px; font-weight:800; color:#0f172a; margin:22px 0 8px 0;">
        {html.escape(ui['table_title'].format(dt=date_only_str))}
      </h2>
      {comp_table_html}
      {snapshot_html}

      {green_section_block}

      <h2 id="part1-quarterly" style="font-size:19px; font-weight:800; color:#0f172a; margin:26px 0 12px 0; background:#f8fafc; padding:10px 14px; border-left:4px solid #1d4ed8; border-radius:6px;">
        {html.escape(ui['part1'])}
      </h2>
      {q_chart_html}
      {q_cards}

      <h2 id="part2-annual" style="font-size:19px; font-weight:800; color:#0f172a; margin:28px 0 12px 0; background:#f8fafc; padding:10px 14px; border-left:4px solid #0f766e; border-radius:6px;">
        {html.escape(ui['part2'])}
      </h2>
      {y_chart_html}
      {y_cards}

      <h2 id="part3-52w-bonus" style="font-size:19px; font-weight:800; color:#0f172a; margin:28px 0 12px 0; background:#f8fafc; padding:10px 14px; border-left:4px solid #d97706; border-radius:6px;">
        {html.escape(ui['part3'])}
      </h2>
      {nm_chart_html}
      {nm_cards}

      {sec_html}

      <div style="background:#f8fafc; border:1px solid #cbd5e1; border-radius:8px; padding:14px 16px; margin:22px 0;">
        <h3 style="margin:0 0 6px 0; font-size:15.5px; font-weight:800; color:#0f172a;">{html.escape(ui['method_title'])}</h3>
        <p style="margin:0; font-size:14px; line-height:1.7; color:#334155;">{html.escape(ui['method_body'].format(dt=date_only_str))}</p>
      </div>

      <div id="faqs-section" style="margin:24px 0;">
        <h2 style="font-size:19px; font-weight:800; color:#0f172a; margin-bottom:12px; border-left:4px solid #0f766e; padding-left:10px;">{html.escape(ui['faq'])}</h2>
        {faq_html}
      </div>

      {internal_links}

      <hr style="border: none; border-top: 1px solid #e2e8f0; margin: 22px 0;" />
      <p style="font-size: 12.5px; color: #64748b; line-height: 1.65;">
        <strong>{html.escape(ui['disclaimer_lbl'])}:</strong> {html.escape(ui['disclaimer_txt'])}
      </p>
    </article>
    """
    return full_html, meta_desc


def run_final_pre_publish_html_gate(lang_payloads):
    errors = []
    for lc, item in lang_payloads.items():
        body = str(item.get("body_html") or "")
        if "workers.dev" in body.lower():
            errors.append(f"[{lc}] workers.dev URL leaked into final HTML.")
        if ARABIC_URDU_RE.search(body):
            errors.append(f"[{lc}] Arabic/Urdu characters leaked into final HTML.")
        if lc != "en":
            no_bar = re.sub(r'<nav\s+class="mm-langbar".*?</nav>', " ", body, flags=re.I | re.S)
            no_ld = re.sub(r'<script[^>]*>.*?</script>', " ", no_bar, flags=re.I | re.S)
            for other_c, rng in SCRIPT_RANGES.items():
                if other_c != lc and re.search(f"[{rng}]", strip_html(no_ld)):
                    errors.append(f"[{lc}] Cross-script leak from '{other_c}' detected in final HTML.")
        ld_blocks = re.findall(r'<script type="application/ld\+json">(.*?)</script>', body, flags=re.S)
        if not ld_blocks:
            errors.append(f"[{lc}] Missing JSON-LD schema.")
        for idx, blk in enumerate(ld_blocks, 1):
            try:
                json.loads(blk)
            except Exception as je:
                errors.append(f"[{lc}] Invalid JSON-LD #{idx}: {je}")
    if errors:
        raise ValueError("FINAL PRE-PUBLISH HTML GATE BLOCKED POST -> " + " | ".join(errors))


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
    today_key_date = ist_now.strftime("%Y-%m-%d")
    today_key = f"{today_key_date}|top10_debtfree_single_article"
    force_run = os.environ.get("FORCE_RUN", "false").strip().lower() == "true"
    daily_angle = DAILY_EDITORIAL_ANGLES[ist_now.timetuple().tm_yday % len(DAILY_EDITORIAL_ANGLES)]

    cache = load_draft_cache(today_key_date)
    cached_langs = set((cache.get("lang_packs") or {}).keys())

    print(f"🌐 Active Canonical Domain: {BLOG_BASE_URL}")
    print(f"🌐 Active Languages: {', '.join(lc.upper() for lc in ACTIVE_LANGS)} | Already Cached Today: {', '.join(sorted(lc.upper() for lc in cached_langs)) or 'None'}")
    print(f"⏱️ Gemini Quota Remaining Today: {GEMINI_LIMITER.remaining_today()}/{GEMINI_MAX_PER_DAY} (Cap: {GEMINI_MAX_PER_MINUTE}/min)")

    if not force_run and is_posted_today(today_key):
        print(f"⏭️ આજનો ({date_only_str}) Top 10 All-Green આર્ટિકલ પહેલેથી પબ્લિશ થઈ ચૂક્યો છે — ડુપ્લીકેટ ટાળવા સ્કિપ કર્યું.")
        return

    pending_langs = [lc for lc in ACTIVE_LANGS if lc not in cached_langs]
    if pending_langs and not GEMINI_LIMITER.can_call(len(pending_langs) * 2):
        print(f"🛑 Remaining Gemini quota ({GEMINI_LIMITER.remaining_today()}) insufficient for pending languages: {pending_langs}.")
        return

    recent_posts = fetch_existing_posts(limit=50) or []
    recent_titles = list(dict.fromkeys(
        [p.get("title", "").strip() for p in recent_posts if p.get("title")] + get_recent_db_titles(limit=30)
    ))

    # જો આજના સ્કેન થયેલા સ્ટોક્સ પહેલેથી કેશમાં હોય તો Playwright ફરી ચલાવ્યા વગર સીધા વાપરો
    cached_stocks = cache.get("stocks")
    if isinstance(cached_stocks, dict) and (cached_stocks.get("top_5_green") or cached_stocks.get("top_5_q")):
        top_5_green = cached_stocks.get("top_5_green") or []
        top_5_q = cached_stocks.get("top_5_q") or []
        top_5_y = cached_stocks.get("top_5_y") or []
        top_5_nm = cached_stocks.get("top_5_nm") or []
        print(f"♻️ 1. Reusing today's cached stock scan ({len(top_5_green)} All-Green, {len(top_5_q)} Quarterly, {len(top_5_y)} Annual, {len(top_5_nm)} Bonus)!")
    else:
        print("🔍 1. Top 5 All-Green (🟢) અને Low-Debt સ્ટોક્સનું લાઈવ સ્કેનિંગ શરૂ...")
        top_5_green, top_5_q, top_5_y, top_5_nm = scan_best_stocks()
        if not top_5_green and not top_5_q and not top_5_y:
            print("⚠️ હાલ કડક ફિલ્ટર મુજબના શેર્સ મળ્યા નથી.")
            return
        cache["stocks"] = {
            "top_5_green": top_5_green,
            "top_5_q": top_5_q,
            "top_5_y": top_5_y,
            "top_5_nm": top_5_nm,
        }
        save_draft_cache(cache)
        print(f"💾 Saved today's scanned stocks to {DRAFT_CACHE_FILE}.")

    print(f"✅ {len(top_5_green)} All-Green (🟢), {len(top_5_q)} Quarterly, {len(top_5_y)} Annual, અને {len(top_5_nm)} Bonus શેર્સ તૈયાર. કડક 200/200 વેરિફિકેશન શરૂ...")
    try:
        verified = generate_and_verify_5_lang_mega_article(
            top_5_green, top_5_q, top_5_y, top_5_nm, date_only_str, today_key_date, recent_titles, daily_angle
        )
    except DailyGeminiQuotaExhausted as qe:
        print(f"🛑 {qe}")
        return

    if not verified:
        print("🚫 200/200 સ્કોર પાસ ન થવાથી આર્ટિકલ પબ્લિશ કર્યો નથી (પૂર્ણ થયેલી ભાષાઓ કેશમાં સેવ છે).")
        return

    final_title = ensure_unique_title(verified["seo_title"], recent_titles, top_5_green, top_5_q, top_5_y, date_only_str)
    verified["seo_title"] = final_title
    verified["lang_packs"]["en"]["seo_title"] = final_title

    print("🎨 2. અલગ સ્ટુડિયો થીમ સાથે ઓટો-થમ્બનેલ અને 4 બાર-ચાર્ટ બની રહ્યા છે...")
    save_key = f"{today_key}|force_{ist_now.strftime('%H%M%S')}" if force_run else today_key
    theme_idx = get_total_posted_count()
    slug_id = hashlib.md5(f"{save_key}|{final_title}".encode()).hexdigest()[:10]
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

    lang_payloads = {}
    for lc in ACTIVE_LANGS:
        pack = verified["lang_packs"][lc]
        body_html, meta_desc = build_single_lang_mega_html(
            lc, pack, top_5_green, top_5_q, top_5_y, top_5_nm,
            green_chart, q_chart, y_chart, nm_chart, recent_posts, date_only_str, ist_now,
        )
        lang_payloads[lc] = {
            "title": str(pack["seo_title"]).strip()[:115],
            "body_html": body_html,
            "description": meta_desc,
        }

    run_final_pre_publish_html_gate(lang_payloads)

    print(f"🚀 3. marketmunafa.com પર {len(ACTIVE_LANGS)} ભાષાની પોસ્ટ 1 એટોમિક કમિટમાં પબ્લિશ થઈ રહી છે...")
    labels = ["TOP 10 STOCKS", "DEBT FREE 10 STOCKS", "STOCKS RESULT"]
    try:
        pub_res = publish_multilingual_to_website(
            lang_payloads=lang_payloads,
            labels=labels,
            thumb_url="",
            local_thumb_path=local_thumb_path,
        )
    except Exception as exc:
        print(f"⚠️ Website Publish Error (all 5 drafts stay saved in cache for next retry): {exc}")
        return

    live_url = pub_res.get("url", "")
    all_urls = pub_res.get("urls", {"en": live_url})
    if live_url:
        final_live_url = normalize_marketmunafa_url(live_url)
        save_posted_record(save_key, final_title, final_live_url)
        clear_draft_cache()
        print("✅ Published 5-LANGUAGE 200/200 Verified All-Green Fundamental Article in 1 Atomic Commit:")
        for lc, u in all_urls.items():
            print(f"   🔗 [{lc.upper()}] {normalize_marketmunafa_url(u)}")
    else:
        print("⚠️ Website publish failed (drafts preserved in cache).")


if __name__ == "__main__":
    main()
