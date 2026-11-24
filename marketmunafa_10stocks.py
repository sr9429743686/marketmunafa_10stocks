import os
import re
import io
import html
import json
import time
import base64
import statistics
import urllib.parse
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
import requests
from bs4 import BeautifulSoup, Comment
from curl_cffi import requests as c_requests
from PIL import Image, ImageDraw, ImageFont
from google import genai
from playwright.sync_api import sync_playwright

# ==========================================
# 1. API KEYS & CREDENTIALS (GitHub Secrets)
# ==========================================
CLIENT_ID = os.environ.get("CLIENT_ID", "").strip('"\' ')
CLIENT_SECRET = os.environ.get("CLIENT_SECRET", "").strip('"\' ')
REFRESH_TOKEN = os.environ.get("REFRESH_TOKEN", "").strip('"\' ')
BLOG_ID = os.environ.get("BLOG_ID", "6996150531679127159").strip('"\' ')
BLOG_BASE_URL = os.environ.get("BLOG_BASE_URL", "https://marketmunafa.blogspot.com").strip('"\' ').rstrip("/")
IMGBB_API_KEY = os.environ.get("IMGBB_API_KEY", "").strip('"\' ')

GEMINI_KEYS = [
    k.strip('"\' ')
    for k in [
        os.environ.get("GEMINI_API_KEY_1", ""),
        os.environ.get("GEMINI_API_KEY_2", ""),
        os.environ.get("GEMINI_API_KEY", ""),
    ]
    if k and k.strip('"\' ')
]

AUTHOR_PHOTO_PATH = "author_photo.png"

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

BAD_NEWS_KEYWORDS = [
    "fraud", "scam", "sebi ban", "sebi action", "ed raid", "income tax raid",
    "default", "bankruptcy", "insolvency", "nclt", "arrest", "penalty",
    "pledge", "crash", "downgrade", "fir ", "investigation", "delist", "raid"
]

LANGUAGES = [
    ("gu", "Gujarati", "ગુજરાતી"),
    ("en", "English", "English"),
    ("hi", "Hindi", "हिन्दी"),
]


def get_ist_now():
    return datetime.now(timezone.utc) + timedelta(hours=5, minutes=30)


def fmt_pct(val):
    try:
        v = float(val)
        return f"{v:+.1f}%"
    except Exception:
        return "0.0%"


def build_url(domain_parts, path=""):
    return "https://" + ".".join(domain_parts) + path


# ==========================================
# 2. PERMANENT IMAGE UPLOADER (NO EXPIRY)
# ==========================================
def upload_image_and_get_url(image_bytes, filename="thumbnail.jpg"):
    # 1. Permanent ImgBB upload (if IMGBB_API_KEY is set in GitHub Secrets)
    if IMGBB_API_KEY:
        try:
            imgbb_url = build_url(["api", "imgbb", "com"], "/1/upload")
            b64_img = base64.b64encode(image_bytes).decode("utf-8")
            res = requests.post(imgbb_url, data={"key": IMGBB_API_KEY, "image": b64_img}, timeout=25)
            if res.status_code == 200:
                j = res.json()
                if j.get("success") and j.get("data", {}).get("url"):
                    return j["data"]["url"]
        except Exception:
            pass

    # 2. Permanent Catbox.moe upload
    try:
        catbox_url = build_url(["catbox", "moe"], "/user/api.php")
        res = requests.post(
            catbox_url,
            data={"reqtype": "fileupload"},
            files={"fileToUpload": (filename, image_bytes, "image/jpeg")},
            timeout=30,
        )
        if res.status_code == 200 and res.text.strip().startswith("http"):
            return res.text.strip()
    except Exception:
        pass

    # 3. Clean Fallback
    return build_url(
        ["image", "pollinations", "ai"],
        "/prompt/Indian%20stock%20market%20clean%20analytics%20green%20chart%20navy%20background?width=1280&height=720&nologo=true",
    )


# ==========================================
# 3. NEWS CHECKER (BAD NEWS FILTER + UPDATES)
# ==========================================
def check_stock_news_and_brokerage(comp_name):
    try:
        q = urllib.parse.quote(f"{comp_name} share news India")
        rss_url = build_url(["news", "google", "com"], f"/rss/search?q={q}&hl=en-IN&gl=IN&ceid=IN:en")
        res = requests.get(rss_url, headers={"User-Agent": "Mozilla/5.0"}, timeout=10)
        if res.status_code != 200:
            return False, ""

        root = ET.fromstring(res.content)
        brokerage_note = ""
        for item in root.findall(".//item")[:8]:
            title = (item.find("title").text or "").strip()
            t_low = title.lower()
            if any(bad in t_low for bad in BAD_NEWS_KEYWORDS):
                print(f"🚫 ખરાબ ન્યૂઝના કારણે {comp_name} રિજેક્ટ: {title[:65]}")
                return True, ""
            if not brokerage_note and any(k in t_low for k in ["brokerage", "outperform", "upgrade", "earnings", "order"]):
                brokerage_note = title
        return False, brokerage_note
    except Exception:
        return False, ""


# ==========================================
# 4. GEMINI MULTI-MODEL CALLER (2-STEP CHECK)
# ==========================================
def call_gemini(prompt):
    models_to_try = ["gemini-2.5-flash", "gemini-2.5-flash-lite", "gemini-2.0-flash"]
    last_err = ""
    for idx, api_key in enumerate(GEMINI_KEYS, 1):
        if not api_key or "YOUR_" in api_key:
            continue
        try:
            client = genai.Client(api_key=api_key)
            for model_name in models_to_try:
                try:
                    response = client.models.generate_content(model=model_name, contents=prompt)
                    if response and response.text:
                        return response.text.strip()
                except Exception as e:
                    last_err = f"Key#{idx} ({model_name}): {str(e)[:80]}"
                    continue
        except Exception as e:
            last_err = f"Key#{idx} Init: {str(e)[:80]}"
            continue
    if last_err:
        print(f"⚠️ Gemini Warning -> {last_err}")
    return None


def ke(text):
    """શેરના નામ, ઇન્ડિકેટર્સ અને આંકડા હંમેશા અંગ્રેજીમાં જ રહે તે માટે."""
    return f'<span class="keep-en">{html.escape(str(text))}</span>'


def build_accurate_research_html(s, is_no_movement=False):
    cap_label = "Large-Cap" if s["mkt_cap"] >= 20000 else ("Mid-Cap" if s["mkt_cap"] >= 5000 else "Small-Cap")

    if s["ind_pe"] > 0:
        pe_header = f"P/E Ratio (TTM): {s['pe']} vs Industry P/E: {s['ind_pe']}"
        if s["pe"] < s["ind_pe"] * 0.95:
            pe_txt = f"આ શેર તેના સેક્ટરના સરેરાશ ({ke(s['ind_pe'])}) કરતા સસ્તા ભાવે મળી રહ્યો છે, એટલે કે વેલ્યુએશન વાજબી છે ✅"
        elif s["pe"] <= s["ind_pe"] * 1.15:
            pe_txt = f"સેક્ટરના સરેરાશ ({ke(s['ind_pe'])}) ની આસપાસ સંતુલિત વેલ્યુએશન પર ટ્રેડ થાય છે ✅"
        else:
            pe_txt = f"સેક્ટરના સરેરાશ ({ke(s['ind_pe'])}) કરતા ઊંચો છે, એટલે કે હાલ પ્રીમિયમ ભાવે ટ્રેડ થાય છે ⚠️"
    else:
        pe_header = f"P/E Ratio (TTM): {s['pe']}"
        pe_txt = "વેલ્યુએશન નિયંત્રણમાં છે ✅" if s["pe"] <= 35 else "ઊંચા ગ્રોથના કારણે પ્રીમિયમ P/E પર ટ્રેડ થઈ રહ્યો છે ⚠️"

    roe_txt = "કંપની રોકાણકારોની મૂડી પર મજબૂત વળતર કમાઈ રહી છે ✅" if s["roe"] >= 18 else ("વળતર સંતોષકારક છે અને સુધારાની ગુંજાઈશ છે ⚠️" if s["roe"] >= 12 else "વળતર પ્રમાણમાં ઓછું છે ❌")
    eps_txt = "પ્રતિ શેર કમાણી મજબૂત છે ✅" if s["eps"] >= 15 else "કમાણી સ્થિર છે, નફો વધતા વધુ સુધરી શકે ⚠️"
    pb_txt = "બુક વેલ્યુની સરખામણીમાં ભાવ વાજબી લેવલ પર છે ✅" if s["pb"] <= 5 else "બુક વેલ્યુ કરતા શેર ઊંચા ભાવે ટ્રેડ થાય છે ⚠️"
    debt_txt = "કંપની લગભગ દેવામુક્ત (Debt-Free) છે, જે મજબૂત પાસું છે ✅" if s["de_ratio"] <= 0.10 else ("દેવું ઓછું અને નિયંત્રણમાં છે ✅" if s["de_ratio"] <= 0.45 else "દેવું થોડું વધુ છે, સાવધાની રાખવી ⚠️")
    div_txt = f"શેરધારકોને {ke(str(s['div_yield']) + '%')} ડિવિડન્ડ ચૂકવે છે ✅" if s["div_yield"] > 0 else "હાલ ડિવિડન્ડ નથી આપતી, નફો બિઝનેસના વિસ્તરણમાં વાપરે છે ⚠️"

    prom_li = ""
    if s.get("promoter_holding", 0) > 0:
        prom_status = "પ્રમોટર્સનો કંપનીમાં મજબૂત હિસ્સો દેખાય છે ✅" if s["promoter_holding"] >= 50 else "પ્રમોટર હિસ્સો સંતોષકારક છે ⚠️"
        prom_li = f"<li><strong>{ke('Promoter Holding: ' + str(s['promoter_holding']) + '%')}</strong> — {prom_status}</li>"

    biz_li = f"<li><strong>બિઝનેસ અને સેક્ટર:</strong> {ke(s['sector'])} — {html.escape(s['about_short'])}</li>" if s.get("about_short") else ""
    extra_li = ""
    if is_no_movement:
        extra_li = f"""
        <li><strong>વર્ષ દરમિયાન ભાવ કેમ વધ્યો નથી?:</strong> આ શેર તેના {ke('52W High ₹' + str(s['high_52w']))} થી હાલ {ke(str(s['pct_below_high']) + '%')} નીચે છે. સારા પરિણામ છતાં સેક્ટરમાં નફાવસૂલી અને કોન્સોલિડેશનને કારણે ભાવ અટકેલો રહ્યો છે.</li>
        <li><strong>આગળ શું ટ્રેક કરવું?:</strong> ઓછા દેવા ({ke('Debt/Equity: ' + str(s['de_ratio']))}) અને વધતા નફાને જોતા આગામી ક્વાર્ટરમાં માર્જિન અને વોલ્યુમ ટ્રેન્ડ પર નજર રાખી શકાય ✅</li>
        """
    brokerage_li = f"<li><strong>{ke('Recent Market Update:')}</strong> તાજેતરના અહેવાલો મુજબ — {ke(s['brokerage_note'])}</li>" if s.get("brokerage_note") else ""

    rev_g_str = fmt_pct(s["q_rev_growth"])
    eb_g_str = fmt_pct(s["q_ebitda_growth"])
    np_g_str = fmt_pct(s["q_np_growth"])
    ynp_g_str = fmt_pct(s["y_np_growth"])

    return f"""
    {biz_li}
    <li><strong>નાણાકીય પરિણામ:</strong> {ke('Revenue: ₹' + str(s['q_rev_curr']) + ' Cr (' + rev_g_str + ')')} | {ke('EBITDA: ₹' + str(s['q_ebitda_curr']) + ' Cr (' + eb_g_str + ')')} | {ke('Net Profit: ₹' + str(s['q_np_curr']) + ' Cr (' + np_g_str + ')')} | {ke('Annual Profit Growth: ' + ynp_g_str)} ✅</li>
    <li><strong>{ke('Mkt Cap: ₹' + str(s['mkt_cap']) + ' Cr')}</strong> — આ એક સ્થાપિત {ke(cap_label)} કંપની છે ✅</li>
    <li><strong>{ke(pe_header)}</strong> — {pe_txt}</li>
    <li><strong>{ke('ROE: ' + str(s['roe']) + '%')}</strong> — {roe_txt}</li>
    <li><strong>{ke('EPS (TTM): ₹' + str(s['eps']))}</strong> — {eps_txt}</li>
    <li><strong>{ke('P/B Ratio: ' + str(s['pb']) + ' | Book Value: ₹' + str(s['book_value']))}</strong> — {pb_txt}</li>
    <li><strong>{ke('Debt to Equity: ' + str(s['de_ratio']))}</strong> — {debt_txt}</li>
    {prom_li}
    <li><strong>{ke('Div Yield: ' + str(s['div_yield']) + '%')}</strong> — {div_txt}</li>
    <li><strong>{ke('Face Value: ₹' + str(s['face_value']))}</strong> — શેરનું મૂળ અંકિત મૂલ્ય {ke('₹' + str(s['face_value']))} છે ✅</li>
    {extra_li}
    {brokerage_li}
    <li style="background:#f8fafc; padding:12px; border-left:4px solid #1a73e8; list-style:none; margin-left:-18px; margin-top:10px; border-radius:6px;">
        <strong>📌 ફંડામેન્ટલ નિષ્કર્ષ:</strong> {ke('₹' + str(s['mkt_cap']) + ' Cr')} ના માર્કેટ કેપ, {ke(str(s['de_ratio']))} ના નીચા દેવા અને સતત નફાકારકતાને ધ્યાનમાં રાખી લાંબા ગાળાના અભ્યાસ માટે આ શેરને વોચલિસ્ટમાં રાખી શકાય.
    </li>
    """


def analyze_and_double_check_stock(stock_data, category_type="Quarterly", is_no_movement=False):
    raw_json = json.dumps(stock_data, ensure_ascii=False)
    extra_inst = ""
    if is_no_movement:
        extra_inst = f"વધારાના 2 <li> ઉમેરો: (1) વર્ષ દરમિયાન ભાવ કેમ વધ્યો નથી? (52W High ₹{stock_data['high_52w']} થી {stock_data['pct_below_high']}% નીચે હોવાનું કારણ), (2) આગામી ક્વાર્ટરમાં કયા પરિબળો ટ્રેક કરવા?"

    prompt_step1 = f"""
    તું ભારતીય શેર બજારનો SEBI-compliant Equity Research Analyst છે. નીચેના અસલી ડેટા પરથી 100% મૌલિક, તથ્યપૂર્ણ અને કુદરતી ગુજરાતી વિશ્લેષણ HTML <li> લિસ્ટમાં લખો.

    કડક નિયમો:
    1. માત્ર Raw Data માં આપેલા સચોટ આંકડા જ વાપરવા. એક પણ આંકડો ખોટો કે અંદાજિત ન હોવો જોઈએ.
    2. કોઈપણ ખરીદ-વેચાણની સલાહ કે ફિક્સ રિટર્ન/ટાર્ગેટની ગેરંટી આપવી નહીં (માત્ર શૈક્ષણિક અને ફંડામેન્ટલ વિશ્લેષણ).
    3. તમામ શેરના નામ, ઇન્ડિકેટર્સ (Mkt Cap, P/E Ratio, Industry P/E, ROE, EPS, P/B Ratio, Book Value, Debt to Equity, Div Yield, Face Value, Promoter Holding, Revenue, EBITDA, Net Profit) અને આંકડા અંગ્રેજીમાં જ રાખી <span class="keep-en">...</span> માં મૂકવા.
    4. નિશાની (✅ સારું હોય તો, ⚠️ મધ્યમ/મોંઘું હોય તો, ❌ નબળું હોય તો) લાઇનની અંતે જ મૂકો.
    5. પ્રથમ બુલેટમાં કંપનીનો બિઝનેસ અને સેક્ટર ટૂંકમાં ગુજરાતીમાં જણાવો.
    6. અંતે '📌 ફંડામેન્ટલ નિષ્કર્ષ:' લખવો.
    {extra_inst}

    Raw Data: {raw_json}
    માત્ર <li>...</li> ટેગ્સ જ આપો (કોઈ ```html કે <ul> ટેગ નહીં).
    """
    draft = call_gemini(prompt_step1)
    if not draft or "<li" not in draft:
        return build_accurate_research_html(stock_data, is_no_movement)

    time.sleep(2.0)
    prompt_step2 = f"""
    તું ચીફ ફેક્ટ-ચેકર એડિટર છે. નીચેના ડ્રાફ્ટને Raw Data સાથે ચેક કરો:
    1. શું Revenue, EBITDA, Net Profit, Mkt Cap, P/E, Industry P/E, ROE, EPS, Book Value, Debt/Equity ના આંકડા 100% સાચા છે?
    2. શું બધા અંગ્રેજી ઇન્ડિકેટર્સ, શેરના નામ અને આંકડા <span class="keep-en">...</span> માં જ છે?
    3. શું કોઈ ખોટા ટાર્ગેટ કે બાય/સેલ રિકમેન્ડેશન નથી ને?

    Raw Data: {raw_json}
    Draft HTML: {draft}
    સુધારીને માત્ર ફાઇનલ <li>...</li> HTML આપો.
    """
    verified = call_gemini(prompt_step2)
    final_html = (verified or draft).replace("```html", "").replace("```", "").strip()
    return final_html if "<li" in final_html else build_accurate_research_html(stock_data, is_no_movement)


# ==========================================
# 5. PRE-PUBLISH 3-LANGUAGE ENGINE (GU, EN, HI)
# ==========================================
def translate_batch_strings(texts, target_lang, lang_name):
    if not texts:
        return []

    prompt = f"""
    Translate the following JSON array of Gujarati stock-market research phrases into natural, fluent, publication-quality {lang_name}.
    STRICT RULES:
    - Keep any English financial terms, stock names, symbols (₹, %, ✅, ⚠️, ❌, 📌, 🚀, 🏆, 💎, ❓), and numbers strictly in English.
    - Keep exact same array length ({len(texts)} items).
    - Return ONLY a valid JSON array of strings. No markdown, no explanation.

    Input JSON:
    {json.dumps(texts, ensure_ascii=False)}
    """
    gem_res = call_gemini(prompt)
    if gem_res:
        try:
            cleaned = gem_res.replace("```json", "").replace("```", "").strip()
            parsed = json.loads(cleaned)
            if isinstance(parsed, list) and len(parsed) == len(texts):
                return [str(x) for x in parsed]
        except Exception:
            pass

    gt_base = build_url(["translate", "googleapis", "com"], "/translate_a/single")
    results = []
    for txt in texts:
        try:
            params = {"client": "gtx", "sl": "gu", "tl": target_lang, "dt": "t", "q": txt}
            r = requests.get(gt_base, params=params, timeout=10)
            if r.status_code == 200:
                data = r.json()
                trans = "".join([part[0] for part in data[0] if part[0]])
                results.append(trans if trans else txt)
            else:
                results.append(txt)
        except Exception:
            results.append(txt)
        time.sleep(0.15)
    return results


def prebuild_language_html(master_gu_html, target_lang, lang_name):
    if target_lang == "gu":
        return master_gu_html

    soup = BeautifulSoup(master_gu_html, "html.parser")
    nodes_to_translate = []

    for node in soup.find_all(string=True):
        if isinstance(node, Comment):
            continue
        parent = node.parent
        if parent and parent.name in ["script", "style"]:
            continue
        if any("keep-en" in (p.get("class") or []) for p in node.parents if hasattr(p, "get")):
            continue
        raw = str(node)
        if not raw.strip():
            continue
        if not re.search(r"[\u0A80-\u0AFF]", raw):
            continue
        nodes_to_translate.append(node)

    batch_size = 20
    for i in range(0, len(nodes_to_translate), batch_size):
        batch_nodes = nodes_to_translate[i:i + batch_size]
        raw_texts = [str(n).strip() for n in batch_nodes]
        translated_texts = translate_batch_strings(raw_texts, target_lang, lang_name)

        for node, new_txt in zip(batch_nodes, translated_texts):
            orig = str(node)
            lead_sp = orig[:len(orig) - len(orig.lstrip())]
            trail_sp = orig[len(orig.rstrip()):]
            node.replace_with(f"{lead_sp}{new_txt.strip()}{trail_sp}")

    return str(soup)


# ==========================================
# 6. REAL DATA & PEER INDUSTRY P/E SCRAPER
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
            "mkt_cap": mkt_cap, "price": current_price, "pe": pe, "ind_pe": ind_pe,
            "pb": pb, "book_value": book_val, "roe": roe, "eps": eps,
            "div_yield": div_yield, "de_ratio": de_ratio, "face_value": face_val,
            "promoter_holding": promoter_holding, "sector": sector, "about_short": about_short,
            "high_52w": high_52w, "low_52w": low_52w, "pct_below_high": pct_below_high,
            "q_rev_curr": q_rev_curr, "q_rev_growth": q_rev_growth,
            "q_ebitda_curr": q_ebitda_curr, "q_ebitda_growth": q_ebitda_growth,
            "q_np_curr": q_np_curr, "q_np_growth": q_np_growth,
            "y_sales_growth": y_sales_growth, "y_np_growth": y_np_growth,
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
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
            viewport={"width": 1920, "height": 1080},
        )
        page = context.new_page()
        detail_page = context.new_page()

        try:
            page.goto(mc_url, wait_until="domcontentloaded", timeout=30000)
            page.wait_for_timeout(4000)
            page.mouse.wheel(0, 1200)
            page.wait_for_timeout(2000)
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
                    has_bad, brok = check_stock_news_and_brokerage(comp_name)
                    if has_bad:
                        continue
                    all_scanned.append({"name": comp_name, "brokerage_note": brok, **fund})
                if len(all_scanned) >= 20:
                    break
        except Exception as e:
            print(f"⚠️ Moneycontrol Info: {str(e)[:100]}")

        if len(all_scanned) < 20:
            for s_url in screener_urls:
                try:
                    page.goto(s_url, wait_until="domcontentloaded", timeout=30000)
                    page.wait_for_timeout(2500)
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
                            has_bad, brok = check_stock_news_and_brokerage(comp_name)
                            if has_bad:
                                continue
                            all_scanned.append({"name": comp_name, "brokerage_note": brok, **fund})
                        if len(all_scanned) >= 28:
                            break
                except Exception as e:
                    print(f"⚠️ Screener Info: {str(e)[:100]}")
                if len(all_scanned) >= 24:
                    break

        browser.close()

    print(f"🎯 કુલ {len(all_scanned)} હાઈ-ક્વોલિટી શેર્સ પાસ થયા.")

    q_candidates = [s for s in all_scanned if s["q_np_growth"] >= 12] or all_scanned
    top_5_q = sorted(q_candidates, key=lambda x: (x["q_np_growth"] * 0.5 + x["roe"] * 0.8 - x["de_ratio"] * 25), reverse=True)[:5]
    q_names = {s["name"] for s in top_5_q}

    y_candidates = [s for s in all_scanned if s["name"] not in q_names and s["y_np_growth"] >= 10] or [s for s in all_scanned if s["name"] not in q_names]
    top_5_y = sorted(y_candidates, key=lambda x: (x["y_np_growth"] * 0.5 + x["roe"] * 0.8), reverse=True)[:5]

    no_move_candidates = [s for s in all_scanned if s["de_ratio"] <= 0.30 and (s["q_np_growth"] > 5 or s["y_np_growth"] > 5)]
    top_5_nm = sorted(no_move_candidates, key=lambda x: x["pct_below_high"], reverse=True)[:5]

    return top_5_q, top_5_y, top_5_nm


# ==========================================
# 7. DYNAMIC BAR CHART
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
                "title": {"display": True, "text": title_text, "font": {"size": 16}},
                "datalabels": {"display": True, "anchor": "end", "align": "top", "color": "#0f172a", "font": {"weight": "bold"}},
            },
            "scales": {"y": {"beginAtZero": True, "suggestedMax": y_max}},
        },
    }
    encoded = urllib.parse.quote(json.dumps(chart_config))
    return build_url(["quickchart", "io"], f"/chart?width=750&height=390&backgroundColor=white&c={encoded}")


# ==========================================
# 8. CLEAN SAFE-MARGIN THUMBNAIL (1280x720)
# ==========================================
def get_bold_font(size):
    font_paths = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        "/usr/share/fonts/truetype/freefont/FreeSansBold.ttf",
    ]
    for path in font_paths:
        if os.path.exists(path):
            return ImageFont.truetype(path, size)
    return ImageFont.load_default(size=size)


def draw_3d_text(draw, pos, text, font, fill_color):
    x, y = pos
    draw.text((x + 6, y + 6), text, font=font, fill=(0, 0, 0, 235))
    draw.text((x, y), text, font=font, fill=fill_color, stroke_width=9, stroke_fill=(0, 0, 0, 255))


def generate_thumbnail_url(top_q_names, top_y_names):
    bg_prompt = "Indian stock market clean dark navy background glowing green financial chart subtle gold lighting 4k"
    bg_url = build_url(["image", "pollinations", "ai"], f"/prompt/{urllib.parse.quote(bg_prompt)}?width=1280&height=720&nologo=true")
    try:
        bg_res = requests.get(bg_url, timeout=20)
        bg = Image.open(io.BytesIO(bg_res.content)).convert("RGBA").resize((1280, 720))
    except Exception:
        bg = Image.new("RGBA", (1280, 720), (8, 16, 34, 255))

    overlay = Image.new("RGBA", (1280, 720), (0, 0, 0, 0))
    draw_ov = ImageDraw.Draw(overlay)
    for x in range(900):
        alpha = int(235 * (1 - (x / 900) ** 1.45))
        draw_ov.line([(x, 0), (x, 720)], fill=(4, 9, 22, alpha))
    bg = Image.alpha_composite(bg, overlay)

    if os.path.exists(AUTHOR_PHOTO_PATH):
        author = Image.open(AUTHOR_PHOTO_PATH).convert("RGBA")
        datas = author.get_flattened_data() if hasattr(author, "get_flattened_data") else author.getdata()
        new_data = [
            (255, 255, 255, 0) if (item[0] > 230 and item[1] > 230 and item[2] > 230) else item
            for item in datas
        ]
        author.putdata(new_data)
        aspect = author.width / author.height
        new_h = 650
        new_w = int(new_h * aspect)
        author = author.resize((new_w, new_h), Image.Resampling.LANCZOS)
        bg.paste(author, (1280 - new_w - 20, 720 - new_h), author)

    draw = ImageDraw.Draw(bg)
    draw.rectangle([8, 8, 1272, 712], outline=(255, 204, 0, 255), width=8)

    f_pill = get_bold_font(24)
    f_huge = get_bold_font(108)
    f_big = get_bold_font(76)
    f_badge = get_bold_font(32)
    f_sub = get_bold_font(26)

    draw.rounded_rectangle([72, 48, 410, 94], radius=20, fill=(220, 38, 38, 255), outline=(255, 255, 255, 255), width=3)
    draw.text((94, 57), "● LIVE EQUITY RESEARCH", font=f_pill, fill=(255, 255, 255, 255))

    draw_3d_text(draw, (72, 114), "TOP 10", f_huge, (255, 255, 255, 255))
    draw_3d_text(draw, (72, 240), "DEBT-FREE", f_big, (255, 212, 0, 255))
    draw_3d_text(draw, (72, 338), "BEST SHARES", f_big, (74, 222, 128, 255))

    draw.rounded_rectangle([72, 458, 560, 526], radius=14, fill=(255, 204, 0, 255), outline=(0, 0, 0, 255), width=5)
    draw.text((98, 474), "MARKETMUNAFA VERIFIED", font=f_badge, fill=(0, 0, 0, 255))

    draw.rounded_rectangle([72, 562, 730, 622], radius=10, fill=(15, 23, 42, 230), outline=(74, 222, 128, 255), width=3)
    top_names = "  |  ".join((top_q_names[:2] + top_y_names[:1]))
    draw.text((92, 577), f"★ {top_names.upper()[:34]}", font=f_sub, fill=(255, 255, 255, 255))

    final_rgb = bg.convert("RGB")
    buf = io.BytesIO()
    final_rgb.save(buf, format="JPEG", quality=92)
    buf.seek(0)
    return upload_image_and_get_url(buf.read(), "thumbnail.jpg")


# ==========================================
# 9. BUILD CLEAN 3-LANGUAGE POST (THEME-SYNCED)
# ==========================================
def build_complete_post(q_stocks, q_ans, y_stocks, y_ans, nm_stocks, nm_ans, q_chart, y_chart, nm_chart, thumb_url, date_only_str, display_time_str, iso_time_str):
    all_names = [s["name"] for s in (q_stocks + y_stocks)]
    top_preview = ", ".join(all_names[:3])

    title_prompt = (
        f"Generate 1 clean, factual, SEO-friendly English headline (under 72 chars) for {date_only_str} "
        f"about Top 10 Debt-Free & Low-Debt Stocks with Strong Quarterly Results in India featuring {top_preview}. "
        f"Do NOT include time of day. Return ONLY the headline."
    )
    dynamic_title = call_gemini(title_prompt) or f"Top 10 Debt-Free & Low-Debt Best Result Stocks ({date_only_str})"
    dynamic_title = html.unescape(dynamic_title.replace('"', "").strip().splitlines()[0]).strip()
    if date_only_str.split()[0] not in dynamic_title:
        dynamic_title = f"{dynamic_title[:68]} ({date_only_str})"

    meta_desc = f"Top 10 Debt-Free & Low-Debt Best Result Stocks ({date_only_str}): Fundamental analysis of {top_preview} with ROE, P/E, and quarterly profit growth."
    if len(meta_desc) > 152:
        meta_desc = meta_desc[:149].rsplit(" ", 1)[0] + "..."

    def render_cards(stocks_list, analyses_list, start_num=1):
        html_out = ""
        for idx, (s, analysis_html) in enumerate(zip(stocks_list, analyses_list), start_num):
            html_out += f"""
            <section style="background:#ffffff; border:1px solid #e2e8f0; border-radius:12px; padding:18px; margin-bottom:22px; box-shadow:0 2px 6px rgba(0,0,0,0.04);">
                <h3 class="keep-en" style="color:#0f172a; margin-top:0; border-bottom:2px solid #1a73e8; padding-bottom:8px;">
                    {idx}. {html.escape(s['name'])} (CMP: ₹{s['price']} | 52W High: ₹{s['high_52w']})
                </h3>
                <ul style="line-height:1.8; color:#1e293b; padding-left:20px;">
                    {analysis_html}
                </ul>
            </section>
            """
        return html_out

    q_html = render_cards(q_stocks, q_ans, 1)
    y_html = render_cards(y_stocks, y_ans, len(q_stocks) + 1)
    nm_html = render_cards(nm_stocks, nm_ans, 1)

    web_story_slides = ""
    for idx, s in enumerate(q_stocks + y_stocks, 1):
        tag_label = "QUARTERLY STAR" if idx <= len(q_stocks) else "ANNUAL STAR"
        web_story_slides += f"""
        <div class="keep-en" style="min-width:250px; background:linear-gradient(135deg, #0f172a, #1e3a8a); color:#fff; border-radius:16px; padding:18px; scroll-snap-align:start; box-shadow:0 4px 10px rgba(0,0,0,0.2);">
            <div style="font-size:11px; background:#22c55e; color:#000; display:inline-block; padding:2px 8px; border-radius:10px; font-weight:bold;">{tag_label} • #{idx}</div>
            <h4 style="margin:10px 0 6px 0; font-size:17px; color:#facc15;">{html.escape(s['name'])}</h4>
            <p style="margin:4px 0; font-size:13px;">💰 CMP: <b>₹{s['price']}</b> | Mkt Cap: <b>₹{s['mkt_cap']} Cr</b></p>
            <p style="margin:4px 0; font-size:13px;">📈 Q-Profit: <b>{fmt_pct(s['q_np_growth'])}</b> | Y-Profit: <b>{fmt_pct(s['y_np_growth'])}</b></p>
            <p style="margin:4px 0; font-size:13px;">🏦 Debt/Equity: <b>{s['de_ratio']}</b> | ROE: <b>{s['roe']}%</b></p>
        </div>
        """

    master_gu_body = f"""
        <div style="background:#f0f7ff; border:1px solid #bfdbfe; border-radius:12px; padding:15px 18px; margin-bottom:22px;">
            <strong style="color:#1e3a8a; font-size:15px;">📌 આ રિપોર્ટની મુખ્ય હાઇલાઇટ્સ (Key Takeaways):</strong>
            <ul style="margin:8px 0 0 0; padding-left:20px; line-height:1.7; color:#1e293b;">
                <li>માત્ર <span class="keep-en">Market Cap ≥ ₹500 Cr</span> અને ત્રિમાસિક નફો <span class="keep-en">≥ ₹10 Cr</span> ધરાવતી મજબૂત કંપનીઓ જ પસંદ કરી છે.</li>
                <li>દરેક શેરના નકારાત્મક સમાચાર ચેક કરીને અને બે વાર ડેટા વેરિફાય કરીને યાદી બનાવી છે.</li>
                <li>ટોચના <span class="keep-en">5 Quarterly</span>, <span class="keep-en">5 Annual</span> અને બોનસમાં <span class="keep-en">5 Low-Debt Stocks Below 52W High</span> નો સમાવેશ કર્યો છે.</li>
            </ul>
        </div>

        <p style="font-size:16px; line-height:1.75; color:#334155;">
            શેર બજારમાં સુરક્ષિત અને લાંબા ગાળાના અભ્યાસ માટે ઓછું દેવું (<span class="keep-en">Low Debt</span>), મજબૂત <span class="keep-en">ROE</span> અને સતત વધતો ચોખ્ખો નફો સૌથી મહત્વપૂર્ણ છે. તાજેતરના કોર્પોરેટ પરિણામો અને બેલેન્સ શીટના અભ્યાસ બાદ અમે આજના <strong>ટોપ 10 દેવામુક્ત અને શ્રેષ્ઠ પરિણામ ધરાવતા શેર્સ</strong> અલગ તારવ્યા છે.
        </p>

        <h2 style="color:#0f172a; margin-top:25px;">⚡ ક્વિક હાઇલાઇટ્સ — <span class="keep-en">Top 10 Stocks Snapshot</span></h2>
        <div style="display:flex; gap:14px; overflow-x:auto; padding:10px 4px 18px 4px; scroll-snap-type:x mandatory;">
            {web_story_slides}
        </div>

        <h2 style="color:#0f172a; margin-top:28px; background:#eff6ff; padding:10px 15px; border-left:5px solid #1a73e8; border-radius:6px;">
            🚀 ભાગ ૧: ત્રિમાસિક <span class="keep-en">(Quarterly)</span> બેસ્ટ રિઝલ્ટ ધરાવતા ટોપ <span class="keep-en">5</span> શેર્સ
        </h2>
        <figure style="text-align:center; background:#f8fafc; padding:12px; border-radius:12px; border:1px solid #e2e8f0; margin-bottom:20px;">
            <img src="{q_chart}" alt="Top 5 Quarterly Profit Growth Bar Chart" width="750" height="390" loading="lazy" style="max-width:100%; height:auto; border-radius:8px;" />
        </figure>
        {q_html}

        <h2 style="color:#0f172a; margin-top:32px; background:#f0fdf4; padding:10px 15px; border-left:5px solid #16a34a; border-radius:6px;">
            🏆 ભાગ ૨: વાર્ષિક <span class="keep-en">(Annual)</span> બેસ્ટ રિઝલ્ટ ધરાવતા ટોપ <span class="keep-en">5</span> શેર્સ
        </h2>
        <figure style="text-align:center; background:#f8fafc; padding:12px; border-radius:12px; border:1px solid #e2e8f0; margin-bottom:20px;">
            <img src="{y_chart}" alt="Top 5 Annual Profit Growth Bar Chart" width="750" height="390" loading="lazy" style="max-width:100%; height:auto; border-radius:8px;" />
        </figure>
        {y_html}

        <h2 style="color:#0f172a; margin-top:32px; background:#fefce8; padding:10px 15px; border-left:5px solid #eab308; border-radius:6px;">
            💎 બોનસ: દેવામુક્ત અને સારા રિઝલ્ટ છતાં વર્ષ દરમિયાન ન વધેલા <span class="keep-en">5</span> શેર્સ
        </h2>
        <figure style="text-align:center; background:#f8fafc; padding:12px; border-radius:12px; border:1px solid #e2e8f0; margin-bottom:20px;">
            <img src="{nm_chart}" alt="Discount from 52-Week High Bar Chart" width="750" height="390" loading="lazy" style="max-width:100%; height:auto; border-radius:8px;" />
        </figure>
        {nm_html}

        <section style="background:#f8fafc; border:1px solid #e2e8f0; border-radius:12px; padding:18px; margin-top:28px;">
            <h2 style="margin-top:0; color:#0f172a;">❓ રોકાણકારોના સામાન્ય પ્રશ્નો <span class="keep-en">(FAQs)</span></h2>
            <p><strong>પ્રશ્ન ૧: ઓછા દેવાવાળા <span class="keep-en">(Low Debt)</span> શેર્સમાં જોખમ કેમ ઓછું ગણાય છે?</strong><br>જવાબ: જે કંપની પર દેવું ઓછું હોય તેના પર વ્યાજનો બોજ રહેતો નથી, જેનાથી મંદીના સમયમાં પણ કંપનીનો નફો અને કેશ ફ્લો મજબૂત રહે છે.</p>
            <p><strong>પ્રશ્ન ૨: ફંડામેન્ટલ સ્ટોક્સનું મૂલ્યાંકન કેટલા સમયગાળા માટે કરવું જોઈએ?</strong><br>જવાબ: ફંડામેન્ટલી મજબૂત કંપનીઓના બિઝનેસ ગ્રોથને જોવા માટે સામાન્ય રીતે <span class="keep-en">1 to 3 years</span> કે તેથી વધુનો દ્રષ્ટિકોણ રાખવામાં આવે છે.</p>
        </section>
    """

    print("🌐 3. ગુજરાતી, English અને हिन्दी વર્ઝન પ્રી-બિલ્ડ થઈ રહ્યા છે...")
    prebuilt_langs = {"gu": master_gu_body}
    for code, lname, _ in LANGUAGES:
        if code == "gu":
            continue
        print(f"   ✍️ {lname} ({code}) વર્ઝન તૈયાર થઈ રહ્યું છે...")
        prebuilt_langs[code] = prebuild_language_html(master_gu_body, code, lname)

    langs_json_safe = json.dumps(prebuilt_langs, ensure_ascii=False).replace("</", "<\\/")

    lang_buttons_html = ""
    for code, _, label in LANGUAGES:
        active_cls = " active" if code == "gu" else ""
        active_style = "background:#1a73e8; color:#fff; border:none;" if code == "gu" else "background:#fff; color:#1e293b; border:1px solid #cbd5e1;"
        lang_buttons_html += f'<button type="button" onclick="mmSwitchLang(\'{code}\', this)" class="mm-lbtn{active_cls}" style="{active_style} padding:7px 14px; border-radius:20px; font-weight:bold; cursor:pointer; font-size:13px;">{label}</button>'

    schema_ctx = build_url(["schema", "org"])
    schema_bundle = [
        {
            "@context": schema_ctx,
            "@type": "NewsArticle",
            "headline": dynamic_title,
            "description": meta_desc,
            "image": [thumb_url],
            "datePublished": iso_time_str,
            "dateModified": iso_time_str,
            "author": {"@type": "Organization", "name": "Market Munafa", "url": BLOG_BASE_URL},
            "publisher": {"@type": "Organization", "name": "Market Munafa", "url": BLOG_BASE_URL},
        },
        {
            "@context": schema_ctx,
            "@type": "FAQPage",
            "mainEntity": [
                {
                    "@type": "Question",
                    "name": "Which are the top low-debt stocks with strong quarterly results in India?",
                    "acceptedAnswer": {
                        "@type": "Answer",
                        "text": f"Based on verified financial results, Market Cap above ₹500 Cr, and low Debt-to-Equity ratios, companies like {', '.join(all_names[:5])} reported strong profit growth and healthy ROE.",
                    },
                },
                {
                    "@type": "Question",
                    "name": "Why is Debt-to-Equity ratio important when screening stocks?",
                    "acceptedAnswer": {
                        "@type": "Answer",
                        "text": "A low Debt-to-Equity ratio (under 0.50) indicates manageable borrowings, lower interest costs, and stronger balance sheet resilience.",
                    },
                },
            ],
        },
    ]

    safe_title_attr = html.escape(dynamic_title, quote=True)

    full_html = f"""
    <article class="mm-seo-article" style="font-family: 'Segoe UI', Roboto, Arial, sans-serif; max-width:860px; margin:auto;">
        <script type="application/ld+json">{json.dumps(schema_bundle, ensure_ascii=False)}</script>

        <div style="font-size:13px; color:#555; margin-bottom:10px;">
            📅 Published on: {display_time_str} | By <strong>Market Munafa Equity Research Desk</strong> | ✅ 2-Step Verified
        </div>

        <div id="mm-lang-bar" class="mm-langbar" style="background:#f4f8ff; border:1px solid #d0e2ff; border-radius:14px; padding:12px 15px; margin-bottom:20px; display:flex; flex-wrap:wrap; align-items:center; gap:8px;">
            <span style="font-weight:bold; color:#1e293b; margin-right:4px;">🌐 ભાષા / Language:</span>
            {lang_buttons_html}
        </div>

        <figure style="text-align:center; margin:0 0 22px 0;">
            <img src="{thumb_url}" alt="{safe_title_attr}" width="1280" height="720" fetchpriority="high" style="width:100%; height:auto; border-radius:12px; box-shadow:0 6px 16px rgba(0,0,0,0.15);" />
            <figcaption style="font-size:12px; color:#64748b; margin-top:6px;">{html.escape(dynamic_title)} | Market Munafa</figcaption>
        </figure>

        <div id="mm-post-body">
            {master_gu_body}
        </div>

        <!-- Clean Internal Links (Strict 8 Approved Categories Only) -->
        <div style="background:#eff6ff; border:1px dashed #60a5fa; border-radius:10px; padding:14px 16px; margin-top:24px; font-size:14px; color:#1e3a8a;">
            <strong>🔗 Explore More on Market Munafa:</strong>
            <ul style="margin:8px 0 0 0; padding-left:18px; line-height:1.8;">
                <li><a href="{BLOG_BASE_URL}/search/label/TOP%2010%20STOCKS" style="color:#1d4ed8; font-weight:600; text-decoration:none;">🏆 Top 10 Stocks to Watch</a></li>
                <li><a href="{BLOG_BASE_URL}/search/label/DEBT%20FREE%2010%20STOCKS" style="color:#1d4ed8; font-weight:600; text-decoration:none;">💎 Debt-Free &amp; Low-Debt 10 Stocks</a></li>
                <li><a href="{BLOG_BASE_URL}/search/label/STOCKS%20RESULT" style="color:#1d4ed8; font-weight:600; text-decoration:none;">📊 Quarterly Stocks Results Analysis</a></li>
                <li><a href="{BLOG_BASE_URL}/search/label/MARKET%20NEWS" style="color:#1d4ed8; font-weight:600; text-decoration:none;">📰 Latest Indian Stock Market News</a></li>
            </ul>
        </div>

        <div style="background:#f1f5f9; padding:15px; border-radius:10px; font-size:12.5px; color:#475569; margin-top:20px; line-height:1.6;">
            <strong>Disclaimer:</strong> This fundamental research report is prepared by Market Munafa strictly for educational and informational purposes using publicly available financial ratios. We are not SEBI-registered investment advisors. Please consult a certified financial advisor before investing.
        </div>

        <script type="text/javascript">
            var MM_PREBUILT_LANGS = {langs_json_safe};
            function mmSwitchLang(code, btn) {{
                var box = document.getElementById('mm-post-body');
                if (box && MM_PREBUILT_LANGS[code]) {{
                    box.innerHTML = MM_PREBUILT_LANGS[code];
                    document.querySelectorAll('.mm-lbtn').forEach(function(b) {{
                        b.classList.remove('active');
                        b.style.background = '#fff';
                        b.style.color = '#1e293b';
                        b.style.border = '1px solid #cbd5e1';
                    }});
                    if (btn) {{
                        btn.classList.add('active');
                        btn.style.background = '#1a73e8';
                        btn.style.color = '#fff';
                        btn.style.border = 'none';
                    }}
                }}
            }}
        </script>
    </article>
    """
    return dynamic_title, full_html, meta_desc


# ==========================================
# 10. SMART UNIQUE-TITLE BLOGGER PUBLISHER
# ==========================================
def _norm_title(text):
    return " ".join(re.findall(r"[a-z0-9]+", html.unescape(str(text or "")).lower()))


def is_title_similar(candidate, existing_titles):
    c_norm = _norm_title(candidate)
    c_words = set(c_norm.split())
    if not c_norm:
        return True
    for old in existing_titles:
        o_norm = _norm_title(old)
        if not o_norm:
            continue
        if c_norm == o_norm or (len(c_norm) > 25 and c_norm[:40] == o_norm[:40]):
            return True
        o_words = set(o_norm.split())
        if c_words and o_words:
            overlap = len(c_words & o_words) / max(len(c_words), len(o_words))
            if overlap >= 0.72:
                return True
    return False


def fetch_recent_blog_titles(access_token, max_results=40):
    try:
        url = build_url(
            ["www", "googleapis", "com"],
            f"/blogger/v3/blogs/{BLOG_ID}/posts?maxResults={max_results}&fields=items(title)",
        )
        res = requests.get(url, headers={"Authorization": f"Bearer {access_token}"}, timeout=15)
        if res.status_code == 200:
            return [item.get("title", "") for item in res.json().get("items", []) if item.get("title")]
    except Exception:
        pass
    return []


def get_ist_session_label():
    hr = get_ist_now().hour
    if hr < 12:
        return "Morning Screen"
    if hr < 16:
        return "Mid-Day Update"
    if hr < 20:
        return "Closing Bell Report"
    return "Evening Research"


def ensure_unique_title(proposed_title, existing_titles, stock_names, date_only_str):
    if not is_title_similar(proposed_title, existing_titles):
        return proposed_title

    print(f"🔄 સરખું ટાઇટલ મળ્યું ({proposed_title}) -> નવું યુનિક ટાઇટલ બની રહ્યું છે...")
    names = [str(n).strip() for n in (stock_names or []) if str(n).strip()]
    s1 = names[0] if len(names) > 0 else "Low-Debt Leaders"
    s2 = names[1] if len(names) > 1 else "High ROE Picks"
    s3 = names[2] if len(names) > 2 else "Strong Earnings Stocks"
    session_lbl = get_ist_session_label()

    # Step 1: Gemini પાસેથી સાવ અલગ અને ફ્રેશ ટાઇટલ બનાવડાવો
    recent_block = "\n".join(f"- {t}" for t in existing_titles[:15])
    prompt = (
        f"Write 1 completely fresh, unique, SEO-friendly English stock market headline (under 78 chars) "
        f"for {date_only_str} ({session_lbl}) featuring Indian companies like {s1}, {s2}, {s3}.\n"
        f"CRITICAL: It MUST be clearly different in wording from ALL these existing titles:\n"
        f"{recent_block}\n"
        f"Return ONLY the new headline, no quotes."
    )
    for _ in range(2):
        ai_title = call_gemini(prompt)
        if ai_title:
            ai_title = html.unescape(ai_title.replace('"', "").strip().splitlines()[0]).strip()
            if len(ai_title) >= 20 and not is_title_similar(ai_title, existing_titles):
                print(f"✨ Gemini નવું યુનિક ટાઇટલ: {ai_title}")
                return ai_title[:105]

    # Step 2: 100% ગેરંટેડ અલગ-અલગ ફોલબેક ટેમ્પલેટ્સ
    fallback_candidates = [
        f"{s1}, {s2} & {s3}: Low-Debt Profit Growth Stocks ({date_only_str})",
        f"High ROE & Low-Debt Quarterly Winners: {s1}, {s2} ({date_only_str})",
        f"{session_lbl}: {s1} & {s3} Lead Debt-Free Stock Screen ({date_only_str})",
        f"Fundamental Equity Watchlist: {s2}, {s3} & Strong Result Shares ({date_only_str})",
        f"Balance Sheet Strength: {s1}, {s2} Among Top Profit Growers ({date_only_str})",
        f"Indian Earnings Tracker ({session_lbl}): {s1}, {s2} & {s3} ({date_only_str})",
    ]
    for cand in fallback_candidates:
        if not is_title_similar(cand, existing_titles):
            print(f"✨ ઓટો-જનરેટેડ યુનિક ટાઇટલ: {cand}")
            return cand[:105]

    # Step 3: અંતિમ યુનિક નંબર ફોલબેક
    for num in range(2, 20):
        cand = f"{s1}, {s2} Low-Debt Earnings Report — Part {num} ({date_only_str})"
        if not is_title_similar(cand, existing_titles):
            return cand[:105]

    return f"{proposed_title[:85]} ({get_ist_now().strftime('%I:%M %p')})"


def publish_to_blogger(title, html_content, meta_desc, date_only_str, stock_names=None):
    if not all([CLIENT_ID, CLIENT_SECRET, REFRESH_TOKEN]):
        print("❌ Error: GitHub Secrets માં CLIENT_ID, CLIENT_SECRET કે REFRESH_TOKEN સેટ નથી!")
        return

    token_url = build_url(["oauth2", "googleapis", "com"], "/token")
    payload = {
        "client_id": CLIENT_ID,
        "client_secret": CLIENT_SECRET,
        "refresh_token": REFRESH_TOKEN,
        "grant_type": "refresh_token",
    }
    res = requests.post(token_url, data=payload, timeout=15)
    if res.status_code != 200:
        print(f"❌ OAuth Token Error: {res.text}")
        return

    access_token = res.json().get("access_token")
    existing_titles = fetch_recent_blog_titles(access_token, max_results=40)

    # જો સરખું ટાઇટલ હશે તો ઓટોમેટિક નવું યુનિક ટાઇટલ બનશે
    final_title = ensure_unique_title(title, existing_titles, stock_names or [], date_only_str)

    # HTML ના Schema, Image Alt અને Caption માં પણ નવું ટાઇટલ અપડેટ કરો
    if final_title != title:
        html_content = html_content.replace(html.escape(title, quote=True), html.escape(final_title, quote=True))
        html_content = html_content.replace(html.escape(title), html.escape(final_title))
        html_content = html_content.replace(title, final_title)

    api_url = build_url(["www", "googleapis", "com"], f"/blogger/v3/blogs/{BLOG_ID}/posts/")
    headers = {"Authorization": f"Bearer {access_token}", "Content-Type": "application/json"}

    safe_labels = [lb for lb in ["TOP 10 STOCKS", "DEBT FREE 10 STOCKS", "STOCKS RESULT"] if lb in APPROVED_LABELS]

    post_data = {
        "title": final_title[:110],
        "content": html_content,
        "labels": safe_labels,
        "customMetaData": meta_desc,
    }
    post_res = requests.post(api_url, json=post_data, headers=headers, timeout=30)
    if post_res.status_code == 400 and "customMetaData" in post_res.text:
        post_data.pop("customMetaData", None)
        post_res = requests.post(api_url, json=post_data, headers=headers, timeout=30)

    if post_res.status_code in [200, 201]:
        print(f"✅ પોસ્ટ લાઈવ થઈ ગઈ! Title: {final_title} | Labels: {safe_labels} | URL: {post_res.json().get('url')}")
    else:
        print(f"❌ Blogger Post Error: {post_res.text}")


# ==========================================
# MAIN EXECUTION
# ==========================================
if __name__ == "__main__":
    print("🔍 1. ₹500 Cr+ હાઈ-ક્વોલિટી લાઈવ માર્કેટ સ્કેનિંગ શરૂ...")
    top_5_q, top_5_y, top_5_nm = scan_best_stocks()

    if not top_5_q and not top_5_y:
        print("⚠️ હાલ કડક ફિલ્ટર મુજબના શેર્સ મળ્યા નથી.")
    else:
        print(f"✅ {len(top_5_q)} Quarterly, {len(top_5_y)} Annual, અને {len(top_5_nm)} Bonus શેર્સ મળ્યા. 2-Step વેરિફિકેશન શરૂ...")
        q_ans = [analyze_and_double_check_stock(s, "Quarterly Best Result", False) for s in top_5_q]
        y_ans = [analyze_and_double_check_stock(s, "Annual Best Result", False) for s in top_5_y]
        nm_ans = [analyze_and_double_check_stock(s, "Debt-Free No Upside Movement", True) for s in top_5_nm]

        print("📊 2. અસલી ડાયનેમિક સ્તંભ આલેખ અને 1280x720 થમ્બનેલ બની રહ્યું છે...")
        q_chart = generate_quickchart_bar_url(top_5_q, "Top 5 Quarterly Profit Growth (%)", "q_np_growth", "Quarterly Growth (%)", "#1a73e8")
        y_chart = generate_quickchart_bar_url(top_5_y, "Top 5 Annual Profit Growth (%)", "y_np_growth", "Annual Growth (%)", "#16a34a")
        nm_chart = generate_quickchart_bar_url(top_5_nm, "Bonus 5 Debt-Free Stocks: Below 52W High (%)", "pct_below_high", "Below 52W High (%)", "#eab308")
        thumb_url = generate_thumbnail_url([s["name"] for s in top_5_q], [s["name"] for s in top_5_y])

        ist_now = get_ist_now()
        date_only_str = ist_now.strftime("%d %b %Y")
        display_time_str = ist_now.strftime("%B %d, %Y | %I:%M %p IST")
        iso_time_str = ist_now.strftime("%Y-%m-%dT%H:%M:%S+05:30")

        title, html_body, meta_desc = build_complete_post(
            top_5_q, q_ans, top_5_y, y_ans, top_5_nm, nm_ans,
            q_chart, y_chart, nm_chart, thumb_url,
            date_only_str, display_time_str, iso_time_str,
        )

        print("🚀 4. Blogger પર 3-ભાષાની ક્લીન પોસ્ટ પબ્લિશ થઈ રહી છે...")
        publish_to_blogger(
            title,
            html_body,
            meta_desc,
            date_only_str,
            stock_names=[s["name"] for s in (top_5_q + top_5_y)],
        )
