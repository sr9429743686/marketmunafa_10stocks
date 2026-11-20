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

def build_fallback_gujarati_analysis(s, is_no_movement=False):
    cap_type = "લાર્જ-કેપ" if s['mkt_cap'] >= 20000 else ("મિડ-કેપ" if s['mkt_cap'] >= 5000 else "સ્મોલ-કેપ")
    pe_status = "✅ સારું (ઇન્ડસ્ટ્રી કરતા સસ્તો)" if s['pe'] <= s['ind_pe'] else "⚠️ ખરાબ/મોંઘો (ઇન્ડસ્ટ્રી P/E કરતા ઊંચો)"
    roe_status = "✅ સારું (મજબૂત વળતર)" if s['roe'] >= 15 else ("🟡 મધ્યમ" if s['roe'] >= 10 else "❌ ખરાબ (ઓછું વળતર)")
    pb_status = "✅ સારું (વાજબી વેલ્યુએશન)" if s['pb'] <= 4 else "⚠️ મોંઘો (બુક વેલ્યુ કરતા વધુ)"
    eps_status = "✅ સારું (મજબૂત કમાણી)" if s['eps'] >= 10 else "🟡 મધ્યમ કમાણી"
    debt_status = "✅ ખૂબ સારું (દેવામુક્ત/ઓછું દેવું)" if s['de_ratio'] <= 0.25 else ("✅ સારું (નિયંત્રણમાં)" if s['de_ratio'] <= 0.65 else "❌ ખરાબ (વધુ દેવું)")
    div_status = "✅ સારું (નિયમિત ડિવિડન્ડ)" if s['div_yield'] > 0 else "🟡 નફો બિઝનેસમાં રોકે છે (ડિવિડન્ડ નથી)"

    extra_block = ""
    if is_no_movement:
        extra_block = f"""
* **વર્ષ દરમિયાન ભાવ કેમ વધ્યો નથી? (Reason for No Upside):** આ શેર તેના 52-વીક હાઈ (₹{s['high_52w']}) થી હાલ **{s['pct_below_high']}% નીચે** ટ્રેડ થઈ રહ્યો છે. માર્કેટમાં સેક્ટર રોટેશન, પ્રોફિટ બુકિંગ અથવા ઊંચા વેલ્યુએશનના કોન્સોલિડેશનને કારણે સારા પરિણામ છતાં ભાવ એક રેન્જમાં અટવાયેલો છે.
* **ભવિષ્યમાં મુવમેન્ટ આવશે કે કેમ? (Future Outlook):** કંપની લગભગ દેવામુક્ત (Debt/Equity: {s['de_ratio']}) છે અને તેના ત્રિમાસિક/વાર્ષિક નફામાં સારો વધારો થયો છે. જો આગામી ક્વાર્ટરમાં પણ આ જ ગ્રોથ જળવાઈ રહે, તો આ શેરમાં **મજબૂત બ્રેકઆઉટ (Upside Movement)** આવવાની પૂરી શક્યતા છે.
"""

    return f"""
* **નાણાકીય પરિણામ (ચોક્કસ આંકડા):** ત્રિમાસિક આવક (Revenue): **₹{s['q_rev_curr']} Cr** ({s['q_rev_growth']}% ગ્રોથ) | EBITDA (કામકાજી નફો): **₹{s['q_ebitda_curr']} Cr** ({s['q_ebitda_growth']}% ગ્રોથ) | ચોખ્ખો નફો (Net Profit): **₹{s['q_np_curr']} Cr** ({s['q_np_growth']}% ગ્રોથ). વાર્ષિક નફામાં **{s['y_np_growth']}%** ની વૃદ્ધિ.
* **Mkt Cap (માર્કેટ કેપ): ₹{s['mkt_cap']} Cr** — કંપનીનું કુલ બજાર મૂલ્ય દર્શાવે છે. આ એક {cap_type} કંપની છે (**સ્થિતિ: ✅ સારું**).
* **P/E Ratio (TTM): {s['pe']} vs Industry P/E: {s['ind_pe']}** — શેર કેટલો સસ્તો કે મોંઘો છે તે દર્શાવે છે (**સ્થિતિ: {pe_status}**).
* **ROE (Return on Equity): {s['roe']}%** — શેરધારકોના પૈસા પર કંપની કેટલું વળતર કમાય છે તે દર્શાવે છે (**સ્થિતિ: {roe_status}**).
* **EPS (TTM): ₹{s['eps']}** — એક શેર દીઠ કંપનીની વાર્ષિક કમાણી દર્શાવે છે (**સ્થિતિ: {eps_status}**).
* **P/B Ratio: {s['pb']} અને Book Value: ₹{s['book_value']}** — કંપનીની ચોખ્ખી સંપત્તિની સરખામણીમાં શેરનો ભાવ (₹{s['price']}) દર્શાવે છે (**સ્થિતિ: {pb_status}**).
* **Debt to Equity: {s['de_ratio']}** — કંપની પર તેની મૂડીની સરખામણીમાં કેટલું દેવું છે તે દર્શાવે છે (**સ્થિતિ: {debt_status}**).
* **Div Yield: {s['div_yield']}%** — શેરના ભાવ પર મળતા વાર્ષિક ડિવિડન્ડની ટકાવારી દર્શાવે છે (**સ્થિતિ: {div_status}**).
* **Face Value: ₹{s['face_value']}** — શેરનું મૂળ અંકિત મૂલ્ય દર્શાવે છે, જે ભવિષ્યમાં સ્ટોક સ્પ્લિટની શક્યતા બતાવે છે (**સ્થિતિ: ✅ સારું**).{extra_block}
"""

def analyze_and_double_check_stock(stock_data, category_type="Quarterly", is_no_movement=False):
    raw_json = json.dumps(stock_data, ensure_ascii=False)
    
    extra_instruction = ""
    if is_no_movement:
        extra_instruction = f"""
        વધારાના ૨ ફરજિયાત મુદ્દા ઉમેરો:
        * **વર્ષ દરમિયાન ભાવ કેમ વધ્યો નથી?:** (આ શેર તેના 52-વીક હાઈ ₹{stock_data['high_52w']} થી {stock_data['pct_below_high']}% નીચે છે, તેનું સચોટ કારણ સમજાવો).
        * **ભવિષ્યમાં મુવમેન્ટ આવશે કે કેમ?:** (ઓછા દેવા અને સારા રિઝલ્ટના આધારે ભવિષ્યમાં અપસાઇડ મુવમેન્ટની શક્યતા જણાવો).
        """

    prompt_step1 = f"""
    તું ભારતીય શેર બજારનો નિષ્ણાત (SEBI-compliant Equity Research Writer) છે. નીચેના ડેટા પરથી શુદ્ધ ગુજરાતીમાં SEO-friendly, કોપીરાઇટ-ફ્રી અને ભૂલરહિત વિશ્લેષણ લખો.
    કેટેગરી: {category_type}
    ડેટા: {raw_json}

    નીચેના તમામ મુદ્દાઓ (ચોક્કસ આંકડા + દરેક ઇન્ડિકેટરનો અર્થ + તે સારું છે કે ખરાબ) ફરજિયાત આવરી લો:
    * **નાણાકીય પરિણામ (Revenue, EBITDA, Net Profit):** ત્રિમાસિક અને વાર્ષિક ચોક્કસ આંકડા (₹ Cr અને % ગ્રોથ) લખો.
    * **Mkt Cap (માર્કેટ કેપ):** ₹{stock_data['mkt_cap']} Cr — અર્થ અને [સારું/ખરાબ] જણાવો.
    * **P/E Ratio (TTM) vs Industry P/E:** {stock_data['pe']} vs {stock_data['ind_pe']} — અર્થ અને [સારું/ખરાબ] જણાવો.
    * **ROE (Return on Equity):** {stock_data['roe']}% — અર્થ અને [સારું/ખરાબ] જણાવો.
    * **EPS (TTM):** ₹{stock_data['eps']} — અર્થ અને [સારું/ખરાબ] જણાવો.
    * **P/B Ratio & Book Value:** {stock_data['pb']} અને ₹{stock_data['book_value']} — અર્થ અને [સારું/ખરાબ] જણાવો.
    * **Debt to Equity:** {stock_data['de_ratio']} — અર્થ અને [સારું/ખરાબ] જણાવો.
    * **Div Yield:** {stock_data['div_yield']}% — અર્થ અને [સારું/ખરાબ] જણાવો.
    * **Face Value:** ₹{stock_data['face_value']} — અર્થ અને [સારું/ખરાબ] જણાવો.
    {extra_instruction}

    માત્ર બુલેટ પોઈન્ટ્સ જ આપો, કોઈ વધારાની પ્રસ્તાવના નહીં.
    """
    draft = call_gemini_35_flash_lite(prompt_step1)
    if not draft:
        return build_fallback_gujarati_analysis(stock_data, is_no_movement)

    # STEP 2: બીજી વાર વેરિફિકેશન (Double Check for Zero Errors)
    prompt_step2 = f"""
    Raw Data: {raw_json}
    Draft: {draft}
    ઉપરના ડ્રાફ્ટને Raw Data સાથે બે વાર ચેક કરો. કોઈ પણ આંકડો (Revenue, EBITDA, Net Profit, P/E, ROE, Debt, Book Value, Face Value) ખોટો ન હોવો જોઈએ. ભૂલ હોય તો સુધારીને માત્ર ફાઇનલ શુદ્ધ ગુજરાતી બુલેટ પોઈન્ટ્સ આપો.
    """
    verified = call_gemini_35_flash_lite(prompt_step2)
    return verified or draft

# ==========================================
# 4. MONEYCONTROL & SCREENER FULL SCANNER (15 STOCKS)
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

        # 52-Week High / Low (વર્ષ દરમિયાન મુવમેન્ટ ચેક કરવા માટે)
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

        # Quarterly EBITDA (Operating Profit) from Screener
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

        # Annual Revenue, EBITDA & Net Profit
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

def scan_15_best_stocks():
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
            if fund['de_ratio'] <= 0.65 and fund['roe'] >= 8.0 and 0 < fund['pe'] < 95:
                all_scanned.append({
                    "name": comp_name, "q_rev_curr": q_rev_curr, "q_rev_growth": q_rev_g,
                    "q_np_curr": q_np_curr, "q_np_growth": q_np_g, **fund
                })
            if len(all_scanned) >= 35: break

    # ભાગ 1: 5 શેર (ત્રિમાસિક બેસ્ટ રિઝલ્ટ)
    q_candidates = [s for s in all_scanned if s['q_np_growth'] > 5]
    top_5_q = sorted(q_candidates, key=lambda x: (x['q_np_growth'] * 0.6 + x['roe'] - x['de_ratio'] * 15), reverse=True)[:5]
    q_names = {s['name'] for s in top_5_q}

    # ભાગ 2: 5 શેર (વાર્ષિક બેસ્ટ રિઝલ્ટ)
    y_candidates = [s for s in all_scanned if s['name'] not in q_names and s['y_np_growth'] > 0]
    top_5_y = sorted(y_candidates, key=lambda x: (x['y_np_growth'] * 0.6 + x['y_sales_growth'] * 0.2 + x['roe']), reverse=True)[:5]

    # ભાગ 3: 5 શેર (વર્ષ દરમિયાન Upside ગયા નથી + દેવામુક્ત/ઓછું દેવું + સારું રિઝલ્ટ)
    no_move_candidates = [
        s for s in all_scanned
        if s['de_ratio'] <= 0.30 and (s['q_np_growth'] > 0 or s['y_np_growth'] > 0)
    ]
    top_5_no_move = sorted(no_move_candidates, key=lambda x: x['pct_below_high'], reverse=True)[:5]

    return top_5_q, top_5_y, top_5_no_move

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
# 6. PRO YOUTUBE-STYLE THUMBNAIL WITH YOUR PHOTO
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
    bg_prompt = "Explosive stock market bull run glowing green and gold neon candlestick charts dramatic lighting 4k youtube thumbnail background"
    bg_url = f"https://image.pollinations.ai/prompt/{urllib.parse.quote(bg_prompt)}?width=1280&height=720&nologo=true"
    try:
        bg_res = requests.get(bg_url, timeout=20)
        bg = Image.open(io.BytesIO(bg_res.content)).convert("RGBA").resize((1280, 720))
    except:
        bg = Image.new("RGBA", (1280, 720), (15, 23, 42, 255))

    overlay = Image.new("RGBA", (1280, 720), (0, 0, 0, 0))
    draw_ov = ImageDraw.Draw(overlay)
    draw_ov.rectangle([0, 0, 780, 720], fill=(0, 0, 0, 120))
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
        new_h = 690
        new_w = int(new_h * aspect)
        author = author.resize((new_w, new_h), Image.Resampling.LANCZOS)
        bg.paste(author, (1280 - new_w - 10, 720 - new_h), author)

    draw = ImageDraw.Draw(bg)
    f_huge = get_bold_font(105)
    f_big = get_bold_font(84)
    f_badge = get_bold_font(42)
    f_sub = get_bold_font(32)

    draw.text((45, 70), "TOP 15", font=f_huge, fill=(255, 255, 255, 255), stroke_width=12, stroke_fill=(0, 0, 0, 255))
    draw.text((45, 195), "DEBT-FREE", font=f_big, fill=(255, 204, 0, 255), stroke_width=12, stroke_fill=(0, 0, 0, 255))
    draw.text((45, 310), "HIDDEN GEMS!", font=f_big, fill=(255, 255, 255, 255), stroke_width=12, stroke_fill=(0, 0, 0, 255))

    draw.rounded_rectangle([45, 450, 610, 530], radius=12, fill=(255, 204, 0, 255), outline=(0, 0, 0, 255), width=6)
    draw.text((70, 465), "MARKETMUNAFA RESEARCH", font=f_badge, fill=(0, 0, 0, 255))

    top_names = " | ".join((top_q_names[:2] + top_y_names[:1]))
    draw.text((45, 575), f"PICKS: {top_names.upper()[:35]}", font=f_sub, fill=(134, 239, 172, 255), stroke_width=5, stroke_fill=(0, 0, 0, 255))

    final_rgb = bg.convert("RGB")
    buf = io.BytesIO()
    final_rgb.save(buf, format="JPEG", quality=92)
    buf.seek(0)
    return upload_image_and_get_url(buf.read(), "thumbnail.jpg")

# ==========================================
# 7. 8-LANGUAGE SWITCHER + SEO HTML + WEB STORY
# ==========================================
def build_complete_post(q_stocks, q_ans, y_stocks, y_ans, nm_stocks, nm_ans, q_chart, y_chart, nm_chart, thumb_url, today_str):
    all_names = [s['name'] for s in (q_stocks + y_stocks + nm_stocks)]
    title_prompt = f"Generate 1 unique, high-CTR Google News & SEO friendly English blog title (under 72 chars) for today ({today_str}) about Top 15 Debt-Free Stocks (Quarterly, Annual & Undervalued Picks): {', '.join(all_names[:4])}. Return ONLY the title."
    dynamic_title = call_gemini_35_flash_lite(title_prompt) or f"Top 15 Debt-Free Stocks: Quarterly, Annual & Hidden Gems ({today_str})"
    dynamic_title = dynamic_title.replace('"', '').strip()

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
                <h4 style="color:#1a73e8; font-size:16px; margin-bottom:10px;">મુખ્ય આંકડાઓ અને ૧૦ ઇન્ડિકેટર્સનું વિશ્લેષણ</h4>
                <ul style="line-height:1.7; color:#1e293b; padding-left:20px;">
                    {bullets_html}
                </ul>
            </section>
            """
        return html_out

    q_html = render_cards(q_stocks, q_ans, 1)
    y_html = render_cards(y_stocks, y_ans, len(q_stocks) + 1)
    nm_html = render_cards(nm_stocks, nm_ans, len(q_stocks) + len(y_stocks) + 1)

    web_story_slides = ""
    for idx, s in enumerate(q_stocks + y_stocks + nm_stocks, 1):
        tag_label = "QUARTERLY STAR" if idx <= len(q_stocks) else ("ANNUAL STAR" if idx <= len(q_stocks)+len(y_stocks) else "HIDDEN GEM")
        web_story_slides += f"""
        <div style="min-width:250px; background:linear-gradient(135deg, #0f172a, #1e3a8a); color:#fff; border-radius:16px; padding:18px; scroll-snap-align:start; box-shadow:0 4px 10px rgba(0,0,0,0.2);">
            <div style="font-size:11px; background:#22c55e; color:#000; display:inline-block; padding:2px 8px; border-radius:10px; font-weight:bold;">{tag_label} • #{idx}</div>
            <h4 style="margin:10px 0 6px 0; font-size:17px; color:#facc15;">{s['name']}</h4>
            <p style="margin:4px 0; font-size:13px;">💰 ભાવ: <b>₹{s['price']}</b></p>
            <p style="margin:4px 0; font-size:13px;">📈 Q-નફો: <b>+{s['q_np_growth']}%</b> | Y-નફો: <b>+{s['y_np_growth']}%</b></p>
            <p style="margin:4px 0; font-size:13px;">🏦 Debt/Equity: <b>{s['de_ratio']}</b> | ROE: <b>{s['roe']}%</b></p>
            <p style="margin:4px 0; font-size:13px;">📉 52W High થી નીચે: <b>{s['pct_below_high']}%</b></p>
        </div>
        """

    seo_keywords = [
        "best debt free stocks to buy now India", "top 15 low debt stocks", "undervalued stocks with good results",
        "quarterly and annual profit growth shares", "fundamental analysis all 10 indicators", "MarketMunafa research",
        *[f"{name} share fundamental analysis" for name in all_names[:10]]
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
            આજના આ મેગા રિપોર્ટમાં આપણે Screener અને Moneycontrol પરથી તમામ શેર્સનું સ્કેનિંગ કરીને <strong>કુલ ૧૫ શ્રેષ્ઠ શેર્સ</strong> પસંદ કર્યા છે: (૧) ૫ બેસ્ટ ત્રિમાસિક રિઝલ્ટ, (૨) ૫ બેસ્ટ વાર્ષિક રિઝલ્ટ, અને (૩) ૫ એવા <strong>દેવામુક્ત શેર્સ જેમના પરિણામ સારા હોવા છતાં વર્ષ દરમિયાન ભાવ વધ્યો નથી</strong>. દરેક શેરના Revenue, EBITDA, Net Profit અને તમામ ૧૦ ફંડામેન્ટલ ઇન્ડિકેટર્સનું ૨-સ્ટેપ વેરિફાઇડ વિશ્લેષણ નીચે આપેલ છે.
        </p>

        <h3 style="color:#0f172a; margin-top:25px;">⚡ ક્વિક વેબ સ્ટોરી (Top 15 Stocks Highlights)</h3>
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
            💎 ભાગ ૩: દેવામુક્ત અને સારા રિઝલ્ટ છતાં વર્ષ દરમિયાન ન વધેલા 5 શેર્સ (Hidden Gems)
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
    
    safe_labels = ["Stock Market", "Quarterly Results", "Debt Free Stocks", "Hidden Gems", "MarketMunafa"]
    post_data = {
        "title": title[:95],
        "content": html_content,
        "labels": safe_labels
    }
    post_res = requests.post(api_url, json=post_data, headers=headers, timeout=25)
    if post_res.status_code in [200, 201]:
        print(f"✅ સફળતાપૂર્વક MarketMunafa બ્લોગ પર 15 શેર્સની પોસ્ટ લાઈવ થઈ ગઈ! URL: {post_res.json().get('url')}")
    else:
        print(f"❌ Blogger Post Error: {post_res.text}")

# ==========================================
# MAIN EXECUTION
# ==========================================
if __name__ == "__main__":
    print("🔍 1. Moneycontrol અને Screener પરથી કુલ 15 શેર્સ (5 Q + 5 Y + 5 No-Movement) સ્કેન થઈ રહ્યા છે...")
    top_5_q, top_5_y, top_5_nm = scan_15_best_stocks()
    
    if not top_5_q and not top_5_y:
        print("⚠️ હાલ ફિલ્ટર મુજબના શેર્સ મળ્યા નથી.")
    else:
        print(f"✅ {len(top_5_q)} Quarterly, {len(top_5_y)} Annual, અને {len(top_5_nm)} No-Movement શેર્સ મળ્યા. Gemini 2-Step વેરિફિકેશન શરૂ...")
        q_ans = [analyze_and_double_check_stock(s, "Quarterly Best Result", False) for s in top_5_q]
        y_ans = [analyze_and_double_check_stock(s, "Annual Best Result", False) for s in top_5_y]
        nm_ans = [analyze_and_double_check_stock(s, "Debt-Free No Upside Movement", True) for s in top_5_nm]

        print("📊 2. ત્રણેય સ્તંભ આલેખ (Bar Charts) અને YouTube-સ્ટાઇલ થમ્બનેલ બની રહ્યું છે...")
        q_chart = generate_quickchart_bar_url(top_5_q, "Top 5 Quarterly Profit Growth (%)", "q_np_growth", "Quarterly Growth (%)", "#1a73e8")
        y_chart = generate_quickchart_bar_url(top_5_y, "Top 5 Annual Profit Growth (%)", "y_np_growth", "Annual Growth (%)", "#16a34a")
        nm_chart = generate_quickchart_bar_url(top_5_nm, "5 Debt-Free Stocks: Discount from 52W High (%)", "pct_below_high", "Below 52W High (%)", "#eab308")
        thumb_url = generate_thumbnail_url([s['name'] for s in top_5_q], [s['name'] for s in top_5_y])

        today_str = get_ist_now().strftime("%B %d, %Y | %I:%M %p IST")
        title, html_body = build_complete_post(
            top_5_q, q_ans, top_5_y, y_ans, top_5_nm, nm_ans,
            q_chart, y_chart, nm_chart, thumb_url, today_str
        )

        print("🚀 3. Blogger પર 15 શેર્સની પોસ્ટ પબ્લિશ થઈ રહી છે...")
        publish_to_blogger(title, html_body)
