import streamlit as st
import re
import html
import datetime
import urllib.parse
import pandas as pd
import time
from concurrent.futures import ThreadPoolExecutor
from bs4 import BeautifulSoup
import requests
import google.generativeai as genai
from PIL import Image

st.set_page_config(page_title="ふるさと納税 返礼品企画・改善サポート", page_icon="🔍", layout="centered")

# --- APIキー・連携URL設定（すべてSecretsから安全に読み込み） ---
active_api_key = st.secrets.get("GEMINI_API_KEY", "").strip()
RAKUTEN_APP_ID = st.secrets.get("RAKUTEN_APP_ID", "").strip()
RAKUTEN_ACCESS_KEY = st.secrets.get("RAKUTEN_ACCESS_KEY", "").strip()
SCRAPINGANT_API_KEY = st.secrets.get("SCRAPINGANT_API_KEY", "").strip()
DEFAULT_GAS_URL = "https://script.google.com/a/macros/uproject.jp/s/AKfycby6Vdg2dTPIldJ2pl99M9NXiEjUKLCmTBOf72odGuscQDrt6zmyTXlFJCgSsE2AuQRvCQ/exec"

BROWSER_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Accept-Language": "ja,en-US;q=0.9,en;q=0.8"
}

# 漢字・表記ゆれで人気返礼品を取りこぼさないための関連語辞書
KEYWORD_SYNONYMS = {
    "米": ["お米", "精米", "玄米", "無洗米", "コシヒカリ", "こしひかり", "つや姫", "ななつぼし", "ひとめぼれ", "あきたこまち", "ゆめぴりか", "ヒノヒカリ", "新米", "ブレンド米"],
    "お米": ["米", "精米", "玄米", "無洗米", "コシヒカリ", "こしひかり", "つや姫", "ななつぼし", "ひとめぼれ", "あきたこまち", "ゆめぴりか", "新米"],
    "牛": ["牛肉", "和牛", "黒毛和牛", "ステーキ", "焼肉", "すき焼き", "しゃぶしゃぶ", "切り落とし", "牛タン"],
    "豚": ["豚肉", "ロース", "バラ", "切り落とし", "しゃぶしゃぶ", "とんかつ"],
    "鶏": ["鶏肉", "地鶏", "もも肉", "むね肉", "唐揚げ", "炭火焼"],
    "地鶏": ["鶏", "鶏肉", "炭火焼", "たたき", "もも肉"]
}

# --- デザイン・スタイル設定（ダークモードでも文字がくっきり見えるよう配色を固定） ---
st.markdown("""
<style>
    @import url('https://fonts.googleapis.com/css2?family=Zen+Kaku+Gothic+New:wght@400;500;700&display=swap');
    html, body, [class*="st-"], .stApp, .hero-title, .hero-subtitle, label, button, input, div, p, span:not([data-testid="stIconMaterial"]):not(.material-symbols-rounded) {
        font-family: 'Zen Kaku Gothic New', sans-serif !important;
    }
    [data-testid="stIconMaterial"], .material-symbols-rounded {
        font-family: "Material Symbols Rounded" !important;
    }
    .stApp {
        background-color: #fcece9;
        background-image: linear-gradient(rgba(252, 236, 233, 0.90), rgba(252, 236, 233, 0.90)), url("https://images.unsplash.com/photo-1610832958506-aa56368176cf?auto=format&fit=crop&w=1200&q=80");
        background-size: cover; background-position: center; background-attachment: fixed; color: #2c3e50;
    }
    .hero-card {
        background: #ffffff; border-radius: 18px; padding: 24px; box-shadow: 0 10px 30px rgba(184, 46, 62, 0.12); margin-bottom: 18px; border: 2px solid #f7d5cd; border-top: 6px solid #b82e3e;
    }
    .hero-title { font-size: 25px !important; font-weight: 700; color: #b82e3e; margin-bottom: 8px; }
    .hero-subtitle { font-size: 14px; color: #5a4b4e; line-height: 1.75; font-weight: 500; }
    .step-badge {
        display: inline-block; background: #b82e3e; color: #ffffff; font-size: 12px; font-weight: 700; padding: 2px 8px; border-radius: 12px; margin-right: 6px;
    }
    .guide-box {
        background: #fff9fa; border: 1px solid #f0d5d8; border-radius: 10px; padding: 14px 16px; font-size: 14px; color: #2c3e50; line-height: 1.8;
    }
    label, .stSelectbox label, .stTextInput label, .stRadio > label, div[data-testid="stFileUploader"] label {
        color: #b82e3e !important; font-weight: 700 !important; font-size: 16px !important;
    }
    div[role="radiogroup"] { gap: 10px !important; }
    div[role="radiogroup"] > label {
        background-color: #ffffff !important; border: 1.5px solid #e6b8be !important; border-radius: 10px !important; padding: 10px 16px !important; box-shadow: 0 2px 6px rgba(184, 46, 62, 0.08) !important;
    }
    div[role="radiogroup"] > label p { color: #2c3e50 !important; font-weight: 700 !important; font-size: 15px !important; }

    /* エクスパンダー（折りたたみ枠）の視認性確保 */
    div[data-testid="stExpander"] {
        background-color: #ffffff !important;
        border: 1.5px solid #e6b8be !important;
        border-radius: 12px !important;
        margin-bottom: 14px !important;
    }
    div[data-testid="stExpander"] summary p {
        color: #b82e3e !important;
        font-weight: 700 !important;
        font-size: 15px !important;
    }

    /* プライマリボタン（分析開始） */
    div.stButton > button[kind="primary"] {
        background: linear-gradient(90deg, #b82e3e 0%, #c83246 100%) !important; color: #ffffff !important; font-weight: 700 !important; font-size: 18px !important; border: none !important; border-radius: 30px !important; padding: 14px 30px !important; box-shadow: 0 6px 20px rgba(184, 46, 62, 0.35) !important;
    }
    div.stButton > button[kind="primary"] p { color: #ffffff !important; }

    /* セカンダリ・保存・リンク・Uploadボタン（ダークモード対策） */
    div.stButton > button[kind="secondary"],
    div.stDownloadButton > button,
    div.stLinkButton > a,
    section[data-testid="stFileUploaderDropzone"] button {
        background-color: #ffffff !important;
        color: #2c3e50 !important;
        border: 1.5px solid #e6b8be !important;
        border-radius: 12px !important;
        font-weight: 700 !important;
        white-space: nowrap !important;
        box-shadow: 0 2px 6px rgba(184, 46, 62, 0.08) !important;
    }
    div.stButton > button[kind="secondary"] p,
    div.stDownloadButton > button p,
    div.stLinkButton > a p,
    section[data-testid="stFileUploaderDropzone"] button span {
        color: #2c3e50 !important;
    }
    div.stButton > button[kind="secondary"]:hover,
    div.stDownloadButton > button:hover,
    div.stLinkButton > a:hover,
    section[data-testid="stFileUploaderDropzone"] button:hover {
        background-color: #fff5f6 !important;
        border-color: #b82e3e !important;
        color: #b82e3e !important;
    }

    /* タブ（非選択時でも文字がくっきり見えるよう固定） */
    button[data-baseweb="tab"] {
        background-color: rgba(255, 255, 255, 0.75) !important;
        border-radius: 10px 10px 0 0 !important;
        padding: 8px 18px !important;
        margin-right: 6px !important;
    }
    button[data-baseweb="tab"] p {
        color: #5a4b4e !important;
        font-weight: 700 !important;
        font-size: 15px !important;
    }
    button[data-baseweb="tab"][aria-selected="true"] {
        background-color: #ffffff !important;
        border-bottom: 3px solid #b82e3e !important;
    }
    button[data-baseweb="tab"][aria-selected="true"] p {
        color: #b82e3e !important;
    }

    .metric-box {
        background: #ffffff; border-radius: 12px; padding: 14px; text-align: center; border: 1.5px solid #f7d5cd; box-shadow: 0 4px 10px rgba(184, 46, 62, 0.06);
    }
    .metric-label { font-size: 12px; color: #5a4b4e; font-weight: 700; }
    .metric-val { font-size: 20px; color: #b82e3e; font-weight: 700; margin-top: 4px; }
    .report-card {
        background: #ffffff !important; border-radius: 16px !important; padding: 28px !important; border: 2px solid #f7c5cc !important; margin-top: 15px !important; overflow-x: auto !important; line-height: 1.8 !important; font-size: 15px !important; color: #2c3e50 !important;
    }
    .report-card h2 {
        color: #b82e3e; background: #fff5f6; border-left: 5px solid #b82e3e; padding: 10px 14px; border-radius: 6px; margin-top: 28px; margin-bottom: 14px; font-size: 19px; font-weight: 700;
    }
    .report-card h2:first-child { margin-top: 0; }
    .report-card h3 { color: #8c2230; font-size: 16px; margin-top: 16px; margin-bottom: 8px; font-weight: 700; }
    .report-card ul, .report-card ol { padding-left: 22px; margin-bottom: 14px; }
    .report-card li { margin-bottom: 8px; }
    .report-card table { width: 100%; border-collapse: collapse; margin: 16px 0; font-size: 14px; }
    .report-card th { background-color: #b82e3e; color: #ffffff; padding: 10px 12px; text-align: left; border: 1px solid #e6b8be; white-space: nowrap; }
    .report-card td { padding: 10px 12px; border: 1px solid #f0d5d8; vertical-align: top; }
    .report-card td.col-title { min-width: 220px; }
    .report-card td.col-num { white-space: nowrap; text-align: right; }
    .report-card td.col-rank { white-space: nowrap; text-align: center; font-weight: 700; }
    .report-card tr:nth-child(even) td { background-color: #fff9fa; }
    .report-card a { color: #b82e3e; font-weight: 700; text-decoration: underline; }
    .rank-note { font-size: 13px; color: #5a4b4e; margin-bottom: 10px; background: #fff9fa; padding: 8px 12px; border-radius: 6px; border: 1px solid #f0d5d8; }
    mark { background-color: #fff3cd; padding: 2px 6px; border-radius: 4px; color: #856404; font-weight: bold; }
</style>
<div class="hero-card">
    <div class="hero-title">🔍 ふるさと納税 返礼品企画・改善サポート</div>
    <div class="hero-subtitle">
        主要ポータルサイトで人気を集めている返礼品（レビュー数・感想数上位）を自動で調査し、<b>総務省の募集適正基準に配慮した改善レポート</b>を作成します。<br>
        庁内での新返礼品企画や、地域の事業者様への分かりやすいアドバイス資料としてそのままご活用いただけます。
    </div>
</div>
""", unsafe_allow_html=True)

# --- はじめての方へ（かんたん使い方ガイド） ---
with st.expander("📖 はじめての方へ（かんたん3ステップの使い方）", expanded=False):
    st.markdown("""
    <div class="guide-box">
        <p><span class="step-badge">STEP 1</span><b>サイトと品目を選ぶ</b><br>
        調査したいポータルサイト（楽天・ふるさとチョイス・さとふる・ふるなび）を選び、調べたい品目名（例：米、うなぎ、みかん）を入力します。</p>
        <p><span class="step-badge">STEP 2</span><b>分析ボタンを押す（約30秒）</b><br>
        下の赤いボタンを押すだけで、人気上位5件のデータと改善レポートが自動で作成されます。<br>
        ※特定の返礼品を診断したい場合や、想定寄付額が決まっている場合は「任意項目」も入力できます。</p>
        <p><span class="step-badge">STEP 3</span><b>資料として保存・共有する</b><br>
        作成されたレポートは「HTMLで保存（印刷・PDF化用）」から保存して庁内会議や事業者様への説明資料にそのままお使いいただけます。</p>
    </div>
    """, unsafe_allow_html=True)

def safe_int(val, default=0):
    try:
        if val is None:
            return default
        return int(float(str(val).replace(',', '').strip()))
    except Exception:
        return default

def safe_float(val, default=0.0):
    try:
        if val is None:
            return default
        return float(str(val).replace(',', '').strip())
    except Exception:
        return default

def safe_decode_response(res):
    try:
        return res.content.decode('utf-8')
    except UnicodeDecodeError:
        res.encoding = res.apparent_encoding or 'shift_jis'
        return res.text

def expand_keyword_tokens(keyword):
    """検索キーワードに関連語を加えて、人気銘柄の取りこぼしを防ぐ"""
    base_tokens = [w for w in re.split(r'[\s ]+', keyword.strip()) if w]
    expanded = list(base_tokens)
    for tok in base_tokens:
        if tok in KEYWORD_SYNONYMS:
            expanded.extend(KEYWORD_SYNONYMS[tok])
    return list(dict.fromkeys(expanded))

def is_pr_or_ad_item(raw_href, a_tag, parent_card, title):
    """PR枠・広告枠（楽天RPPや各ポータルのスポンサー枠）を判定して除外する"""
    href_lower = (raw_href or "").lower()
    ad_url_patterns = [
        "rd.rakuten.co.jp", "r.rakuten.co.jp", "ias.rakuten.co.jp",
        "rpp", "ad_type=", "sponsored", "promotion", "is_pr=", "pr_flg="
    ]
    if any(p in href_lower for p in ad_url_patterns):
        return True

    if re.search(r'(^|[\s\[\【\(（])(PR|広告|スポンサー)([\s\]\】\)）]|$)', title, re.IGNORECASE):
        return True

    if parent_card:
        card_classes = " ".join(parent_card.get("class", [])).lower()
        if any(k in card_classes for k in ["rpp", "sponsor", "pr-item", "ad-item", "promotion", "cpc"]):
            return True
        if parent_card.get("data-rpp") or parent_card.get("data-ad") or parent_card.get("data-pr"):
            return True

        for badge in parent_card.find_all(['span', 'div', 'p', 'em', 'i', 'label']):
            b_text = badge.get_text(strip=True)
            if b_text in ["PR", "【PR】", "[PR]", "広告", "スポンサー", "プロモーション", "PR枠"]:
                return True
            b_cls = " ".join(badge.get("class", [])).lower()
            if any(k in b_cls for k in ["pr-badge", "ad-badge", "rpp", "sponsor"]):
                return True

    return False

@st.cache_data(ttl=600, show_spinner=False)
def scrape_target_page(url):
    if not url or not url.startswith("http"):
        return None
    modes = ["direct", "scrapingant"] if SCRAPINGANT_API_KEY else ["direct"]
    for mode in modes:
        try:
            if mode == "direct":
                res = requests.get(url, headers=BROWSER_HEADERS, timeout=8)
            else:
                res = requests.get(
                    "https://api.scrapingant.com/v2/general",
                    params={'x-api-key': SCRAPINGANT_API_KEY, 'url': url, 'proxy_country': 'JP', 'browser': 'false'},
                    timeout=15
                )
            if res.status_code == 200:
                soup = BeautifulSoup(safe_decode_response(res), 'html.parser')
                title = soup.title.text.strip() if soup.title else ""
                if title and len(title) > 3:
                    meta = soup.find('meta', {'name': 'description'}) or soup.find('meta', {'property': 'og:description'})
                    desc = meta.get('content', '').strip() if meta else ""
                    return {"url": url, "title": title, "description": desc[:250]}
        except Exception:
            pass
    return {"url": url, "title": "指定の返礼品", "description": "詳細はリンク先を参照"}

def parse_rating_from_html(html_txt):
    """詳細ページHTMLから評価（1.0〜5.0）とレビュー数を抽出する"""
    score, count = 0.0, 0
    m_json_score = re.search(r'"ratingValue"\s*:\s*"?([1-5](?:\.\d{1,2})?)"?', html_txt)
    if m_json_score:
        val = safe_float(m_json_score.group(1), 0.0)
        if 1.0 <= val <= 5.0:
            score = val

    m_json_cnt = re.search(r'"(?:reviewCount|ratingCount)"\s*:\s*"?([0-9,]+)"?', html_txt)
    if m_json_cnt:
        count = safe_int(m_json_cnt.group(1), 0)

    if score > 0.0:
        return score, count

    soup = BeautifulSoup(html_txt, 'html.parser')
    for el in soup.find_all(['span', 'div', 'p', 'i']):
        cls_str = " ".join(el.get("class", [])).lower()
        if any(k in cls_str for k in ["star", "rate", "rating", "review"]):
            style = el.get("style", "")
            m_w = re.search(r'width\s*:\s*([0-9.]+)\s*%', style)
            if m_w:
                pct = safe_float(m_w.group(1), 0.0)
                if 20.0 <= pct <= 100.0:
                    score = round(pct / 20.0, 1)
                    break
            m_c = re.search(r'(?:star|rate|rating)[-_]?([1-5])[-_]?([0-9])', cls_str)
            if m_c:
                val = safe_float(f"{m_c.group(1)}.{m_c.group(2)}", 0.0)
                if 1.0 <= val <= 5.0:
                    score = val
                    break

    if score == 0.0:
        page_txt = soup.get_text(" ", strip=True)
        m_pair = re.search(r'([1-5]\.[0-9])\s*[\(（]\s*([0-9,]+)\s*件?\s*[\)）]', page_txt)
        if m_pair:
            val = safe_float(m_pair.group(1), 0.0)
            if 1.0 <= val <= 5.0:
                score = val
                if count == 0:
                    count = safe_int(m_pair.group(2), 0)

    return score, count

def fetch_detail_rating(item):
    """検索結果で評価が0.0だった商品の詳細ページから評価を補完"""
    if item.get('レビュー評価', 0.0) > 0.0 and item.get('レビュー数', 0) > 0:
        return item
    url = item.get('商品URL', '')
    if not url or not url.startswith('http'):
        return item

    modes = ["direct", "scrapingant"] if SCRAPINGANT_API_KEY else ["direct"]
    for mode in modes:
        try:
            if mode == "direct":
                res = requests.get(url, headers=BROWSER_HEADERS, timeout=7)
            else:
                res = requests.get(
                    "https://api.scrapingant.com/v2/general",
                    params={'x-api-key': SCRAPINGANT_API_KEY, 'url': url, 'proxy_country': 'JP', 'browser': 'false'},
                    timeout=15
                )
            if res.status_code == 200:
                score, count = parse_rating_from_html(safe_decode_response(res))
                if score > 0.0 and item.get('レビュー評価', 0.0) == 0.0:
                    item['レビュー評価'] = score
                if count > 0 and item.get('レビュー数', 0) == 0:
                    item['レビュー数'] = count
                if item.get('レビュー評価', 0.0) > 0.0:
                    break
        except Exception:
            pass
    return item

def enrich_items_with_detail_scores(items):
    """評価が0.0の商品がある場合のみ、最大5件を並列で詳細ページ補完する"""
    if not items:
        return items
    needs_enrich = any(it.get('レビュー評価', 0.0) == 0.0 for it in items)
    if not needs_enrich:
        return items
    with ThreadPoolExecutor(max_workers=5) as ex:
        return list(ex.map(fetch_detail_rating, items))

def find_product_card(a_tag):
    """商品リンクから、価格（円）を含む最小の商品カード要素を特定する"""
    curr = a_tag
    for _ in range(5):
        parent = curr.find_parent(['li', 'article', 'div'])
        if not parent:
            break
        txt = parent.get_text(" ", strip=True)
        if re.search(r'[0-9,]+\s*円', txt) and len(txt) < 1200:
            return parent
        curr = parent
    return a_tag.find_parent(['li', 'article', 'div'])

def extract_title_from_element(a_tag, parent_card):
    title = re.sub(r'\s+', ' ', a_tag.get_text(" ", strip=True))
    if len(title) >= 8:
        return title
    t_attr = (a_tag.get('title') or '').strip()
    if len(t_attr) >= 8:
        return t_attr
    img = a_tag.find('img')
    if img:
        alt_text = (img.get('alt') or '').strip()
        if len(alt_text) >= 8:
            return alt_text
    if parent_card:
        for tag in parent_card.find_all(['h2', 'h3', 'h4', 'p', 'span', 'div'], class_=re.compile(r'title|name|ItemName|product', re.I)):
            txt = re.sub(r'\s+', ' ', tag.get_text(" ", strip=True))
            if len(txt) >= 8:
                return txt
        for heading in parent_card.find_all(['h2', 'h3', 'h4']):
            txt = re.sub(r'\s+', ' ', heading.get_text(" ", strip=True))
            if len(txt) >= 8:
                return txt
        p_img = parent_card.find('img')
        if p_img:
            alt_text = (p_img.get('alt') or '').strip()
            if len(alt_text) >= 8:
                return alt_text
    return title

def extract_metrics_from_card(card_text, parent_card=None):
    """商品カードテキストから寄付額・感想/レビュー件数・評価を精度高く抽出する"""
    price_m = re.search(r'([0-9,]+)\s*円', card_text)
    price = safe_int(price_m.group(1), 10000) if price_m else 10000

    rev_score = 0.0
    score_m = re.search(r'(?:★|評価|レビュー)?\s*(?<![0-9.])([1-5]\.[0-9]{1,2})(?![0-9.])', card_text)
    if score_m:
        val = safe_float(score_m.group(1), 0.0)
        if 1.0 <= val <= 5.0:
            rev_score = val

    if rev_score == 0.0 and parent_card:
        for el in parent_card.find_all(['img', 'span', 'div']):
            attr_str = f"{el.get('alt', '')} {el.get('aria-label', '')}"
            m_attr = re.search(r'([1-5]\.[0-9])', attr_str)
            if m_attr:
                val = safe_float(m_attr.group(1), 0.0)
                if 1.0 <= val <= 5.0:
                    rev_score = val
                    break
            cls_str = " ".join(el.get("class", [])).lower()
            if any(k in cls_str for k in ["star", "rate", "rating"]):
                m_w = re.search(r'width\s*:\s*([0-9.]+)\s*%', el.get("style", ""))
                if m_w:
                    pct = safe_float(m_w.group(1), 0.0)
                    if 20.0 <= pct <= 100.0:
                        rev_score = round(pct / 20.0, 1)
                        break

    rev_count = 0
    rev_patterns = [
        r'(?:感想|コメント|レビュー|口コミ|評価)[^\d]{0,8}([0-9,]+)\s*件?',
        r'([0-9,]+)\s*件',
        r'[1-5]\.[0-9]{1,2}\s*[\(（]\s*([0-9,]+)\s*[\)）]',
        r'[\(（]\s*([0-9,]+)\s*[\)）]'
    ]
    for pat in rev_patterns:
        m = re.search(pat, card_text)
        if m:
            c = safe_int(m.group(1), 0)
            if 0 < c < 1000000:
                rev_count = c
                break

    return price, rev_count, rev_score

def parse_portal_html(html_text, keyword, base_url, link_pattern, sort_by_count=True):
    soup = BeautifulSoup(html_text, 'html.parser')

    for noise in soup.find_all(['header', 'footer', 'nav', 'aside']):
        noise.decompose()

    kw_tokens = expand_keyword_tokens(keyword)
    strict_items = []
    seen_urls = set()

    collect_limit = 20 if sort_by_count else 5

    for a in soup.find_all('a', href=re.compile(link_pattern, re.IGNORECASE)):
        raw_href = a.get('href', '')
        full_href = urllib.parse.urljoin(base_url, raw_href)
        if 'satofull.jp' in base_url and 'product_id=' in full_href.lower():
            m_pid = re.search(r'product_id=\d+', full_href, re.IGNORECASE)
            href = f"https://www.satofull.jp/products/detail.php?{m_pid.group(0)}" if m_pid else full_href.split('&')[0]
        elif 'furunavi.jp' in base_url and 'pid=' in full_href.lower():
            m_pid = re.search(r'pid=\d+', full_href, re.IGNORECASE)
            href = f"https://furunavi.jp/product_detail.aspx?{m_pid.group(0)}" if m_pid else full_href.split('&')[0]
        else:
            href = full_href.split('?')[0]

        if href in seen_urls:
            continue

        parent = find_product_card(a)
        title = extract_title_from_element(a, parent)
        if len(title) < 6:
            continue

        if is_pr_or_ad_item(raw_href, a, parent, title):
            continue

        if kw_tokens and not any(tok in title for tok in kw_tokens):
            continue

        card_text = parent.get_text(" ", strip=True) if parent else title
        price, rev_count, rev_score = extract_metrics_from_card(card_text, parent)

        seen_urls.add(href)
        strict_items.append({
            'オーガニック順位': 0, '商品名': title[:120], '商品名文字数': len(title),
            '寄付金額': price, 'レビュー数': rev_count, 'レビュー評価': rev_score,
            '商品URL': href
        })

        if len(strict_items) >= collect_limit:
            break

    final_items = strict_items[:]
    if sort_by_count:
        final_items.sort(key=lambda x: x['レビュー数'], reverse=True)
        final_items = final_items[:5]

    for idx, it in enumerate(final_items, 1):
        it['オーガニック順位'] = idx

    return final_items

def build_top_items_html(df, portal, keyword):
    """列ズレ・書き間違いをゼロにするため、Python側で『1. 実際の上位商品の特徴』のHTML表を正確に生成する"""
    metric_name = "感想数" if portal == "ふるさとチョイス" else "レビュー数"
    criteria = f"{portal}の検索結果から{metric_name}が多い順に上位を抽出（広告枠を除く）"

    rows_html = []
    for _, r in df.iterrows():
        title_esc = html.escape(str(r['商品名']))
        url_esc = html.escape(str(r['商品URL']), quote=True)
        score_str = f"{r['レビュー評価']:.1f}" if r['レビュー評価'] > 0 else "—"
        rows_html.append(
            f"<tr>"
            f"<td class='col-rank'>{r['オーガニック順位']}位</td>"
            f"<td class='col-title'><a href='{url_esc}' target='_blank' rel='noopener noreferrer'>{title_esc}</a></td>"
            f"<td class='col-num'>{int(r['寄付金額']):,}円</td>"
            f"<td class='col-num'>{int(r['レビュー数']):,}件</td>"
            f"<td class='col-num'>{score_str}</td>"
            f"</tr>"
        )

    return (
        f"<h2>1. 人気の返礼品一覧（上位{len(df)}件）</h2>\n"
        f"<div class='rank-note'>📌 抽出基準：{criteria}（品目：「{html.escape(keyword)}」）</div>\n"
        f"<table><thead><tr>"
        f"<th>順位</th><th>返礼品名</th><th>寄付額</th><th>{metric_name}</th><th>評価</th>"
        f"</tr></thead><tbody>\n"
        + "\n".join(rows_html)
        + "\n</tbody></table>\n"
    )

@st.cache_data(ttl=300, show_spinner=False)
def get_market_real_data(portal, keyword, app_id, access_key):
    items, source_note = [], ""
    debug_logs = []
    q = urllib.parse.quote(keyword)
    q_furusato = urllib.parse.quote(f"ふるさと納税 {keyword}")
    is_choice = (portal == "ふるさとチョイス")
    count_label = "感想数順" if is_choice else "レビュー数順"

    # 1. 楽天公式API（レビュー件数が多い順）
    if portal == "楽天ふるさと納税" and app_id:
        api_attempts = [
            ("https://app.rakuten.co.jp/services/api/IchibaItem/Search/20220601", {"applicationId": app_id, "keyword": f"ふるさと納税 {keyword}", "hits": 20, "sort": "-reviewCount"}, {})
        ]
        if access_key:
            api_attempts.append(
                ("https://openapi.rakuten.co.jp/ichibams/api/IchibaItem/Search/20220601", {"applicationId": app_id, "accessKey": access_key, "keyword": f"ふるさと納税 {keyword}", "hits": 20, "sort": "-reviewCount"}, {"Authorization": f"Bearer {access_key}"})
            )
        for ep, params, headers in api_attempts:
            if items:
                break
            try:
                res = requests.get(ep, params=params, headers=headers, timeout=8)
                if res.status_code == 200:
                    data = res.json()
                    raw_api_items = []
                    for item_data in data.get("Items", []):
                        item = item_data.get("Item", item_data)
                        t = str(item.get("itemName", "")).strip()
                        u = str(item.get("itemUrl", "")).strip()
                        if not t or not u:
                            continue
                        if is_pr_or_ad_item(u, None, None, t):
                            continue
                        raw_api_items.append({
                            'オーガニック順位': 0, '商品名': t[:120], '商品名文字数': len(t),
                            '寄付金額': safe_int(item.get("itemPrice"), 10000),
                            'レビュー数': safe_int(item.get("reviewCount"), 0),
                            'レビュー評価': safe_float(item.get("reviewAverage"), 0.0),
                            '商品URL': u
                        })
                    raw_api_items.sort(key=lambda x: x['レビュー数'], reverse=True)
                    items = raw_api_items[:5]
                    for idx, it in enumerate(items, 1):
                        it['オーガニック順位'] = idx
                    if items:
                        source_note = "楽天公式データ（レビュー数順）"
                    else:
                        debug_logs.append("楽天API: HTTP 200 だが該当商品0件")
                else:
                    debug_logs.append(f"楽天API: HTTP {res.status_code} ({res.text[:100]})")
            except Exception as e:
                debug_logs.append(f"楽天API 例外: {str(e)[:120]}")

    portal_configs = {
        "楽天ふるさと納税": (f"https://search.rakuten.co.jp/search/mall/{q_furusato}/?s=5", "https://search.rakuten.co.jp/", r'https://item\.rakuten\.co\.jp/[^/]+/[^/]+', 'false', None, True),
        "ふるさとチョイス": (f"https://www.furusato-tax.jp/search?q={q}", "https://www.furusato-tax.jp/", r'/product/detail/\d+/\d+', 'true', 'a[href*="/product/detail/"]', True),
        "さとふる": (f"https://www.satofull.jp/products/list.php?q={q}", "https://www.satofull.jp/", r'/products/detail\.php.*product_id=\d+', 'true', 'a[href*="product_id="]', True),
        "ふるなび": (f"https://furunavi.jp/Product/Search?keyword={q}&order=3", "https://furunavi.jp/", r'product_detail\.aspx.*pid=\d+', 'true', 'a[href*="pid="]', False)
    }
    search_url, base_url, link_pattern, use_browser, wait_selector, allow_direct = portal_configs.get(portal, portal_configs["楽天ふるさと納税"])

    # 2. 直接アクセス
    if len(items) < 3 and allow_direct:
        try:
            res = requests.get(search_url, headers=BROWSER_HEADERS, timeout=10)
            if res.status_code == 200:
                html_txt = safe_decode_response(res)
                parsed = parse_portal_html(html_txt, keyword, base_url, link_pattern, sort_by_count=True)
                if len(parsed) >= 3:
                    items = parsed
                    source_note = f"{portal}（{count_label}）"
                else:
                    debug_logs.append(f"直接アクセス: HTTP 200 / HTMLサイズ={len(html_txt):,}文字 / 抽出商品数={len(parsed)}件")
            else:
                debug_logs.append(f"直接アクセス: HTTP {res.status_code}（アクセス制限の可能性）")
        except Exception as e:
            debug_logs.append(f"直接アクセス 例外: {str(e)[:120]}")

    # 3. ScrapingAnt
    if len(items) < 3:
        if not SCRAPINGANT_API_KEY:
            debug_logs.append("ScrapingAnt: Secretsに SCRAPINGANT_API_KEY が未設定のためスキップしました")
        else:
            attempts = [wait_selector, None] if (wait_selector and use_browser == 'true') else [None]
            for idx, selector in enumerate(attempts, 1):
                try:
                    params = {
                        'x-api-key': SCRAPINGANT_API_KEY,
                        'url': search_url,
                        'proxy_country': 'JP',
                        'browser': use_browser
                    }
                    if selector:
                        params['wait_for_selector'] = selector

                    res = requests.get("https://api.scrapingant.com/v2/general", params=params, timeout=35)
                    if res.status_code == 200:
                        html_txt = safe_decode_response(res)
                        parsed = parse_portal_html(html_txt, keyword, base_url, link_pattern, sort_by_count=True)
                        if parsed:
                            items = parsed
                            source_note = f"{portal}（{count_label}）"
                            break
                        else:
                            debug_logs.append(f"ScrapingAnt({idx}回目): HTTP 200 / HTMLサイズ={len(html_txt):,}文字 / 抽出商品数=0件")
                    else:
                        debug_logs.append(f"ScrapingAnt({idx}回目): HTTP {res.status_code} ({res.text[:120]})")
                except Exception as e:
                    debug_logs.append(f"ScrapingAnt({idx}回目) 例外: {str(e)[:120]}")

    # 4. 評価が0.0の商品があれば詳細ページから並列補完
    if items:
        items = enrich_items_with_detail_scores(items)

    return items, source_note, search_url, debug_logs

@st.cache_data(ttl=3600, show_spinner=False)
def get_candidate_models(api_key, deep_mode=False):
    genai.configure(api_key=api_key)
    candidates = []
    try:
        available = [m.name for m in genai.list_models() if 'generateContent' in m.supported_generation_methods]
        available.sort(reverse=True)
        primary_key = 'pro' if deep_mode else 'flash'
        for m in available:
            ml = m.lower()
            if primary_key in ml and 'thinking' not in ml and '1.5' not in ml:
                candidates.append(m)
        for m in available:
            ml = m.lower()
            if m not in candidates and '1.5' not in ml:
                candidates.append(m)
    except Exception:
        pass
    if not candidates:
        candidates = ['models/gemini-2.5-pro', 'models/gemini-2.5-flash'] if deep_mode else ['models/gemini-2.5-flash', 'models/gemini-2.0-flash']
    return candidates

def clean_ai_html(raw_text):
    text = re.sub(r"```[a-zA-Z]*", "", raw_text).replace("```", "")
    matches = list(re.finditer(r"<h2[^>]*>\s*2[\.．]", text, re.IGNORECASE))
    if matches:
        text = text[matches[-1].start():]
    else:
        m = re.search(r"<h2\b[^>]*>", text, re.IGNORECASE)
        if m:
            text = text[m.start():]
    return "\n".join([line.strip() for line in text.split('\n') if line.strip() != ""])

# --- 基本入力エリア（必須の2項目だけを表示して迷わせない） ---
portal_name = st.selectbox("1. 調査したいポータルサイトを選ぶ（必須）", ["楽天ふるさと納税", "ふるさとチョイス", "さとふる", "ふるなび"])
search_keyword = st.text_input("2. 調べたい返礼品の品目・キーワードを入力（必須）", value="米", placeholder="例：米、ハンバーグ、シャインマスカット、うなぎ")

# --- 詳細診断エリア（任意項目は折りたたみに収納） ---
with st.expander("➕ さらに詳しく診断したい場合（任意：想定寄付額・個別URL・写真診断）", expanded=False):
    st.caption("※すべて空欄のままでも分析できます。条件を入れると、より自自治体の実情に合った提案になります。")
    planned_spec = st.text_input("・自自治体の想定寄付額・内容量", value="", placeholder="例：15,000円 / 5kg、20,000円 / 定期便3回 など")
    target_url = st.text_input("・改善したい既存の返礼品ページURL", value="", placeholder="https://...")
    uploaded_files = st.file_uploader("・診断したい返礼品の写真（最大10枚まで）", type=["jpg", "jpeg", "png"], accept_multiple_files=True)

analysis_mode = st.radio(
    "3. レポートの詳しさを選ぶ",
    [
        "⚡ 標準モード（普段の調査向け・約20〜40秒）",
        "🧠 じっくり詳細モード（会議資料・新規企画向け・約1〜2分）"
    ]
)

uploaded_images = []
if uploaded_files:
    st.markdown("<b style='color:#b82e3e;'>📷 登録された診断用の写真:</b>", unsafe_allow_html=True)
    cols = st.columns(min(len(uploaded_files), 5))
    for idx, file in enumerate(uploaded_files[:10]):
        try:
            img = Image.open(file)
            img.verify()
            img = Image.open(file)
            uploaded_images.append(img)
            with cols[idx % 5]:
                st.image(img, caption=f"写真 {idx+1}", use_container_width=True)
        except Exception:
            st.warning(f"⚠️ {file.name} は破損しているか未対応の形式です。")

# --- 実行＆最新データ更新ボタン ---
col_run, col_clear = st.columns([3.2, 1.3])
with col_run:
    run_clicked = st.button("🔍 人気返礼品の傾向を分析する", type="primary", use_container_width=True)
with col_clear:
    if st.button("🔄 最新データに更新", help="一時保存データを消去し、ポータルサイトから最新の情報を再取得します", use_container_width=True):
        st.cache_data.clear()
        st.toast("最新データを再取得できる状態にしました！", icon="✅")

if run_clicked:
    if not active_api_key:
        st.error("🚨 システム設定（GEMINI_API_KEY）が未登録です。管理者にお問い合わせください。")
        st.stop()

    with st.spinner(f"1/2 {portal_name} から人気の返礼品データを取得しています..."):
        with ThreadPoolExecutor(max_workers=2) as executor:
            f_market = executor.submit(get_market_real_data, portal_name, search_keyword, RAKUTEN_APP_ID, RAKUTEN_ACCESS_KEY)
            f_target = executor.submit(scrape_target_page, target_url.strip())
            items, data_source, fallback_search_url, debug_logs = f_market.result()
            target_data = f_target.result()

        if not items:
            st.error(f"🚨 {portal_name} から「{search_keyword}」のデータを取得できませんでした。時間をおいて再度お試しいただくか、別のキーワードでお試しください。")
            with st.expander("🔍 管理者向け：取得エラーの詳細を見る", expanded=False):
                st.write(f"**対象URL:** {fallback_search_url}")
                for log in debug_logs:
                    st.code(log, language="text")
            st.stop()

        df = pd.DataFrame(items)
        top_section_html = build_top_items_html(df, portal_name, search_keyword)
        metric_name = "感想数" if portal_name == "ふるさとチョイス" else "レビュー数"
        real_data_text = f"【データ取得元: {data_source}】\n" + "\n".join([
            f"順位:{r['オーガニック順位']}位, 商品名:{r['商品名']}, 文字数:{r['商品名文字数']}文字, 価格:{r['寄付金額']}円, {metric_name}:{r['レビュー数']}件, 評価:{r['レビュー評価']}, URL:{r['商品URL']}"
            for _, r in df.iterrows()
        ])

    planned_spec_text = f"\n▼ 【自自治体の想定寄付額・内容量】\n{planned_spec.strip()}\n（※この条件を前提に、競合との価格差や容量差を踏まえた現実的な差別化・企画案を提案してください）\n" if planned_spec.strip() else ""
    target_info_text = f"\n▼ 【特別診断対象返礼品】\nURL: {target_data['url']}\n現在の商品名: {target_data['title']}\n現在の説明文抜粋: {target_data['description']}\n" if target_data else ""

    if uploaded_images:
        img_inst = "ユーザーから実際の返礼品画像がアップロードされています。画像を直接視覚的に分析し、地域の事業者様にも分かりやすい言葉で写真の改善点を提案してください。"
        img_sec = "アップロードされた画像の明るさ・構図・文字の読みやすさ・余白・美味しそうに見える工夫を直接評価し、事業者様や制作担当者がそのまま使えるように【POINT 1】〜【POINT 8】の形式で分かりやすく具体的な修正指示を出力してください。"
    else:
        img_inst = "画像はアップロードされていません。返礼品に最適なサムネイル画像の構成案を文章で具体的に作成してください。"
        img_sec = "サムネイル画像に入れるべき見出し・ラベル・写真の撮り方・配色・余白の取り方を、事業者様や制作担当者へそのまま依頼できるレベルで【POINT 1】〜【POINT 8】の形式で具体的に指導してください。"

    combined_prompt = f"""あなたは「自治体のふるさと納税担当職員」と「地域の返礼品事業者」に伴走する、ふるさと納税専門の企画・マーケティングアドバイザーです。
ポータルサイト「{portal_name}」におけるキーワード「{search_keyword}」の市場動向を分析し、庁内の検討資料および地域の事業者様への共有資料としてそのまま使えるプロ品質のHTMLレポートを出力してください。

{img_inst}

※「1. 人気の返礼品一覧」はシステム側で自動生成して先頭に結合するため、あなたは必ず <h2>2. 返礼品企画のヒントと上位の共通点 から出力を開始してください。

以下の「取得した競合データ（全{len(df)}件）」を根拠として分析してください。
{real_data_text}
{planned_spec_text}

<h2>2. 返礼品企画のヒントと上位の共通点（容量・定期便・発送時期・キーワード）</h2>
（上位商品の共通点をもとに、①価格帯・容量バリエーション ②定期便や小分けの需要 ③発送時期・先行予約の傾向 ④検索されやすいキーワード戦略 ⑤{metric_name}が増えている要因 の5つ以上を、具体的な数字や商品名を交えて分かりやすく解説。想定寄付額・内容量の入力がある場合は、その条件で勝つための差別化方針も明記）
<h2>3. 避けるべき表現・NG施策（総務省基準・寄附者に選ばれない要因）</h2>
（①総務省の募集適正基準・景品表示法に抵触しやすい表現の注意点 ②写真やページ構成で寄附者が離脱しやすいポイント など、最低5つ以上を具体的に解説）
<h2>4. 【重要】写真・サムネイル画像の改善指示書</h2>
（{img_sec}）
<h2>5. アクションプラン（明日から取り組む改善策・優先度順）</h2>
（【最優先・即日対応】【中期・ページと企画の改善】【長期・{metric_name}とリピート対策】の3段階に分けて合計6つ以上の具体的な行動計画を提示）
<h2>6. 【コピペ用】改善後の推奨商品名タイトル案（5パターン・総務省基準準拠）</h2>
（①検索キーワード網羅型 ②大容量・満足感訴求 ③贈答用・品質訴求 ④小分け・使いやすさ訴求 ⑤発送時期・訳あり訴求 の5パターンをそのまま使える文字数で提案）
<h2>7. 【地域の事業者様向け】そのまま渡せる改善お願いメモ</h2>
（専門用語を使わず、自治体の担当者が地域の農家さんや事業者さんにメールや打ち合わせでそのまま共有できる、丁寧で分かりやすい箇条書きの改善ポイント3〜5点）
<h2>8. 【指定返礼品の特別診断】</h2>（※対象URL情報がある場合のみ、現在のタイトルと説明文の課題点とBefore/After改善案を詳細に記載。URLがない場合は「対象URLの指定なし」と1行のみ記載）

【厳守事項（法令・総務省基準・出力形式）】
・総務省のふるさと納税募集適正基準および景品表示法を厳守すること。「お得」「激安」「コスパ最強」「還元率」「実質無料」「根拠のないNo.1・ランキング1位」など、過度な経済的利益を強調する表現や根拠のない最上級表現はタイトル案・本文ともに絶対に使用しないこと。
・EC専門用語（CVR、SEO、シズル感など）は極力避け、「寄附につながる率」「検索で見つかりやすさ」「美味しそうに見える工夫」など、自治体職員や地域の事業者様にも直感的に伝わる表現を使うこと。
・HTMLの <img> タグは一切出力せず、かつ「画像タグは使用せず〜」などのメタ注記もレポート本文に絶対に書かないこと。
・英語のメモ、思考プロセス、挨拶、前置きは一切書かず、必ず <h2>2. 返礼品企画のヒントと上位の共通点 から直接出力すること。
・重要なキーワードは <mark>キーワード</mark> で強調すること（**などのマークダウン記号は使用禁止）。
{target_info_text}"""

    st.divider()
    stream_status = st.empty()
    stream_box = st.empty()
    stream_status.info("✍️ 人気返礼品の傾向を分析し、レポートを作成しています...")
    stream_box.markdown(f'<div class="report-card">{top_section_html}</div>', unsafe_allow_html=True)

    genai.configure(api_key=active_api_key)
    deep_mode = "じっくり詳細" in analysis_mode
    req_timeout = 90 if deep_mode else 45
    prompt_parts = [combined_prompt] + (uploaded_images if uploaded_images else [])
    report_html, last_error, used_model = "", "", ""

    for model_name in get_candidate_models(active_api_key, deep_mode=deep_mode):
        try:
            response = genai.GenerativeModel(model_name).generate_content(
                prompt_parts,
                stream=True,
                request_options={"timeout": req_timeout}
            )
            accumulated = ""
            for chunk in response:
                chunk_text = ""
                if hasattr(chunk, 'candidates') and chunk.candidates:
                    for part in chunk.candidates[0].content.parts:
                        if not getattr(part, 'thought', False) and getattr(part, 'text', ''):
                            chunk_text += part.text
                if chunk_text:
                    accumulated += chunk_text
                    if re.search(r"<h2[^>]*>\s*2[\.．]", accumulated, re.IGNORECASE):
                        stream_box.markdown(f'<div class="report-card">{top_section_html}{clean_ai_html(accumulated)}</div>', unsafe_allow_html=True)
            if accumulated:
                report_html = accumulated
                used_model = model_name
                break
        except Exception as e:
            last_error = str(e)
            if any(k in last_error.lower() for k in ["404", "no longer available", "not found", "deadline", "timeout"]):
                continue
            elif any(k in last_error for k in ["429", "ResourceExhausted"]):
                time.sleep(2)
                continue
            break

    stream_status.empty()
    stream_box.empty()

    if not report_html:
        st.error(f"🚨 レポート作成中にエラーが発生しました。少し時間をおいて再度お試しください。\n詳細: {last_error}")
        st.stop()

    full_report_text = top_section_html + "\n" + clean_ai_html(report_html)

    st.session_state["analysis_result"] = {
        "portal": portal_name,
        "keyword": search_keyword,
        "report_text": full_report_text,
        "df": df,
        "data_source": data_source,
        "used_model": used_model,
        "doc_url": None
    }

# --- 分析結果の表示エリア ---
if "analysis_result" in st.session_state:
    res_obj = st.session_state["analysis_result"]
    df = res_obj["df"]
    report_text = res_obj["report_text"]
    kw = res_obj["keyword"]
    rev_label = "上位の平均感想数" if res_obj["portal"] == "ふるさとチョイス" else "上位の平均レビュー数"

    st.divider()
    st.markdown(f"<div style='font-size:13px; color:#5a4b4e; margin-bottom:8px;'>📊 調査対象: <b>{res_obj['data_source']}</b>（品目：<b>{html.escape(kw)}</b>）</div>", unsafe_allow_html=True)

    avg_price = safe_int(df['寄付金額'].mean(), 0) if not df.empty else 0
    avg_len = safe_int(df['商品名文字数'].mean(), 0) if not df.empty else 0
    avg_rev = safe_int(df['レビュー数'].mean(), 0) if not df.empty else 0

    m1, m2, m3 = st.columns(3)
    with m1:
        st.markdown(f"<div class='metric-box'><div class='metric-label'>上位の平均寄付額</div><div class='metric-val'>¥{avg_price:,}</div></div>", unsafe_allow_html=True)
    with m2:
        st.markdown(f"<div class='metric-box'><div class='metric-label'>上位の平均タイトル文字数</div><div class='metric-val'>{avg_len} 文字</div></div>", unsafe_allow_html=True)
    with m3:
        st.markdown(f"<div class='metric-box'><div class='metric-label'>{rev_label}</div><div class='metric-val'>{avg_rev:,} 件</div></div>", unsafe_allow_html=True)

    st.write("")

    # --- ローカル保存ボタン（庁内PCでも確実に使えるため最上部に配置） ---
    dl1, dl2 = st.columns(2)
    now_tag = datetime.datetime.now().strftime('%Y%m%d_%H%M')
    with dl1:
        full_html_doc = f"<html><head><meta charset='utf-8'><title>{kw}_ふるさと納税分析レポート</title></head><body style='font-family:sans-serif; padding:24px; line-height:1.8;'>{report_text}</body></html>"
        st.download_button("📥 レポートを保存（印刷・PDF化用）", data=full_html_doc.encode('utf-8'), file_name=f"ふるさと納税分析レポート_{kw}_{now_tag}.html", mime="text/html", use_container_width=True)
    with dl2:
        st.download_button("📥 上位データ一覧をExcel用CSVで保存", data=df.to_csv(index=False).encode('utf-8-sig'), file_name=f"上位データ_{kw}_{now_tag}.csv", mime="text/csv", use_container_width=True)

    # --- Googleドキュメント作成ボタン（利用可能な環境向け） ---
    if res_obj.get("doc_url"):
        st.link_button("📄 作成したGoogleドキュメントを開く", res_obj["doc_url"], use_container_width=True)
    else:
        if st.button("📄 Googleドキュメントに出力する（利用可能な環境向け）", use_container_width=True):
            with st.spinner("Googleドキュメントを生成中..."):
                payload = {
                    "portal": res_obj["portal"],
                    "keyword": kw,
                    "reportText": report_text,
                    "rawData": [df.columns.values.tolist()] + df.values.tolist()
                }
                try:
                    g_res = requests.post(DEFAULT_GAS_URL, json=payload, timeout=60).json()
                    if g_res.get("status") == "success" and g_res.get("docUrl"):
                        st.session_state["analysis_result"]["doc_url"] = g_res.get("docUrl")
                        st.rerun()
                    else:
                        st.warning("⚠️ Googleドキュメントの生成に失敗しました。上の「レポートを保存」ボタンをご利用ください。")
                except Exception:
                    st.warning("⚠️ ネットワーク制限等によりGoogle連携が利用できません。上の「レポートを保存」ボタンをご利用ください。")

    # --- タブ表示 ---
    tab1, tab2 = st.tabs(["📑 企画・改善レポート", "📊 取得した上位データ一覧"])
    with tab1:
        st.markdown(f'<div class="report-card">{report_text}</div>', unsafe_allow_html=True)
    with tab2:
        display_cols = ['オーガニック順位', '商品名', '寄付金額', 'レビュー数', 'レビュー評価', '商品URL']
        display_df = df[[c for c in display_cols if c in df.columns]].copy()
        display_df = display_df.rename(columns={
            'オーガニック順位': '順位',
            '商品名': '返礼品名',
            'レビュー数': '感想数' if res_obj["portal"] == "ふるさとチョイス" else 'レビュー数',
            'レビュー評価': '評価'
        })
        st.dataframe(display_df, use_container_width=True, hide_index=True)
# === コード終了 ===
