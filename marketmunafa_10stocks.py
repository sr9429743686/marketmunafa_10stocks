import os
import re
import io
import json
import time
import urllib.parse
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta
import requests
from bs4 import BeautifulSoup
from curl_cffi import requests as c_requests
from PIL import Image, ImageDraw, ImageFont
from google import genai
from selenium import webdriver
from selenium.webdriver.chrome.options import Options

# ==========================================
# 1. API KEYS & CREDENTIALS (GitHub Secrets)
# ==========================================
CLIENT_ID = os.environ.get("CLIENT_ID", "564622016264-e7o6as0nsj3s5l96n90u9amrp8o633ob.apps.googleusercontent.com")
CLIENT_SECRET = os.environ.get("CLIENT_SECRET", "YOUR_CLIENT_SECRET")
REFRESH_TOKEN = os.environ.get("REFRESH_TOKEN", "YOUR_REFRESH_TOKEN")
BLOG_ID = os.environ.get("BLOG_ID", "6996150531679127159")

GEMINI_KEYS = [
    os.environ.get("GEMINI_API_KEY_1", ""),
    os.environ.get("GEMINI_API_KEY_2", ""),
    os.environ.get("GEMINI_API_KEY", "")
]

AUTHOR_PHOTO_PATH = "author_photo.png"

BAD_NEWS_KEYWORDS = [
    "fraud", "scam", "sebi ban", "sebi action", "ed raid", "income tax raid",
    "default", "bankruptcy", "insolvency", "nclt", "arrest", "penalty",
    "pledge", "crash", "downgrade", "fir ", "investigation", "delist"
]

def get_ist_now():
    return datetime.utcnow() + timedelta(hours=5, minutes=30)

# ==========================================
# 2. MULTI-HOST IMAGE UPLOADER
# ==========================================
def upload_image_and_get_url(image_bytes, filename="thumbnail.jpg"):
    try:
        res = requests.post(
            "https://uguu.se/upload",
            files={"files[]": (filename, image_bytes, "image/jpeg")},
            timeout=25
        )
        if res.status_code == 200:
            data = res.json()
            if data.get("success") and data.get("files"):
                return data["files"][0]["url"]
    except Exception:
        pass

    try:
        res = requests.post(
            "https://catbox.moe/user/api.php",
            data={'reqtype': 'fileupload'},
            files={'fileToUpload': (filename, image_bytes, 'image/jpeg')},
            timeout=25
        )
        if res.status_code == 200 and res.text.startswith("https://"):
            return res.text.strip()
    except Exception:
        pass

    return "https://image.pollinations.ai/prompt/Indian%20stock%20market%20bull%20run%20green%20chart%20finance%20news%204k?width=1280&height=720&nologo=true"

# ==========================================
# 3. NEWS CHECKER (BAD NEWS FILTER + BROKERAGE)
# ==========================================
def check_stock_news_and_brokerage(comp_name):
    try:
        q = urllib.parse.quote(f"{comp_name} share news India")
        rss_url = f"https://news.google.com/rss/search?q={q}&hl=en-IN&gl=IN&ceid=IN:en"
        res = requests.get(rss_url, timeout=10)
        if res.status_code != 200:
            return False, ""
        
        root = ET.fromstring(res.content)
        brokerage_note = ""
        for item in root.findall(".//item")[:8]:
            title = (item.find("title").text or "").strip()
            t_low = title.lower()
            if any(bad in t_low for bad in BAD_NEWS_KEYWORDS):
                print(f"🚫 ખરાબ ન્યૂઝ મળ્યા, તેથી {comp_name} રિજેક્ટ: {title[:65]}")
                return True, ""
            if not brokerage_note and any(k in t_low for k in ["buy", "target", "brokerage", "upside", "outperform"]):
                brokerage_note = title
        return False, brokerage_note
    except Exception:
        return False, ""

# ==========================================
# 4. GEMINI 3.5 FLASH-LITE (HUMAN-TONE + 2-STEP CHECK)
# ==========================================
def call_gemini_35_flash_lite(prompt):
    models_to_try = ["gemini-3.5-flash-lite", "gemini-2.5-flash-lite", "gemini-2.5-flash"]
    for api_key in GEMINI_KEYS:
        if not api_key or "YOUR_" in api_key:
            continue
        try:
            client = genai.Client(api_key=api_key)
            for model_name in models_to_try:
                try:
                    response = client.models.generate_content(
                        model=model_name,
                        contents=prompt
                    )
                    if response and response.text:
                        return response.text.strip()
                except Exception:
                    continue
        except Exception:
            continue
    return None

def nt(text):
    """શેરના નામ, ઇન્ડિકેટર્સ અને આંકડા હંમેશા અંગ્રેજીમાં જ રહે તે માટે."""
    return f'<span class="notranslate">{text}</span>'

def build_human_research_html(s, is_no_movement=False):
    cap_type = "Large-Cap" if s['mkt_cap'] >= 20000 else ("Mid-Cap" if s['mkt_cap'] >= 5000 else "Small-Cap")
    
    if s['pe'] < s['ind_pe']:
        pe_txt = f"ઇન્ડસ્ટ્રીના સરેરાશ ({nt(s['ind_pe'])}) કરતા સસ્તા ભાવે મળી રહ્યો છે, એટલે કે શેર ઓવરવેલ્યુડ નથી ✅"
    elif s['pe'] <= s['ind_pe'] * 1.15:
        pe_txt = f"ઇન્ડસ્ટ્રીના સરેરાશ ({nt(s['ind_pe'])}) ની આસપાસ એકદમ વાજબી ભાવે ચાલી રહ્યો છે ✅"
    else:
        pe_txt = f"ઇન્ડસ્ટ્રીના સરેરાશ ({nt(s['ind_pe'])}) કરતા થોડો ઊંચો છે, એટલે કે હાલ પ્રીમિયમ ભાવે ટ્રેડ થાય છે ⚠️"

    roe_txt = "કંપની રોકાણકારોની મૂડી પર શાનદાર વળતર કાઢી રહી છે ✅" if s['roe'] >= 16 else ("વળતર સંતોષકારક છે, આગામી સમયમાં હજુ સુધરી શકે ⚠️" if s['roe'] >= 10 else "વળતર ઘણું નબળું છે ❌")
    eps_txt = "પ્રતિ શેર કમાણી મજબૂત છે ✅" if s['eps'] >= 12 else "કમાણી મધ્યમ છે, નફો વધતા સુધારો જોવા મળી શકે ⚠️"
    pb_txt = "બુક વેલ્યુની સરખામણીમાં શેર વાજબી લેવલ પર છે ✅" if s['pb'] <= 4.5 else "બુક વેલ્યુ કરતા શેર ઊંચા ભાવે ચાલી રહ્યો છે ⚠️"
    debt_txt = "કંપની લગભગ દેવામુક્ત (Debt-Free) છે, જે સૌથી મોટું જમા પાસું છે ✅" if s['de_ratio'] <= 0.10 else ("દેવું ઘણું ઓછું અને નિયંત્રણમાં છે ✅" if s['de_ratio'] <= 0.45 else "દેવું થોડું વધુ છે, ધ્યાન રાખવું જરૂરી ⚠️")
    div_txt = f"રોકાણકારોને {nt(str(s['div_yield']) + '%')} ડિવિડન્ડ આપે છે ✅" if s['div_yield'] > 0 else "હાલ ડિવિડન્ડ નથી આપતી, નફો બિઝનેસ વધારવામાં વાપરે છે ⚠️"

    extra_li = ""
    if is_no_movement:
        extra_li = f"""
        <li><strong>વર્ષ દરમિયાન ભાવ કેમ વધ્યો નથી?:</strong> આ શેર તેના {nt('52W High ₹' + str(s['high_52w']))} થી હાલ {nt(str(s['pct_below_high']) + '%')} નીચે છે. માર્કેટમાં સેક્ટર રોટેશન અને પ્રોફિટ બુકિંગના કારણે સારા રિઝલ્ટ છતાં ભાવ એક જ રેન્જમાં અટવાયેલો રહ્યો છે.</li>
        <li><strong>ભવિષ્યમાં મુવમેન્ટ આવશે કે કેમ?:</strong> દેવું નહિવત હોવાથી અને નફો સતત વધી રહ્યો હોવાથી, આગામી ક્વાર્ટરમાં જો આ જ ગતિ જળવાઈ રહેશે તો સારો અપસાઇડ બ્રેકઆઉટ જોવા મળી શકે છે ✅</li>
        """

    brokerage_li = f"<li><strong>Brokerage / Analyst Call:</strong> તાજેતરના માર્કેટ અપડેટ મુજબ — {nt(s['brokerage_note'])}</li>" if s.get('brokerage_note') else ""

    return f"""
    <li><strong>Financial Results:</strong> {nt('Revenue: ₹' + str(s['q_rev_curr']) + ' Cr (+' + str(s['q_rev_growth']) + '%)')} | {nt('EBITDA: ₹' + str(s['q_ebitda_curr']) + ' Cr (+' + str(s['q_ebitda_growth']) + '%)')} | {nt('Net Profit: ₹' + str(s['q_np_curr']) + ' Cr (+' + str(s['q_np_growth']) + '%)')} | {nt('Annual Profit Growth: +' + str(s['y_np_growth']) + '%')} ✅</li>
    <li><strong>{nt('Mkt Cap: ₹' + str(s['mkt_cap']) + ' Cr')}</strong> — મજબૂત {nt(cap_type)} કંપની છે, જેમાં લાંબા ગાળે સારી વૃદ્ધિની શક્યતા છે ✅</li>
    <li><strong>{nt('P/E Ratio (TTM): ' + str(s['pe']) + ' vs Industry P/E: ' + str(s['ind_pe']))}</strong> — {pe_txt}</li>
    <li><strong>{nt('ROE: ' + str(s['roe']) + '%')}</strong> — {roe_txt}</li>
    <li><strong>{nt('EPS (TTM): ₹' + str(s['eps']))}</strong> — {eps_txt}</li>
    <li><strong>{nt('P/B Ratio: ' + str(s['pb']) + ' | Book Value: ₹' + str(s['book_value']))}</strong> — {pb_txt}</li>
    <li><strong>{nt('Debt to Equity: ' + str(s['de_ratio']))}</strong> — {debt_txt}</li>
    <li><strong>{nt('Div Yield: ' + str(s['div_yield']) + '%')}</strong> — {div_txt}</li>
    <li><strong>{nt('Face Value: ₹' + str(s['face_value']))}</strong> — કંપનીનું અંકિત મૂલ્ય {nt('₹' + str(s['face_value']))} છે ✅</li>
    {extra_li}
    {brokerage_li}
    <li style="background:#f8fafc; padding:10px; border-left:4px solid #1a73e8; list-style:none; margin-left:-18px; margin-top:10px; border-radius:4px;">
        <strong>📌 અમારો નિષ્કર્ષ:</strong> કંપની પર દેવું ઓછું છે, ત્રિમાસિક અને વાર્ષિક નફામાં સારી વૃદ્ધિ છે અને હાલ કોઈ ખરાબ સમાચાર નથી. લાંબા ગાળાના રોકાણકારો આ શેરને <strong>૧ થી ૩ વર્ષ</strong> માટે વોચલિસ્ટમાં રાખી તબક્કાવાર રોકાણ અંગે વિચારી શકે છે.
    </li>
    """

def analyze_and_double_check_stock(stock_data, category_type="Quarterly", is_no_movement=False):
    raw_json = json.dumps(stock_data, ensure_ascii=False)
    extra_inst = ""
    if is_no_movement:
        extra_inst = f"વધારાના ૨ <li> ઉમેરો: (1) વર્ષ દરમિયાન ભાવ કેમ વધ્યો નથી? (52W High ₹{stock_data['high_52w']} થી {stock_data['pct_below_high']}% નીચે), (2) ભવિષ્યમાં મુવમેન્ટ આવશે કે કેમ?"

    prompt_step1 = f"""
    તું ભારતીય શેર બજારનો અનુભવી રિસર્ચ એનાલિસ્ટ છે. નીચેના ડેટા પરથી એકદમ કુદરતી, જાતે રિસર્ચ કરીને લખ્યું હોય તેવું (100% Human-like, બિલકુલ AI જેવું નહીં) ગુજરાતી વિશ્લેષણ HTML <li> લિસ્ટમાં લખો.
    
    કડક નિયમો:
    1. તમામ શેરના નામ, ઇન્ડિકેટરના નામ (Mkt Cap, P/E Ratio, Industry P/E, ROE, EPS, P/B Ratio, Book Value, Debt to Equity, Div Yield, Face Value, Revenue, EBITDA, Net Profit) અને તમામ આંકડા હંમેશા અંગ્રેજીમાં જ રાખવા અને <span class="notranslate">...</span> ટેગમાં મૂકવા.
    2. કોઈ પણ ઇન્ડિકેટરની પુસ્તકિયા વ્યાખ્યા/અર્થ લખવો નહીં — સીધું જ પ્રેક્ટિકલ રિસર્ચ તારણ લખો.
    3. નિશાની (✅ / ⚠️ / ❌) હંમેશા લાઇનની પાછળ (અંતે) મૂકો. બધામાં ✅ ન મૂકવું, જ્યાં મોંઘું કે ઓછું હોય ત્યાં ⚠️ કે ❌ મૂકવું.
    4. અંતે '📌 અમારો નિષ્કર્ષ:' લખવો (કેમ નજર રાખવી/લેવો અને કેટલા સમય સુધી રાખી શકાય). જો brokerage_note હોય તો તેનો પણ ઉલ્લેખ કરો.
    {extra_inst}

    ડેટા: {raw_json}
    માત્ર <li>...</li> ટેગ્સ જ આપો (કોઈ ```html કે <ul> ટેગ નહીં).
    """
    draft = call_gemini_35_flash_lite(prompt_step1)
    if not draft or "<li" not in draft:
        return build_human_research_html(stock_data, is_no_movement)

    time.sleep(2.5)
    prompt_step2 = f"""
    Raw Data: {raw_json}
    Draft HTML: {draft}
    આ ડ્રાફ્ટને Raw Data સાથે બે વાર બારીકાઈથી ચેક કરો:
    1) બધા આંકડા 100% સાચા છે? કોઈ ખોટી માહિતી તો નથી ને?
    2) બધા ઇન્ડિકેટર્સ, શેરના નામ અને આંકડા અંગ્રેજીમાં <span class="notranslate"> માં છે?
    3) ભાષા એકદમ કુદરતી (જાતે લખી હોય તેવી) છે અને નિશાની (✅/⚠️/❌) લાઇનની પાછળ છે?
    કોઈ ભૂલ હોય તો સુધારીને માત્ર ફાઇનલ <li>...</li> HTML આપો.
    """
    verified = call_gemini_35_flash_lite(prompt_step2)
    final_html = (verified or draft).replace("```html", "").replace("```", "").strip()
    return final_html if "<li" in final_html else build_human_research_html(stock_data, is_no_movement)

# ==========================================
# 5. REAL-USER STEALTH CHROME + LIVE SCANNER
# ==========================================
def create_real_user_chrome():
    """વેબસાઈટને 100% રિયલ યુઝર જ લાગે તેવું Stealth Chrome બ્રાઉઝર."""
    options = Options()
    options.add_argument("--headless=new")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument("--disable-gpu")
    options.add_argument("--window-size=1920,1080")
    options.add_argument("--disable-blink-features=AutomationControlled")
    options.add_experimental_option("excludeSwitches", ["enable-automation"])
    options.add_experimental_option("useAutomationExtension", False)
    options.add_argument("user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36")

    driver = webdriver.Chrome(options=options)
    driver.execute_cdp_cmd("Page.addScriptToEvaluateOnNewDocument", {
        "source": "Object.defineProperty(navigator, 'webdriver', {get: () => undefined})"
    })
    return driver

def fetch_screener_full_fundamentals(comp_name, comp_url_path=None):
    try:
        if comp_url_path:
            comp_url = "[https://www.screener.in](https://www.screener.in)" + comp_url_path
        else:
            clean_q = re.sub(r'\b(ltd|limited|ind|industries|corpn|corp)\b', '', comp_name, flags=re.I).strip()
            search_url = f"[https://www.screener.in/api/company/search/?q=](https://www.screener.in/api/company/search/?q=){urllib.parse.quote(clean_q)}"
            res = c_requests.get(search_url, impersonate="chrome120", timeout=12)
            if res.status_code != 200 or not res.json():
                return None
            comp_url = "[https://www.screener.in](https://www.screener.in)" + res.json()[0]['url']

        c_res = c_requests.get(comp_url, impersonate="chrome120", timeout=15)
        if c_res.status_code != 200:
            return None

        soup = BeautifulSoup(c_res.content, 'html.parser')
        ratios = {}
        for li in soup.select('#top-ratios li'):
            name_el = li.find('span', class_='name')
            val_el = li.find('span', class_='number')
            if name_el and val_el:
                ratios[name_el.get_text(strip=True)] = li.get_text(" ", strip=True)

        def extract_num(text, default=0.0):
            m = re.search(r'[-+]?\d[\d,]*\.?\d*', str(text))
            if m:
                try: return float(m.group(0).replace(',', ''))
                except: pass
            return default

        def get_ratio_val(key, default=0.0):
            for k, v in ratios.items():
                if key.lower() in k.lower():
                    return extract_num(v.replace(k, ''), default)
            return default

        mkt_cap = get_ratio_val('Market Cap')
        current_price = get_ratio_val('Current Price')
        pe = get_ratio_val('Stock P/E')
        book_val = get_ratio_val('Book Value')
        div_yield = get_ratio_val('Dividend Yield')
        roe = get_ratio_val('ROE')
        face_val = get_ratio_val('Face Value', 10.0)

        high_52w, low_52w = current_price, current_price
        for k, v in ratios.items():
            if 'high / low' in k.lower():
                nums = re.findall(r'\d[\d,]*\.?\d*', v.replace(k, ''))
                if len(nums) >= 2:
                    high_52w = float(nums[0].replace(',', ''))
                    low_52w = float(nums[1].replace(',', ''))

        pct_below_high = round(((high_52w - current_price) / high_52w) * 100, 1) if high_52w > 0 else 0.0

        de_ratio, ind_pe = 0.0, pe
        for li in soup.find_all('li'):
            txt = li.get_text(" ", strip=True)
            if 'Debt to equity' in txt:
                m = re.search(r'Debt to equity\s*([0-9.]+)', txt, re.I)
                if m: de_ratio = float(m.group(1))
            if 'Industry PE' in txt:
                m = re.search(r'Industry PE\s*([0-9.]+)', txt, re.I)
                if m: ind_pe = float(m.group(1))

        pb = round(current_price / book_val, 2) if book_val > 0 else 0.0
        eps = round(current_price / pe, 2) if pe > 0 else 0.0

        q_rev_curr, q_rev_prev = 0.0, 0.0
        q_ebitda_curr, q_ebitda_prev = 0.0, 0.0
        q_np_curr, q_np_prev = 0.0, 0.0

        q_sec = soup.find('section', id='quarters')
        if q_sec:
            for tr in q_sec.find_all('tr'):
                cols = [c.get_text(strip=True).replace(',', '') for c in tr.find_all(['td', 'th'])]
                if len(cols) >= 6:
                    title_low = cols[0].lower()
                    try:
                        curr_v = float(cols[-1])
                        yoy_v = float(cols[-5]) if len(cols) >= 6 else float(cols[-2])
                        if 'sales' in title_low or 'revenue' in title_low:
                            q_rev_curr, q_rev_prev = curr_v, yoy_v
                        elif 'operating profit' in title_low or 'ebitda' in title_low:
                            q_ebitda_curr, q_ebitda_prev = curr_v, yoy_v
                        elif 'net profit' in title_low:
                            q_np_curr, q_np_prev = curr_v, yoy_v
                    except:
                        pass

        q_rev_growth = round(((q_rev_curr - q_rev_prev) / abs(q_rev_prev)) * 100, 1) if q_rev_prev > 0 else 0.0
        q_ebitda_growth = round(((q_ebitda_curr - q_ebitda_prev) / abs(q_ebitda_prev)) * 100, 1) if q_ebitda_prev > 0 else 0.0
        q_np_growth = round(((q_np_curr - q_np_prev) / abs(q_np_prev)) * 100, 1) if q_np_prev > 0 else 0.0

        y_sales_curr, y_sales_prev, y_np_curr, y_np_prev = 0.0, 0.0, 0.0, 0.0
        pnl_sec = soup.find('section', id='profit-loss')
        if pnl_sec:
            for tr in pnl_sec.find_all('tr'):
                cols = [c.get_text(strip=True).replace(',', '') for c in tr.find_all(['td', 'th'])]
                if len(cols) >= 4:
                    c1, c2 = cols[-2], cols[-3]
                    if 'Sales' in cols[0] or 'Revenue' in cols[0]:
                        try: y_sales_curr, y_sales_prev = float(c1), float(c2)
                        except: pass
                    elif 'Net Profit' in cols[0]:
                        try: y_np_curr, y_np_prev = float(c1), float(c2)
                        except: pass

        y_np_growth = round(((y_np_curr - y_np_prev) / abs(y_np_prev)) * 100, 1) if y_np_prev > 0 else 0.0
        y_sales_growth = round(((y_sales_curr - y_sales_prev) / abs(y_sales_prev)) * 100, 1) if y_sales_prev > 0 else 0.0

        return {
            "mkt_cap": mkt_cap, "price": current_price, "pe": pe, "ind_pe": ind_pe,
            "pb": pb, "book_value": book_val, "roe": roe, "eps": eps,
            "div_yield": div_yield, "de_ratio": de_ratio, "face_value": face_val,
            "high_52w": high_52w, "low_52w": low_52w, "pct_below_high": pct_below_high,
            "q_rev_curr": q_rev_curr, "q_rev_growth": q_rev_growth,
            "q_ebitda_curr": q_ebitda_curr, "q_ebitda_growth": q_ebitda_growth,
            "q_np_curr": q_np_curr, "q_np_growth": q_np_growth,
            "y_sales_growth": y_sales_growth, "y_np_growth": y_np_growth
        }
    except:
        return None


def scan_best_stocks():
    """
    પહેલા અસલી Chrome બ્રાઉઝર રિયલ યુઝરની જેમ વેબસાઈટ ખોલશે, સ્ક્રોલ કરશે,
    અને પછી અસલી લાઈવ ડેટા સ્કેન કરશે.
    """
    all_scanned, seen = [], set()
    driver = None

    try:
        print("🌐 રિયલ યુઝર Chrome બ્રાઉઝર શરૂ થઈ રહ્યું છે...")
        driver = create_real_user_chrome()

        # 1. પહેલા Moneycontrol પર રિયલ યુઝરની જેમ વિઝિટ
        try:
            driver.get("[https://www.moneycontrol.com/markets/earnings/latest-results/](https://www.moneycontrol.com/markets/earnings/latest-results/)")
            time.sleep(5)
            driver.execute_script("window.scrollTo(0, 800);")
            time.sleep(2)
            driver.execute_script("window.scrollTo(0, 1800);")
            time.sleep(2)

            soup = BeautifulSoup(driver.page_source, 'html.parser')
            mc_found = 0
            for table in soup.find_all('table'):
                if 'Revenue' not in table.get_text() or 'Net Profit' not in table.get_text():
                    continue
                card = table.parent
                comp_name = ""
                for tag in card.find_all(['a', 'h2', 'h3', 'strong']):
                    if not tag.find_parent('table'):
                        txt = tag.get_text(strip=True)
                        if 2 < len(txt) < 40 and 'Rs.Cr' not in txt:
                            comp_name = txt
                            break
                if not comp_name or comp_name in seen:
                    continue
                seen.add(comp_name)
                mc_found += 1

                fund = fetch_screener_full_fundamentals(comp_name)
                if not fund or fund['q_np_curr'] <= 0:
                    continue
                if fund['de_ratio'] <= 0.60 and fund['roe'] >= 10.0 and 0 < fund['pe'] <= 90:
                    has_bad_news, brokerage_note = check_stock_news_and_brokerage(comp_name)
                    if has_bad_news:
                        continue
                    all_scanned.append({"name": comp_name, "brokerage_note": brokerage_note, **fund})
                if len(all_scanned) >= 20:
                    break
            print(f"✅ Moneycontrol (Chrome) પરથી {mc_found} કંપનીઓ મળી, તેમાંથી {len(all_scanned)} ફિલ્ટર પાસ થઈ.")
        except Exception as e:
            print(f"⚠️ Moneycontrol Chrome Info: {str(e)[:80]}")

        # 2. Screener.in ના લાઈવ સ્ક્રીન્સ પર રિયલ યુઝરની જેમ વિઝિટ
        if len(all_scanned) < 15:
            print("🔍 Chrome દ્વારા Screener.in ના લાઈવ સ્ક્રીન્સ સ્કેન થઈ રહ્યા છે...")
            screener_urls = [
                "[https://www.screener.in/screens/1/the-bull-cartel/](https://www.screener.in/screens/1/the-bull-cartel/)",
                "[https://www.screener.in/screens/71064/best-quarterly-results/](https://www.screener.in/screens/71064/best-quarterly-results/)",
                "[https://www.screener.in/screens/357649/quarterly-results/](https://www.screener.in/screens/357649/quarterly-results/)"
            ]
            for s_url in screener_urls:
                try:
                    driver.get(s_url)
                    time.sleep(4)
                    driver.execute_script("window.scrollTo(0, 700);")
                    time.sleep(2)

                    soup = BeautifulSoup(driver.page_source, 'html.parser')
                    links = soup.select('table.data-table tbody tr td a[href^="/company/"]')
                    print(f"📊 Screener સ્ક્રીન પર {len(links)} કંપનીઓ મળી.")

                    for a_tag in links:
                        comp_name = a_tag.get_text(strip=True)
                        comp_href = a_tag.get('href')
                        if not comp_name or comp_name in seen:
                            continue
                        seen.add(comp_name)

                        fund = fetch_screener_full_fundamentals(comp_name, comp_url_path=comp_href)
                        if not fund or fund['q_np_curr'] <= 0:
                            continue
                        if fund['de_ratio'] <= 0.60 and fund['roe'] >= 10.0 and 0 < fund['pe'] <= 90:
                            has_bad_news, brokerage_note = check_stock_news_and_brokerage(comp_name)
                            if has_bad_news:
                                continue
                            all_scanned.append({"name": comp_name, "brokerage_note": brokerage_note, **fund})
                        if len(all_scanned) >= 25:
                            break
                except Exception as e:
                    print(f"⚠️ Screener Chrome Info: {str(e)[:80]}")
                if len(all_scanned) >= 20:
                    break
    finally:
        if driver:
            driver.quit()

    q_candidates = [s for s in all_scanned if s['q_np_growth'] > 10] or all_scanned
    top_5_q = sorted(q_candidates, key=lambda x: (x['q_np_growth'] * 0.6 + x['roe'] - x['de_ratio'] * 20), reverse=True)[:5]
    q_names = {s['name'] for s in top_5_q}

    y_candidates = [s for s in all_scanned if s['name'] not in q_names and s['y_np_growth'] > 5] or [s for s in all_scanned if s['name'] not in q_names]
    top_5_y = sorted(y_candidates, key=lambda x: (x['y_np_growth'] * 0.6 + x['roe']), reverse=True)[:5]

    no_move_candidates = [s for s in all_scanned if s['de_ratio'] <= 0.30 and (s['q_np_growth'] > 0 or s['y_np_growth'] > 0)]
    top_5_nm = sorted(no_move_candidates, key=lambda x: x['pct_below_high'], reverse=True)[:5]

    return top_5_q, top_5_y, top_5_nm

# ==========================================
# 6. સ્તંભ આલેખ (QUICKCHART.IO URL)
# ==========================================
def generate_quickchart_bar_url(stocks, title_text, metric_key, label_text, bar_color):
    if not stocks:
        return ""
    labels = [s['name'][:12] for s in stocks]
    values = [round(min(max(s[metric_key], 0), 300), 1) for s in stocks]
    chart_config = {
        "type": "bar",
        "data": {
            "labels": labels,
            "datasets": [{"label": label_text, "data": values, "backgroundColor": bar_color, "borderRadius": 6}]
        },
        "options": {
            "plugins": {
                "title": {"display": True, "text": title_text, "font": {"size": 16}},
                "datalabels": {"display": True, "anchor": "end", "align": "top", "color": "#000"}
            },
            "scales": {"y": {"beginAtZero": True}}
        }
    }
    encoded = urllib.parse.quote(json.dumps(chart_config))
    return f"[https://quickchart.io/chart?width=750&height=380&backgroundColor=white&c=](https://quickchart.io/chart?width=750&height=380&backgroundColor=white&c=){encoded}"

# ==========================================
# 7. HIGH-CTR PRO THUMBNAIL WITH YOUR PHOTO
# ==========================================
def get_bold_font(size):
    font_paths = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        "/usr/share/fonts/truetype/freefont/FreeSansBold.ttf"
    ]
    for path in font_paths:
        if os.path.exists(path):
            return ImageFont.truetype(path, size)
    return ImageFont.load_default(size=size)

def draw_3d_text(draw, pos, text, font, fill_color):
    x, y = pos
    draw.text((x + 6, y + 6), text, font=font, fill=(0, 0, 0, 220))
    draw.text((x, y), text, font=font, fill=fill_color, stroke_width=10, stroke_fill=(0, 0, 0, 255))

def generate_thumbnail_url(top_q_names, top_y_names):
    bg_prompt = "Dramatic stock market bull run glowing neon green upward arrow gold fire sparks dark cinematic trading chart 4k youtube thumbnail"
    bg_url = f"[https://image.pollinations.ai/prompt/](https://image.pollinations.ai/prompt/){urllib.parse.quote(bg_prompt)}?width=1280&height=720&nologo=true"
    try:
        bg_res = requests.get(bg_url, timeout=20)
        bg = Image.open(io.BytesIO(bg_res.content)).convert("RGBA").resize((1280, 720))
    except:
        bg = Image.new("RGBA", (1280, 720), (10, 18, 36, 255))

    overlay = Image.new("RGBA", (1280, 720), (0, 0, 0, 0))
    draw_ov = ImageDraw.Draw(overlay)
    for x in range(850):
        alpha = int(225 * (1 - (x / 850) ** 1.5))
        draw_ov.line([(x, 0), (x, 720)], fill=(5, 10, 24, alpha))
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
        new_h = 685
        new_w = int(new_h * aspect)
        author = author.resize((new_w, new_h), Image.Resampling.LANCZOS)
        bg.paste(author, (1280 - new_w - 5, 720 - new_h), author)

    draw = ImageDraw.Draw(bg)
    draw.rectangle([6, 6, 1274, 714], outline=(255, 204, 0, 255), width=10)

    f_huge = get_bold_font(122)
    f_big = get_bold_font(86)
    f_badge = get_bold_font(38)
    f_sub = get_bold_font(28)

    draw_3d_text(draw, (50, 55), "TOP 10", f_huge, (255, 255, 255, 255))
    draw_3d_text(draw, (50, 195), "DEBT-FREE", f_big, (255, 210, 0, 255))
    draw_3d_text(draw, (50, 305), "BEST SHARES!", f_big, (255, 255, 255, 255))

    draw.rounded_rectangle([50, 440, 585, 518], radius=14, fill=(255, 204, 0, 255), outline=(0, 0, 0, 255), width=6)
    draw.text((80, 456), "MARKETMUNAFA RESEARCH", font=f_badge, fill=(0, 0, 0, 255))

    top_names = " • ".join((top_q_names[:2] + top_y_names[:1]))
    draw.text((50, 565), f"HOT PICKS: {top_names.upper()[:32]}", font=f_sub, fill=(74, 222, 128, 255), stroke_width=5, stroke_fill=(0, 0, 0, 255))

    final_rgb = bg.convert("RGB")
    buf = io.BytesIO()
    final_rgb.save(buf, format="JPEG", quality=93)
    buf.seek(0)
    return upload_image_and_get_url(buf.read(), "thumbnail.jpg")

# ==========================================
# 8. GOOGLE TRANSLATOR + ULTIMATE SEO & E-E-A-T HTML
# ==========================================
def build_complete_post(q_stocks, q_ans, y_stocks, y_ans, nm_stocks, nm_ans, q_chart, y_chart, nm_chart, thumb_url, today_str):
    all_names = [s['name'] for s in (q_stocks + y_stocks)]
    title_prompt = f"Generate 1 unique, high-CTR Google News & SEO friendly English blog title (under 70 chars) for today ({today_str}) strictly starting with 'Top 10' about Debt-Free Best Result Stocks in India: {', '.join(all_names[:3])}. Return ONLY the title."
    dynamic_title = call_gemini_35_flash_lite(title_prompt) or f"Top 10 Debt-Free Best Result Stocks to Watch in India ({today_str})"
    dynamic_title = dynamic_title.replace('"', '').strip()
    if "10" not in dynamic_title:
        dynamic_title = f"Top 10 Debt-Free Stocks: {dynamic_title}"

    lang_switcher_html = f"""
    <style>
        .goog-te-banner-frame, .skiptranslate {{ display: none !important; }}
        body {{ top: 0px !important; }}
    </style>
    <div class="notranslate" style="font-size:13px; color:#555; margin-bottom:10px;">
        📅 Published on: {today_str} | By <strong>MarketMunafa Equity Research Desk</strong>
    </div>
    <div id="mm-lang-bar" class="notranslate" style="background:#f4f8ff; border:1px solid #d0e2ff; border-radius:14px; padding:12px 15px; margin-bottom:22px; display:flex; flex-wrap:wrap; align-items:center; gap:8px;">
        <span style="font-weight:bold; color:#1e293b; margin-right:5px;">🌐 ભાષા / Language:</span>
        <button onclick="switchMMLang('gu', this)" class="mm-lbtn" style="background:#1a73e8; color:#fff; border:none; padding:6px 14px; border-radius:20px; font-weight:bold; cursor:pointer;">🇮🇳 ગુજરાતી</button>
        <button onclick="switchMMLang('hi', this)" class="mm-lbtn" style="background:#fff; color:#1e293b; border:1px solid #cbd5e1; padding:6px 14px; border-radius:20px; font-weight:bold; cursor:pointer;">🇮🇳 हिन्दी</button>
        <button onclick="switchMMLang('en', this)" class="mm-lbtn" style="background:#fff; color:#1e293b; border:1px solid #cbd5e1; padding:6px 14px; border-radius:20px; font-weight:bold; cursor:pointer;">🌐 English</button>
        <button onclick="switchMMLang('mr', this)" class="mm-lbtn" style="background:#fff; color:#1e293b; border:1px solid #cbd5e1; padding:6px 14px; border-radius:20px; font-weight:bold; cursor:pointer;">🇮🇳 मराठी</button>
        <button onclick="switchMMLang('te', this)" class="mm-lbtn" style="background:#fff; color:#1e293b; border:1px solid #cbd5e1; padding:6px 14px; border-radius:20px; font-weight:bold; cursor:pointer;">🇮🇳 తెలుగు</button>
        <button onclick="switchMMLang('ta', this)" class="mm-lbtn" style="background:#fff; color:#1e293b; border:1px solid #cbd5e1; padding:6px 14px; border-radius:20px; font-weight:bold; cursor:pointer;">🇮🇳 தமிழ்</button>
        <button onclick="switchMMLang('kn', this)" class="mm-lbtn" style="background:#fff; color:#1e293b; border:1px solid #cbd5e1; padding:6px 14px; border-radius:20px; font-weight:bold; cursor:pointer;">🇮🇳 ಕನ್ನಡ</button>
        <button onclick="switchMMLang('bn', this)" class="mm-lbtn" style="background:#fff; color:#1e293b; border:1px solid #cbd5e1; padding:6px 14px; border-radius:20px; font-weight:bold; cursor:pointer;">🇮🇳 বাংলা</button>
    </div>
    <div id="google_translate_element" style="position:fixed; top:-9999px; left:-9999px;"></div>
    <script type="text/javascript">
        function googleTranslateElementInit() {{
            new google.translate.TranslateElement({{
                pageLanguage: 'gu',
                includedLanguages: 'gu,hi,en,mr,te,ta,kn,bn',
                autoDisplay: false
            }}, 'google_translate_element');
        }}
        function switchMMLang(lang, btn) {{
            document.querySelectorAll('.mm-lbtn').forEach(b => {{ b.style.background='#fff'; b.style.color='#1e293b'; }});
            btn.style.background='#1a73e8'; btn.style.color='#fff';
            document.cookie = "googtrans=/gu/" + lang + "; path=/";
            document.cookie = "googtrans=/gu/" + lang + "; domain=" + window.location.hostname + "; path=/";
            var combo = document.querySelector('.goog-te-combo');
            if (combo) {{
                combo.value = lang;
                combo.dispatchEvent(new Event('change', {{ bubbles: true }}));
            }} else {{
                window.location.reload();
            }}
        }}
    </script>
    <script type="text/javascript" src="[https://translate.google.com/translate_a/element.js?cb=googleTranslateElementInit](https://translate.google.com/translate_a/element.js?cb=googleTranslateElementInit)"></script>
    """

    def render_cards(stocks_list, analyses_list, start_num=1):
        html_out = ""
        for idx, (s, analysis_html) in enumerate(zip(stocks_list, analyses_list), start_num):
            html_out += f"""
            <section style="background:#ffffff; border:1px solid #e2e8f0; border-radius:12px; padding:18px; margin-bottom:22px; box-shadow:0 2px 6px rgba(0,0,0,0.04);">
                <h3 style="color:#0f172a; margin-top:0; border-bottom:2px solid #1a73e8; padding-bottom:8px;">
                    {idx}. <span class="notranslate">{s['name']} (CMP: ₹{s['price']} | 52W High: ₹{s['high_52w']})</span>
                </h3>
                <ul style="line-height:1.75; color:#1e293b; padding-left:20px;">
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
        <div class="notranslate" style="min-width:250px; background:linear-gradient(135deg, #0f172a, #1e3a8a); color:#fff; border-radius:16px; padding:18px; scroll-snap-align:start; box-shadow:0 4px 10px rgba(0,0,0,0.2);">
            <div style="font-size:11px; background:#22c55e; color:#000; display:inline-block; padding:2px 8px; border-radius:10px; font-weight:bold;">{tag_label} • #{idx}</div>
            <h4 style="margin:10px 0 6px 0; font-size:17px; color:#facc15;">{s['name']}</h4>
            <p style="margin:4px 0; font-size:13px;">💰 Price: <b>₹{s['price']}</b></p>
            <p style="margin:4px 0; font-size:13px;">📈 Q-Profit: <b>+{s['q_np_growth']}%</b> | Y-Profit: <b>+{s['y_np_growth']}%</b></p>
            <p style="margin:4px 0; font-size:13px;">🏦 Debt/Equity: <b>{s['de_ratio']}</b> | ROE: <b>{s['roe']}%</b></p>
        </div>
        """

    seo_keywords = [
        "best stocks to buy today", "multibagger stocks 2026", "debt free stocks India",
        "share market news today", "NSE BSE top gainers", "stock market India",
        "top 10 debt free stocks in India", "best quarterly results stocks today",
        "high ROE low debt stocks India", "undervalued stocks to buy now",
        "best small cap and mid cap stocks 2026", "long term investment stocks India",
        "which debt free stocks have best quarterly and annual profit growth",
        "fundamentally strong undervalued Indian stocks near 52 week low",
        "best stocks to buy for 1 to 3 years in Indian stock market",
        "MarketMunafa daily equity research report",
        *[f"{name} share price target fundamental analysis" for name in all_names]
    ]

    news_schema = {
        "@context": "[https://schema.org](https://schema.org)",
        "@type": "NewsArticle",
        "headline": dynamic_title,
        "image": [thumb_url],
        "datePublished": get_ist_now().isoformat(),
        "dateModified": get_ist_now().isoformat(),
        "author": {"@type": "Person", "name": "Sachin Patel - MarketMunafa"},
        "publisher": {"@type": "Organization", "name": "MarketMunafa"},
        "keywords": ", ".join(seo_keywords)
    }

    faq_schema = {
        "@context": "[https://schema.org](https://schema.org)",
        "@type": "FAQPage",
        "mainEntity": [
            {
                "@type": "Question",
                "name": "Which are the best low-debt stocks with strong quarterly results in India?",
                "acceptedAnswer": {"@type": "Answer", "text": f"Based on recent financial results and low Debt-to-Equity ratios, stocks like {', '.join(all_names[:5])} have shown strong profit growth and healthy ROE."}
            },
            {
                "@type": "Question",
                "name": "Why is Debt-to-Equity ratio important before investing in stocks?",
                "acceptedAnswer": {"@type": "Answer", "text": "A low Debt-to-Equity ratio (under 0.50) indicates that the company has manageable debt, lower interest burden, and higher safety during market downturns."}
            }
        ]
    }

    full_html = f"""
    <article class="mm-seo-article" style="font-family: 'Segoe UI', Roboto, Arial, sans-serif; max-width:860px; margin:auto;">
        <script type="application/ld+json">{json.dumps(news_schema)}</script>
        <script type="application/ld+json">{json.dumps(faq_schema)}</script>
        
        {lang_switcher_html}

        <figure style="text-align:center; margin:0 0 20px 0;">
            <img src="{thumb_url}" alt="{dynamic_title}" style="width:100%; border-radius:12px; box-shadow:0 4px 12px rgba(0,0,0,0.12);" />
            <figcaption class="notranslate" style="font-size:12px; color:#64748b; margin-top:6px;">{dynamic_title} | MarketMunafa Equity Research</figcaption>
        </figure>

        <p style="font-size:16px; line-height:1.75; color:#334155;">
            શેર બજારમાં જ્યારે પણ ઉતાર-ચઢાવ આવે ત્યારે એવી કંપનીઓ સૌથી વધુ સુરક્ષિત રહે છે જેમના પર દેવું નહિવત હોય અને જેમના નફામાં સતત વધારો થઈ રહ્યો હોય. અમે તાજેતરના તમામ કોર્પોરેટ પરિણામો, બેલેન્સ શીટ અને ન્યૂઝનો ઊંડાણપૂર્વક અભ્યાસ કરીને <strong>ટોપ 10 દેવામુક્ત (<span class="notranslate">Debt-Free</span>) અને મજબૂત પરિણામ ધરાવતા શેર્સ</strong> અલગ તારવ્યા છે. આ ઉપરાંત, બોનસમાં એવા ૫ શેર્સ પણ મૂક્યા છે જેમના પરિણામ સારા હોવા છતાં વર્ષ દરમિયાન ભાવ વધ્યો નથી.
        </p>

        <h3 style="color:#0f172a; margin-top:25px;">⚡ ક્વિક વેબ સ્ટોરી (<span class="notranslate">Top 10 Stocks Highlights</span>)</h3>
        <div style="display:flex; gap:14px; overflow-x:auto; padding:10px 4px 18px 4px; scroll-snap-type:x mandatory;">
            {web_story_slides}
        </div>

        <h2 style="color:#0f172a; margin-top:28px; background:#eff6ff; padding:10px 15px; border-left:5px solid #1a73e8; border-radius:6px;">
            🚀 ભાગ ૧: ત્રિમાસિક (<span class="notranslate">Quarterly</span>) બેસ્ટ રિઝલ્ટ ધરાવતા ટોપ 5 શેર્સ
        </h2>
        <figure style="text-align:center; background:#f8fafc; padding:12px; border-radius:12px; border:1px solid #e2e8f0; margin-bottom:20px;">
            <img src="{q_chart}" alt="Top 5 Quarterly Profit Growth Bar Chart" style="max-width:100%; border-radius:8px;" />
        </figure>
        {q_html}

        <h2 style="color:#0f172a; margin-top:32px; background:#f0fdf4; padding:10px 15px; border-left:5px solid #16a34a; border-radius:6px;">
            🏆 ભાગ ૨: વાર્ષિક (<span class="notranslate">Annual</span>) બેસ્ટ રિઝલ્ટ ધરાવતા ટોપ 5 શેર્સ
        </h2>
        <figure style="text-align:center; background:#f8fafc; padding:12px; border-radius:12px; border:1px solid #e2e8f0; margin-bottom:20px;">
            <img src="{y_chart}" alt="Top 5 Annual Profit Growth Bar Chart" style="max-width:100%; border-radius:8px;" />
        </figure>
        {y_html}

        <h2 style="color:#0f172a; margin-top:32px; background:#fefce8; padding:10px 15px; border-left:5px solid #eab308; border-radius:6px;">
            💎 બોનસ: દેવામુક્ત અને સારા રિઝલ્ટ છતાં વર્ષ દરમિયાન ન વધેલા 5 શેર્સ (<span class="notranslate">Hidden Gems</span>)
        </h2>
        <figure style="text-align:center; background:#f8fafc; padding:12px; border-radius:12px; border:1px solid #e2e8f0; margin-bottom:20px;">
            <img src="{nm_chart}" alt="Discount from 52-Week High Bar Chart" style="max-width:100%; border-radius:8px;" />
        </figure>
        {nm_html}

        <section style="background:#f8fafc; border:1px solid #e2e8f0; border-radius:12px; padding:18px; margin-top:28px;">
            <h3 style="margin-top:0; color:#0f172a;">❓ રોકાણકારોના સામાન્ય પ્રશ્નો (FAQs)</h3>
            <p><strong>પ્રશ્ન ૧: ઓછા દેવાવાળા (<span class="notranslate">Low Debt</span>) શેર્સમાં રોકાણ કેમ સુરક્ષિત ગણાય છે?</strong><br>જવાબ: જે કંપની પર દેવું ઓછું હોય તેના પર વ્યાજનો બોજ રહેતો નથી, જેનાથી મંદીના સમયમાં પણ કંપનીનો નફો ટકી રહે છે.</p>
            <p><strong>પ્રશ્ન ૨: આ શેર્સમાં કેટલા સમય માટે રોકાણ કરવું જોઈએ?</strong><br>જવાબ: ફંડામેન્ટલી મજબૂત શેર્સમાં સાચું વળતર મેળવવા માટે ઓછામાં ઓછા ૧ થી ૩ વર્ષનો સમયગાળો રાખવો હિતાવહ છે.</p>
        </section>

        <div class="notranslate" style="background:#f1f5f9; padding:15px; border-radius:10px; font-size:13px; color:#475569; margin-top:22px;">
            <strong>About Author:</strong> Written & Verified by <strong>MarketMunafa Equity Research Desk</strong> — Dedicated to unbiased, data-backed Indian stock market fundamental analysis.<br><br>
            <strong>Trending Search Keywords:</strong> {", ".join(seo_keywords)}
            <hr style="border:none; border-top:1px solid #cbd5e1; margin:10px 0;">
            <strong>Disclaimer (AdSense & SEBI Compliance):</strong> This article is strictly for educational and informational purposes. We are not SEBI registered investment advisors. Please consult your financial advisor before investing in the stock market.
        </div>
    </article>
    """
    return dynamic_title, full_html

# ==========================================
# 9. BLOGGER AUTO-PUBLISHER
# ==========================================
def publish_to_blogger(title, html_content):
    token_url = "[https://oauth2.googleapis.com/token](https://oauth2.googleapis.com/token)"
    payload = {
        "client_id": CLIENT_ID,
        "client_secret": CLIENT_SECRET,
        "refresh_token": REFRESH_TOKEN,
        "grant_type": "refresh_token"
    }
    res = requests.post(token_url, data=payload, timeout=15)
    if res.status_code != 200:
        print(f"❌ OAuth Token Error: {res.text}")
        return

    access_token = res.json().get("access_token")
    api_url = f"[https://www.googleapis.com/blogger/v3/blogs/](https://www.googleapis.com/blogger/v3/blogs/){BLOG_ID}/posts/"
    headers = {"Authorization": f"Bearer {access_token}", "Content-Type": "application/json"}
    
    safe_labels = ["Top 10 Stocks", "Debt Free Stocks", "Quarterly Results", "Multibagger", "MarketMunafa"]
    post_data = {
        "title": title[:95],
        "content": html_content,
        "labels": safe_labels
    }
    post_res = requests.post(api_url, json=post_data, headers=headers, timeout=25)
    if post_res.status_code in [200, 201]:
        print(f"✅ સફળતાપૂર્વક MarketMunafa બ્લોગ પર પોસ્ટ લાઈવ થઈ ગઈ! URL: {post_res.json().get('url')}")
    else:
        print(f"❌ Blogger Post Error: {post_res.text}")

# ==========================================
# MAIN EXECUTION
# ==========================================
if __name__ == "__main__":
    print("🔍 1. રિયલ યુઝર Chrome દ્વારા ૧૦૦% લાઈવ માર્કેટ સ્કેનિંગ શરૂ...")
    top_5_q, top_5_y, top_5_nm = scan_best_stocks()
    
    if not top_5_q and not top_5_y:
        print("⚠️ હાલ ફિલ્ટર મુજબના શેર્સ મળ્યા નથી.")
    else:
        print(f"✅ {len(top_5_q)} Quarterly, {len(top_5_y)} Annual, અને {len(top_5_nm)} Bonus શેર્સ મળ્યા. Gemini 2-Step વેરિફિકેશન શરૂ...")
        q_ans = [analyze_and_double_check_stock(s, "Quarterly Best Result", False) for s in top_5_q]
        y_ans = [analyze_and_double_check_stock(s, "Annual Best Result", False) for s in top_5_y]
        nm_ans = [analyze_and_double_check_stock(s, "Debt-Free No Upside Movement", True) for s in top_5_nm]

        print("📊 2. સ્તંભ આલેખ અને હાઈ-CTR TOP 10 થમ્બનેલ બની રહ્યું છે...")
        q_chart = generate_quickchart_bar_url(top_5_q, "Top 5 Quarterly Profit Growth (%)", "q_np_growth", "Quarterly Growth (%)", "#1a73e8")
        y_chart = generate_quickchart_bar_url(top_5_y, "Top 5 Annual Profit Growth (%)", "y_np_growth", "Annual Growth (%)", "#16a34a")
        nm_chart = generate_quickchart_bar_url(top_5_nm, "Bonus 5 Debt-Free Stocks: Below 52W High (%)", "pct_below_high", "Below 52W High (%)", "#eab308")
        thumb_url = generate_thumbnail_url([s['name'] for s in top_5_q], [s['name'] for s in top_5_y])

        today_str = get_ist_now().strftime("%B %d, %Y | %I:%M %p IST")
        title, html_body = build_complete_post(
            top_5_q, q_ans, top_5_y, y_ans, top_5_nm, nm_ans,
            q_chart, y_chart, nm_chart, thumb_url, today_str
        )

        print("🚀 3. Blogger પર પોસ્ટ પબ્લિશ થઈ રહી છે...")
        publish_to_blogger(title, html_body)
