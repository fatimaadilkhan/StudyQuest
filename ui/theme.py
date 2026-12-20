"""
theme.py  -  the LOOK of StudyQuest: a pixel-art platformer world
(blue sky, drifting clouds, grass-topped platforms, wooden menu, chunky buttons).

Two kinds of things live here:
  1. inject_css()  - one big stylesheet that restyles Streamlit.
  2. tiny helpers  - panel(), tile(), bar(), speech(), hero() ... that return
                     HTML strings, so every page looks consistent.

Colour palette comes from the reference game: sky blue, grass green,
dirt brown, mushroom red, coin gold.
"""
import html as _html

import streamlit as st

# Keep the stylesheet inside one string. Comments use /* */ because the
# helper below joins all lines together.
CSS = """
@import url('https://fonts.googleapis.com/css2?family=Press+Start+2P&family=Pixelify+Sans:wght@400;500;600;700&display=swap');
:root{--ink:#3b2412;--cream:#fff6dc;--grass:#58c04c;--grass-d:#2e8b3a;--dirt:#c98a46;--dirt-d:#7a4a1e;
--gold:#ffd23f;--red:#ef4b4b;--blue:#3f8cff;--purple:#9b6bff;--orange:#ff8a1f;--pink:#ff7eb6}

/* ---------- world background ---------- */
.stApp{background:linear-gradient(180deg,#59b7f5 0%,#9edcff 45%,#d6f1ff 100%);background-attachment:fixed;
font-family:'Pixelify Sans','Trebuchet MS',sans-serif;font-size:17px;color:var(--ink)}
[data-testid="stHeader"]{background:transparent}
#MainMenu,footer,[data-testid="stDecoration"],[data-testid="stMainMenu"],[data-testid="stAppDeployButton"],.stDeployButton{display:none!important}
.block-container{position:relative;z-index:2;padding-top:2rem!important;padding-bottom:100px!important;max-width:1250px}
.stApp p,.stApp label,.stApp li,.stMarkdown{color:var(--ink)}
.stApp label p{font-weight:600;font-size:16px}
.sq-cloud{position:fixed;left:0;width:110px;height:34px;background:#fff;border-radius:34px;box-shadow:0 5px 0 #cfe9f7;
z-index:-1;pointer-events:none;animation:drift linear infinite}
.sq-cloud::before{content:"";position:absolute;width:50px;height:50px;background:#fff;border-radius:50%;top:-24px;left:18px}
.sq-cloud::after{content:"";position:absolute;width:38px;height:38px;background:#fff;border-radius:50%;top:-16px;left:58px}
.sq-ground{position:fixed;left:0;right:0;bottom:0;height:34px;z-index:-1;pointer-events:none;border-top:4px solid var(--ink);
background:linear-gradient(180deg,#58c04c 0,#58c04c 9px,#2e8b3a 9px,#2e8b3a 13px,#c98a46 13px,#b97a3a 100%)}
.sq-deco{position:fixed;bottom:26px;font-size:32px;z-index:-1;pointer-events:none}
@keyframes drift{from{transform:translateX(-260px)}to{transform:translateX(calc(100vw + 260px))}}
@keyframes bob{0%,100%{transform:translateY(0)}50%{transform:translateY(-9px)}}
@keyframes grow{from{width:0}}
@keyframes pulse{0%,100%{transform:scale(1)}50%{transform:scale(1.05)}}
@keyframes shine{0%{background-position:-200% 0}100%{background-position:200% 0}}

/* ---------- sidebar (wooden menu) ---------- */
[data-testid="stSidebar"]{background:repeating-linear-gradient(0deg,#6b4423 0,#6b4423 40px,#5b3a1a 40px,#5b3a1a 44px);
border-right:5px solid var(--ink)}
[data-testid="stSidebar"]>div:first-child{background:transparent}
[data-testid="stSidebar"] .stButton button{font-size:10px!important;justify-content:flex-start;text-align:left;
background:linear-gradient(#f6d29a,#dba95f)!important;color:var(--ink)!important;box-shadow:0 5px 0 #3b2412!important;
text-shadow:none!important;width:100%!important;box-sizing:border-box!important;
height:56px!important;min-height:56px!important;max-height:56px!important;padding:0 12px!important;
white-space:nowrap;overflow:hidden}
/* every menu button is exactly the same size, however long its label is */
[data-testid="stSidebar"] [data-testid="stElementContainer"],[data-testid="stSidebar"] [data-testid="stButton"],
[data-testid="stSidebar"] .stButton{width:100%!important;max-width:100%!important;flex:1 1 100%!important}
[data-testid="stSidebar"] .stButton button>div,[data-testid="stSidebar"] .stButton button p{
white-space:nowrap!important;overflow:hidden;text-overflow:ellipsis;width:100%;text-align:left}
[data-testid="stSidebar"] .stButton button[kind="primary"],[data-testid="stSidebar"] .stButton button[data-testid="stBaseButton-primary"]{
background:linear-gradient(#ffa84d,#ff7a1a)!important;color:#fff!important;text-shadow:2px 2px 0 rgba(0,0,0,.35)!important}
.sq-player{background:var(--cream);border:4px solid var(--ink);border-radius:10px;padding:14px;margin-bottom:14px;
box-shadow:0 5px 0 #3b2412;text-align:center}
.sq-avatar{font-size:54px;line-height:1.1;animation:bob 2.2s ease-in-out infinite}
.sq-pname{font-family:'Press Start 2P',monospace;font-size:13px;margin:6px 0 4px;color:var(--ink)}
.sq-ptitle2{font-size:15px;font-weight:600;color:#7a4a1e}

/* ---------- headings & hero ---------- */
.sq-hero{position:relative;overflow:hidden;border:5px solid var(--ink);border-radius:12px;padding:26px 24px 62px;margin-bottom:22px;
background:linear-gradient(180deg,#3fa9f5 0,#8fd5ff 62%,#58c04c 62%,#58c04c 80%,#c98a46 80%);box-shadow:0 7px 0 var(--ink)}
.sq-hero-title{font-family:'Press Start 2P',monospace;font-size:clamp(16px,2.4vw,26px);line-height:1.5;color:#fff;
text-shadow:3px 3px 0 var(--ink),-1px -1px 0 var(--ink);max-width:80%}
.sq-hero-sub{margin-top:12px;font-size:20px;font-weight:600;color:#fff;text-shadow:2px 2px 0 var(--ink);max-width:80%}
.sq-mascot{position:absolute;right:30px;bottom:34px;font-size:66px;animation:bob 2s ease-in-out infinite}
.sq-sign{display:inline-block;margin:22px 0 14px;padding:10px 18px;background:linear-gradient(#b9783a,#8a5526);
border:4px solid var(--ink);border-radius:8px;box-shadow:0 5px 0 var(--ink);font-family:'Press Start 2P',monospace;
font-size:13px;color:#fff3d1;text-shadow:2px 2px 0 var(--ink)}
.sq-sign.wide{display:flex;align-items:center;justify-content:center;box-sizing:border-box;width:100%;min-height:64px;margin:22px 0 14px}

/* ---------- panels, cards, tiles ---------- */
.sq-panel{position:relative;background:var(--cream);border:4px solid var(--ink);border-radius:10px;padding:30px 20px 18px;
margin:16px 0 20px;box-shadow:0 6px 0 var(--dirt-d)}
.sq-panel::before{content:"";position:absolute;left:-4px;right:-4px;top:-4px;height:14px;border:4px solid var(--ink);
border-radius:10px 10px 0 0;background:repeating-linear-gradient(90deg,#4caf50 0,#4caf50 12px,#66bb6a 12px,#66bb6a 24px)}
.sq-panel.t-blue::before{background:repeating-linear-gradient(90deg,#2f6fd6 0,#2f6fd6 12px,#4f8ff0 12px,#4f8ff0 24px)}
.sq-panel.t-red::before{background:repeating-linear-gradient(90deg,#d63a3a 0,#d63a3a 12px,#f05a5a 12px,#f05a5a 24px)}
.sq-panel.t-gold::before{background:repeating-linear-gradient(90deg,#f2b705 0,#f2b705 12px,#ffd23f 12px,#ffd23f 24px)}
.sq-panel.t-purple::before{background:repeating-linear-gradient(90deg,#7b4fe0 0,#7b4fe0 12px,#9b6bff 12px,#9b6bff 24px)}
.sq-ptitle{font-family:'Press Start 2P',monospace;font-size:13px;line-height:1.6;margin:0 0 12px;color:var(--ink)}
.sq-card{position:relative;background:#fffdf2;border:3px solid var(--ink);border-radius:10px;padding:14px 16px;margin:10px 0;
box-shadow:0 4px 0 rgba(59,36,18,.55)}
.sq-card.done{background:#e6f7d9}
.sq-card.locked{filter:grayscale(1);opacity:.55}
.sq-card.ready{background:#fff1b8;animation:pulse 1.3s ease-in-out infinite}
.sq-card h4{margin:0 0 4px;font-size:19px;font-weight:700;color:var(--ink)}
.sq-muted{color:#7a5a3a;font-size:15px}
.sq-row{display:flex;gap:14px;align-items:center}
.sq-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(210px,1fr));gap:14px}
.sq-tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:16px;margin-bottom:8px}
.sq-tile{border:4px solid var(--ink);border-radius:12px;padding:14px 10px;text-align:center;color:#fff;box-shadow:0 6px 0 rgba(0,0,0,.35)}
.sq-tile .i{font-size:30px}
.sq-tile .v{font-family:'Press Start 2P',monospace;font-size:21px;margin:6px 0;text-shadow:3px 3px 0 rgba(0,0,0,.3)}
.sq-tile .l{font-size:16px;font-weight:600;text-shadow:1px 1px 0 rgba(0,0,0,.3)}
.sq-tile.gold{background:linear-gradient(#ffd84d,#f5b400);color:var(--ink)}
.sq-tile.gold .v,.sq-tile.gold .l{text-shadow:none}
.sq-tile.red{background:linear-gradient(#ff7a6b,#e0443a)}.sq-tile.blue{background:linear-gradient(#5aa2ff,#2f6fd6)}
.sq-tile.green{background:linear-gradient(#6fd45f,#3fae3a)}.sq-tile.purple{background:linear-gradient(#b18cff,#7b4fe0)}
.sq-tile.orange{background:linear-gradient(#ffa84d,#f07412)}
.sq-pill{display:inline-block;padding:3px 10px;border:3px solid var(--ink);border-radius:20px;font-size:14px;font-weight:700;
margin:2px 4px 2px 0;background:#fff}
.sq-pill.green{background:#b9f0a8}.sq-pill.red{background:#ffb3a8}.sq-pill.gold{background:#ffe27a}.sq-pill.blue{background:#b5d4ff}

/* ---------- progress bars & charts ---------- */
.sq-barlabel{display:flex;justify-content:space-between;font-weight:700;font-size:15px;margin:6px 0 4px}
.sq-bar{height:24px;border:3px solid var(--ink);border-radius:6px;background:#d9c7a5;overflow:hidden}
.sq-fill{height:100%;animation:grow .9s ease-out;
background-image:repeating-linear-gradient(90deg,rgba(255,255,255,.28) 0,rgba(255,255,255,.28) 6px,transparent 6px,transparent 12px)}
.f-green{background-color:#4cc23f}.f-gold{background-color:#ffc107}.f-red{background-color:#ef4b4b}
.f-blue{background-color:#3f8cff}.f-purple{background-color:#9b6bff}.f-orange{background-color:#ff8a1f}
.sq-chart{display:flex;align-items:stretch;gap:8px;height:190px;padding-top:6px}
.sq-col{flex:1;display:flex;flex-direction:column;text-align:center;min-width:0}
.sq-colval{font-size:13px;font-weight:700;height:18px}
.sq-colbox{flex:1;display:flex;align-items:flex-end}
.sq-colbar{width:100%;border:3px solid var(--ink);border-radius:5px 5px 0 0;animation:grow .9s ease-out;
background-image:repeating-linear-gradient(0deg,rgba(255,255,255,.25) 0,rgba(255,255,255,.25) 6px,transparent 6px,transparent 12px)}
.sq-collabel{font-size:13px;font-weight:700;height:20px;overflow:hidden;white-space:nowrap}

/* ---------- speech bubble, clock, boss ---------- */
.sq-speech{display:flex;gap:14px;align-items:flex-start;margin:12px 0}
.sq-speech .m{font-size:46px;animation:bob 2.2s ease-in-out infinite}
.sq-bubble{position:relative;flex:1;background:#fff;border:4px solid var(--ink);border-radius:12px;padding:12px 16px;
font-size:18px;box-shadow:0 4px 0 rgba(59,36,18,.5)}
.sq-bubble::before{content:"";position:absolute;left:-14px;top:18px;border:8px solid transparent;border-right:10px solid var(--ink)}
.sq-clock{font-family:'Press Start 2P',monospace;font-size:clamp(28px,6vw,56px);text-align:center;color:#fff;background:#1d2b53;
border:6px solid var(--ink);border-radius:14px;padding:30px 10px;margin:10px 0;
text-shadow:4px 4px 0 #000,0 0 18px #6ec6ff;box-shadow:inset 0 0 0 4px #3a4d8f,0 8px 0 #0e1530}
.sq-clock small{display:block;font-size:12px;margin-top:14px;color:#9edcff;text-shadow:none}
.sq-boss{text-align:center}
.sq-boss .e{font-size:70px;animation:bob 1.6s ease-in-out infinite}
.sq-levelup{text-align:center;padding:16px;margin:14px 0;border:4px solid var(--ink);border-radius:12px;color:var(--ink);
font-family:'Press Start 2P',monospace;font-size:15px;line-height:1.7;
background:linear-gradient(110deg,#ffd23f 30%,#fff3a8 50%,#ffd23f 70%);background-size:200% 100%;animation:shine 2.4s linear infinite}
.sq-bigxp{font-family:'Press Start 2P',monospace;font-size:clamp(28px,5vw,46px);color:#f5b400;text-align:center;
text-shadow:4px 4px 0 var(--ink);margin:6px 0}

/* ---------- goal tree ---------- */
.sq-tree{text-align:center}
.sq-root{display:inline-block;background:linear-gradient(#ffd84d,#f5b400);border:4px solid var(--ink);border-radius:12px;padding:12px 22px;
font-family:'Press Start 2P',monospace;font-size:12px;box-shadow:0 5px 0 var(--ink)}
.sq-stem{width:6px;height:24px;background:var(--ink);margin:0 auto}
.sq-branches{display:flex;gap:18px;justify-content:center;flex-wrap:wrap;border-top:6px solid var(--ink);padding-top:22px}
.sq-branch{flex:1;min-width:220px;max-width:340px;text-align:left}
.sq-bhead{background:linear-gradient(#b9783a,#8a5526);color:#fff3d1;border:4px solid var(--ink);border-radius:10px;padding:10px 12px;
font-family:'Press Start 2P',monospace;font-size:10px;line-height:1.6;box-shadow:0 4px 0 var(--ink);text-shadow:2px 2px 0 var(--ink)}
.sq-leaf{border:3px solid var(--ink);border-radius:10px;padding:8px 10px;margin:12px 0 0 14px;background:#fffdf2;font-size:16px;font-weight:600;
position:relative}
.sq-leaf::before{content:"";position:absolute;left:-17px;top:50%;width:14px;height:4px;background:var(--ink)}
.sq-leaf.done{background:#b9f0a8}.sq-leaf.active{background:#fff1b8}

/* ---------- Streamlit widgets in game style ---------- */
.stButton button,[data-testid="stFormSubmitButton"] button{font-family:'Press Start 2P','Courier New',monospace!important;
font-size:11px!important;line-height:1.7;color:#fff!important;background:linear-gradient(#6fd45f,#3fae3a)!important;
border:4px solid var(--ink)!important;border-radius:8px!important;box-shadow:0 6px 0 #1f6d2b!important;padding:12px 14px!important;
text-shadow:2px 2px 0 rgba(0,0,0,.35);width:100%;min-height:52px;transition:transform .08s,box-shadow .08s}
/* buttons always stretch to fill their column, so buttons side by side are the same size */
.stButton,[data-testid="stButton"],[data-testid="stColumn"] [data-testid="stElementContainer"]:has(.stButton){width:100%!important;max-width:100%!important}
.stButton button{width:100%!important;min-height:64px}
.stButton button:hover,[data-testid="stFormSubmitButton"] button:hover{transform:translateY(-2px);filter:brightness(1.08)}
.stButton button:active,[data-testid="stFormSubmitButton"] button:active{transform:translateY(4px);box-shadow:0 2px 0 #1f6d2b!important}
.stButton button[kind="primary"],.stButton button[data-testid="stBaseButton-primary"],
[data-testid="stFormSubmitButton"] button[kind="primaryFormSubmit"],[data-testid="stFormSubmitButton"] button[data-testid="stBaseButton-primaryFormSubmit"]{
background:linear-gradient(#ffa84d,#ff7a1a)!important;box-shadow:0 6px 0 #b04a00!important}
.stButton button p,[data-testid="stFormSubmitButton"] button p{font-family:inherit!important;font-size:inherit!important;color:inherit!important;margin:0}
[data-baseweb="input"],[data-baseweb="textarea"],[data-baseweb="select"]>div{background:#fffdf2!important;
border:3px solid var(--ink)!important;border-radius:8px!important}
[data-testid="stForm"]{background:var(--cream);border:4px solid var(--ink)!important;border-radius:10px;box-shadow:0 6px 0 var(--dirt-d);padding:18px}
[data-testid="stExpander"]{background:var(--cream);border:4px solid var(--ink)!important;border-radius:10px}
[data-testid="stAlert"]{border:3px solid var(--ink);border-radius:10px}
[data-testid="stChatMessage"]{background:var(--cream);border:3px solid var(--ink);border-radius:12px}
[data-testid="stChatInput"]{border:3px solid var(--ink);border-radius:10px}
[data-baseweb="tab-list"]{gap:4px;border-bottom:4px solid var(--ink)}
button[data-baseweb="tab"]{font-family:'Press Start 2P',monospace;font-size:11px;background:#fff6dc;color:var(--ink);
border:3px solid var(--ink);border-bottom:none;border-radius:8px 8px 0 0;padding:12px 16px;height:auto}
button[data-baseweb="tab"][aria-selected="true"]{background:var(--gold)}
button[data-baseweb="tab"] p{font-family:inherit;font-size:inherit;margin:0}
[data-baseweb="tab-highlight"],[data-baseweb="tab-border"]{display:none}
"""

# Pixel clouds drifting across the sky + ground strip with mushrooms and trees.
SCENERY = (
    '<div class="sq-cloud" style="top:9%;animation-duration:85s"></div>'
    '<div class="sq-cloud" style="top:24%;animation-duration:120s;animation-delay:-40s;transform:scale(1.3)"></div>'
    '<div class="sq-cloud" style="top:44%;animation-duration:100s;animation-delay:-70s;transform:scale(.8)"></div>'
    '<div class="sq-ground"></div>'
    '<div class="sq-deco" style="left:30%">🍄</div><div class="sq-deco" style="left:52%">🌳</div>'
    '<div class="sq-deco" style="left:74%">🍄</div><div class="sq-deco" style="left:93%">🌼</div>'
)


# ------------------------------------------------------------- helpers ----
def esc(text):
    """Make user text safe to put inside HTML (also blocks Markdown '$' maths)."""
    return _html.escape(str(text), quote=True).replace("$", "&#36;")


def html(markup):
    """
    Show HTML. We strip indentation and line breaks first, because Markdown
    would otherwise treat indented lines as a code block.
    """
    st.markdown("".join(line.strip() for line in markup.strip().splitlines()),
                unsafe_allow_html=True)


def inject_css():
    html(f"<style>{CSS}</style>")
    html(SCENERY)


def go_to(page):
    """Button callback: jump to another page."""
    st.session_state["page"] = page


def hero(title, subtitle="", mascot="🎮"):
    html(f'<div class="sq-hero"><div class="sq-hero-title">{esc(title)}</div>'
         f'<div class="sq-hero-sub">{esc(subtitle)}</div><div class="sq-mascot">{mascot}</div></div>')


def section(text, wide=False):
    """Wooden heading sign. wide=True stretches it to fill its column (same size as a button)."""
    html(f'<div class="sq-sign{" wide" if wide else ""}">{esc(text)}</div>')


def panel(title, body="", tone="green"):
    """Returns HTML for a grass-topped platform panel. `body` must already be safe HTML."""
    return (f'<div class="sq-panel t-{tone}"><div class="sq-ptitle">{esc(title)}</div>{body}</div>')


def tile(icon, value, label, tone="blue"):
    return (f'<div class="sq-tile {tone}"><div class="i">{icon}</div>'
            f'<div class="v">{esc(value)}</div><div class="l">{esc(label)}</div></div>')


def tiles(items):
    """items: list of tile() strings -> responsive row."""
    html(f'<div class="sq-tiles">{"".join(items)}</div>')


def bar(value, maximum, tone="green", label="", right=""):
    pct = 0 if maximum <= 0 else max(0.0, min(100.0, value / maximum * 100))
    return (f'<div><div class="sq-barlabel"><span>{esc(label)}</span><span>{esc(right)}</span></div>'
            f'<div class="sq-bar"><div class="sq-fill f-{tone}" style="width:{pct:.1f}%"></div></div></div>')


def pill(text, tone=""):
    return f'<span class="sq-pill {tone}">{esc(text)}</span>'


def speech(text, mascot="🦉"):
    html(f'<div class="sq-speech"><div class="m">{mascot}</div><div class="sq-bubble">{esc(text)}</div></div>')


def column_chart(items, tone="blue", unit=""):
    """items: list of (label, value). Returns HTML for a pixel bar chart."""
    top = max([v for _, v in items] + [1])
    cols = ""
    for label, v in items:
        h = max(4.0, v / top * 100) if v > 0 else 2.0
        cols += (f'<div class="sq-col"><div class="sq-colval">{v:.0f}{unit}</div>'
                 f'<div class="sq-colbox"><div class="sq-colbar f-{tone}" style="height:{h:.0f}%"></div></div>'
                 f'<div class="sq-collabel">{esc(label)}</div></div>')
    return f'<div class="sq-chart">{cols}</div>'