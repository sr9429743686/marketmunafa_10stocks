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
# 3. NEWS CHECKER (BAD NEWS FILTER + BROKERAGE BUY CALLS)
# ==========================================
def check_stock_news_and_brokerage(comp_name):
    """
    Google News RSS પરથી શેરના તાજેતરના સમાચાર ચેક કરે છે.
    - જો ખરાબ ન્યૂઝ હોય તો has_bad_news = True આપે છે (શેર રિજેક્ટ થશે).
    - જો કોઈ બ્રોકરેજે Buy/Target આપ્યો હોય તો તે નોંધે છે.
    """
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
            
            # ખરાબ ન્યૂઝ ચેક
            if any(bad in t_low for bad in BAD_NEWS_KEYWORDS):
                print(f"🚫 ખરાબ ન્યૂઝ મળ્યા, તેથી {comp_name} ને રિજેક્ટ કર્યું: {title[:70]}")
                return True, ""
            
            # બ્રોકરેજ / એનાલિસ્ટ Buy કે Target ચેક
            if not brokerage_note and any(k in t_low for k in ["buy", "target", "brokerage", "upside", "outperform"]):
                brokerage_note = title
                
        return False, brokerage_note
    except Exception:
        return False, ""

# ==========================================
# 4. GEMINI 3.5 FLASH-LITE (2-STEP VERIFICATION)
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

def build_research_gujarati_analysis(s, is_no_movement=False):
    """નિશાની (✅/⚠️/❌) પાછળ રાખીને, સરળ અને સચોટ ગુજરાતી વિશ્લેષણ + નિષ્કર્ષ."""
    cap_type = "લાર્જ-કેપ" if s['mkt_cap'] >= 20000 else ("મિડ-કેપ" if s['mkt_cap'] >= 5000 else "સ્મોલ-કેપ")
    
    if s['pe'] < s['ind_pe']:
        pe_txt = f"ઇન્ડસ્ટ્રીના સરેરાશ P/E ({s['ind_pe']}) કરતા સસ્તા ભાવે મળી રહ્યો છે, ઓવરવેલ્યુડ નથી ✅"
    elif s['pe'] <= s['ind_pe'] * 1.15:
        pe_txt = f"ઇન્ડસ્ટ્રીના સરેરાશ P/E ({s['ind_pe']}) ની આસપાસ વાજબી ભાવે ટ્રેડ થઈ રહ્યો છે ✅"
    else:
        pe_txt = f"ઇન્ડસ્ટ્રી P/E ({s['ind_pe']}) કરતા ઊંચો છે, એટલે કે શેર થોડો મોંઘો (પ્રીમિયમ વેલ્યુએશન પર) છે ⚠️"

    roe_txt = "શેરધારકોના પૈસા પર કંપની ખૂબ જ મજબૂત વળતર કમાઈ રહી છે ✅" if s['roe'] >= 16 else ("વળતર સંતોષકારક છે, હજુ સુધારાની શક્યતા છે ⚠️" if s['roe'] >= 10 else "વળતર ઘણું ઓછું છે ❌")
    eps_txt = "પ્રતિ શેર કમાણી મજબૂત છે ✅" if s['eps'] >= 12 else "પ્રતિ શેર કમાણી મધ્યમ છે, નફો વધતા સુધરી શકે છે ⚠️"
    pb_txt = "બુક વેલ્યુની સરખામણીમાં શેર વાજબી ભાવે છે ✅" if s['pb'] <= 4.5 else "બુક વેલ્યુ કરતા શેર ઘણો ઊંચો ચાલી રહ્યો છે ⚠️"
    debt_txt = "કંપની લગભગ દેવામુક્ત (Debt-Free) છે, જે સૌથી મોટું સકારાત્મક પાસું છે ✅" if s['de_ratio'] <= 0.10 else ("કંપની પર દેવું ઘણું ઓછું અને નિયંત્રણમાં છે ✅" if s['de_ratio'] <= 0.45 else "કંપની પર દેવું થોડું વધુ છે ⚠️")
    div_txt = f"રોકાણકારોને {s['div_yield']}% ડિવિડન્ડ આપે છે ✅" if s['div_yield'] > 0 else "હાલ ડિવિડન્ડ આપતી નથી, નફો બિઝનેસના વિસ્તરણમાં વાપરે છે ⚠️"

    brokerage_line = f"\n* **બ્રોકરેજ / એનાલિસ્ટ અપડેટ:** તાજેતરના અહેવાલો મુજબ — *{s['brokerage_note']}*" if s.get('brokerage_note') else ""

    extra_block = ""
    if is_no_movement:
        extra_block = f"""
* **વર્ષ દરમિયાન ભાવ કેમ વધ્યો નથી?:** આ શેર તેના 52-વીક હાઈ (₹{s['high_52w']}) થી હાલ **{s['pct_below_high']}% નીચે** છે. સેક્ટર રોટેશન અને પ્રોફિટ બુકિંગને કારણે સારા પરિણામ છતાં ભાવ કોન્સોલિડેશનમાં રહ્યો છે.
* **ભવિષ્યમાં મુવમેન્ટ આવશે કે કેમ?:** કંપની લગભગ દેવામુક્ત છે અને નફામાં સતત ગ્રોથ છે, તેથી આગામી ક્વાર્ટરમાં મજબૂત બ્રેકઆઉટ આવવાની પૂરી શક્યતા છે ✅"""

    return f"""
* **નાણાકીય પરિણામ (ચોક્કસ આંકડા):** ત્રિમાસિક આવક: **₹{s['q_rev_curr']} Cr** (+{s['q_rev_growth']}%) | EBITDA: **₹{s['q_ebitda_curr']} Cr** (+{s['q_ebitda_growth']}%) | ચોખ્ખો નફો: **₹{s['q_np_curr']} Cr** (+{s['q_np_growth']}%) | વાર્ષિક નફામાં **+{s['y_np_growth']}%** નો વધારો ✅
* **Mkt Cap: ₹{s['mkt_cap']} Cr** — આ એક {cap_type} કંપની છે, જેમાં લાંબા ગાળે સારી વૃદ્ધિની ક્ષમતા છે ✅
* **P/E Ratio (TTM): {s['pe']} vs Industry P/E: {s['ind_pe']}** — {pe_txt}
* **ROE: {s['roe']}%** — {roe_txt}
* **EPS (TTM): ₹{s['eps']}** — {eps_txt}
* **P/B Ratio: {s['pb']} | Book Value: ₹{s['book_value']}** — {pb_txt}
* **Debt to Equity: {s['de_ratio']}** — {debt_txt}
* **Div Yield: {s['div_yield']}%** — {div_txt}
* **Face Value: ₹{s['face_value']}** — શેરનું અંકિત મૂલ્ય ₹{s['face_value']} છે ✅{extra_block}{brokerage_line}
* **📌 નિષ્કર્ષ (કેમ લેવો અને ક્યાં સુધી રાખવો?):** કંપનીનું દેવું ઓછું છે અને ત્રિમાસિક/વાર્ષિક નફામાં મજબૂત વૃદ્ધિ થઈ છે, તેમજ હાલ કોઈ મોટા નકારાત્મક સમાચાર નથી. લાંબા ગાળાના રોકાણકારો આ શેરને **૧ થી ૩ વર્ષ** ના સમયગાળા માટે વોચલિસ્ટમાં રાખીને તબક્કાવાર રોકાણ અંગે વિચારી શકે છે.
"""

def analyze_and_double_check_stock(stock_data, category_type="Quarterly", is_no_movement=False):
    raw_json = json.dumps(stock_data, ensure_ascii=False)
    
    extra_instruction = ""
    if is_no_movement:
        extra_instruction = f"""
        વધારાના ૨ મુદ્દા ઉમેરો:
        * **વર્ષ દરમિયાન ભાવ કેમ વધ્યો નથી?:** (52-વીક હાઈ ₹{stock_data['high_52w']} થી {stock_data['pct_below_high']}% નીચે હોવાનું કારણ).
        * **ભવિષ્યમાં મુવમેન્ટ આવશે કે કેમ?:** (દેવામુક્ત અને સારા પરિણામના આધારે ભવિષ્યની શક્યતા).
        """

    brokerage_inst = f"જો ડેટામાં brokerage_note હોય તો તેનો ઉલ્લેખ કરો." if stock_data.get("brokerage_note") else ""

    prompt_step1 = f"""
    તું ભારતીય શેર બજારનો પ્રોફેશનલ રિસર્ચ એનાલિસ્ટ છે. નીચેના ડેટા પરથી સરળ અને સ્પષ્ટ ગુજરાતીમાં રિસર્ચ વિશ્લેષણ લખો.
    ખાસ નિયમો:
    1. કોઈ પણ ઇન્ડિકેટરની પુસ્તકિયા વ્યાખ્યા/અર્થ લખવો નહીં. સીધું રિસર્ચ તારણ લખો.
    2. નિશાની (✅ સારું હોય તો, ⚠️ મધ્યમ/મોંઘું હોય તો, ❌ ખરાબ હોય તો) હંમેશા વાક્યની **પાછળ (અંતે)** મૂકો. બધામાં ✅ કરવું નહીં, સાચું તારણ જ લખવું.
    3. અંતે **📌 નિષ્કર્ષ** ફરજિયાત લખવો (કેમ લેવો/જોવો જોઈએ અને કેટલા સમય સુધી રાખી શકાય). {brokerage_inst}
    
    ડેટા: {raw_json}

    ફોર્મેટ:
    * **નાણાકીય પરિણામ (ચોક્કસ આંકડા):** Revenue, EBITDA, Net Profit (₹ Cr અને % ગ્રોથ) અને વાર્ષિક ગ્રોથ.
    * **Mkt Cap: ₹{stock_data['mkt_cap']} Cr** — (સરળ રિસર્ચ તારણ + અંતે ✅/⚠️)
    * **P/E Ratio (TTM): {stock_data['pe']} vs Industry P/E: {stock_data['ind_pe']}** — (સસ્તો છે કે મોંઘો, ઓવરવેલ્યુડ છે કે નહીં + અંતે ✅/⚠️/❌)
    * **ROE: {stock_data['roe']}%** — (સરળ તારણ + અંતે ✅/⚠️/❌)
    * **EPS (TTM): ₹{stock_data['eps']}** — (સરળ તારણ + અંતે ✅/⚠️)
    * **P/B Ratio: {stock_data['pb']} | Book Value: ₹{stock_data['book_value']}** — (સરળ તારણ + અંતે ✅/⚠️)
    * **Debt to Equity: {stock_data['de_ratio']}** — (સરળ તારણ + અંતે ✅/⚠️/❌)
    * **Div Yield: {stock_data['div_yield']}%** — (સરળ તારણ + અંતે ✅/⚠️)
    * **Face Value: ₹{stock_data['face_value']}** — (સરળ તારણ + અંતે ✅)
    {extra_instruction}
    * **📌 નિષ્કર્ષ (કેમ લેવો અને ક્યાં સુધી રાખવો?):** (૨-૩ લીટીમાં સ્પષ્ટ માર્ગદર્શન)

    માત્ર બુલેટ પોઈન્ટ્સ જ આપો.
    """
    draft = call_gemini_35_flash_lite(prompt_step1)
    if not draft:
        return build_research_gujarati_analysis(stock_data, is_no_movement)

    time.sleep(2)  # આરામથી 2nd check માટે

    # STEP 2: બીજી વાર વેરિફિકેશન (Double Check)
    prompt_step2 = f"""
    Raw Data: {raw_json}
    Draft: {draft}
    ઉપરના ડ્રાફ્ટને Raw Data સાથે બે વાર બારીકાઈથી ચેક કરો:
    1) બધા આંકડા (Revenue, EBITDA, Net Profit, P/E, ROE, Debt, EPS, Book Value) 100% સાચા હોવા જોઈએ.
    2) નિશાની (✅/⚠️/❌) લાઇનની પાછળ જ હોવી જોઈએ અને જ્યાં ખરેખર મોંઘું કે ઓછું હોય ત્યાં ⚠️ કે ❌ હોવું જોઈએ.
    3) અંતે '📌 નિષ્કર્ષ' હોવો જોઈએ.
    ફાઇનલ શુદ્ધ ગુજરાતી બુલેટ પોઈન્ટ્સ જ આપો.
    """
    verified = call_gemini_35_flash_lite(prompt_step2)
    return verified or draft

# ==========================================
# 5. MONEYCONTROL (/earnings/) & SCREENER SCANNER
# ==========================================
def fetch_screener_full_fundamentals(comp_name):
    clean_q = re.sub(r'\b(ltd|limited|ind|industries|corpn|corp)\b', '', comp_name, flags=re.I).strip()
    try:
        search_url = f"https://www.screener.in/api/company/search/?q={urllib.parse.quote(clean_q)}"
        res = c_requests.get(search_url, impersonate="chrome120", timeout=12)
        if res.status_code != 200 or not res.json():
            return None
        
        comp_url = "https://www.screener.in" + res.json()[0]['url']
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

        q_ebitda_curr, q_ebitda_prev = 0.0, 0.0
        q_sec = soup.find('section', id='quarters')
        if q_sec:
            for tr in q_sec.find_all('tr'):
                cols = [c.get_text(strip=True).replace(',', '') for c in tr.find_all(['td', 'th'])]
                if len(cols) >= 3 and ('operating profit' in cols[0].lower() or 'ebitda' in cols[0].lower()):
                    try:
                        q_ebitda_curr = float(cols[-1])
                        q_ebitda_prev = float(cols[-2])
                    except: pass
        q_ebitda_growth = round(((q_ebitda_curr - q_ebitda_prev) / abs(q_ebitda_prev)) * 100, 1) if q_ebitda_prev != 0 else 0.0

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
            "q_ebitda_curr": q_ebitda_curr, "q_ebitda_growth": q_ebitda_growth,
            "y_sales_growth": y_sales_growth, "y_np_growth": y_np_growth
        }
    except:
        return None

def scan_best_stocks():
    # તમે આપેલી લિંક પ્રથમ, અને બેકઅપ તરીકે latest-results
    urls = [
        "https://www.moneycontrol.com/markets/earnings/",
        "https://www.moneycontrol.com/markets/earnings/latest-results/"
    ]
    all_scanned, seen = [], set()

    for url in urls:
        try:
            res = c_requests.get(url, impersonate="chrome120", timeout=15)
            soup = BeautifulSoup(res.text, 'html.parser')
            for table in soup.find_all('table'):
                t_text = table.get_text()
                if 'Revenue' not in t_text or 'Net Profit' not in t_text:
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
                
                q_rev_curr, q_rev_g, q_np_curr, q_np_g = 0.0, 0.0, 0.0, 0.0
                for row in table.find_all('tr')[1:]:
                    cols = [c.get_text(strip=True).replace(',', '').replace('%', '') for c in row.find_all(['td', 'th'])]
                    if len(cols) >= 4:
                        try:
                            if 'Revenue' in cols[0]: q_rev_curr, q_rev_g = float(cols[1]), float(cols[3])
                            elif 'Net Profit' in cols[0]: q_np_curr, q_np_g = float(cols[1]), float(cols[3])
                        except: pass
                            
                if q_np_curr > 0:
                    fund = fetch_screener_full_fundamentals(comp_name)
                    if not fund: continue
                    # સખત ફંડામેન્ટલ ફિલ્ટર
                    if fund['de_ratio'] <= 0.50 and fund['roe'] >= 12.0 and 0 < fund['pe'] <= 75 and fund['eps'] > 0:
                        # ખરાબ ન્યૂઝ અને બ્રોકરેજ રેટિંગ ચેક
                        has_bad_news, brokerage_note = check_stock_news_and_brokerage(comp_name)
                        if has_bad_news:
                            continue
                        all_scanned.append({
                            "name": comp_name, "q_rev_curr": q_rev_curr, "q_rev_growth": q_rev_g,
                            "q_np_curr": q_np_curr, "q_np_growth": q_np_g,
                            "brokerage_note": brokerage_note, **fund
                        })
                    if len(all_scanned) >= 35: break
        except Exception:
            continue

    q_candidates = [s for s in all_scanned if s['q_np_growth'] > 10]
    top_5_q = sorted(q_candidates, key=lambda x: (x['q_np_growth'] * 0.6 + x['roe'] - x['de_ratio'] * 20), reverse=True)[:5]
    q_names = {s['name'] for s in top_5_q}

    y_candidates = [s for s in all_scanned if s['name'] not in q_names and s['y_np_growth'] > 10]
    top_5_y = sorted(y_candidates, key=lambda x: (x['y_np_growth'] * 0.6 + x['y_sales_growth'] * 0.2 + x['roe']), reverse=True)[:5]

    no_move_candidates = [s for s in all_scanned if s['de_ratio'] <= 0.25 and (s['q_np_growth'] > 5 or s['y_np_growth'] > 5)]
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
    return f"https://quickchart.io/chart?width=750&height=380&backgroundColor=white&c={encoded}"

# ==========================================
# 7. CLEAN PRO YOUTUBE-STYLE THUMBNAIL (TOP 10)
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

def generate_thumbnail_url(top_q_names, top_y_names):
    bg_prompt = "Modern stock market bull run glowing emerald green and gold finance chart dark navy background ultra clean 4k"
    bg_url = f"https://image.pollinations.ai/prompt/{urllib.parse.quote(bg_prompt)}?width=1280&height=720&nologo=true"
    try:
        bg_res = requests.get(bg_url, timeout=20)
        bg = Image.open(io.BytesIO(bg_res.content)).convert("RGBA").resize((1280, 720))
    except:
        bg = Image.new("RGBA", (1280, 720), (10, 20, 40, 255))

    # ડાબી બાજુ સ્મૂધ ડાર્ક ગ્રેડિયન્ટ
    overlay = Image.new("RGBA", (1280, 720), (0, 0, 0, 0))
    draw_ov = ImageDraw.Draw(overlay)
    for x in range(820):
        alpha = int(215 * (1 - (x / 820) ** 1.6))
        draw_ov.line([(x, 0), (x, 720)], fill=(6, 14, 30, alpha))
    bg = Image.alpha_composite(bg, overlay)

    # જમણી બાજુ તમારો ફોટો (ફ્રેમમાં પરફેક્ટ ફિટ)
    if os.path.exists(AUTHOR_PHOTO_PATH):
        author = Image.open(AUTHOR_PHOTO_PATH).convert("RGBA")
        datas = author.get_flattened_data() if hasattr(author, "get_flattened_data") else author.getdata()
        new_data = [
            (255, 255, 255, 0) if (item[0] > 230 and item[1] > 230 and item[2] > 230) else item
            for item in datas
        ]
        author.putdata(new_data)
        aspect = author.width / author.height
        new_h = 660
        new_w = int(new_h * aspect)
        author = author.resize((new_w, new_h), Image.Resampling.LANCZOS)
        bg.paste(author, (1280 - new_w - 15, 720 - new_h), author)

    draw = ImageDraw.Draw(bg)
    # ગોલ્ડન બોર્ડર ફ્રેમ
    draw.rectangle([8, 8, 1272, 712], outline=(255, 204, 0, 255), width=8)

    f_huge = get_bold_font(118)
    f_big = get_bold_font(84)
    f_badge = get_bold_font(38)
    f_sub = get_bold_font(28)

    draw.text((55, 65), "TOP 10", font=f_huge, fill=(255, 255, 255, 255), stroke_width=10, stroke_fill=(0, 0, 0, 255))
    draw.text((55, 205), "DEBT-FREE", font=f_big, fill=(255, 204, 0, 255), stroke_width=10, stroke_fill=(0, 0, 0, 255))
    draw.text((55, 315), "BEST SHARES!", font=f_big, fill=(255, 255, 255, 255), stroke_width=10, stroke_fill=(0, 0, 0, 255))

    draw.rounded_rectangle([55, 445, 575, 520], radius=14, fill=(255, 204, 0, 255), outline=(0, 0, 0, 255), width=5)
    draw.text((85, 462), "MARKETMUNAFA RESEARCH", font=f_badge, fill=(0, 0, 0, 255))

    top_names = " • ".join((top_q_names[:2] + top_y_names[:1]))
    draw.text((55, 575), f"PICKS: {top_names.upper()[:34]}", font=f_sub, fill=(134, 239, 172, 255), stroke_width=4, stroke_fill=(0, 0, 0, 255))

    final_rgb = bg.convert("RGB")
    buf = io.BytesIO()
    final_rgb.save(buf, format="JPEG", quality=92)
    buf.seek(0)
    return upload_image_and_get_url(buf.read(), "thumbnail.jpg")

# ==========================================
# 8. 100% WORKING IN-PAGE 8-LANGUAGE SWITCHER + HTML
# ==========================================
def build_complete_post(q_stocks, q_ans, y_stocks, y_ans, nm_stocks, nm_ans, q_chart, y_chart, nm_chart, thumb_url, today_str):
    all_names = [s['name'] for s in (q_stocks + y_stocks)]
    title_prompt = f"Generate 1 unique, high-CTR Google News & SEO friendly English blog title (under 70 chars) for today ({today_str}) strictly starting with 'Top 10' about Debt-Free Best Result Stocks: {', '.join(all_names[:4])}. Return ONLY the title."
    dynamic_title = call_gemini_35_flash_lite(title_prompt) or f"Top 10 Debt-Free Best Result Stocks to Watch ({today_str})"
    dynamic_title = dynamic_title.replace('"', '').strip()
    if "10" not in dynamic_title:
        dynamic_title = f"Top 10 Debt-Free Stocks: {dynamic_title}"

    # 100% Working In-Page Translator (No Google Widget Bug, Works on Mobile ?m=1)
    lang_switcher_html = f"""
    <div style="font-size:13px; color:#555; margin-bottom:10px;">
        📅 Published on: {today_str} | By <strong>MarketMunafa Equity Research Desk</strong>
    </div>
    <div id="mm-lang-bar" style="background:#f4f8ff; border:1px solid #d0e2ff; border-radius:14px; padding:12px 15px; margin-bottom:22px; display:flex; flex-wrap:wrap; align-items:center; gap:8px;">
        <span style="font-weight:bold; color:#1e293b; margin-right:5px;">🌐 ભાષા / Language:</span>
        <button onclick="mmTranslatePost('gu', this)" class="mm-lbtn" style="background:#1a73e8; color:#fff; border:none; padding:6px 14px; border-radius:20px; font-weight:bold; cursor:pointer;">🇮🇳 ગુજરાતી</button>
        <button onclick="mmTranslatePost('hi', this)" class="mm-lbtn" style="background:#fff; color:#1e293b; border:1px solid #cbd5e1; padding:6px 14px; border-radius:20px; font-weight:bold; cursor:pointer;">🇮🇳 हिन्दी</button>
        <button onclick="mmTranslatePost('en', this)" class="mm-lbtn" style="background:#fff; color:#1e293b; border:1px solid #cbd5e1; padding:6px 14px; border-radius:20px; font-weight:bold; cursor:pointer;">🌐 English</button>
        <button onclick="mmTranslatePost('mr', this)" class="mm-lbtn" style="background:#fff; color:#1e293b; border:1px solid #cbd5e1; padding:6px 14px; border-radius:20px; font-weight:bold; cursor:pointer;">🇮🇳 मराठी</button>
        <button onclick="mmTranslatePost('te', this)" class="mm-lbtn" style="background:#fff; color:#1e293b; border:1px solid #cbd5e1; padding:6px 14px; border-radius:20px; font-weight:bold; cursor:pointer;">🇮🇳 తెలుగు</button>
        <button onclick="mmTranslatePost('ta', this)" class="mm-lbtn" style="background:#fff; color:#1e293b; border:1px solid #cbd5e1; padding:6px 14px; border-radius:20px; font-weight:bold; cursor:pointer;">🇮🇳 தமிழ்</button>
        <button onclick="mmTranslatePost('kn', this)" class="mm-lbtn" style="background:#fff; color:#1e293b; border:1px solid #cbd5e1; padding:6px 14px; border-radius:20px; font-weight:bold; cursor:pointer;">🇮🇳 ಕನ್ನಡ</button>
        <button onclick="mmTranslatePost('bn', this)" class="mm-lbtn" style="background:#fff; color:#1e293b; border:1px solid #cbd5e1; padding:6px 14px; border-radius:20px; font-weight:bold; cursor:pointer;">🇮🇳 বাংলা</button>
        <span id="mm-lang-status" style="font-size:12px; color:#1a73e8; font-weight:bold; margin-left:6px;"></span>
    </div>
    <script>
    var mmOriginalHTML = null;
    async function mmTranslatePost(targetLang, btn) {{
        var container = document.getElementById('mm-translatable-body');
        var statusEl = document.getElementById('mm-lang-status');
        if (!container) return;
        if (!mmOriginalHTML) mmOriginalHTML = container.innerHTML;

        document.querySelectorAll('.mm-lbtn').forEach(b => {{ b.style.background='#fff'; b.style.color='#1e293b'; }});
        btn.style.background='#1a73e8'; btn.style.color='#fff';

        if (targetLang === 'gu') {{
            container.innerHTML = mmOriginalHTML;
            statusEl.innerText = '';
            return;
        }}

        statusEl.innerText = '⏳ Translating...';
        container.innerHTML = mmOriginalHTML;
        var elements = container.querySelectorAll('p, h2, h3, h4, li, figcaption');
        for (let el of elements) {{
            let txt = el.innerText.trim();
            if (!txt || txt.length < 3) continue;
            try {{
                let url = 'https://translate.googleapis.com/translate_a/single?client=gtx&sl=gu&tl=' + targetLang + '&dt=t&q=' + encodeURIComponent(txt);
                let resp = await fetch(url);
                let data = await resp.json();
                if (data && data[0]) {{
                    el.innerText = data[0].map(item => item[0]).join('');
                }}
            }} catch(e) {{}}
        }}
        statusEl.innerText = '✅ Done';
        setTimeout(() => {{ statusEl.innerText = ''; }}, 2000);
    }}
    </script>
    """

    def render_cards(stocks_list, analyses_list, start_num=1):
        html_out = ""
        for idx, (s, analysis_text) in enumerate(zip(stocks_list, analyses_list), start_num):
            bullets_html = ""
            for line in (analysis_text or "").split('\n'):
                clean_l = line.strip().lstrip('*').lstrip('-').strip()
                if clean_l:
                    clean_l = re.sub(r'\*\*(.*?)\*\*', r'<strong>\1</strong>', clean_l)
                    bullets_html += f"<li style='margin-bottom:9px;'>{clean_l}</li>"

            html_out += f"""
            <section style="background:#ffffff; border:1px solid #e2e8f0; border-radius:12px; padding:18px; margin-bottom:22px; box-shadow:0 2px 6px rgba(0,0,0,0.04);">
                <h3 style="color:#0f172a; margin-top:0; border-bottom:2px solid #1a73e8; padding-bottom:8px;">
                    {idx}. {s['name']} (ભાવ: ₹{s['price']} | 52W High: ₹{s['high_52w']})
                </h3>
                <h4 style="color:#1a73e8; font-size:16px; margin-bottom:10px;">મુખ્ય ફંડામેન્ટલ રિસર્ચ વિશ્લેષણ</h4>
                <ul style="line-height:1.7; color:#1e293b; padding-left:20px;">
                    {bullets_html}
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
        <div style="min-width:250px; background:linear-gradient(135deg, #0f172a, #1e3a8a); color:#fff; border-radius:16px; padding:18px; scroll-snap-align:start; box-shadow:0 4px 10px rgba(0,0,0,0.2);">
            <div style="font-size:11px; background:#22c55e; color:#000; display:inline-block; padding:2px 8px; border-radius:10px; font-weight:bold;">{tag_label} • #{idx}</div>
            <h4 style="margin:10px 0 6px 0; font-size:17px; color:#facc15;">{s['name']}</h4>
            <p style="margin:4px 0; font-size:13px;">💰 ભાવ: <b>₹{s['price']}</b></p>
            <p style="margin:4px 0; font-size:13px;">📈 Q-નફો: <b>+{s['q_np_growth']}%</b> | Y-નફો: <b>+{s['y_np_growth']}%</b></p>
            <p style="margin:4px 0; font-size:13px;">🏦 Debt/Equity: <b>{s['de_ratio']}</b> | ROE: <b>{s['roe']}%</b></p>
        </div>
        """

    seo_keywords = [
        "top 10 debt free stocks to buy now India", "best quarterly result shares 2026",
        "low debt high ROE stocks India", "undervalued hidden gem stocks",
        "MarketMunafa stock research", *[f"{name} share fundamental analysis" for name in all_names]
    ]

    schema_json = {
        "@context": "https://schema.org",
        "@type": "NewsArticle",
        "headline": dynamic_title,
        "image": [thumb_url],
        "datePublished": get_ist_now().isoformat(),
        "author": {"@type": "Person", "name": "Sachin Patel - MarketMunafa"},
        "publisher": {"@type": "Organization", "name": "MarketMunafa"},
        "keywords": ", ".join(seo_keywords)
    }

    full_html = f"""
    <article class="mm-seo-article" style="font-family: 'Segoe UI', Roboto, Arial, sans-serif; max-width:860px; margin:auto;">
        <script type="application/ld+json">{json.dumps(schema_json)}</script>
        
        {lang_switcher_html}

        <div id="mm-translatable-body">
            <figure style="text-align:center; margin:0 0 20px 0;">
                <img src="{thumb_url}" alt="{dynamic_title}" style="width:100%; border-radius:12px; box-shadow:0 4px 12px rgba(0,0,0,0.12);" />
                <figcaption style="font-size:12px; color:#64748b; margin-top:6px;">{dynamic_title} | MarketMunafa Research</figcaption>
            </figure>

            <p style="font-size:16px; line-height:1.7; color:#334155;">
                આજના આ ખાસ રિપોર્ટમાં તાજેતરના નાણાકીય પરિણામો અને ઊંડાણપૂર્વકના ફંડામેન્ટલ રિસર્ચના આધારે <strong>ટોપ 10 શ્રેષ્ઠ અને ઓછા દેવાવાળા (Debt-Free) શેર્સ</strong> પસંદ કર્યા છે, જેમાં ૫ બેસ્ટ ત્રિમાસિક રિઝલ્ટ અને ૫ બેસ્ટ વાર્ષિક રિઝલ્ટ ધરાવતા શેર્સ સામેલ છે. દરેક શેરના નકારાત્મક સમાચાર પણ ચેક કરવામાં આવ્યા છે. સાથે જ બોનસમાં એવા ૫ દેવામુક્ત શેર્સ પણ આપ્યા છે જેમના સારા પરિણામ છતાં વર્ષ દરમિયાન ભાવ વધ્યો નથી.
            </p>

            <h3 style="color:#0f172a; margin-top:25px;">⚡ ક્વિક વેબ સ્ટોરી (Top 10 Stocks Highlights)</h3>
            <div style="display:flex; gap:14px; overflow-x:auto; padding:10px 4px 18px 4px; scroll-snap-type:x mandatory;">
                {web_story_slides}
            </div>

            <h2 style="color:#0f172a; margin-top:28px; background:#eff6ff; padding:10px 15px; border-left:5px solid #1a73e8; border-radius:6px;">
                🚀 ભાગ ૧: ત્રિમાસિક (Quarterly) બેસ્ટ રિઝલ્ટ ધરાવતા ટોપ 5 શેર્સ
            </h2>
            <figure style="text-align:center; background:#f8fafc; padding:12px; border-radius:12px; border:1px solid #e2e8f0; margin-bottom:20px;">
                <img src="{q_chart}" alt="Top 5 Quarterly Profit Growth Bar Chart" style="max-width:100%; border-radius:8px;" />
            </figure>
            {q_html}

            <h2 style="color:#0f172a; margin-top:32px; background:#f0fdf4; padding:10px 15px; border-left:5px solid #16a34a; border-radius:6px;">
                🏆 ભાગ ૨: વાર્ષિક (Annual) બેસ્ટ રિઝલ્ટ ધરાવતા ટોપ 5 શેર્સ
            </h2>
            <figure style="text-align:center; background:#f8fafc; padding:12px; border-radius:12px; border:1px solid #e2e8f0; margin-bottom:20px;">
                <img src="{y_chart}" alt="Top 5 Annual Profit Growth Bar Chart" style="max-width:100%; border-radius:8px;" />
            </figure>
            {y_html}

            <h2 style="color:#0f172a; margin-top:32px; background:#fefce8; padding:10px 15px; border-left:5px solid #eab308; border-radius:6px;">
                💎 બોનસ: દેવામુક્ત અને સારા રિઝલ્ટ છતાં વર્ષ દરમિયાન ન વધેલા 5 શેર્સ (Hidden Gems)
            </h2>
            <figure style="text-align:center; background:#f8fafc; padding:12px; border-radius:12px; border:1px solid #e2e8f0; margin-bottom:20px;">
                <img src="{nm_chart}" alt="Discount from 52-Week High Bar Chart" style="max-width:100%; border-radius:8px;" />
            </figure>
            {nm_html}

            <div style="background:#f1f5f9; padding:15px; border-radius:10px; font-size:13px; color:#475569; margin-top:25px;">
                <strong>SEO Keywords & Tags:</strong> {", ".join(seo_keywords)}
                <hr style="border:none; border-top:1px solid #cbd5e1; margin:10px 0;">
                <strong>Disclaimer (AdSense & SEBI Compliance):</strong> આ લેખ માત્ર શૈક્ષણિક અને માહિતીના હેતુ માટે તૈયાર કરવામાં આવ્યો છે. અમે SEBI રજિસ્ટર્ડ એડવાઈઝર નથી. રોકાણ કરતા પહેલા તમારા નાણાકીય સલાહકારની સલાહ અવશ્ય લો.
            </div>
        </div>
    </article>
    """
    return dynamic_title, full_html

# ==========================================
# 9. BLOGGER AUTO-PUBLISHER
# ==========================================
def publish_to_blogger(title, html_content):
    token_url = "https://oauth2.googleapis.com/token"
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
    api_url = f"https://www.googleapis.com/blogger/v3/blogs/{BLOG_ID}/posts/"
    headers = {"Authorization": f"Bearer {access_token}", "Content-Type": "application/json"}
    
    safe_labels = ["Top 10 Stocks", "Quarterly Results", "Debt Free Stocks", "Hidden Gems", "MarketMunafa"]
    post_data = {
        "title": title[:95],
        "content": html_content,
        "labels": safe_labels
    }
    post_res = requests.post(api_url, json=post_data, headers=headers, timeout=25)
    if post_res.status_code in [200, 201]:
        print(f"✅ સફળતાપૂર્વક MarketMunafa બ્લોગ પર Top 10 પોસ્ટ લાઈવ થઈ ગઈ! URL: {post_res.json().get('url')}")
    else:
        print(f"❌ Blogger Post Error: {post_res.text}")

# ==========================================
# MAIN EXECUTION
# ==========================================
if __name__ == "__main__":
    print("🔍 1. બેસ્ટ ફંડામેન્ટલ શેર્સ સ્કેન અને ખરાબ ન્યૂઝ ફિલ્ટર થઈ રહ્યા છે...")
    top_5_q, top_5_y, top_5_nm = scan_best_stocks()
    
    if not top_5_q and not top_5_y:
        print("⚠️ હાલ ફિલ્ટર મુજબના શેર્સ મળ્યા નથી.")
    else:
        print(f"✅ {len(top_5_q)} Quarterly, {len(top_5_y)} Annual, અને {len(top_5_nm)} Bonus Hidden Gems મળ્યા. Gemini 2-Step વેરિફિકેશન શરૂ...")
        q_ans = [analyze_and_double_check_stock(s, "Quarterly Best Result", False) for s in top_5_q]
        y_ans = [analyze_and_double_check_stock(s, "Annual Best Result", False) for s in top_5_y]
        nm_ans = [analyze_and_double_check_stock(s, "Debt-Free No Upside Movement", True) for s in top_5_nm]

        print("📊 2. સ્તંભ આલેખ અને TOP 10 થમ્બનેલ બની રહ્યું છે...")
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
