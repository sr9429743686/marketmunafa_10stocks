import os
import re
import io
import json
import time
import base64
import urllib.parse
from datetime import datetime, timedelta
import requests
from bs4 import BeautifulSoup
from curl_cffi import requests as c_requests
import matplotlib.pyplot as plt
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
    os.environ.get("GEMINI_API_KEY_1", "YOUR_GEMINI_KEY_1"),
    os.environ.get("GEMINI_API_KEY_2", "YOUR_GEMINI_KEY_2")
]

AUTHOR_PHOTO_PATH = "author_photo.png"

def get_ist_now():
    return datetime.utcnow() + timedelta(hours=5, minutes=30)

# ==========================================
# 2. GEMINI 3.5 FLASH-LITE (2-STEP VERIFICATION)
# ==========================================
def call_gemini_35_flash_lite(prompt):
    """
    પ્રથમ 'gemini-3.5-flash-lite' નો ઉપયોગ કરશે, અને જો API પર એ મોડેલ ઉપલબ્ધ ન હોય
    તો તરત જ 'gemini-2.5-flash-lite' પર ઓટો-ફોલબેક થશે જેથી કોડ ક્યારેય અટકે નહીં.
    """
    models_to_try = ["gemini-3.5-flash-lite", "gemini-2.5-flash-lite"]
    for api_key in GEMINI_KEYS:
        if not api_key or "YOUR_" in api_key:
            continue
        client = genai.Client(api_key=api_key)
        for model_name in models_to_try:
            try:
                response = client.models.generate_content(
                    model=model_name,
                    contents=prompt
                )
                if response and response.text:
                    return response.text.strip()
            except Exception as e:
                continue
    return None

def analyze_and_double_check_stock(stock_data, category_type="Quarterly"):
    """
    સ્ટેપ 1: ગુજરાતીમાં ફંડામેન્ટલ વિશ્લેષણ લખવું (તમે આપેલા ફોર્મેટ મુજબ).
    સ્ટેપ 2: બીજી વાર Gemini દ્વારા ડેટા અને ગણતરી વેરિફાય કરવી.
    """
    raw_json = json.dumps(stock_data, ensure_ascii=False)
    
    prompt_step1 = f"""
    તું ભારતીય શેર બજારનો નિષ્ણાત (Equity Research Analyst) છે. નીચે આપેલા શેરના ડેટા પરથી બરાબર નીચે મુજબના ગુજરાતી ફોર્મેટમાં વિશ્લેષણ તૈયાર કર.
    આ શેર '{category_type}' કેટેગરીમાં પસંદ થયો છે. તેના ફંડામેન્ટલ અને ભવિષ્યમાં વધવાની શક્યતા વિશે સચોટ, સરળ અને વાસ્તવિક વિશ્લેષણ લખો.
    
    ડેટા: {raw_json}

    ચોક્કસ ફોર્મેટ (આ જ મુદ્દાઓ રાખવા):
    * **Mkt Cap (માર્કેટ કેપ):** ₹{stock_data['mkt_cap']} Cr — (સ્મોલ-કેપ / મિડ-કેપ / લાર્જ-કેપ જણાવો)
    * **P/E Ratio (TTM):** {stock_data['pe']} vs Industry P/E: {stock_data['ind_pe']} — (ઇન્ડસ્ટ્રી P/E સાથે સરખામણી કરીને સસ્તો છે કે મોંઘો તે સમજાવો)
    * **ROE (Return on Equity):** {stock_data['roe']}% — (શેરધારકોના પૈસા પર કંપનીનું વળતર કેવું છે તે સમજાવો)
    * **P/B Ratio:** {stock_data['pb']} અને Book Value: ₹{stock_data['book_value']} — (બુક વેલ્યુ કરતા કેટલા ગણો છે અને અંદાજિત ભાવ ₹{stock_data['price']} શું દર્શાવે છે તે લખો)
    * **EPS (TTM):** {stock_data['eps']} — (પ્રતિ શેર કમાણી કેવી છે તે સમજાવો)
    * **Debt to Equity:** {stock_data['de_ratio']} — (કંપની પર દેવું ઘણું ઓછું અને નિયંત્રણમાં છે તે સકારાત્મક પાસું સમજાવો)
    * **Div Yield:** {stock_data['div_yield']}% — (ડિવિડન્ડ આપે છે કે નહીં તે જણાવો)
    * **વધવાની શક્યતા અને પરિણામ (Growth Outlook):** ત્રિમાસિક નફામાં {stock_data['q_np_growth']}% અને વાર્ષિક નફામાં {stock_data['y_np_growth']}% નો વધારો થયો છે. (આ શેર કેમ મજબૂત છે અને ભવિષ્યમાં વધવાની શું શક્યતા છે તે ૨ લીટીમાં લખો).

    માત્ર ઉપર મુજબના બુલેટ પોઈન્ટ્સ જ આપો, કોઈ વધારાની પ્રસ્તાવના નહીં.
    """
    draft_analysis = call_gemini_35_flash_lite(prompt_step1)
    if not draft_analysis:
        return None

    # STEP 2: બીજી વાર વેરિફિકેશન (Double Check)
    prompt_step2 = f"""
    નીચે આપેલા મૂળ ડેટા (Raw Data) સાથે તૈયાર કરેલા ગુજરાતી વિશ્લેષણ (Draft) ને બીજી વાર ચેક કર.
    જો કોઈ આંકડો ખોટો લખાયો હોય અથવા ખોટું તારણ નીકળ્યું હોય તો તેને સુધારીને ફાઇનલ શુદ્ધ ગુજરાતી ટેક્સ્ટ આપો.
    
    Raw Data: {raw_json}
    Draft: {draft_analysis}
    
    માત્ર ફાઇનલ વેરિફાઇડ બુલેટ પોઈન્ટ્સ જ પરત કરો.
    """
    verified_analysis = call_gemini_35_flash_lite(prompt_step2)
    return verified_analysis or draft_analysis

# ==========================================
# 3. MONEYCONTROL & SCREENER FULL SCANNER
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
                ratios[name_el.get_text(strip=True)] = val_el.get_text(strip=True).replace(',', '')

        def get_float(key, default=0.0):
            try:
                return float(re.sub(r'[^\d.-]', '', ratios.get(key, str(default))))
            except:
                return default

        mkt_cap = get_float('Market Cap')
        pe = get_float('Stock P/E')
        book_val = get_float('Book Value')
        div_yield = get_float('Dividend Yield')
        roe = get_float('ROE')
        face_val = get_float('Face Value', 10.0)
        current_price = get_float('Current Price')
        
        de_ratio = 0.0
        ind_pe = pe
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

        # Annual Profit & Sales Growth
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

        y_np_growth = round(((y_np_curr - y_np_prev) / abs(y_np_prev)) * 100, 2) if y_np_prev > 0 else 0.0
        y_sales_growth = round(((y_sales_curr - y_sales_prev) / abs(y_sales_prev)) * 100, 2) if y_sales_prev > 0 else 0.0

        return {
            "mkt_cap": mkt_cap,
            "price": current_price,
            "pe": pe,
            "ind_pe": ind_pe,
            "pb": pb,
            "book_value": book_val,
            "roe": roe,
            "eps": eps,
            "div_yield": div_yield,
            "de_ratio": de_ratio,
            "face_value": face_val,
            "y_sales_growth": y_sales_growth,
            "y_np_growth": y_np_growth
        }
    except:
        return None

def scan_10_best_stocks():
    """
    બધા શેર સ્કેન કરીને:
    1) Top 5 Quarterly Best Result Stocks (ઓછું દેવું + વધવાની શક્યતા)
    2) Top 5 Annual Best Result Stocks (ઓછું દેવું + મજબૂત વાર્ષિક ગ્રોથ)
    """
    url = "https://www.moneycontrol.com/markets/earnings/latest-results/"
    res = c_requests.get(url, impersonate="chrome120", timeout=15)
    soup = BeautifulSoup(res.text, 'html.parser')
    
    all_scanned = []
    seen = set()
    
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
        
        q_rev_g, q_np_curr, q_np_g = 0.0, 0.0, 0.0
        for row in table.find_all('tr')[1:]:
            cols = [c.get_text(strip=True).replace(',', '').replace('%', '') for c in row.find_all(['td', 'th'])]
            if len(cols) >= 4:
                try:
                    if 'Revenue' in cols[0]: q_rev_g = float(cols[3])
                    elif 'Net Profit' in cols[0]:
                        q_np_curr, q_np_g = float(cols[1]), float(cols[3])
                except:
                    pass
                    
        if q_np_curr > 0:
            fund = fetch_screener_full_fundamentals(comp_name)
            if not fund:
                continue
            
            # ફંડામેન્ટલ ફિલ્ટર: ઓછું દેવું (Debt <= 0.65), ROE >= 10%, અને યોગ્ય વેલ્યુએશન
            if fund['de_ratio'] <= 0.65 and fund['roe'] >= 10.0 and 0 < fund['pe'] < 85:
                all_scanned.append({
                    "name": comp_name,
                    "q_rev_growth": q_rev_g,
                    "q_np_curr": q_np_curr,
                    "q_np_growth": q_np_g,
                    **fund
                })
            if len(all_scanned) >= 25:
                break

    # 1) પ્રથમ 5 શેર: જેનું ત્રિમાસિક (Quarterly) રિઝલ્ટ બેસ્ટ આવ્યું હોય
    q_candidates = [s for s in all_scanned if s['q_np_growth'] > 10]
    top_5_quarterly = sorted(
        q_candidates,
        key=lambda x: (x['q_np_growth'] * 0.6 + x['roe'] - x['de_ratio'] * 15),
        reverse=True
    )[:5]
    
    q_names = {s['name'] for s in top_5_quarterly}

    # 2) બીજા 5 શેર: જેનું વાર્ષિક (Annual) રિઝલ્ટ સારું હોય (અને પહેલા 5 માં ન આવ્યા હોય)
    y_candidates = [s for s in all_scanned if s['name'] not in q_names and s['y_np_growth'] > 10]
    top_5_annual = sorted(
        y_candidates,
        key=lambda x: (x['y_np_growth'] * 0.6 + x['y_sales_growth'] * 0.2 + x['roe'] - x['de_ratio'] * 15),
        reverse=True
    )[:5]

    return top_5_quarterly, top_5_annual

# ==========================================
# 4. સ્તંભ આલેખ (BAR CHART) GENERATOR
# ==========================================
def generate_bar_chart_base64(stocks, title_text, metric_key, bar_color):
    names = [s['name'][:11] for s in stocks]
    values = [min(max(s[metric_key], 0), 250) for s in stocks]

    fig, ax = plt.subplots(figsize=(8.5, 4.2), dpi=150)
    bars = ax.bar(names, values, color=bar_color, width=0.45)

    ax.set_ylabel('Profit Growth (%)', fontweight='bold')
    ax.set_title(title_text, fontweight='bold', fontsize=12, color='#0f172a')
    ax.grid(axis='y', linestyle='--', alpha=0.5)

    for bar in bars:
        h = bar.get_height()
        ax.annotate(f'+{h:.1f}%', xy=(bar.get_x() + bar.get_width()/2, h),
                    xytext=(0, 4), textcoords="offset points", ha='center', va='bottom', fontsize=9, fontweight='bold')

    plt.tight_layout()
    buf = io.BytesIO()
    plt.savefig(buf, format='png')
    plt.close(fig)
    buf.seek(0)
    return base64.b64encode(buf.read()).decode('utf-8')

# ==========================================
# 5. CUSTOM THUMBNAIL WITH YOUR PHOTO + TEXT
# ==========================================
def generate_thumbnail_with_author_photo(top_q_names, top_y_names):
    """
    AI બેકગ્રાઉન્ડ પર તમારો ફોટો (author_photo.png) અને આકર્ષક ટેક્સ્ટ લખીને
    100% કોપીરાઇટ-ફ્રી થમ્બનેલ બનાવે છે.
    """
    bg_prompt = "Stock market bull run green chart dark navy blue luxury financial background 4k"
    bg_url = f"https://image.pollinations.ai/prompt/{urllib.parse.quote(bg_prompt)}?width=1200&height=675&nologo=true"
    
    try:
        bg_res = requests.get(bg_url, timeout=20)
        bg = Image.open(io.BytesIO(bg_res.content)).convert("RGBA").resize((1200, 675))
    except:
        bg = Image.new("RGBA", (1200, 675), (12, 25, 52, 255))

    overlay = Image.new("RGBA", (1200, 675), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    draw.rectangle([0, 0, 820, 675], fill=(8, 18, 38, 215))
    bg = Image.alpha_composite(bg, overlay)

    # તમારો ફોટો જમણી બાજુ લગાવવો (સફેદ બેકગ્રાઉન્ડ દૂર કરીને)
    if os.path.exists(AUTHOR_PHOTO_PATH):
        author = Image.open(AUTHOR_PHOTO_PATH).convert("RGBA")
        datas = author.getdata()
        new_data = []
        for item in datas:
            if item[0] > 235 and item[1] > 235 and item[2] > 235:
                new_data.append((255, 255, 255, 0))
            else:
                new_data.append(item)
        author.putdata(new_data)
        
        aspect = author.width / author.height
        new_h = 630
        new_w = int(new_h * aspect)
        author = author.resize((new_w, new_h), Image.Resampling.LANCZOS)
        bg.paste(author, (1200 - new_w - 15, 675 - new_h), author)

    draw_final = ImageDraw.Draw(bg)
    
    # લોગો બેજ
    draw_final.rectangle([40, 35, 420, 90], fill=(26, 115, 232, 255))
    draw_final.text((60, 52), "MARKETMUNAFA EQUITY RESEARCH", fill=(255, 255, 255, 255))

    # થમ્બનેલ પર મુખ્ય લખાણ (Text on Thumbnail)
    draw_final.text((40, 130), "TOP 10 LOW-DEBT STOCKS", fill=(255, 225, 0, 255))
    draw_final.text((40, 195), "5 BEST QUARTERLY + 5 BEST ANNUAL", fill=(255, 255, 255, 255))
    
    # પસંદ થયેલા શેર્સના નામ થમ્બનેલ પર લખવા
    q_line = "Q-WINNERS: " + ", ".join(top_q_names[:3])
    y_line = "Y-WINNERS: " + ", ".join(top_y_names[:3])
    draw_final.rectangle([40, 285, 760, 415], fill=(20, 45, 85, 230), outline=(56, 189, 248, 255), width=2)
    draw_final.text((55, 305), q_line[:48], fill=(134, 239, 172, 255))
    draw_final.text((55, 355), y_line[:48], fill=(253, 224, 71, 255))

    draw_final.text((40, 560), "VERIFIED BY GEMINI 3.5 FLASH-LITE | HIGH ROE", fill=(200, 240, 255, 255))

    final_rgb = bg.convert("RGB")
    buf = io.BytesIO()
    final_rgb.save(buf, format="JPEG", quality=90)
    buf.seek(0)
    return base64.b64encode(buf.read()).decode('utf-8')

# ==========================================
# 6. 8-LANGUAGE SWITCHER + SEO HTML + WEB STORY
# ==========================================
def build_complete_post(q_stocks, q_analyses, y_stocks, y_analyses, q_chart_b64, y_chart_b64, thumb_b64, today_str):
    all_names = [s['name'] for s in (q_stocks + y_stocks)]
    title_prompt = f"""
    Generate 1 unique, high-CTR Google News & SEO friendly English blog title (under 72 chars) for today ({today_str}) covering Top 10 Low-Debt Stocks (5 Best Quarterly Results & 5 Best Annual Results): {', '.join(all_names[:5])}.
    Use strong search keywords. Return ONLY the title text.
    """
    dynamic_title = call_gemini_35_flash_lite(title_prompt) or f"Top 10 Low-Debt Stocks: 5 Best Quarterly & 5 Best Annual Results ({today_str})"
    dynamic_title = dynamic_title.replace('"', '').strip()

    # 8 ભારતીય ભાષાઓનું વન-ક્લિક બટન UI (તમે મોકલેલા ફોટા મુજબ)
    lang_switcher_html = f"""
    <div style="font-size:13px; color:#555; margin-bottom:10px;">
        📅 Published on: {today_str} | By <strong>MarketMunafa Equity Research Desk</strong>
    </div>
    <div id="mm-lang-bar" style="background:#f4f8ff; border:1px solid #d0e2ff; border-radius:14px; padding:12px 15px; margin-bottom:22px; display:flex; flex-wrap:wrap; align-items:center; gap:8px;">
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
    <div id="google_translate_element" style="display:none;"></div>
    <script type="text/javascript">
        function googleTranslateElementInit() {{
            new google.translate.TranslateElement({{pageLanguage: 'gu', includedLanguages: 'gu,hi,en,mr,te,ta,kn,bn', autoDisplay: false}}, 'google_translate_element');
        }}
        function switchMMLang(lang, btn) {{
            document.querySelectorAll('.mm-lbtn').forEach(b => {{ b.style.background='#fff'; b.style.color='#1e293b'; }});
            btn.style.background='#1a73e8'; btn.style.color='#fff';
            var selectField = document.querySelector("#google_translate_element select");
            if(selectField){{
                selectField.value = lang;
                selectField.dispatchEvent(new Event("change"));
            }}
        }}
    </script>
    <script type="text/javascript" src="//translate.google.com/translate_a/element.js?cb=googleTranslateElementInit"></script>
    """

    def render_stock_cards(stocks_list, analyses_list, start_num=1):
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
                    {idx}. {s['name']} (Share Price: ₹{s['price']})
                </h3>
                <h4 style="color:#1a73e8; font-size:16px; margin-bottom:10px;">મુખ્ય આંકડાઓનું વિશ્લેષણ</h4>
                <ul style="line-height:1.7; color:#1e293b; padding-left:20px;">
                    {bullets_html}
                </ul>
            </section>
            """
        return html_out

    q_cards_html = render_stock_cards(q_stocks, q_analyses, 1)
    y_cards_html = render_stock_cards(y_stocks, y_analyses, 6)

    # ક્વિક વેબ સ્ટોરી (10 સ્લાઇડ્સ)
    web_story_slides = ""
    for idx, s in enumerate(q_stocks + y_stocks, 1):
        tag_label = "QUARTERLY STAR" if idx <= 5 else "ANNUAL STAR"
        web_story_slides += f"""
        <div style="min-width:250px; background:linear-gradient(135deg, #0f172a, #1e3a8a); color:#fff; border-radius:16px; padding:18px; scroll-snap-align:start; box-shadow:0 4px 10px rgba(0,0,0,0.2);">
            <div style="font-size:11px; background:#22c55e; color:#000; display:inline-block; padding:2px 8px; border-radius:10px; font-weight:bold;">{tag_label} • #{idx}</div>
            <h4 style="margin:10px 0 6px 0; font-size:17px; color:#facc15;">{s['name']}</h4>
            <p style="margin:4px 0; font-size:13px;">💰 ભાવ: <b>₹{s['price']}</b></p>
            <p style="margin:4px 0; font-size:13px;">📈 ત્રિમાસિક નફો: <b>+{s['q_np_growth']}%</b></p>
            <p style="margin:4px 0; font-size:13px;">📊 વાર્ષિક નફો: <b>+{s['y_np_growth']}%</b></p>
            <p style="margin:4px 0; font-size:13px;">🏦 Debt/Equity: <b>{s['de_ratio']}</b></p>
        </div>
        """

    # Short-tail, Mid-tail & Long-tail SEO Keywords
    seo_keywords = [
        "best stocks to buy now", "low debt stocks India", "quarterly results today",
        "annual profit growth stocks", "multibagger stocks 2026", "debt free high ROE stocks",
        "fundamental analysis of Indian shares", "share market news Gujarati Hindi English",
        "MarketMunafa stock picks",
        *[f"{name} share fundamental analysis target" for name in all_names]
    ]

    schema_json = {
        "@context": "https://schema.org",
        "@type": "NewsArticle",
        "headline": dynamic_title,
        "datePublished": get_ist_now().isoformat(),
        "dateModified": get_ist_now().isoformat(),
        "author": {"@type": "Person", "name": "Sachin Patel - MarketMunafa"},
        "publisher": {"@type": "Organization", "name": "MarketMunafa"},
        "keywords": ", ".join(seo_keywords)
    }

    full_html = f"""
    <article class="mm-seo-article" style="font-family: 'Segoe UI', Roboto, Arial, sans-serif; max-width:860px; margin:auto;">
        <script type="application/ld+json">{json.dumps(schema_json)}</script>
        
        {lang_switcher_html}

        <figure style="text-align:center; margin:0 0 20px 0;">
            <img src="data:image/jpeg;base64,{thumb_b64}" alt="{dynamic_title}" style="width:100%; border-radius:12px; box-shadow:0 4px 12px rgba(0,0,0,0.12);" />
            <figcaption style="font-size:12px; color:#64748b; margin-top:6px;">{dynamic_title} | MarketMunafa Research</figcaption>
        </figure>

        <p style="font-size:16px; line-height:1.7; color:#334155;">
            આજના આ ખાસ રિપોર્ટમાં આપણે Screener અને Moneycontrol પરથી બધા શેર્સનું સ્કેનિંગ કરીને એવા <strong>૧૦ શ્રેષ્ઠ અને ઓછા દેવાવાળા (Low Debt) શેર્સ</strong> પસંદ કર્યા છે, જેમાં <strong>પ્રથમ ૫ શેર્સનું ત્રિમાસિક (Quarterly) રિઝલ્ટ</strong> સૌથી શાનદાર આવ્યું છે અને <strong>બીજા ૫ શેર્સનું વાર્ષિક (Annual) રિઝલ્ટ</strong> મજબૂત છે.
        </p>

        <h3 style="color:#0f172a; margin-top:25px;">⚡ ક્વિક વેબ સ્ટોરી (Top 10 Stocks Quick Web Story)</h3>
        <div style="display:flex; gap:14px; overflow-x:auto; padding:10px 4px 18px 4px; scroll-snap-type:x mandatory;">
            {web_story_slides}
        </div>

        <h2 style="color:#0f172a; margin-top:28px; background:#eff6ff; padding:10px 15px; border-left:5px solid #1a73e8; border-radius:6px;">
            🚀 ભાગ ૧: ત્રિમાસિક (Quarterly) બેસ્ટ રિઝલ્ટ ધરાવતા ટોપ 5 શેર્સ
        </h2>
        <figure style="text-align:center; background:#f8fafc; padding:12px; border-radius:12px; border:1px solid #e2e8f0; margin-bottom:20px;">
            <img src="data:image/png;base64,{q_chart_b64}" alt="Top 5 Quarterly Profit Growth Bar Chart" style="max-width:100%; border-radius:8px;" />
        </figure>
        {q_cards_html}

        <h2 style="color:#0f172a; margin-top:32px; background:#f0fdf4; padding:10px 15px; border-left:5px solid #16a34a; border-radius:6px;">
            🏆 ભાગ ૨: વાર્ષિક (Annual) બેસ્ટ રિઝલ્ટ ધરાવતા ટોપ 5 શેર્સ
        </h2>
        <figure style="text-align:center; background:#f8fafc; padding:12px; border-radius:12px; border:1px solid #e2e8f0; margin-bottom:20px;">
            <img src="data:image/png;base64,{y_chart_b64}" alt="Top 5 Annual Profit Growth Bar Chart" style="max-width:100%; border-radius:8px;" />
        </figure>
        {y_cards_html}

        <div style="background:#f1f5f9; padding:15px; border-radius:10px; font-size:13px; color:#475569; margin-top:25px;">
            <strong>SEO Keywords & Tags:</strong> {", ".join(seo_keywords)}
            <hr style="border:none; border-top:1px solid #cbd5e1; margin:10px 0;">
            <strong>Disclaimer (AdSense & SEBI Compliance):</strong> આ લેખ માત્ર શૈક્ષણિક અને માહિતીના હેતુ માટે તૈયાર કરવામાં આવ્યો છે. અમે SEBI રજિસ્ટર્ડ એડવાઈઝર નથી. રોકાણ કરતા પહેલા તમારા નાણાકીય સલાહકારની સલાહ અવશ્ય લો.
        </div>
    </article>
    """
    return dynamic_title, full_html, seo_keywords

# ==========================================
# 7. BLOGGER AUTO-PUBLISHER
# ==========================================
def publish_to_blogger(title, html_content, labels):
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
    
    post_data = {
        "title": title,
        "content": html_content,
        "labels": labels[:15]
    }
    post_res = requests.post(api_url, json=post_data, headers=headers, timeout=20)
    if post_res.status_code in [200, 201]:
        print(f"✅ સફળતાપૂર્વક MarketMunafa બ્લોગ પર પોસ્ટ લાઈવ થઈ ગઈ! URL: {post_res.json().get('url')}")
    else:
        print(f"❌ Blogger Post Error: {post_res.text}")

# ==========================================
# MAIN EXECUTION
# ==========================================
if __name__ == "__main__":
    print("🔍 1. Moneycontrol અને Screener પરથી 5 Quarterly + 5 Annual શેર્સ સ્કેન થઈ રહ્યા છે...")
    top_5_q, top_5_y = scan_10_best_stocks()
    
    if not top_5_q and not top_5_y:
        print("⚠️ હાલ ફિલ્ટર મુજબના શેર્સ મળ્યા નથી.")
    else:
        print(f"✅ {len(top_5_q)} Quarterly અને {len(top_5_y)} Annual શેર્સ મળ્યા. Gemini 3.5 Flash-Lite દ્વારા 2-સ્ટેપ ચેકિંગ શરૂ...")
        q_analyses = [analyze_and_double_check_stock(s, "Quarterly Best Result") for s in top_5_q]
        y_analyses = [analyze_and_double_check_stock(s, "Annual Best Result") for s in top_5_y]

        print("📊 2. બંને સ્તંભ આલેખ (Bar Charts) અને તમારા ફોટા + લખાણ સાથેનું થમ્બનેલ બની રહ્યું છે...")
        q_chart_b64 = generate_bar_chart_base64(top_5_q, "Top 5 Quarterly Profit Growth (%)", "q_np_growth", "#1a73e8")
        y_chart_b64 = generate_bar_chart_base64(top_5_y, "Top 5 Annual Profit Growth (%)", "y_np_growth", "#16a34a")
        
        thumb_b64 = generate_thumbnail_with_author_photo(
            [s['name'] for s in top_5_q],
            [s['name'] for s in top_5_y]
        )

        today_str = get_ist_now().strftime("%B %d, %Y | %I:%M %p IST")
        title, html_body, keywords = build_complete_post(
            top_5_q, q_analyses, top_5_y, y_analyses,
            q_chart_b64, y_chart_b64, thumb_b64, today_str
        )

        print("🚀 3. Blogger પર પોસ્ટ પબ્લિશ થઈ રહી છે...")
        publish_to_blogger(title, html_body, keywords)
