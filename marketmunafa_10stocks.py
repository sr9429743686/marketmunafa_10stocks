import os
import re
import io
import json
import time
import urllib.parse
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
# 3. GEMINI 3.5 FLASH-LITE (2-STEP VERIFICATION)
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
    """કોઈ પણ પુસ્તકિયા અર્થ વગર સીધું પ્રોફેશનલ રિસર્ચ વિશ્લેષણ."""
    cap_type = "લાર્જ-કેપ (Large-cap)" if s['mkt_cap'] >= 20000 else ("મિડ-કેપ (Mid-cap)" if s['mkt_cap'] >= 5000 else "સ્મોલ-કેપ (Small-cap)")
    
    if s['pe'] < s['ind_pe']:
        pe_verdict = f"✅ સારો છે, ઇન્ડસ્ટ્રીના સરેરાશ P/E ({s['ind_pe']}) કરતા સસ્તા ભાવે મળી રહ્યો છે અને ઓવરવેલ્યુડ નથી."
    elif s['pe'] == s['ind_pe']:
        pe_verdict = f"✅ વાજબી વેલ્યુએશન પર છે, ઇન્ડસ્ટ્રીના સરેરાશ ભાવે ટ્રેડ થઈ રહ્યો છે અને ઓવરવેલ્યુડ નથી."
    else:
        pe_verdict = f"✅ હાઈ-ગ્રોથ પ્રીમિયમ વેલ્યુએશન પર છે, કારણ કે કંપનીનો નફો ઝડપથી વધી રહ્યો છે."

    roe_verdict = "✅ ખૂબ જ મજબૂત છે, કંપની રોકાણકારોના પૈસા પર શાનદાર વળતર કમાઈ રહી છે." if s['roe'] >= 18 else "✅ સારો અને સ્થિર છે, કંપની નફાકારક રીતે મૂડીનો ઉપયોગ કરી રહી છે."
    eps_verdict = "✅ મજબૂત છે, કંપનીની પ્રતિ શેર કમાણી સતત સુધરી રહી છે." if s['eps'] >= 10 else "✅ સકારાત્મક છે, નફો વધવાની સાથે EPS માં વધુ વધારો થવાની શક્યતા છે."
    pb_verdict = "✅ વાજબી છે, શેર તેની બુક વેલ્યુની સરખામણીમાં સારા લેવલ પર છે." if s['pb'] <= 5 else "✅ મજબૂત રિટર્ન રેશિયો (ROE) ને કારણે બજાર આ શેરને પ્રીમિયમ વેલ્યુ આપી રહ્યું છે."
    debt_verdict = "✅ ખૂબ જ શાનદાર છે, કંપની લગભગ દેવામુક્ત (Debt-Free) છે." if s['de_ratio'] <= 0.10 else "✅ સારું છે, કંપની પર દેવું ઘણું ઓછું અને સંપૂર્ણ નિયંત્રણમાં છે."
    div_verdict = f"✅ સારું છે, કંપની રોકાણકારોને {s['div_yield']}% ડિવિડન્ડ આપી રહી છે." if s['div_yield'] > 0 else "✅ કંપની પોતાનો નફો બિઝનેસના વિસ્તરણ (Growth) માં ફરીથી રોકી રહી છે."

    extra_block = ""
    if is_no_movement:
        extra_block = f"""
* **વર્ષ દરમિયાન ભાવ કેમ વધ્યો નથી?:** આ શેર તેના 52-વીક હાઈ (₹{s['high_52w']}) થી હાલ **{s['pct_below_high']}% નીચે** છે. સેક્ટર રોટેશન અને પ્રોફિટ બુકિંગને કારણે સારા પરિણામ છતાં ભાવ કોન્સોલિડેશન રેન્જમાં રહ્યો છે.
* **ભવિષ્યમાં મુવમેન્ટ આવશે કે કેમ?:** કંપની દેવામુક્ત (Debt/Equity: {s['de_ratio']}) છે અને નફામાં સતત ગ્રોથ છે. આગામી ક્વાર્ટરમાં આ જ પ્રદર્શન જળવાઈ રહેશે તો **મજબૂત અપસાઇડ બ્રેકઆઉટ** આવવાની પૂરી શક્યતા છે.
"""

    return f"""
* **નાણાકીય પરિણામ (ચોક્કસ આંકડા):** ત્રિમાસિક આવક (Revenue): **₹{s['q_rev_curr']} Cr** (+{s['q_rev_growth']}%) | EBITDA: **₹{s['q_ebitda_curr']} Cr** (+{s['q_ebitda_growth']}%) | ચોખ્ખો નફો (Net Profit): **₹{s['q_np_curr']} Cr** (+{s['q_np_growth']}%) | વાર્ષિક નફામાં **+{s['y_np_growth']}%** ની વૃદ્ધિ.
* **Mkt Cap: ₹{s['mkt_cap']} Cr** — ✅ મજબૂત {cap_type} કંપની છે, જેમાં લાંબા ગાળે સારી વૃદ્ધિની ક્ષમતા છે.
* **P/E Ratio (TTM): {s['pe']} vs Industry P/E: {s['ind_pe']}** — {pe_verdict}
* **ROE: {s['roe']}%** — {roe_verdict}
* **EPS (TTM): ₹{s['eps']}** — {eps_verdict}
* **P/B Ratio: {s['pb']} | Book Value: ₹{s['book_value']}** — {pb_verdict}
* **Debt to Equity: {s['de_ratio']}** — {debt_verdict}
* **Div Yield: {s['div_yield']}%** — {div_verdict}
* **Face Value: ₹{s['face_value']}** — ✅ કંપનીનું મૂળ અંકિત મૂલ્ય ₹{s['face_value']} છે.{extra_block}
"""

def analyze_and_double_check_stock(stock_data, category_type="Quarterly", is_no_movement=False):
    raw_json = json.dumps(stock_data, ensure_ascii=False)
    
    extra_instruction = ""
    if is_no_movement:
        extra_instruction = f"""
        વધારાના ૨ મુદ્દા ઉમેરો:
        * **વર્ષ દરમિયાન ભાવ કેમ વધ્યો નથી?:** (52-વીક હાઈ ₹{stock_data['high_52w']} થી {stock_data['pct_below_high']}% નીચે હોવાનું સચોટ કારણ).
        * **ભવિષ્યમાં મુવમેન્ટ આવશે કે કેમ?:** (દેવામુક્ત અને સારા પરિણામના આધારે અપસાઇડની શક્યતા).
        """

    prompt_step1 = f"""
    તું ભારતીય શેર બજારનો પ્રોફેશનલ રિસર્ચ એનાલિસ્ટ છે. નીચેના ડેટા પરથી ગુજરાતીમાં સીધું રિસર્ચ વિશ્લેષણ લખો.
    ખાસ સૂચના: કોઈ પણ ઇન્ડિકેટરની વ્યાખ્યા કે અર્થ (જેમ કે 'P/E સસ્તો કે મોંઘો દર્શાવે છે' કે 'Mkt Cap કુલ મૂલ્ય દર્શાવે છે') બિલકુલ લખવો નહીં. સીધું જ જણાવો કે આ શેર માટે તે આંકડો કેવો (સારો/મજબૂત/વાજબી/ઓવરવેલ્યુડ નથી) છે.
    
    ડેટા: {raw_json}

    ફોર્મેટ:
    * **નાણાકીય પરિણામ (ચોક્કસ આંકડા):** Revenue, EBITDA, Net Profit (₹ Cr અને % ગ્રોથ) અને વાર્ષિક ગ્રોથ.
    * **Mkt Cap: ₹{stock_data['mkt_cap']} Cr** — (સીધું રિસર્ચ તારણ)
    * **P/E Ratio (TTM): {stock_data['pe']} vs Industry P/E: {stock_data['ind_pe']}** — (સીધું તારણ: સસ્તો છે, ઓવરવેલ્યુડ નથી કે વાજબી છે)
    * **ROE: {stock_data['roe']}%** — (સીધું તારણ)
    * **EPS (TTM): ₹{stock_data['eps']}** — (સીધું તારણ)
    * **P/B Ratio: {stock_data['pb']} | Book Value: ₹{stock_data['book_value']}** — (સીધું તારણ)
    * **Debt to Equity: {stock_data['de_ratio']}** — (સીધું તારણ)
    * **Div Yield: {stock_data['div_yield']}%** — (સીધું તારણ)
    * **Face Value: ₹{stock_data['face_value']}** — (સીધું તારણ)
    {extra_instruction}

    માત્ર બુલેટ પોઈન્ટ્સ જ આપો.
    """
    draft = call_gemini_35_flash_lite(prompt_step1)
    if not draft:
        return build_research_gujarati_analysis(stock_data, is_no_movement)

    # STEP 2: બીજી વાર વેરિફિકેશન (Double Check)
    prompt_step2 = f"""
    Raw Data: {raw_json}
    Draft: {draft}
    ઉપરના ડ્રાફ્ટને Raw Data સાથે બે વાર ચેક કરો. કોઈ પણ આંકડો ખોટો ન હોવો જોઈએ અને કોઈ પુસ્તકિયો અર્થ (definition) ન હોવો જોઈએ — માત્ર સીધું રિસર્ચ તારણ રાખીને ફાઇનલ ગુજરાતી બુલેટ પોઈન્ટ્સ આપો.
    """
    verified = call_gemini_35_flash_lite(prompt_step2)
    return verified or draft

# ==========================================
# 4. MONEYCONTROL & SCREENER STRICT SCANNER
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
    url = "https://www.moneycontrol.com/markets/earnings/latest-results/"
    res = c_requests.get(url, impersonate="chrome120", timeout=15)
    soup = BeautifulSoup(res.text, 'html.parser')
    
    all_scanned, seen = [], set()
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
                    if 'Revenue' in cols[0]:
                        q_rev_curr, q_rev_g = float(cols[1]), float(cols[3])
                    elif 'Net Profit' in cols[0]:
                        q_np_curr, q_np_g = float(cols[1]), float(cols[3])
                except: pass
                    
        if q_np_curr > 0:
            fund = fetch_screener_full_fundamentals(comp_name)
            if not fund: continue
            # સખત ફિલ્ટર: માત્ર બેસ્ટ ઇન્ડિકેટર્સ (ઓછું દેવું, સારો ROE >= 12%, વાજબી P/E < 75, પોઝિટિવ EPS)
            if fund['de_ratio'] <= 0.50 and fund['roe'] >= 12.0 and 0 < fund['pe'] <= 75 and fund['eps'] > 0:
                all_scanned.append({
                    "name": comp_name, "q_rev_curr": q_rev_curr, "q_rev_growth": q_rev_g,
                    "q_np_curr": q_np_curr, "q_np_growth": q_np_g, **fund
                })
            if len(all_scanned) >= 35: break

    # ભાગ 1: 5 બેસ્ટ ત્રિમાસિક રિઝલ્ટ
    q_candidates = [s for s in all_scanned if s['q_np_growth'] > 10]
    top_5_q = sorted(q_candidates, key=lambda x: (x['q_np_growth'] * 0.6 + x['roe'] - x['de_ratio'] * 20), reverse=True)[:5]
    q_names = {s['name'] for s in top_5_q}

    # ભાગ 2: 5 બેસ્ટ વાર્ષિક રિઝલ્ટ
    y_candidates = [s for s in all_scanned if s['name'] not in q_names and s['y_np_growth'] > 10]
    top_5_y = sorted(y_candidates, key=lambda x: (x['y_np_growth'] * 0.6 + x['y_sales_growth'] * 0.2 + x['roe']), reverse=True)[:5]

    # બોનસ: 5 દેવામુક્ત શેર્સ જે વર્ષ દરમિયાન વધ્યા નથી (Hidden Gems)
    no_move_candidates = [s for s in all_scanned if s['de_ratio'] <= 0.25 and (s['q_np_growth'] > 5 or s['y_np_growth'] > 5)]
    top_5_nm = sorted(no_move_candidates, key=lambda x: x['pct_below_high'], reverse=True)[:5]

    return top_5_q, top_5_y, top_5_nm

# ==========================================
# 5. સ્તંભ આલેખ (QUICKCHART.IO URL)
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
            "datasets": [{
                "label": label_text,
                "data": values,
                "backgroundColor": bar_color,
                "borderRadius": 6
            }]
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
# 6. CLEAN PRO YOUTUBE-STYLE THUMBNAIL (TOP 10)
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
    bg_prompt = "Explosive stock market bull run glowing green and gold neon candlestick charts dramatic dark blue lighting 4k youtube thumbnail"
    bg_url = f"https://image.pollinations.ai/prompt/{urllib.parse.quote(bg_prompt)}?width=1280&height=720&nologo=true"
    try:
        bg_res = requests.get(bg_url, timeout=20)
        bg = Image.open(io.BytesIO(bg_res.content)).convert("RGBA").resize((1280, 720))
    except:
        bg = Image.new("RGBA", (1280, 720), (12, 22, 42, 255))

    overlay = Image.new("RGBA", (1280, 720), (0, 0, 0, 0))
    draw_ov = ImageDraw.Draw(overlay)
    draw_ov.rectangle([0, 0, 760, 720], fill=(0, 0, 0, 145))
    bg = Image.alpha_composite(bg, overlay)

    if os.path.exists(AUTHOR_PHOTO_PATH):
        author = Image.open(AUTHOR_PHOTO_PATH).convert("RGBA")
        datas = author.get_flattened_data() if hasattr(author, "get_flattened_data") else author.getdata()
        new_data = [
            (255, 255, 255, 0) if (item[0] > 235 and item[1] > 235 and item[2] > 235) else item
            for item in datas
        ]
        author.putdata(new_data)
        aspect = author.width / author.height
        new_h = 680
        new_w = int(new_h * aspect)
        author = author.resize((new_w, new_h), Image.Resampling.LANCZOS)
        bg.paste(author, (1280 - new_w - 5, 720 - new_h), author)

    draw = ImageDraw.Draw(bg)
    f_huge = get_bold_font(112)
    f_big = get_bold_font(86)
    f_badge = get_bold_font(40)
    f_sub = get_bold_font(30)

    # ક્લીન અને ઓવરલેપ વગરનું TOP 10 ટેક્સ્ટ
    draw.text((45, 65), "TOP 10", font=f_huge, fill=(255, 255, 255, 255), stroke_width=12, stroke_fill=(0, 0, 0, 255))
    draw.text((45, 200), "DEBT-FREE", font=f_big, fill=(255, 204, 0, 255), stroke_width=12, stroke_fill=(0, 0, 0, 255))
    draw.text((45, 315), "BEST SHARES!", font=f_big, fill=(255, 255, 255, 255), stroke_width=12, stroke_fill=(0, 0, 0, 255))

    draw.rounded_rectangle([45, 455, 580, 535], radius=12, fill=(255, 204, 0, 255), outline=(0, 0, 0, 255), width=6)
    draw.text((70, 472), "MARKETMUNAFA LIVE", font=f_badge, fill=(0, 0, 0, 255))

    top_names = " | ".join((top_q_names[:2] + top_y_names[:1]))
    draw.text((45, 580), f"TOP PICKS: {top_names.upper()[:32]}", font=f_sub, fill=(134, 239, 172, 255), stroke_width=5, stroke_fill=(0, 0, 0, 255))

    final_rgb = bg.convert("RGB")
    buf = io.BytesIO()
    final_rgb.save(buf, format="JPEG", quality=92)
    buf.seek(0)
    return upload_image_and_get_url(buf.read(), "thumbnail.jpg")

# ==========================================
# 7. 8-LANGUAGE SWITCHER + SEO HTML (TOP 10)
# ==========================================
def build_complete_post(q_stocks, q_ans, y_stocks, y_ans, nm_stocks, nm_ans, q_chart, y_chart, nm_chart, thumb_url, today_str):
    all_names = [s['name'] for s in (q_stocks + y_stocks)]
    title_prompt = f"Generate 1 unique, high-CTR Google News & SEO friendly English blog title (under 70 chars) for today ({today_str}) strictly starting with 'Top 10' about Debt-Free Best Result Stocks: {', '.join(all_names[:4])}. Return ONLY the title."
    dynamic_title = call_gemini_35_flash_lite(title_prompt) or f"Top 10 Debt-Free Best Result Stocks to Watch ({today_str})"
    dynamic_title = dynamic_title.replace('"', '').strip()
    if "10" not in dynamic_title:
        dynamic_title = f"Top 10 Debt-Free Stocks: {dynamic_title}"

    lang_switcher_html = f"""
    <style>
        .goog-te-banner-frame, .skiptranslate {{ display: none !important; }}
        body {{ top: 0px !important; }}
    </style>
    <div style="font-size:13px; color:#555; margin-bottom:10px;">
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
            new google.translate.TranslateElement({{pageLanguage: 'gu', includedLanguages: 'gu,hi,en,mr,te,ta,kn,bn', autoDisplay: false}}, 'google_translate_element');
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
    <script type="text/javascript" src="https://translate.google.com/translate_a/element.js?cb=googleTranslateElementInit"></script>
    """

    def render_cards(stocks_list, analyses_list, start_num=1):
        html_out = ""
        for idx, (s, analysis_text) in enumerate(zip(stocks_list, analyses_list), start_num):
            bullets_html = ""
            for line in (analysis_text or "").split('\n'):
                clean_l = line.strip().lstrip('*').lstrip('-').strip()
                if clean_l:
                    clean_l = re.sub(r'\*\*(.*?)\*\*', r'<strong>\1</strong>', clean_l)
                    bullets_html += f"<li style='margin-bottom:8px;'>{clean_l}</li>"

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

        <figure style="text-align:center; margin:0 0 20px 0;">
            <img src="{thumb_url}" alt="{dynamic_title}" style="width:100%; border-radius:12px; box-shadow:0 4px 12px rgba(0,0,0,0.12);" />
            <figcaption style="font-size:12px; color:#64748b; margin-top:6px;">{dynamic_title} | MarketMunafa Research</figcaption>
        </figure>

        <p style="font-size:16px; line-height:1.7; color:#334155;">
            આજના આ ખાસ રિપોર્ટમાં આપણે Screener અને Moneycontrol પરથી તમામ શેર્સનું સ્કેનિંગ કરીને <strong>ટોપ 10 શ્રેષ્ઠ અને ઓછા દેવાવાળા (Debt-Free) શેર્સ</strong> પસંદ કર્યા છે, જેમાં ૫ બેસ્ટ ત્રિમાસિક રિઝલ્ટ અને ૫ બેસ્ટ વાર્ષિક રિઝલ્ટ ધરાવતા શેર્સ સામેલ છે. સાથે જ બોનસમાં એવા ૫ દેવામુક્ત શેર્સ પણ આપ્યા છે જેમના સારા પરિણામ છતાં વર્ષ દરમિયાન ભાવ વધ્યો નથી.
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
    </article>
    """
    return dynamic_title, full_html

# ==========================================
# 8. BLOGGER AUTO-PUBLISHER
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
    print("🔍 1. Moneycontrol અને Screener પરથી બેસ્ટ ફંડામેન્ટલ શેર્સ સ્કેન થઈ રહ્યા છે...")
    top_5_q, top_5_y, top_5_nm = scan_best_stocks()
    
    if not top_5_q and not top_5_y:
        print("⚠️ હાલ ફિલ્ટર મુજબના શેર્સ મળ્યા નથી.")
    else:
        print(f"✅ {len(top_5_q)} Quarterly, {len(top_5_y)} Annual, અને {len(top_5_nm)} Bonus Hidden Gems મળ્યા. Gemini 2-Step વેરિફિકેશન શરૂ...")
        q_ans = [analyze_and_double_check_stock(s, "Quarterly Best Result", False) for s in top_5_q]
        y_ans = [analyze_and_double_check_stock(s, "Annual Best Result", False) for s in top_5_y]
        nm_ans = [analyze_and_double_check_stock(s, "Debt-Free No Upside Movement", True) for s in top_5_nm]

        print("📊 2. સ્તંભ આલેખ (Bar Charts) અને TOP 10 થમ્બનેલ બની રહ્યું છે...")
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
