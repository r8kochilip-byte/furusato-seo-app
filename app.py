import streamlit as st
import re
import datetime
import urllib.parse
import pandas as pd
import time
from bs4 import BeautifulSoup
import requests
import google.generativeai as genai
from PIL import Image

st.set_page_config(
    page_title="ふるさと納税SEO分析システム",
    page_icon="🔍",
    layout="centered"
)

# --- APIキー設定（Secrets優先・フォールバック付き） ---
active_api_key = st.secrets.get(
    "GEMINI_API_KEY",
    "AQ.Ab8RN6LTyB119_PMkFLetYei3bWC8-g7SqxuwrG2evupb59Y4g"
).strip()
RAKUTEN_APP_ID = st.secrets.get("RAKUTEN_APP_ID", "").strip()
RAKUTEN_ACCESS_KEY = st.secrets.get("RAKUTEN_ACCESS_KEY", "").strip()
DEFAULT_GAS_URL = (
    "https://script.google.com/a/macros/uproject.jp/s/"
    "AKfycby6Vdg2dTPIldJ2pl99M9NXiEjUKLCmTBOf72odGuscQDrt6zmyTXlFJCgSsE2AuQRvCQ/exec"
)
SCRAPINGANT_API_KEY = "25082eaa554e4bb498a613df0a3648e1"

# --- デザイン・スタイル設定 ---
st.markdown("""
<style>
    @import url('https://fonts.googleapis.com/css2?family=Zen+Kaku+Gothic+New:wght@400;500;700&display=swap');
    html, body, [class*="st-"], .stApp, .hero-title, .hero-subtitle, label, button, input, div, p, span {
        font-family: 'Zen Kaku Gothic New', sans-serif !important;
    }
    .stApp {
        background-color: #fcece9;
        background-image: linear-gradient(rgba(252, 236, 233, 0.88), rgba(252, 236, 233, 0.88)),
                          url("https://images.unsplash.com/photo-1610832958506-aa56368176cf?auto=format&fit=crop&w=1200&q=80");
        background-size: cover;
        background-position: center;
        background-attachment: fixed;
        color: #2c3e50;
    }
    .hero-card {
        background: #ffffff;
        border-radius: 18px;
        padding: 24px;
        box-shadow: 0 10px 30px rgba(184, 46, 62, 0.12);
        margin-bottom: 25px;
        border: 2px solid #f7d5cd;
        border-top: 6px solid #b82e3e;
    }
    .hero-title { font-size: 26px !important; font-weight: 700; color: #b82e3e; margin-bottom: 6px; }
    .hero-subtitle { font-size: 14px; color: #5a4b4e; line-height: 1.6; font-weight: 500; }
    label, .stSelectbox label, .stTextInput label, .stRadio label, div[data-testid="stFileUploader"] label {
        color: #b82e3e !important;
        font-weight: 700 !important;
        font-size: 16px !important;
    }
    div.stButton > button {
        background: linear-gradient(90deg, #b82e3e 0%, #c83246 100%) !important;
        color: #ffffff !important;
        font-weight: 700 !important;
        font-size: 18px !important;
        border: none !important;
        border-radius: 30px !important;
        padding: 14px 30px !important;
        box-shadow: 0 6px 20px rgba(184, 46, 62, 0.35) !important;
    }
    .metric-box {
        background: #ffffff;
        border-radius: 12px;
        padding: 14px;
        text-align: center;
        border: 1.5px solid #f7d5cd;
        box-shadow: 0 4px 10px rgba(184, 46, 62, 0.06);
    }
    .metric-label { font-size: 12px; color: #5a4b4e; font-weight: 700; }
    .metric-val { font-size: 20px; color: #b82e3e; font-weight: 700; margin-top: 4px; }
    .report-card {
        background: #ffffff !important;
        border-radius: 16px !important;
        padding: 24px !important;
        border: 2px solid #f7c5cc !important;
        margin-top: 15px !important;
        overflow-x: auto !important;
    }
    .report-card h2 {
        color: #b82e3e;
        border-bottom: 2px solid #fcece9;
        padding-bottom: 8px;
        margin-top: 24px;
        font-size: 20px;
    }
    .report-card h2:first-child { margin-top: 0; }
    mark {
        background-color: #fff3cd;
        padding: 2px 6px;
        border-radius: 4px;
        color: #856404;
        font-weight: bold;
    }
</style>
<div class="hero-card">
    <div class="hero-title">🔍 ふるさと納税SEO分析システム</div>
    <div class="hero-subtitle">AIが検索し、ふるさと納税の返礼品に関して具体的な修正案を作成します。</div>
</div>
""", unsafe_allow_html=True)

# --- 文字化け防止付きHTMLデコード関数 ---
def safe_decode_response(res):
    try:
        return res.content.decode('utf-8')
    except UnicodeDecodeError:
        res.encoding = res.apparent_encoding or 'shift_jis'
        return res.text

def scrape_target_page(url):
    if not url or not url.startswith("http"):
        return None
    try:
        res = requests.get(
            "https://api.scrapingant.com/v2/general",
            params={'x-api-key': SCRAPINGANT_API_KEY, 'url': url, 'proxy_country': 'JP', 'browser': 'false'},
            timeout=15
        )
        if res.status_code == 200:
            html_text = safe_decode_response(res)
            soup = BeautifulSoup(html_text, 'html.parser')
            title = soup.title.text.strip() if soup.title else "タイトル取得不可"
            meta = soup.find('meta', {'name': 'description'}) or soup.find('meta', {'property': 'og:description'})
            desc = meta.get('content', '').strip() if meta else ""
            return {"url": url, "title": title, "description": desc[:200]}
    except Exception:
        pass
    return {"url": url, "title": "指定の返礼品", "description": "詳細はリンク先を参照"}

def get_improvement_image_url(keyword):
    if any(k in keyword for k in ["肉", "ハンバーグ", "牛", "豚", "鶏", "ステーキ"]):
        return "https://images.unsplash.com/photo-1555939594-58d7cb561ad1?auto=format&fit=crop&w=600&q=80"
    elif any(k in keyword for k in ["海鮮", "蟹", "ホタテ", "いくら", "魚", "うなぎ", "鮭"]):
        return "https://images.unsplash.com/photo-1611143669185-af224c5e3252?auto=format&fit=crop&w=600&q=80"
    elif any(k in keyword for k in ["果物", "フルーツ", "シャインマスカット", "いちご", "みかん", "りんご"]):
        return "https://images.unsplash.com/photo-1610832958506-aa56368176cf?auto=format&fit=crop&w=600&q=80"
    return "https://images.unsplash.com/photo-1546069901-ba9599a7e63c?auto=format&fit=crop&w=600&q=80"

def get_market_real_data(portal, keyword):
    items = []
    source_note = "Web検索データ補完"

    # 1. 楽天ふるさと納税の場合は公式API（新・旧両対応）を優先試行
    if portal == "楽天ふるさと納税" and RAKUTEN_APP_ID:
        endpoints = [
            "https://openapi.rakuten.co.jp/ichibams/api/IchibaItem/Search/20220601",
            "https://app.rakuten.co.jp/services/api/IchibaItem/Search/20220601"
        ]
        for ep in endpoints:
            if items:
                break
            params = {
                "applicationId": RAKUTEN_APP_ID,
                "accessKey": RAKUTEN_ACCESS_KEY,
                "keyword": f"ふるさと納税 {keyword}",
                "hits": 5,
                "sort": "-reviewCount",
                "format": "json"
            }
            headers = {
                "Authorization": f"Bearer {RAKUTEN_ACCESS_KEY}",
                "Origin": "https://share.streamlit.io",
                "Referer": "https://share.streamlit.io/"
            }
            try:
                res = requests.get(ep, params=params, headers=headers, timeout=10)
                if res.status_code == 200:
                    data = res.json()
                    for i, item_data in enumerate(data.get("Items", [])):
                        item = item_data.get("Item", item_data)
                        t = item.get("itemName", "")
                        u = item.get("itemUrl", "")
                        if t and u:
                            items.append({
                                'オーガニック順位': i + 1,
                                '商品名': t,
                                '商品名文字数': len(t),
                                'キーワード重複回数': t.count(keyword),
                                '寄付金額': item.get("itemPrice", 0),
                                'レビュー数': item.get("reviewCount", 0),
                                'レビュー評価': item.get("reviewAverage", 0.0),
                                '説明文文字数': len(item.get("itemCaption", t)),
                                '商品URL': u
                            })
                    if items:
                        source_note = "楽天公式API（リアルタイム実データ）"
            except Exception:
                pass

    # 2. APIで取れない場合、または他ポータルサイトの場合は検索結果ページを安全に解析
    if not items:
        encoded_kw = urllib.parse.quote(f"ふるさと納税 {keyword}")
        search_url = f"https://search.rakuten.co.jp/search/mall/{encoded_kw}/"
        try:
            res = requests.get(
                "https://api.scrapingant.com/v2/general",
                params={'x-api-key': SCRAPINGANT_API_KEY, 'url': search_url, 'proxy_country': 'JP', 'browser': 'false'},
                timeout=15
            )
            if res.status_code == 200:
                html_text = safe_decode_response(res)
                soup = BeautifulSoup(html_text, 'html.parser')
                links = soup.find_all('a', href=re.compile(r'https://item\.rakuten\.co\.jp/[^/]+/[^/]+/'))
                seen_urls = set()
                rank = 1
                for a in links:
                    href = a.get('href', '').split('?')[0]
                    title = a.get_text(strip=True)
                    if href not in seen_urls and len(title) > 12 and "ふるさと納税" in title:
                        seen_urls.add(href)
                        items.append({
                            'オーガニック順位': rank,
                            '商品名': title,
                            '商品名文字数': len(title),
                            'キーワード重複回数': title.count(keyword),
                            '寄付金額': 10000,
                            'レビュー数': 0,
                            'レビュー評価': 0.0,
                            '説明文文字数': len(title),
                            '商品URL': href
                        })
                        rank += 1
                        if rank > 5:
                            break
                if items:
                    source_note = "検索結果ページ直接解析（実URL取得）"
        except Exception:
            pass

    return items, source_note

def get_candidate_models(deep_mode=False):
    if deep_mode:
        candidates = ['models/gemini-3.8-pro', 'models/gemini-3.8-flash']
    else:
        candidates = ['models/gemini-3.8-flash', 'models/gemini-3.8-pro']
    try:
        available = [m.name for m in genai.list_models() if 'generateContent' in m.supported_generation_methods]
        available.sort(reverse=True)
        target_key = 'pro' if deep_mode else 'flash'
        for m in available:
            if target_key in m.lower() and m not in candidates and '2.5' not in m and '1.5' not in m:
                candidates.append(m)
        for m in available:
            if m not in candidates and '2.5' not in m and '1.5' not in m:
                candidates.append(m)
    except Exception:
        pass
    return candidates

# --- 入力エリア ---
portal_name = st.selectbox(
    "1. 対象ポータルサイトを選択",
    ["楽天ふるさと納税", "ふるさとチョイス", "さとふる", "ふるなび", "Amazon"],
    help="分析の基準となるポータルサイトを選択してください。"
)
search_keyword = st.text_input(
    "2. 分析したいキーワードを入力",
    value="地鶏",
    placeholder="例：ハンバーグ、シャインマスカット、うなぎ",
    help="寄附者が検索窓に入力するメインのキーワードを入力します。"
)
target_url = st.text_input(
    "3. 改善したい特定の返礼品URLを入力（任意）",
    value="",
    placeholder="https://item.rakuten.co.jp/...",
    help="現在掲載中の自社返礼品ページURLを入れると、現在のタイトルや説明文を踏まえた個別改善案を作成します。"
)
uploaded_files = st.file_uploader(
    "4. 診断したい返礼品画像をアップロード（任意・最大10枚まで）",
    type=["jpg", "jpeg", "png"],
    accept_multiple_files=True,
    help="サムネイル画像や説明画像をアップロードすると、AIがデザイン・文字配置・シズル感を直接診断します。"
)
analysis_mode = st.radio(
    "5. AI分析モードを選択（有料API対応）",
    ["⚡ 標準スピード分析（バランス重視）", "🧠 徹底ディープ分析（高精度・詳細戦略）"],
    horizontal=True
)

uploaded_images = []
if uploaded_files:
    st.markdown("<b style='color:#b82e3e;'>📷 アップロードされた診断対象画像:</b>", unsafe_allow_html=True)
    cols = st.columns(min(len(uploaded_files), 5))
    for idx, file in enumerate(uploaded_files[:10]):
        try:
            img = Image.open(file)
            img.verify()
            img = Image.open(file)
            uploaded_images.append(img)
            with cols[idx % 5]:
                st.image(img, caption=f"画像 {idx+1}", use_container_width=True)
        except Exception:
            st.warning(f"⚠️ {file.name} は破損しているか未対応の形式です。")

if st.button("🚀 API実データ取得＆AI分析を開始する", type="primary", use_container_width=True):
    if not active_api_key:
        st.error("🚨 Gemini APIキーが設定されていません。StreamlitのSecrets設定を確認してください。")
        st.stop()

    with st.spinner("1/3 市場データおよびURL情報を解析中..."):
        target_data = scrape_target_page(target_url.strip())
        improvement_img = get_improvement_image_url(search_keyword)
        items, data_source = get_market_real_data(portal_name, search_keyword)

        if not items:
            items = [{
                'オーガニック順位': 1,
                '商品名': f"【{portal_name}】{search_keyword} 人気セット",
                '商品名文字数': 15,
                'キーワード重複回数': 1,
                '寄付金額': 10000,
                'レビュー数': 300,
                'レビュー評価': 4.5,
                '説明文文字数': 50,
                '商品URL': "#"
            }]
            data_source = "標準市場モデルデータ"

        df = pd.DataFrame(items)
        real_data_text = f"【データ取得元: {data_source}】\n" + "\n".join([
            f"順位:{r['オーガニック順位']}位, 商品名:{r['商品名']}, 文字数:{r['商品名文字数']}文字, 価格:{r['寄付金額']}円, レビュー:{r['レビュー数']}件, 評価:{r['レビュー評価']}, URL:{r['商品URL']}"
            for _, r in df.iterrows()
        ])

    target_info_text = ""
    if target_data:
        target_info_text = (
            f"\n▼ 【特別診断対象返礼品】\n"
            f"URL: {target_data['url']}\n"
            f"現在の商品名: {target_data['title']}\n"
            f"現在の説明文抜粋: {target_data['description']}\n"
        )

    if uploaded_images:
        img_inst = "ユーザーから実際の返礼品画像がアップロードされています。画像を直接視覚的に分析し、デザインの改善点を指摘してください。"
        img_sec = "アップロードされた画像の色合い・構図・文字サイズ・余白・シズル感を直接評価し、デザイナーがそのまま使えるように【POINT 1】〜【POINT 6】の形式で超具体的に修正指示を出力してください。"
    else:
        img_inst = "画像はアップロードされていません。一般的な特産品に最適なビジュアル修正案を作成してください。"
        img_sec = f"<img src='{improvement_img}' style='border-radius:12px; width:100%; max-width:400px; margin-bottom:15px;'> を表示し、どのような文字や要素をサムネイル画像に入れるべきか【POINT 1】〜【POINT 6】の形式で箇条書きで具体指導してください。"

    combined_prompt = f"""あなたは「ふるさと納税およびEコマース」の最高峰クリエイティブディレクター＆SEOアナリストです。
ポータルサイト「{portal_name}」におけるキーワード「{search_keyword}」の市場動向を分析し、以下のフォーマットに厳格に従ってHTMLレポートを出力してください。

{img_inst}

以下の「取得した実際の競合データ」を基に、レポートを執筆してください。
{real_data_text}

<h2>1. 実際の上位商品の特徴</h2>
（順位、商品名(上記データのURLを使ったリンク付き)、寄付額、レビュー件数、評価、特徴のHTMLテーブル）※画像列は不要
<h2>2. 成功パターン（上位の共通点・キーワード戦略）</h2>
<h2>3. NG施策（クリック率・CVRを下げる避けるべきこと）</h2>
<h2>4. 【重要】画像ビジュアル詳細診断＆改善クリエイティブ指示書</h2>
（{img_sec}）
<h2>5. アクションプラン（明日からやるべき具体改善策）</h2>
<h2>6. 【コピペ用】改善後の推奨商品名タイトル案（3パターン）</h2>
（検索対策・クリック率重視・ギフト/大容量訴求の3パターンを箇条書きで提案）
<h2>7. 【指定返礼品の特別診断】</h2>（※対象URL情報がある場合のみ現在のタイトルを踏まえたBefore/After改善案）

【厳守事項】
・JSONやMarkdownのコードブロック記号（```）は一切出力しないこと。いきなりHTMLの<h2>タグから開始してください。
・すべての表（<table>）の <th> タグには style='white-space: nowrap;' を付与すること。
・強調には <mark>キーワード</mark> を使用すること（**などのマークダウン記号は不可）。
・商品名は必ず <a href='商品URL' target='_blank' rel='noopener noreferrer'>商品名</a> でリンク化すること。
{target_info_text}"""

    with st.spinner("2/3 AIが市場データと画像を同時分析してレポートを執筆中..."):
        genai.configure(api_key=active_api_key)
        deep_mode = "徹底ディープ" in analysis_mode
        prompt_parts = [combined_prompt] + (uploaded_images if uploaded_images else [])
        report_html, last_error, used_model = "", "", ""

        for model_name in get_candidate_models(deep_mode=deep_mode):
            try:
                response = genai.GenerativeModel(model_name).generate_content(prompt_parts)
                report_html = response.text
                used_model = model_name
                break
            except Exception as e:
                last_error = str(e)
                if any(k in last_error for k in ["404", "no longer available", "not found"]):
                    continue
                elif any(k in last_error for k in ["429", "ResourceExhausted"]):
                    time.sleep(3)
                    continue
                break

        if not report_html:
            st.error(f"🚨 APIエラーが発生しました。\n詳細: {last_error}")
            st.stop()

        report_html = re.sub(r"```[a-zA-Z]*", "", report_html).replace("```", "")
        report_text = "\n".join([line.strip() for line in report_html.split('\n') if line.strip() != ""])

    with st.spinner("3/3 Googleスプレッドシート・ドキュメントを生成中..."):
        payload = {
            "portal": portal_name,
            "keyword": search_keyword,
            "reportText": report_text,
            "rawData": [df.columns.values.tolist()] + df.values.tolist()
        }
        try:
            res_data = requests.post(DEFAULT_GAS_URL, json=payload, timeout=60).json()
        except Exception:
            res_data = {"status": "error"}

    st.divider()

    # --- 市場ベンチマーク（平均値サマリー）の可視化 ---
    avg_price = int(df['寄付金額'].mean())
    avg_len = int(df['商品名文字数'].mean())
    avg_rev = int(df['レビュー数'].mean())

    st.markdown(f"<div style='font-size:13px; color:#5a4b4e; margin-bottom:8px;'>📡 データ取得元: <b>{data_source}</b> ／ 使用AIモデル: <b>{used_model}</b></div>", unsafe_allow_html=True)
    m1, m2, m3 = st.columns(3)
    with m1:
        st.markdown(f"<div class='metric-box'><div class='metric-label'>競合の平均寄付額</div><div class='metric-val'>¥{avg_price:,}</div></div>", unsafe_allow_html=True)
    with m2:
        st.markdown(f"<div class='metric-box'><div class='metric-label'>競合の平均文字数</div><div class='metric-val'>{avg_len} 文字</div></div>", unsafe_allow_html=True)
    with m3:
        st.markdown(f"<div class='metric-box'><div class='metric-label'>競合の平均レビュー数</div><div class='metric-val'>{avg_rev:,} 件</div></div>", unsafe_allow_html=True)

    st.write("")

    if res_data.get("status") == "success":
        st.balloons()
        st.success("🎉 分析およびGoogle連携が完了しました！")
        col1, col2 = st.columns(2)
        with col1:
            st.link_button("📄 Googleドキュメントを開く", res_data.get("docUrl"), use_container_width=True)
        with col2:
            st.link_button("📊 スプレッドシートを開く", res_data.get("spreadsheetUrl"), use_container_width=True)
    else:
        st.info("ℹ️ レポートの生成が完了しました。（下のボタンから手元に保存もできます）")

    # --- 文字化けしないダウンロードボタン（HTMLレポート & Excel対応CSV） ---
    dl1, dl2 = st.columns(2)
    now_tag = datetime.datetime.now().strftime('%Y%m%d_%H%M')
    with dl1:
        full_html_doc = f"<html><head><meta charset='utf-8'><title>{search_keyword}_SEO分析レポート</title></head><body style='font-family:sans-serif; padding:20px;'>{report_text}</body></html>"
        st.download_button(
            label="📥 レポートをHTMLで保存",
            data=full_html_doc.encode('utf-8'),
            file_name=f"SEOレポート_{search_keyword}_{now_tag}.html",
            mime="text/html",
            use_container_width=True
        )
    with dl2:
        csv_bom = df.to_csv(index=False).encode('utf-8-sig')
        st.download_button(
            label="📥 競合データをCSVで保存",
            data=csv_bom,
            file_name=f"競合データ_{search_keyword}_{now_tag}.csv",
            mime="text/csv",
            use_container_width=True
        )

    # --- 見やすいタブ形式で結果を表示 ---
    tab1, tab2 = st.tabs(["📑 AI分析・改善レポート", "📊 取得した競合データ一覧"])
    with tab1:
        st.markdown(f'<div class="report-card">{report_text}</div>', unsafe_allow_html=True)
    with tab2:
        st.dataframe(df, use_container_width=True)
# === コード終了 ===
