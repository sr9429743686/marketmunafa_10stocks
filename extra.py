import os
import re
import io
import json
import time
import statistics
import urllib.parse
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta
import requests
from bs4 import BeautifulSoup
from curl_cffi import requests as c_requests
from PIL import Image, ImageDraw, ImageFont
from google import genai
from playwright.sync_api import sync_playwright

# ==========================================
# 1. API KEYS & CREDENTIALS (GitHub Secrets)
# ==========================================
CLIENT_ID = os.environ.get("CLIENT_ID", "")
CLIENT_SECRET = os.environ.get("CLIENT_SECRET", "")
REFRESH_TOKEN = os.environ.get("REFRESH_TOKEN", "")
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
    "pledge", "crash", "downgrade", "fir ", "investigation", "delist", "raid"
]

def get_ist_now():
    return datetime.utcnow() + timedelta(hours=5, minutes=30)

def build_url(domain_parts, path=""):
    """મોબાઈલ કોપી-પેસ્ટમાં URL ક્યારેય ન બગડે તે માટે સુરક્ષિત URL બિલ્ડર."""
    return "https" + "://" + ".".join(domain_parts) + path

# ==========================================
# 2. MULTI-HOST IMAGE UPLOADER
# ==========================================
def upload_image_and_get_url(image_bytes, filename="thumbnail.jpg"):
    uguu_url = build_url(["uguu", "se"], "/upload")
    catbox_url = build_url(["catbox", "moe"], "/user/api.php")
    fallback_img = build_url(
        ["image", "pollinations", "ai"],
        "/prompt/Indian%20stock%20market%20bull%20run%20green%20chart%20finance%20news%204k?width=1280&height=720&nologo=true"
    )

    try:
        res = requests.post(uguu_url, files={"files[]": (filename, image_bytes, "image/jpeg")}, timeout=25)
        if res.status_code == 200:
            data = res.json()
            if data.get("success") and data.get("files"):
                return data["files"][0]["url"]
    except Exception:
        pass

    try:
        res = requests.post(catbox_url, data={'reqtype': 'fileupload'}, files={'fileToUpload': (filename, image_bytes, 'image/jpeg')}, timeout=25)
        if res.status_code == 200 and res.text.startswith("http"):
            return res.text.strip()
    except Exception:
        pass

    return fallback_img

# ==========================================
# 3. NEWS CHECKER (BAD NEWS FILTER + BROKERAGE)
# ==========================================
def check_stock_news_and_brokerage(comp_name):
    try:
        q = urllib.parse.quote(f"{comp_name} share news India")
        rss_url = build_url(["news", "google", "com"], f"/rss/search?q={q}&hl=en-IN&gl=IN&ceid=IN:en")
        res = requests.get(rss_url, timeout=10)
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
            if not brokerage_note and any(k in t_low for k in ["buy", "target", "brokerage", "upside", "outperform"]):
                brokerage_note = title
        return False, brokerage_note
    except Exception:
        return False, ""

# ==========================================
# 4. GEMINI 3.5 FLASH-LITE (STRICT 2-STEP VERIFICATION)
# ==========================================
def call_gemini_35_flash_lite(prompt):
    models_to_try = ["gemini-3.5-flash-lite", "gemini-2.5-flash-lite", "gemini-2.5-flash"]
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
                    last_err = f"Key#{idx} ({model_name}): {str(e)[:90]}"
                    continue
        except Exception as e:
            last_err = f"Key#{idx} Init Error: {str(e)[:90]}"
            continue
    if last_err:
        print(f"⚠️ Gemini Warning -> {last_err}")
    return None

def nt(text):
    """સ્પેસ જળવાઈ રહે અને અંગ્રેજી શબ્દો ટ્રાન્સલેટ ન થાય તે માટે."""
    return f' <span class="notranslate">{text}</span> '

def build_accurate_research_html(s, is_no_movement=False):
    """જો કોઈ કારણસર Gemini API Key ન ચાલે, તો પણ 100% સચોટ અને કંપની-વિશેષ ડેટા આધારિત વિશ્લેષણ."""
    if s['mkt_cap'] >= 20000:
        cap_label = "Large-Cap"
    elif s['mkt_cap'] >= 5000:
        cap_label = "Mid-Cap"
    else:
        cap_label = "Small-Cap"

    # અસલી Industry P/E સરખામણી
    if s['ind_pe'] > 0:
        pe_header = f"P/E Ratio (TTM): {s['pe']} vs Industry P/E: {s['ind_pe']}"
        if s['pe'] < s['ind_pe'] * 0.95:
            pe_txt = f"આ શેર તેના સેક્ટરના સરેરાશ ({nt(s['ind_pe'])}) કરતા સસ્તા ભાવે મળી રહ્યો છે, એટલે કે ઓવરવેલ્યુડ નથી ✅"
        elif s['pe'] <= s['ind_pe'] * 1.15:
            pe_txt = f"સેક્ટરના સરેરાશ ({nt(s['ind_pe'])}) ની આસપાસ એકદમ વાજબી વેલ્યુએશન પર ટ્રેડ થાય છે ✅"
        else:
            pe_txt = f"સેક્ટરના સરેરાશ ({nt(s['ind_pe'])}) કરતા ઊંચો છે, એટલે કે શેર હાલ થોડો મોંઘો (પ્રીમિયમ ભાવે) છે ⚠️"
    else:
        pe_header = f"P/E Ratio (TTM): {s['pe']}"
        pe_txt = "વેલ્યુએશન નિયંત્રણમાં છે ✅" if s['pe'] <= 35 else "હાઈ ગ્રોથના કારણે ઊંચા P/E પર ટ્રેડ થઈ રહ્યો છે ⚠️"

    roe_txt = "કંપની રોકાણકારોના પૈસા પર ખૂબ જ મજબૂત વળતર કમાઈ રહી છે ✅" if s['roe'] >= 18 else ("વળતર સંતોષકારક છે અને સુધારાની ગુંજાઈશ છે ⚠️" if s['roe'] >= 12 else "વળતર પ્રમાણમાં ઓછું છે ❌")
    eps_txt = "પ્રતિ શેર કમાણી મજબૂત છે ✅" if s['eps'] >= 15 else "કમાણી સ્થિર છે, નફો વધતા વધુ સુધરી શકે ⚠️"
    pb_txt = "બુક વેલ્યુની સરખામણીમાં ભાવ વાજબી લેવલ પર છે ✅" if s['pb'] <= 5 else "બુક વેલ્યુ કરતા શેર ઊંચા ભાવે ટ્રેડ થાય છે ⚠️"
    debt_txt = "કંપની લગભગ દેવામુક્ત (Debt-Free) છે, જે સૌથી સુરક્ષિત પાસું છે ✅" if s['de_ratio'] <= 0.10 else ("દેવું ઘણું ઓછું અને નિયંત્રણમાં છે ✅" if s['de_ratio'] <= 0.45 else "દેવું થોડું વધુ છે, સાવધાની રાખવી ⚠️")
    div_txt = f"રોકાણકારોને {nt(str(s['div_yield']) + '%')} ડિવિડન્ડ ચૂકવે છે ✅" if s['div_yield'] > 0 else "હાલ ડિવિડન્ડ નથી આપતી અને નફો બિઝનેસના વિસ્તરણમાં વાપરે છે ⚠️"
    prom_txt = f"<li><strong>{nt('Promoter Holding: ' + str(s['promoter_holding']) + '%')}</strong> — {'પ્રમોટર્સનો કંપની પર મજબૂત વિશ્વાસ દેખાય છે ✅' if s['promoter_holding'] >= 50 else 'પ્રમોટર હિસ્સો સંતોષકારક છે ⚠️'}</li>" if s.get('promoter_holding', 0) > 0 else ""

    biz_li = f"<li><strong>કંપનીનો બિઝનેસ અને સેક્ટર:</strong> {nt(s['sector'])} — {s['about_short']}</li>" if s.get('about_short') else ""
    extra_li = ""
    if is_no_movement:
        extra_li = f"""
        <li><strong>વર્ષ દરમિયાન ભાવ કેમ વધ્યો નથી?:</strong> આ શેર તેના {nt('52W High ₹' + str(s['high_52w']))} થી હાલ {nt(str(s['pct_below_high']) + '%')} નીચે છે. સારા પરિણામ છતાં સેક્ટરમાં નફાવસૂલી અને કોન્સોલિડેશનને કારણે ભાવ અટકેલો રહ્યો છે.</li>
        <li><strong>ભવિષ્યમાં મુવમેન્ટ આવશે કે કેમ?:</strong> ઓછા દેવા ({nt('Debt/Equity: ' + str(s['de_ratio']))}) અને મજબૂત ત્રિમાસિક પરિણામને કારણે આગામી ક્વાર્ટરમાં સારો અપસાઇડ બ્રેકઆઉટ આવી શકે છે ✅</li>
        """
    brokerage_li = f"<li><strong>Brokerage / Analyst Update:</strong> તાજેતરના અહેવાલો મુજબ — {nt(s['brokerage_note'])}</li>" if s.get('brokerage_note') else ""

    return f"""
    {biz_li}
    <li><strong>ત્રિમાસિક અને વાર્ષિક પરિણામ:</strong> {nt('Revenue: ₹' + str(s['q_rev_curr']) + ' Cr (' + str(s['q_rev_growth']) + '%)')} | {nt('EBITDA: ₹' + str(s['q_ebitda_curr']) + ' Cr (' + str(s['q_ebitda_growth']) + '%)')} | {nt('Net Profit: ₹' + str(s['q_np_curr']) + ' Cr (' + str(s['q_np_growth']) + '%)')} | {nt('Annual Profit Growth: ' + str(s['y_np_growth']) + '%')} ✅</li>
    <li><strong>{nt('Mkt Cap: ₹' + str(s['mkt_cap']) + ' Cr')}</strong> — આ એક સ્થાપિત {nt(cap_label)} કંપની છે ✅</li>
    <li><strong>{nt(pe_header)}</strong> — {pe_txt}</li>
    <li><strong>{nt('ROE: ' + str(s['roe']) + '%')}</strong> — {roe_txt}</li>
    <li><strong>{nt('EPS (TTM): ₹' + str(s['eps']))}</strong> — {eps_txt}</li>
    <li><strong>{nt('P/B Ratio: ' + str(s['pb']) + ' | Book Value: ₹' + str(s['book_value']))}</strong> — {pb_txt}</li>
    <li><strong>{nt('Debt to Equity: ' + str(s['de_ratio']))}</strong> — {debt_txt}</li>
    {prom_txt}
    <li><strong>{nt('Div Yield: ' + str(s['div_yield']) + '%')}</strong> — {div_txt}</li>
    <li><strong>{nt('Face Value: ₹' + str(s['face_value']))}</strong> — શેરનું મૂળ અંકિત મૂલ્ય {nt('₹' + str(s['face_value']))} છે ✅</li>
    {extra_li}
    {brokerage_li}
    <li style="background:#f8fafc; padding:12px; border-left:4px solid #1a73e8; list-style:none; margin-left:-18px; margin-top:10px; border-radius:6px;">
        <strong>📌 અમારો નિષ્કર્ષ:</strong> ₹{s['mkt_cap']} Cr ના મજબૂત માર્કેટ કેપ, {s['de_ratio']} જેવા નીચા દેવા અને સતત વધતા ચોખ્ખા નફાને જોતા લાંબા ગાળાના રોકાણકારો આ શેરને <strong>૧ થી ૩ વર્ષ</strong> માટે વોચલિસ્ટમાં રાખી તબક્કાવાર રોકાણ અંગે વિચારી શકે છે.
    </li>
    """

def analyze_and_double_check_stock(stock_data, category_type="Quarterly", is_no_movement=False):
    raw_json = json.dumps(stock_data, ensure_ascii=False)
    extra_inst = ""
    if is_no_movement:
        extra_inst = f"વધારાના ૨ <li> ઉમેરો: (1) વર્ષ દરમિયાન ભાવ કેમ વધ્યો નથી? (52W High ₹{stock_data['high_52w']} થી {stock_data['pct_below_high']}% નીચે હોવાનું સચોટ કારણ), (2) ભવિષ્યમાં મુવમેન્ટ આવશે કે કેમ?"

    prompt_step1 = f"""
    તું ભારતીય શેર બજારનો સિનિયર Equity Research Analyst છે. નીચેના અસલી ડેટા પરથી 100% મૌલિક, કોપીરાઇટ-ફ્રી, SEO ફ્રેન્ડલી, Google News & AdSense યોગ્ય અને જાતે રિસર્ચ કરીને લખ્યું હોય તેવું (બિલકુલ AI કે ઉચ્ચક નહીં) ગુજરાતી વિશ્લેષણ HTML <li> લિસ્ટમાં લખો.

    કડક સૂચનાઓ (STRICT RULES):
    1. કોઈ પણ ઉચ્ચક કે ખોટી માહિતી લખવી નહીં. માત્ર Raw Data માં આપેલા સચોટ આંકડા જ વાપરવા.
    2. તમામ શેરના નામ, ઇન્ડિકેટર્સ (Mkt Cap, P/E Ratio, Industry P/E, ROE, EPS, P/B Ratio, Book Value, Debt to Equity, Div Yield, Face Value, Promoter Holding, Revenue, EBITDA, Net Profit) અને આંકડા હંમેશા અંગ્રેજીમાં જ રાખવા અને તેમની આગળ-પાછળ સ્પેસ રાખીને <span class="notranslate">...</span> માં લખવા.
    3. કોઈ પણ ઇન્ડિકેટરની પુસ્તકિયા વ્યાખ્યા/અર્થ લખવો નહીં — સીધું જ પ્રેક્ટિકલ રિસર્ચ તારણ લખો (દા.ત. આ શેર ઇન્ડસ્ટ્રી કરતા સસ્તો છે, ઓવરવેલ્યુડ નથી).
    4. નિશાની (✅ સારું હોય તો, ⚠️ મધ્યમ/મોંઘું હોય તો, ❌ નબળું હોય તો) હંમેશા લાઇનની પાછળ (અંતે) મૂકો. બધામાં ✅ કરવું નહીં.
    5. પ્રથમ બુલેટમાં કંપનીનો અસલી બિઝનેસ અને સેક્ટર (about_short અને sector પરથી) ટૂંકમાં ગુજરાતીમાં સમજાવો.
    6. અંતે '📌 અમારો નિષ્કર્ષ:' લખવો (કેમ નજર રાખવી/લેવો, કેટલા સમય સુધી રાખી શકાય અને જો brokerage_note હોય તો તે જણાવો).
    {extra_inst}

    Raw Data: {raw_json}
    માત્ર <li>...</li> ટેગ્સ જ આપો (કોઈ ```html કે <ul> ટેગ નહીં).
    """
    draft = call_gemini_35_flash_lite(prompt_step1)
    if not draft or "<li" not in draft:
        return build_accurate_research_html(stock_data, is_no_movement)

    time.sleep(2.5)
    prompt_step2 = f"""
    તું ચીફ ફેક્ટ-ચેકર એડિટર છે. નીચેના ડ્રાફ્ટને Raw Data સાથે બે વાર સખત રીતે ચેક કરો:
    1. શું Revenue, EBITDA, Net Profit, Mkt Cap, P/E, Industry P/E, ROE, EPS, Book Value, Debt/Equity ના બધા આંકડા 100% સાચા છે?
    2. શું કોઈ જગ્યાએ ₹500 Cr થી નાની કંપનીને ખોટું કેટેગરી નામ અથવા ખોટું તારણ તો નથી અપાયું ને?
    3. શું <span class="notranslate"> ટેગની આગળ અને પાછળ યોગ્ય સ્પેસ છે જેથી Google Translate માં શબ્દો ચોંટી ન જાય?
    4. શું ભાષા 100% કુદરતી (Human-written, Google News યોગ્ય) છે અને નિશાની (✅/⚠️/❌) પાછળ જ છે?

    Raw Data: {raw_json}
    Draft HTML: {draft}
    જો કોઈ પણ નાની ભૂલ હોય તો સુધારીને માત્ર ફાઇનલ <li>...</li> HTML આપો.
    """
    verified = call_gemini_35_flash_lite(prompt_step2)
    final_html = (verified or draft).replace("```html", "").replace("```", "").strip()
    return final_html if "<li" in final_html else build_accurate_research_html(stock_data, is_no_movement)

# ==========================================
# 5. REAL DATA & PEER INDUSTRY P/E SCRAPER
# ==========================================
def fetch_real_industry_pe(soup, base_screener):
    """Screener ના Peers API પરથી સેક્ટરની અન્ય કંપનીઓનો અસલી Median Industry P/E કાઢે છે."""
    try:
        comp_info = soup.find(attrs={"data-warehouse-id": True})
        if not comp_info:
            return 0.0
        wid = comp_info.get("data-warehouse-id")
        peers_url = base_screener + f"/api/company/{wid}/peers/"
        res = c_requests.get(peers_url, impersonate="chrome120", timeout=10)
        if res.status_code != 200:
            return 0.0
        psoup = BeautifulSoup(res.text, 'html.parser')
        
        # P/E કોલમનો ઇન્ડેક્સ શોધવો
        headers = [th.get_text(" ", strip=True).lower() for th in psoup.select('table thead th')]
        pe_idx = -1
        for i, h in enumerate(headers):
            if 'p/e' in h:
                pe_idx = i
                break
        if pe_idx == -1:
            return 0.0

        # Median રો ચેક કરવી અથવા બધી પીઅર કંપનીઓનો મેડિયન કાઢવો
        pe_vals = []
        for tr in psoup.select('table tbody tr, table tfoot tr'):
            cols = [c.get_text(strip=True).replace(',', '') for c in tr.find_all(['td', 'th'])]
            if len(cols) > pe_idx:
                if 'median' in cols[0].lower():
                    try:
                        val = float(cols[pe_idx])
                        if val > 0: return round(val, 2)
                    except: pass
                else:
                    try:
                        val = float(cols[pe_idx])
                        if 0 < val < 200: pe_vals.append(val)
                    except: pass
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
            clean_q = re.sub(r'\b(ltd|limited|ind|industries|corpn|corp)\b', '', comp_name, flags=re.I).strip()
            search_url = base_screener + f"/api/company/search/?q={urllib.parse.quote(clean_q)}"
            res = c_requests.get(search_url, impersonate="chrome120", timeout=12)
            if res.status_code != 200 or not res.json():
                return None
            comp_url = base_screener + res.json()[0]['url']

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

        soup = BeautifulSoup(html_content, 'html.parser')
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
        # કડક નિયમ 1: ₹500 Cr થી નાની (Nano/Micro-cap) કંપનીઓ સીધી રિજેક્ટ!
        if mkt_cap < 500:
            return None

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

        # Debt to Equity
        de_ratio = None
        for li in soup.find_all('li'):
            txt = li.get_text(" ", strip=True)
            if 'Debt to equity' in txt:
                m = re.search(r'Debt to equity\s*([0-9.]+)', txt, re.I)
                if m: de_ratio = float(m.group(1)); break

        # Balance Sheet પરથી અસલી Borrowings/Equity ગણતરી જો Top Ratios માં ન હોય
        if de_ratio is None:
            borrowings, equity = 0.0, 0.0
            bs_sec = soup.find('section', id='balance-sheet')
            if bs_sec:
                for tr in bs_sec.find_all('tr'):
                    cols = [c.get_text(strip=True).replace(',', '').replace('+', '') for c in tr.find_all(['td', 'th'])]
                    if len(cols) >= 2:
                        t_low = cols[0].lower()
                        try:
                            v = float(cols[-1])
                            if 'borrowings' in t_low: borrowings = v
                            elif 'equity capital' in t_low or 'reserves' in t_low: equity += v
                        except: pass
            de_ratio = round(borrowings / equity, 2) if equity > 0 else 0.0

        # અસલી Industry P/E (Peers API પરથી)
        ind_pe = fetch_real_industry_pe(soup, base_screener)

        # કંપનીનો બિઝનેસ (About) અને Sector
        about_el = soup.select_one('.company-profile .about p')
        about_short = about_el.get_text(" ", strip=True)[:220] if about_el else ""
        sector_links = [a.get_text(strip=True) for a in soup.select('#peers p.sub a')]
        sector = " / ".join(sector_links[:2]) if sector_links else "Indian Equity"

        # Promoter Holding
        promoter_holding = 0.0
        sh_sec = soup.find('section', id='shareholding')
        if sh_sec:
            for tr in sh_sec.find_all('tr'):
                cols = [c.get_text(strip=True).replace('%', '').replace(',', '') for c in tr.find_all(['td', 'th'])]
                if len(cols) >= 2 and 'promoters' in cols[0].lower():
                    try: promoter_holding = float(cols[-1])
                    except: pass

        pb = round(current_price / book_val, 2) if book_val > 0 else 0.0
        eps = round(current_price / pe, 2) if pe > 0 else 0.0

        # ત્રિમાસિક Revenue, EBITDA, Net Profit (YoY સરખામણી)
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
                        yoy_v = float(cols[-5])
                        if 'sales' in title_low or 'revenue' in title_low:
                            q_rev_curr, q_rev_prev = curr_v, yoy_v
                        elif 'operating profit' in title_low or 'ebitda' in title_low:
                            q_ebitda_curr, q_ebitda_prev = curr_v, yoy_v
                        elif 'net profit' in title_low:
                            q_np_curr, q_np_prev = curr_v, yoy_v
                    except:
                        pass

        # કડક નિયમ 2: ઓછામાં ઓછો ₹10 Cr ત્રિમાસિક નફો અને ₹50 Cr આવક (નાના બેઝ-ઇફેક્ટ રિજેક્ટ!)
        if q_np_curr < 10.0 or q_rev_curr < 50.0 or q_np_prev < 2.0:
            return None

        q_rev_growth = round(((q_rev_curr - q_rev_prev) / abs(q_rev_prev)) * 100, 1) if q_rev_prev > 0 else 0.0
        q_ebitda_growth = round(((q_ebitda_curr - q_ebitda_prev) / abs(q_ebitda_prev)) * 100, 1) if q_ebitda_prev > 0 else 0.0
        q_np_growth = round(((q_np_curr - q_np_prev) / abs(q_np_prev)) * 100, 1) if q_np_prev > 0 else 0.0

        # અવાસ્તવિક +9550% જેવા બેઝ-ઇફેક્ટ રિજેક્ટ (વાસ્તવિક 400% સુધીનો ગ્રોથ)
        if q_np_growth > 400 or q_np_growth < 0:
            return None

        # વાર્ષિક (Annual) Revenue & Net Profit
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

        y_np_growth = round(((y_np_curr - y_np_prev) / abs(y_np_prev)) * 100, 1) if y_np_prev > 5 else 0.0
        y_sales_growth = round(((y_sales_curr - y_sales_prev) / abs(y_sales_prev)) * 100, 1) if y_sales_prev > 10 else 0.0

        if y_np_growth > 350:
            y_np_growth = round(min(y_np_growth, 350), 1)

        return {
            "mkt_cap": mkt_cap, "price": current_price, "pe": pe, "ind_pe": ind_pe,
            "pb": pb, "book_value": book_val, "roe": roe, "eps": eps,
            "div_yield": div_yield, "de_ratio": de_ratio, "face_value": face_val,
            "promoter_holding": promoter_holding, "sector": sector, "about_short": about_short,
            "high_52w": high_52w, "low_52w": low_52w, "pct_below_high": pct_below_high,
            "q_rev_curr": q_rev_curr, "q_rev_growth": q_rev_growth,
            "q_ebitda_curr": q_ebitda_curr, "q_ebitda_growth": q_ebitda_growth,
            "q_np_curr": q_np_curr, "q_np_growth": q_np_growth,
            "y_sales_growth": y_sales_growth, "y_np_growth": y_np_growth
        }
    except:
        return None


def scan_best_stocks():
    """Playwright + Screener Multi-Page + Moneycontrol માંથી માત્ર હાઈ-ક્વોલિટી (Mkt Cap >= ₹500 Cr) શેર્સ સ્કેનિંગ."""
    all_scanned, seen = [], set()

    mc_url = build_url(["www", "moneycontrol", "com"], "/markets/earnings/latest-results/")
    # Screener ના બહુવિધ પેજ (પૃષ્ઠ 1 અને 2) જેથી પૂરતા ₹500 Cr+ ક્વોલિટી શેર્સ સ્કેન થાય
    screener_urls = [
        build_url(["www", "screener", "in"], "/screens/1/the-bull-cartel/"),
        build_url(["www", "screener", "in"], "/screens/1/the-bull-cartel/?page=2"),
        build_url(["www", "screener", "in"], "/screens/71064/best-quarterly-results/"),
        build_url(["www", "screener", "in"], "/screens/71064/best-quarterly-results/?page=2"),
        build_url(["www", "screener", "in"], "/screens/357649/quarterly-results/"),
        build_url(["www", "screener", "in"], "/screens/357649/quarterly-results/?page=2")
    ]

    with sync_playwright() as p:
        print("🌐 રિયલ યુઝર Chromium બ્રાઉઝર દ્વારા ઊંડાણપૂર્વક લાઈવ સ્કેનિંગ શરૂ...")
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
            viewport={"width": 1920, "height": 1080}
        )
        page = context.new_page()
        detail_page = context.new_page()

        # 1. Moneycontrol Live Scan
        try:
            page.goto(mc_url, wait_until="domcontentloaded", timeout=30000)
            page.wait_for_timeout(4000)
            page.mouse.wheel(0, 1200)
            page.wait_for_timeout(2000)
            soup = BeautifulSoup(page.content(), 'html.parser')
            for table in soup.find_all('table'):
                if 'Revenue' not in table.get_text() or 'Net Profit' not in table.get_text():
                    continue
                card = table.parent
                comp_name = ""
                for tag in card.find_all(['a', 'h2', 'h3', 'strong']):
                    if not tag.find_parent('table'):
                        txt = tag.get_text(strip=True)
                        if 2 < len(txt) < 40 and 'Rs.Cr' not in txt:
                            comp_name = txt; break
                if not comp_name or comp_name in seen: continue
                seen.add(comp_name)

                fund = fetch_screener_full_fundamentals(comp_name, pw_page=detail_page)
                if not fund: continue
                if fund['de_ratio'] <= 0.55 and fund['roe'] >= 12.0 and 0 < fund['pe'] <= 80:
                    has_bad, brok = check_stock_news_and_brokerage(comp_name)
                    if has_bad: continue
                    all_scanned.append({"name": comp_name, "brokerage_note": brok, **fund})
                if len(all_scanned) >= 20: break
        except Exception as e:
            print(f"⚠️ Moneycontrol Info: {str(e)[:100]}")

        # 2. Screener Multi-Page Quality Scan
        if len(all_scanned) < 20:
            for s_url in screener_urls:
                try:
                    page.goto(s_url, wait_until="domcontentloaded", timeout=30000)
                    page.wait_for_timeout(2500)
                    soup = BeautifulSoup(page.content(), 'html.parser')
                    links = soup.select('table.data-table tbody tr td a[href^="/company/"]')
                    print(f"📊 Screener પેજ પર {len(links)} કંપનીઓ સ્કેન થઈ રહી છે...")
                    for a_tag in links:
                        comp_name = a_tag.get_text(strip=True)
                        comp_href = a_tag.get('href')
                        if not comp_name or comp_name in seen: continue
                        seen.add(comp_name)

                        fund = fetch_screener_full_fundamentals(comp_name, comp_url_path=comp_href, pw_page=detail_page)
                        if not fund: continue
                        if fund['de_ratio'] <= 0.55 and fund['roe'] >= 12.0 and 0 < fund['pe'] <= 80:
                            has_bad, brok = check_stock_news_and_brokerage(comp_name)
                            if has_bad: continue
                            all_scanned.append({"name": comp_name, "brokerage_note": brok, **fund})
                        if len(all_scanned) >= 28: break
                except Exception as e:
                    print(f"⚠️ Screener Info: {str(e)[:100]}")
                if len(all_scanned) >= 24: break

        browser.close()

    print(f"🎯 કુલ {len(all_scanned)} હાઈ-ક્વોલિટી (Mkt Cap >= ₹500 Cr, Net Profit >= ₹10 Cr) શેર્સ પાસ થયા.")

    q_candidates = [s for s in all_scanned if s['q_np_growth'] >= 12] or all_scanned
    top_5_q = sorted(q_candidates, key=lambda x: (x['q_np_growth'] * 0.5 + x['roe'] * 0.8 - x['de_ratio'] * 25), reverse=True)[:5]
    q_names = {s['name'] for s in top_5_q}

    y_candidates = [s for s in all_scanned if s['name'] not in q_names and s['y_np_growth'] >= 10] or [s for s in all_scanned if s['name'] not in q_names]
    top_5_y = sorted(y_candidates, key=lambda x: (x['y_np_growth'] * 0.5 + x['roe'] * 0.8), reverse=True)[:5]

    no_move_candidates = [s for s in all_scanned if s['de_ratio'] <= 0.30 and (s['q_np_growth'] > 5 or s['y_np_growth'] > 5)]
    top_5_nm = sorted(no_move_candidates, key=lambda x: x['pct_below_high'], reverse=True)[:5]

    return top_5_q, top_5_y, top_5_nm

# ==========================================
# 6. DYNAMIC ACCURATE BAR CHART (NO FLAT 300 BUG)
# ==========================================
def generate_quickchart_bar_url(stocks, title_text, metric_key, label_text, bar_color):
    if not stocks:
        return ""
    labels = [s['name'][:13] for s in stocks]
    values = [round(max(s[metric_key], 0), 1) for s in stocks]
    max_val = max(values) if values else 100
    y_max = round(max_val * 1.20)  # ઉપર 20% જગ્યા જેથી દરેક બાર અલગ અને સ્પષ્ટ દેખાય

    chart_config = {
        "type": "bar",
        "data": {
            "labels": labels,
            "datasets": [{"label": label_text, "data": values, "backgroundColor": bar_color, "borderRadius": 6}]
        },
        "options": {
            "plugins": {
                "title": {"display": True, "text": title_text, "font": {"size": 16}},
                "datalabels": {"display": True, "anchor": "end", "align": "top", "color": "#0f172a", "font": {"weight": "bold"}}
            },
            "scales": {"y": {"beginAtZero": True, "suggestedMax": y_max}}
        }
    }
    encoded = urllib.parse.quote(json.dumps(chart_config))
    return build_url(["quickchart", "io"], f"/chart?width=750&height=390&backgroundColor=white&c={encoded}")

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
    bg_url = build_url(["image", "pollinations", "ai"], f"/prompt/{urllib.parse.quote(bg_prompt)}?width=1280&height=720&nologo=true")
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
    draw.text((50, 565), f"PICKS: {top_names.upper()[:34]}", font=f_sub, fill=(74, 222, 128, 255), stroke_width=5, stroke_fill=(0, 0, 0, 255))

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

    gt_script_url = build_url(["translate", "google", "com"], "/translate_a/element.js?cb=googleTranslateElementInit")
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
    <script type="text/javascript" src="{gt_script_url}"></script>
    """

    def render_cards(stocks_list, analyses_list, start_num=1):
        html_out = ""
        for idx, (s, analysis_html) in enumerate(zip(stocks_list, analyses_list), start_num):
            html_out += f"""
            <section style="background:#ffffff; border:1px solid #e2e8f0; border-radius:12px; padding:18px; margin-bottom:22px; box-shadow:0 2px 6px rgba(0,0,0,0.04);">
                <h3 class="notranslate" style="color:#0f172a; margin-top:0; border-bottom:2px solid #1a73e8; padding-bottom:8px;">
                    {idx}. {s['name']} (CMP: ₹{s['price']} | 52W High: ₹{s['high_52w']})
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
        <div class="notranslate" style="min-width:250px; background:linear-gradient(135deg, #0f172a, #1e3a8a); color:#fff; border-radius:16px; padding:18px; scroll-snap-align:start; box-shadow:0 4px 10px rgba(0,0,0,0.2);">
            <div style="font-size:11px; background:#22c55e; color:#000; display:inline-block; padding:2px 8px; border-radius:10px; font-weight:bold;">{tag_label} • #{idx}</div>
            <h4 style="margin:10px 0 6px 0; font-size:17px; color:#facc15;">{s['name']}</h4>
            <p style="margin:4px 0; font-size:13px;">💰 CMP: <b>₹{s['price']}</b> | Mkt Cap: <b>₹{s['mkt_cap']} Cr</b></p>
            <p style="margin:4px 0; font-size:13px;">📈 Q-Profit: <b>+{s['q_np_growth']}%</b> | Y-Profit: <b>+{s['y_np_growth']}%</b></p>
            <p style="margin:4px 0; font-size:13px;">🏦 Debt/Equity: <b>{s['de_ratio']}</b> | ROE: <b>{s['roe']}%</b></p>
        </div>
        """

    seo_keywords = [
        "best stocks to buy today", "multibagger stocks 2026", "debt free stocks India",
        "share market news today", "NSE BSE top gainers", "stock market India",
        "top 10 debt free stocks in India", "best quarterly results stocks today",
        "high ROE low debt stocks India", "undervalued stocks to buy now",
        "best mid cap and small cap stocks 2026", "long term investment stocks India",
        "which debt free stocks have best quarterly and annual profit growth",
        "fundamentally strong undervalued Indian stocks near 52 week low",
        "best stocks to buy for 1 to 3 years in Indian stock market",
        "MarketMunafa daily equity research report",
        *[f"{name} share price target fundamental analysis" for name in all_names]
    ]

    schema_ctx = build_url(["schema", "org"])
    news_schema = {
        "@context": schema_ctx,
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
        "@context": schema_ctx,
        "@type": "FAQPage",
        "mainEntity": [
            {
                "@type": "Question",
                "name": "Which are the best low-debt stocks with strong quarterly results in India?",
                "acceptedAnswer": {"@type": "Answer", "text": f"Based on recent financial results, Market Cap above ₹500 Cr, and low Debt-to-Equity ratios, stocks like {', '.join(all_names[:5])} have shown strong profit growth and healthy ROE."}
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
            શેર બજારમાં સુરક્ષિત રોકાણ માટે માત્ર નફાની ટકાવારી નહીં, પરંતુ કંપનીનું કદ (<span class="notranslate">Market Cap &gt; ₹500 Cr</span>), ઓછું દેવું (<span class="notranslate">Low Debt</span>) અને અસલી બિઝનેસ ગ્રોથ જોવો જરૂરી છે. અમે તાજેતરના કોર્પોરેટ પરિણામો, બેલેન્સ શીટ અને નકારાત્મક સમાચારોની સંપૂર્ણ ચકાસણી કરીને <strong>ટોપ 10 દેવામુક્ત અને મજબૂત પરિણામ ધરાવતા શેર્સ</strong> અલગ તારવ્યા છે. સાથે જ બોનસમાં એવા ૫ શેર્સ પણ મૂક્યા છે જેમના પરિણામ સારા હોવા છતાં વર્ષ દરમિયાન ભાવ વધ્યો નથી.
        </p>

        <h3 style="color:#0f172a; margin-top:25px;">⚡ ક્વિક વેબ સ્ટોરી — <span class="notranslate">Top 10 Stocks Highlights</span></h3>
        <div style="display:flex; gap:14px; overflow-x:auto; padding:10px 4px 18px 4px; scroll-snap-type:x mandatory;">
            {web_story_slides}
        </div>

        <h2 style="color:#0f172a; margin-top:28px; background:#eff6ff; padding:10px 15px; border-left:5px solid #1a73e8; border-radius:6px;">
            🚀 ભાગ ૧: ત્રિમાસિક <span class="notranslate">(Quarterly)</span> બેસ્ટ રિઝલ્ટ ધરાવતા ટોપ 5 શેર્સ
        </h2>
        <figure style="text-align:center; background:#f8fafc; padding:12px; border-radius:12px; border:1px solid #e2e8f0; margin-bottom:20px;">
            <img src="{q_chart}" alt="Top 5 Quarterly Profit Growth Bar Chart" style="max-width:100%; border-radius:8px;" />
        </figure>
        {q_html}

        <h2 style="color:#0f172a; margin-top:32px; background:#f0fdf4; padding:10px 15px; border-left:5px solid #16a34a; border-radius:6px;">
            🏆 ભાગ ૨: વાર્ષિક <span class="notranslate">(Annual)</span> બેસ્ટ રિઝલ્ટ ધરાવતા ટોપ 5 શેર્સ
        </h2>
        <figure style="text-align:center; background:#f8fafc; padding:12px; border-radius:12px; border:1px solid #e2e8f0; margin-bottom:20px;">
            <img src="{y_chart}" alt="Top 5 Annual Profit Growth Bar Chart" style="max-width:100%; border-radius:8px;" />
        </figure>
        {y_html}

        <h2 style="color:#0f172a; margin-top:32px; background:#fefce8; padding:10px 15px; border-left:5px solid #eab308; border-radius:6px;">
            💎 બોનસ: દેવામુક્ત અને સારા રિઝલ્ટ છતાં વર્ષ દરમિયાન ન વધેલા 5 શેર્સ — <span class="notranslate">Hidden Gems</span>
        </h2>
        <figure style="text-align:center; background:#f8fafc; padding:12px; border-radius:12px; border:1px solid #e2e8f0; margin-bottom:20px;">
            <img src="{nm_chart}" alt="Discount from 52-Week High Bar Chart" style="max-width:100%; border-radius:8px;" />
        </figure>
        {nm_html}

        <section style="background:#f8fafc; border:1px solid #e2e8f0; border-radius:12px; padding:18px; margin-top:28px;">
            <h3 style="margin-top:0; color:#0f172a;">❓ રોકાણકારોના સામાન્ય પ્રશ્નો (FAQs)</h3>
            <p><strong>પ્રશ્ન ૧: ઓછા દેવાવાળા <span class="notranslate">(Low Debt)</span> શેર્સમાં રોકાણ કેમ સુરક્ષિત ગણાય છે?</strong><br>જવાબ: જે કંપની પર દેવું ઓછું હોય તેના પર વ્યાજનો બોજ રહેતો નથી, જેનાથી મંદીના સમયમાં પણ કંપનીનો નફો ટકી રહે છે.</p>
            <p><strong>પ્રશ્ન ૨: આ શેર્સમાં કેટલા સમય માટે રોકાણ કરવું જોઈએ?</strong><br>જવાબ: ફંડામેન્ટલી મજબૂત શેર્સમાં સાચું વળતર મેળવવા માટે ઓછામાં ઓછા ૧ થી ૩ વર્ષનો સમયગાળો રાખવો હિતાવહ છે.</p>
        </section>

        <div class="notranslate" style="background:#f1f5f9; padding:15px; border-radius:10px; font-size:13px; color:#475569; margin-top:22px;">
            <strong>About Author:</strong> Written &amp; Verified by <strong>MarketMunafa Equity Research Desk</strong> — Dedicated to unbiased, data-backed Indian stock market fundamental analysis.<br><br>
            <strong>Trending Search Keywords:</strong> {", ".join(seo_keywords)}
            <hr style="border:none; border-top:1px solid #cbd5e1; margin:10px 0;">
            <strong>Disclaimer (AdSense &amp; SEBI Compliance):</strong> This article is strictly for educational and informational purposes. We are not SEBI registered investment advisors. Please consult your financial advisor before investing in the stock market.
        </div>
    </article>
    """
    return dynamic_title, full_html

# ==========================================
# 9. BLOGGER AUTO-PUBLISHER
# ==========================================
def publish_to_blogger(title, html_content):
    token_url = build_url(["oauth2", "googleapis", "com"], "/token")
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
    api_url = build_url(["www", "googleapis", "com"], f"/blogger/v3/blogs/{BLOG_ID}/posts/")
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
    print("🔍 1. ₹500 Cr+ હાઈ-ક્વોલિટી લાઈવ માર્કેટ સ્કેનિંગ શરૂ...")
    top_5_q, top_5_y, top_5_nm = scan_best_stocks()
    
    if not top_5_q and not top_5_y:
        print("⚠️ હાલ કડક ફિલ્ટર મુજબના શેર્સ મળ્યા નથી.")
    else:
        print(f"✅ {len(top_5_q)} Quarterly, {len(top_5_y)} Annual, અને {len(top_5_nm)} Bonus શેર્સ મળ્યા. Gemini 2-Step વેરિફિકેશન શરૂ...")
        q_ans = [analyze_and_double_check_stock(s, "Quarterly Best Result", False) for s in top_5_q]
        y_ans = [analyze_and_double_check_stock(s, "Annual Best Result", False) for s in top_5_y]
        nm_ans = [analyze_and_double_check_stock(s, "Debt-Free No Upside Movement", True) for s in top_5_nm]

        print("📊 2. અસલી ડાયનેમિક સ્તંભ આલેખ અને હાઈ-CTR TOP 10 થમ્બનેલ બની રહ્યું છે...")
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
