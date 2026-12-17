"""AO — asisten AI buatan AOGI (Ampera Official Group Indonesia, Palembang).

Satu halaman chat Streamlit yang terhubung ke model AO_Qwen3VL_Agent_v1 di Google Colab
lewat URL publik Gradio (.gradio.live), lengkap dengan tool calling
(web_search, read_url, edit_file).
"""
import base64
import concurrent.futures as cf
import html
import hashlib
import io
import json
import os
import random
import re
import tempfile
import time
from urllib.parse import quote

import streamlit as st
import streamlit.components.v1 as components
from gradio_client import Client, handle_file
from PIL import Image

import tools

st.set_page_config(page_title="AO · AOGI", page_icon="🦊", layout="centered",
                   initial_sidebar_state="collapsed")

TOOL_RE = re.compile(r"<tool_call>(.*?)(?:</tool_call>|\Z)", re.DOTALL)
MAX_ROUNDS = 3
MAX_FILE_CHARS = 6000
MAX_HISTORY_CHARS = 24000
CALL_TIMEOUT = 300

QUICK_PROMPTS = {
    "web": "Cari berita terbaru tentang perkembangan AI open source dan rangkum poin pentingnya.",
    "brainstorm": "Bantu aku brainstorming ide. Tanyakan dulu topik yang ingin aku kembangkan.",
    "plan": "Bantu aku membuat rencana langkah demi langkah. Tanyakan dulu tujuan dan batas waktunya.",
    "code": "Tuliskan fungsi Python untuk mengecek apakah sebuah string adalah palindrom, lengkap dengan contoh pemakaian.",
    "file": "Aku akan mengunggah sebuah file. Jelaskan apa saja yang bisa kamu lakukan untuk menganalisis dan mengeditnya.",
}

ICON_CODE = '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="m8 7-5 5 5 5M16 7l5 5-5 5"/></svg>'
ICON_SEARCH = '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/></svg>'
ICON_FILE = '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z"/><path d="M14 3v5h5"/></svg>'

CARDS = [
    ("code", ICON_CODE, "Tulis Kode", "Asisten Kode", "Tulis kode yang bersih dan siap pakai dalam hitungan detik."),
    ("web", ICON_SEARCH, "Cari", "Cari di Web", "Temukan info terbaru di web dan rangkum poin pentingnya."),
    ("file", ICON_FILE, "Analisis", "Analisis File", "Baca, rangkum, dan edit gambar, PDF, atau file kode."),
]

_CHECK = "✓"
_SVG_SPIN = ('<svg class="ao-spin" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" '
             'stroke-linecap="round"><path d="M12 3a9 9 0 1 0 9 9" /></svg>')

SPARKLE = ("data:image/svg+xml;utf8,%3Csvg xmlns='http://www.w3.org/2000/svg' width='22' height='22' viewBox='0 0 24 24'%3E"
           "%3Cpath fill='%23c77be6' d='M12 1.5c.6 5.6 4.9 9.9 10.5 10.5-5.6.6-9.9 4.9-10.5 10.5C11.4 16.9 7.1 12.6 1.5 12 7.1 11.4 11.4 7.1 12 1.5z'/%3E%3C/svg%3E")

CSS = """
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600&family=JetBrains+Mono:wght@400;500&display=swap');
:root{--bg:#0a0610;--panel:#120c19;--panel2:#1a1322;--line:rgba(255,255,255,.12);--text:#f4f0f8;--muted:#9b94a6;--accent:#c06be0;--accent2:#8b2fc9}
html,body,.stApp{font-family:'Inter',system-ui,-apple-system,sans-serif}
.stApp{background:radial-gradient(1000px 560px at 92% -12%,#4d2c61 0%,rgba(77,44,97,0) 68%),linear-gradient(180deg,#1b1024 0%,#0e0814 45%,#08050c 100%);color:var(--text)}
#MainMenu,footer,[data-testid="stToolbar"],[data-testid="stDecoration"],[data-testid="stBottom"]{display:none!important}
header[data-testid="stHeader"]{background:transparent}
.block-container{max-width:760px;padding-top:2rem;padding-bottom:3rem}
/* hero */
.ao-hero{text-align:center;padding:5vh 0 0;animation:aoIn .6s both}
.ao-hero h1{font-size:1.5rem;font-weight:400;letter-spacing:-.01em;margin:0 0 4.2rem;color:var(--text);padding:0}
.ao-hint{color:var(--muted);font-size:.78rem;margin:-3.4rem 0 2.6rem}
@keyframes aoIn{from{opacity:0;transform:translateY(10px)}to{opacity:1;transform:none}}
/* chips */
.st-key-chips [data-testid="stHorizontalBlock"]{gap:.6rem;flex-wrap:wrap}
.st-key-chips [data-testid="stColumn"],.st-key-chips [data-testid="column"]{flex:0 0 auto!important;width:auto!important;min-width:0!important}
.st-key-chips button{flex-direction:row-reverse;gap:.45rem;background:rgba(0,0,0,.45);border:1px solid rgba(255,255,255,.16);border-radius:999px;padding:.32rem .9rem;min-height:0;height:auto;color:var(--text);font-size:.74rem;font-weight:400;white-space:nowrap;width:auto;transition:border-color .2s,background .2s}
.st-key-chips button:hover{border-color:var(--accent);background:rgba(192,107,224,.12);color:#fff}
.st-key-chips button p{font-size:.74rem}
/* composer */
.st-key-composer{background:linear-gradient(180deg,rgba(255,255,255,.07),rgba(255,255,255,.025));border:1px solid rgba(255,255,255,.2);border-radius:22px;padding:.9rem 1.1rem .75rem;margin:.9rem 0 .9rem;gap:.2rem;backdrop-filter:blur(14px);box-shadow:0 10px 40px rgba(0,0,0,.35)}
.st-key-composer:focus-within{border-color:rgba(192,107,224,.7)}
.st-key-composer [data-testid="stTextArea"]{position:relative}
.st-key-composer [data-testid="stTextArea"]::before{content:"";position:absolute;left:0;top:.45rem;width:22px;height:22px;background:url("__SPARKLE__") no-repeat center/contain;z-index:2;pointer-events:none}
.st-key-composer [data-baseweb="textarea"],.st-key-composer [data-baseweb="base-input"],.st-key-composer textarea{background:transparent!important;border:0!important;box-shadow:none!important}
.st-key-composer textarea{padding:.55rem .2rem .55rem 2.3rem!important;font-size:.95rem;color:var(--text)!important;min-height:64px;overflow-y:hidden!important;scrollbar-width:none!important}
.st-key-composer textarea::-webkit-scrollbar,.st-key-composer textarea::-webkit-scrollbar-button,.st-key-composer textarea::-webkit-scrollbar-thumb,.st-key-composer textarea::-webkit-scrollbar-track{display:none!important;width:0!important;height:0!important;background:transparent!important}
.st-key-composer textarea{overflow:hidden!important;scrollbar-color:transparent transparent!important;scrollbar-width:none!important}
.st-key-composer,.st-key-composer [data-testid="stVerticalBlock"],.st-key-composer [data-testid="stTextArea"],.st-key-composer [data-baseweb="textarea"],.st-key-composer textarea{overflow-y:hidden!important;scrollbar-width:none!important;-ms-overflow-style:none!important}
.st-key-composer::-webkit-scrollbar,.st-key-composer *::-webkit-scrollbar{display:none!important;width:0!important;height:0!important}
.st-key-composer textarea::placeholder{color:#7d7589}
.st-key-composer [data-testid="InputInstructions"]{display:none}
.st-key-composer [data-testid="stHorizontalBlock"]:not(.st-key-attprev){flex-wrap:nowrap!important;align-items:center;gap:.15rem}
.st-key-composer [data-testid="stHorizontalBlock"]:not(.st-key-attprev) [data-testid="stColumn"],.st-key-composer [data-testid="stHorizontalBlock"]:not(.st-key-attprev) [data-testid="column"]{flex:0 0 auto!important;width:auto!important;min-width:0!important;position:relative}
.st-key-composer [data-testid="stHorizontalBlock"]:not(.st-key-attprev)>div:nth-child(3){flex:1 1 auto!important}
.st-key-composer [data-testid="stPopover"] button{background:transparent;border:0;color:#d4ccdd;font-size:.75rem;padding:.3rem .55rem;min-height:0;gap:.35rem;box-shadow:none}
.st-key-composer [data-testid="stPopover"] button:hover{color:#fff;background:rgba(255,255,255,.06)}
.st-key-composer [data-testid="stPopover"] button p{font-size:.75rem}
.st-key-composer [data-testid="stPopover"] button>div>[data-testid="stIconMaterial"]:last-child,.st-key-composer [data-testid="stPopover"] button svg:last-child:not(:first-child){display:none}
.st-key-composer .stButton>button{padding:0}
.st-key-mic button,.st-key-send button{width:34px;height:34px;min-height:34px;border-radius:50%!important;padding:0!important;display:flex;align-items:center;justify-content:center}
.st-key-mic button p,.st-key-send button p{display:none}
.st-key-mic button{background:#26222d;border:0;color:#d9d2e2}
.st-key-send button{background:linear-gradient(180deg,#b13fdc,#7d22b8);border:0;color:#fff;box-shadow:0 4px 16px rgba(160,60,210,.45);position:relative;transition:background .25s ease,box-shadow .25s ease,transform .18s ease}
.st-key-send button:hover{filter:brightness(1.12);transform:none;background:linear-gradient(180deg,#bd4de6,#8a2cc6);color:#fff}
.st-key-mic,.st-key-send{display:flex;justify-content:flex-end}
/* tombol kirim (pesawat kertas) <-> tombol stop (segitiga) saat loading: morph mulus.
   Streamlit memasang data-test-script-state="running" di .stApp selama script berjalan,
   jadi transformasi terjadi otomatis tanpa render ulang. */
.st-key-send button{isolation:isolate;overflow:visible}
.st-key-send button [data-testid="stIconMaterial"],.st-key-send button svg{transition:opacity .18s ease,transform .3s cubic-bezier(.3,.9,.3,1.2)}
.st-key-send button::after{content:"";position:absolute;left:50%;top:50%;width:12px;height:12px;background:#fff;clip-path:polygon(12% 0,12% 100%,100% 50%);opacity:0;transform:translate(-50%,-50%) rotate(90deg) scale(.2);transition:opacity .18s ease,transform .32s cubic-bezier(.3,.9,.3,1.25);z-index:1;pointer-events:none}
.stApp[data-test-script-state="running"] .st-key-send button [data-testid="stIconMaterial"],.stApp[data-test-script-state="running"] .st-key-send button svg,.stApp[data-test-script-state="rerunRequested"] .st-key-send button [data-testid="stIconMaterial"],.stApp[data-test-script-state="rerunRequested"] .st-key-send button svg,.stApp[data-test-script-state="stopRequested"] .st-key-send button [data-testid="stIconMaterial"],.stApp[data-test-script-state="stopRequested"] .st-key-send button svg{transform:rotate(-90deg) scale(.4);opacity:0}
.stApp[data-test-script-state="running"] .st-key-send button::after,.stApp[data-test-script-state="rerunRequested"] .st-key-send button::after,.stApp[data-test-script-state="stopRequested"] .st-key-send button::after{opacity:1;transform:translate(-50%,-50%) rotate(0deg) scale(1.15)}
.stApp[data-test-script-state="running"] .st-key-send button::before,.stApp[data-test-script-state="rerunRequested"] .st-key-send button::before,.stApp[data-test-script-state="stopRequested"] .st-key-send button::before{content:"";position:absolute;inset:0;border-radius:50%;box-shadow:0 0 0 2px rgba(192,107,224,.4);animation:aoStopPulse 1.4s ease-in-out infinite;pointer-events:none}
@keyframes aoStopPulse{0%,100%{transform:scale(1);opacity:.85}50%{transform:scale(1.25);opacity:.2}}
@media (prefers-reduced-motion:reduce){.st-key-send button::after,.st-key-send button [data-testid="stIconMaterial"],.st-key-send button svg{transition:none!important}.stApp[data-test-script-state="running"] .st-key-send button::before{animation:none!important}}
/* kartu */
[class*="st-key-card_"]{position:relative;background:#050408;border:1px solid rgba(255,255,255,.1);border-radius:16px;padding:.9rem .95rem 1rem;gap:0;min-height:112px}
[class*="st-key-card_"] [data-testid="stElementContainer"]:has(button){position:absolute;top:.85rem;right:.85rem;width:auto!important}
[class*="st-key-card_"] button{background:#1d1a22;border:0;border-radius:8px;color:#e9e3f0;font-size:.64rem;padding:.2rem .6rem;min-height:0;height:auto;width:auto}
[class*="st-key-card_"] button p{font-size:.64rem}
[class*="st-key-card_"] button:hover{background:#2a2433;color:#fff;transform:none}
.ao-card-ic{width:28px;height:28px;border-radius:50%;background:#1b1820;display:flex;align-items:center;justify-content:center;color:#d9d2e2}
.ao-card-t{font-size:.8rem;font-weight:500;margin:.85rem 0 .3rem;color:var(--text)}
.ao-card-d{font-size:.74rem;line-height:1.45;color:var(--muted)}
/* gelembung chat: AO di kiri, pengguna di kanan */
[data-testid="stChatMessage"]{background:transparent!important;padding:.3rem 0;gap:.65rem;align-items:flex-start;animation:aoIn .38s cubic-bezier(.2,.8,.2,1) both}
[data-testid="stChatMessage"]:has([data-testid="stChatMessageContent"][aria-label="Chat message from user"]),
[data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"],[data-testid="chatAvatarIcon-user"]){flex-direction:row-reverse}
[data-testid="stChatMessageContent"]{flex:0 1 auto!important;width:auto;max-width:88%;margin:0!important;padding:.75rem 1rem;border-radius:18px;line-height:1.6;background:var(--panel);border:1px solid var(--line);border-bottom-left-radius:6px}
[data-testid="stChatMessage"]:has([data-testid="stChatMessageContent"][aria-label="Chat message from user"]) [data-testid="stChatMessageContent"],
[data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"],[data-testid="chatAvatarIcon-user"]) [data-testid="stChatMessageContent"]{background:linear-gradient(135deg,#6a2a95,#a23bd0);border-color:#9a46c4;border-bottom-left-radius:18px;border-bottom-right-radius:6px;max-width:80%}
[data-testid="stChatMessageAvatarCustom"]{border-radius:50%!important;border:0!important;background:#1b1820!important;color:#c77be6!important}
[data-testid="stChatMessage"]:has([data-testid="stChatMessageContent"][aria-label="Chat message from assistant"]) [data-testid="stChatMessageAvatarAssistant"],[data-testid="stChatMessage"]:has([data-testid="stChatMessageContent"][aria-label="Chat message from assistant"]) [data-testid="stChatMessageAvatarCustom"]{display:none!important}
[data-testid="stChatMessage"]:has([data-testid="stChatMessageContent"][aria-label="Chat message from assistant"]){padding-left:0!important}
[data-testid="stChatMessage"]:has([data-testid="stChatMessageContent"][aria-label="Chat message from user"]) [data-testid="stChatMessageAvatarCustom"]{background:linear-gradient(135deg,#b13fdc,#7d22b8)!important;color:#fff!important}
[data-testid="stChatMessageContent"] img{border-radius:10px}
/* pesan AO tanpa bubble: teks langsung di atas latar chat */
[data-testid="stChatMessage"]:has([data-testid="stChatMessageContent"][aria-label="Chat message from assistant"]) [data-testid="stChatMessageContent"],
[data-testid="stChatMessage"]:not(:has([data-testid="stChatMessageContent"][aria-label="Chat message from user"])):not(:has([data-testid="stChatMessageAvatarUser"],[data-testid="chatAvatarIcon-user"])) [data-testid="stChatMessageContent"]{background:transparent!important;border:0!important;border-radius:0!important;box-shadow:none!important;padding:.05rem 0!important;max-width:100%!important}
.ao-pills{display:flex;flex-wrap:wrap;gap:.35rem;margin:0 0 .5rem}
.ao-pill{display:inline-flex;align-items:center;gap:.3rem;font-size:.7rem;font-weight:500;padding:.16rem .55rem;border-radius:999px;background:rgba(255,255,255,.14);border:1px solid rgba(255,255,255,.22);color:#f6f0fc;max-width:100%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.ao-pill-s{opacity:.65;font-weight:400}
.ao-pill-n{max-width:160px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.stMarkdown pre,[data-testid="stCode"] pre{border-radius:12px;border:1px solid var(--line);background:#0a0710!important}
code{font-family:'JetBrains Mono',ui-monospace,monospace!important;font-size:.86em}
[data-testid="stExpander"],[data-testid="stStatus"]{border:1px solid var(--line)!important;border-radius:14px!important;background:rgba(18,12,25,.6)!important;margin-bottom:.5rem}
@keyframes aoRingSpin{to{transform:rotateZ(360deg)}}
@keyframes aoStopSpin{to{transform:rotate(360deg)}}
/* loader: 2 busur tumbuh dari bawah -> tetesan naik -> putar 2x -> menutup -> jatuh */
.ao-ld-mini{display:flex;align-items:center;justify-content:center;height:100%;width:100%;gap:0;padding:0;margin:0}
.ao-ld{position:relative;flex:none;width:32px;height:32px;display:inline-block;isolation:isolate}
.ao-ld-bloom{position:absolute;inset:-30%;border-radius:50%;background:radial-gradient(circle,rgba(130,175,255,.3) 0%,rgba(80,110,255,.12) 45%,transparent 70%);filter:blur(3px);animation:aoBloomSeq 5.6s ease-in-out infinite}
.ao-ld-svg{position:absolute;inset:0;width:100%;height:100%;overflow:visible;display:block}
.ao-ld-rot{transform-box:view-box;transform-origin:32px 32px;animation:aoRotSeq 5.6s linear infinite}
.ao-ld-arc{fill:none;stroke:url(#aoRg);stroke-width:2.2;stroke-linecap:round;stroke-dasharray:100;stroke-dashoffset:100;animation:aoArcSeq 5.6s linear infinite}
.ao-ld-dot{fill:#fff;opacity:0;transform-box:fill-box;transform-origin:50% 50%;filter:drop-shadow(0 0 2px #fff) drop-shadow(0 0 5px #7fb2ff) drop-shadow(0 0 11px rgba(70,120,255,.75));animation:aoDotSeq 5.6s linear infinite}
.ao-ld-cap{font-size:.9rem;font-weight:500;display:inline-flex;align-items:center;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;max-width:100%}
.ao-ld-media{display:flex;align-items:center;justify-content:center;width:100%;height:100%;overflow:visible}
.ao-ld-vid{width:100%;height:100%;object-fit:contain;display:block;background:transparent;border-radius:50%}
@keyframes aoArcSeq{0%{stroke-dashoffset:100;opacity:1;stroke-width:2.2}15%{stroke-dashoffset:0;opacity:1;stroke-width:2.2}60%{stroke-dashoffset:0;opacity:1;stroke-width:2.2}78%{stroke-dashoffset:0;opacity:0;stroke-width:1.1}100%{stroke-dashoffset:100;opacity:0;stroke-width:1.1}}
@keyframes aoRotSeq{0%,30%{transform:rotate(0deg)}60%{transform:rotate(720deg)}100%{transform:rotate(720deg)}}
@keyframes aoDotSeq{0%,15%{opacity:0;transform:translateY(25px) scale(.7,1)}18%{opacity:1;transform:translateY(23px) scale(.72,1.3)}26%{opacity:1;transform:translateY(12px) scale(.8,1.25)}30%{opacity:1;transform:translateY(0) scale(1,1)}78%{opacity:1;transform:translateY(0) scale(1,1)}81%{opacity:1;transform:translateY(3px) scale(.8,1.25)}90%{opacity:1;transform:translateY(25px) scale(.82,1.22)}94%{opacity:0;transform:translateY(28px) scale(1,.7)}100%{opacity:0;transform:translateY(25px) scale(.7,1)}}
@keyframes aoBloomSeq{0%,100%{opacity:.62;transform:scale(.92)}45%{opacity:.95;transform:scale(1.05)}80%{opacity:.7;transform:scale(.96)}}
@media (prefers-reduced-motion:reduce){.ao-ld-rot{animation:none!important;transform:none!important}.ao-ld-arc{animation:none!important;stroke-dashoffset:0!important;opacity:1!important}.ao-ld-dot{opacity:1!important;transform:none!important}.ao-ld-bloom{animation:none!important}}
/* baris loader live: iframe orb + label fase (label di-update tanpa restart animasi orb) */
.st-key-ldrow{gap:.55rem!important;align-items:center!important;margin:0 0 .1rem!important;min-height:0!important;row-gap:0!important}
.st-key-ldrow [data-testid="stElementContainer"]{width:auto!important;flex:0 0 auto!important;min-width:0!important;overflow:visible!important}
.st-key-ldrow [data-testid="stElementContainer"]:has(iframe){flex:0 0 40px!important;width:40px!important;height:40px!important;min-width:40px!important;overflow:visible!important}
.st-key-ldrow [data-testid="stMarkdownContainer"]{display:flex!important;align-items:center!important;height:40px!important;margin:0!important;padding:0!important;line-height:1!important}
.st-key-ldrow [data-testid="stMarkdownContainer"] p{margin:0!important;padding:0!important;line-height:1!important}
.st-key-ldrow [data-testid="stElementContainer"]{align-items:center!important}
.st-key-ldrow iframe{border:0!important;background:transparent!important;width:40px!important;height:40px!important;display:block!important;overflow:visible!important}
/* teks glow warna-warni berjalan kiri -> kanan */
.ao-glow{background:linear-gradient(90deg,#cfd8ea 0%,#8fa3c4 14%,#4fd1ff 30%,#c77be6 46%,#ff7ac2 58%,#ffd479 70%,#8fa3c4 86%,#cfd8ea 100%);background-size:280% 100%;-webkit-background-clip:text;background-clip:text;color:transparent;-webkit-text-fill-color:transparent;animation:aoGlowSweep 2.4s linear infinite;filter:drop-shadow(0 0 6px rgba(160,120,255,.5)) drop-shadow(0 0 12px rgba(90,170,255,.3))}
@keyframes aoGlowSweep{from{background-position:0% 0}to{background-position:-280% 0}}
@media (prefers-reduced-motion:reduce){.ao-glow{animation:none!important;background-position:38% 0}}
/* log proses live tanpa kotak */
.ao-log{display:flex;flex-direction:column;gap:.22rem;padding:.05rem 0 .5rem;font-size:.86rem;color:#a9a3b8;line-height:1.45}
.ao-log-open{padding:.1rem 0 .25rem}
/* area log live: iframe transparan tanpa kotak/scrollbar */
[data-testid="stChatMessage"] [data-testid="stElementContainer"]:has(iframe){border:0!important;background:transparent!important;box-shadow:none!important;padding:0!important;overflow:visible!important}
[data-testid="stChatMessage"] iframe{border:0!important;background:transparent!important;display:block;color-scheme:normal}
[data-testid="stChatMessage"] [data-testid="stVerticalBlockBorderWrapper"]:has(iframe){border:0!important;background:transparent!important;box-shadow:none!important;overflow:visible!important}
[data-testid="stChatMessage"] [data-testid="stVerticalBlock"]:has(> [data-testid="stElementContainer"] iframe){gap:0!important}
.ao-log.ao-collapse{animation:none!important}
.ao-log-row{display:flex;align-items:flex-start;gap:.5rem}
.ao-log-ic{flex:none;width:14px;height:14px;margin-top:.15rem;display:inline-flex;align-items:center;justify-content:center;color:#7c768d;font-size:.72rem;line-height:1;font-weight:700}
.ao-log-row.done .ao-log-ic{color:#5fd08a}
.ao-log-row.active .ao-log-ic{color:#dfe9ff}
.ao-log-ic svg{width:14px;height:14px;display:block}
.ao-spin{animation:aoRingSpin 1s linear infinite}
.ao-log-tx{flex:1 1 auto;min-width:0;overflow-wrap:anywhere}
.ao-log-row.done .ao-log-tx{color:#8b859e}
.ao-log-row.active .ao-log-tx{font-weight:500}
.ao-log-row.active .ao-log-tx{font-weight:500}
.ao-log-sub{margin:-.02rem 0 .05rem 1.4rem;font-size:.78rem;color:#8b859e;overflow-wrap:anywhere}
.ao-log-sub a{color:#a9c8ff;text-decoration:none;border-bottom:1px solid rgba(169,200,255,.3)}
.ao-log-pre{margin:.02rem 0 .15rem 1.4rem;padding:0;font-family:'JetBrains Mono',ui-monospace,monospace;font-size:.71rem;line-height:1.5;color:#a9a3b8;white-space:pre-wrap;overflow-wrap:anywhere;max-height:110px;overflow:hidden;-webkit-mask-image:linear-gradient(180deg,#000 68%,transparent);mask-image:linear-gradient(180deg,#000 68%,transparent)}
.ao-log-err{margin:.02rem 0 .1rem 1.4rem;font-size:.78rem;color:#ff9d9d}
.ao-done{display:flex;align-items:center;gap:.38rem;font-size:.72rem;color:#7f7990;padding:.1rem 0 .6rem}
.ao-done-ic{display:inline-flex;align-items:center;justify-content:center;width:14px;height:14px;border-radius:50%;background:rgba(95,208,138,.14);color:#5fd08a;font-size:.6rem;line-height:1;font-weight:700}
.ao-done-ic.ao-stop-ic{background:rgba(255,170,90,.16);color:#ffb066;font-size:.55rem}
.ao-stopped{font-size:.8rem;color:#ffb066;opacity:.9;padding:.1rem 0 .5rem}
.stDownloadButton>button{background:var(--panel2);color:var(--text);border:1px solid var(--line);border-radius:14px}
.stDownloadButton>button:hover{border-color:var(--accent);color:#fff}
[data-testid="stElementContainer"]:has(iframe[height="0"]){position:absolute;height:0;overflow:hidden;visibility:hidden}
@media (max-width:640px){
  .block-container{padding-left:.75rem;padding-right:.75rem}
  [data-testid="stChatMessageContent"],[data-testid="stChatMessage"]:has([data-testid="stChatMessageContent"][aria-label="Chat message from user"]) [data-testid="stChatMessageContent"],[data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"],[data-testid="chatAvatarIcon-user"]) [data-testid="stChatMessageContent"]{max-width:94%}
  .ao-hero{padding-top:2vh}.ao-hero h1{font-size:1.25rem;margin-bottom:3rem}
}
""".replace("__SPARKLE__", SPARKLE)


EXTRA_CSS = """
/* kotak input: hilangkan seluruh gaya bawaan Streamlit */
.st-key-composer [data-baseweb="textarea"],.st-key-composer [data-baseweb="textarea"] *,.st-key-composer [data-testid="stTextAreaRootElement"],.st-key-composer [data-testid="stTextAreaRootElement"] *{background:transparent!important;background-color:transparent!important;border:0!important;box-shadow:none!important;outline:none!important}
.st-key-composer textarea{resize:none!important;caret-color:#c06be0}
.st-key-composer [data-testid="stTextArea"] label{display:none}
.st-key-composer [data-testid="stTextArea"]{margin:0;transform:translateY(44px)}
.st-key-composer [data-testid="stPopover"] button [data-testid="stIconMaterial"]:not(:first-child),.st-key-composer [data-testid="stPopover"] button svg:not(:first-child){display:none!important}
/* popup umum */
[data-testid="stPopoverBody"]{background:#150e1d!important;border:1px solid rgba(255,255,255,.12)!important;border-radius:18px!important;box-shadow:0 18px 50px rgba(0,0,0,.55)!important;padding:.5rem!important}
[data-testid="stPopoverBody"]:has(.st-key-modebox){width:min(340px,90vw)!important;min-width:0!important;max-height:none!important;overflow:visible!important;padding:.65rem!important}
/* popup lampiran (Lampirkan) */
[data-testid="stPopoverBody"]:has([class*="st-key-up_"]){width:min(260px,92vw)!important;max-height:none!important;overflow:visible!important;padding:.35rem!important}
[data-testid="stPopoverBody"]:has([class*="st-key-up_"]) [data-testid="stVerticalBlock"]{gap:.1rem!important}
[class*="st-key-up_"]{--lbl:"";--ic:none;position:relative}
[class*="st-key-up_img"]{--lbl:"Tambahkan gambar";--ic:url("__ICON_IMG__")}
[class*="st-key-up_file"]{--lbl:"Tambahkan file";--ic:url("__ICON_FILE__")}
[class*="st-key-up_"] [data-testid="stWidgetLabel"],[class*="st-key-up_"] label{display:none!important}
[class*="st-key-up_"] [data-testid="stFileUploaderDropzone"]{min-height:0!important;height:auto!important;padding:0!important;background:transparent!important;border:0!important;gap:.1rem!important}
[class*="st-key-up_"] [data-testid="stFileUploaderDropzoneInstructions"],[class*="st-key-up_"] small{display:none!important}
[class*="st-key-up_"] [data-testid="stFileUploaderDropzone"] button{width:100%!important;justify-content:flex-start!important;gap:.9rem!important;background:transparent!important;border:0!important;box-shadow:none!important;padding:.55rem .65rem!important;border-radius:12px!important;color:#eee8f5;min-height:0!important;height:auto!important;line-height:1.2;transition:background .15s}
[class*="st-key-up_"] [data-testid="stFileUploaderDropzone"] button:hover{background:rgba(255,255,255,.07)!important}
[class*="st-key-up_"] [data-testid="stFileUploaderDropzone"] button>*{display:none!important}
[class*="st-key-up_"] [data-testid="stFileUploaderDropzone"] button::before{content:"";flex:none;width:19px;height:19px;background:currentColor;-webkit-mask:var(--ic) center/contain no-repeat;mask:var(--ic) center/contain no-repeat}
[class*="st-key-up_"] [data-testid="stFileUploaderDropzone"] button::after{content:var(--lbl);font-size:.88rem;font-weight:400}
[class*="st-key-up_"] [data-testid="stFileUploaderFile"]{background:rgba(255,255,255,.06);border-radius:10px;margin:.15rem .2rem;padding:.2rem .45rem;width:auto!important}
[class*="st-key-up_"] [data-testid="stFileUploaderFileName"]{font-size:.76rem;color:#e9e3f0;max-width:150px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
[class*="st-key-up_"] [data-testid="stFileUploaderDeleteBtn"] button{width:22px!important;height:22px!important;min-height:22px!important;border-radius:50%!important;padding:0!important;background:transparent!important;border:0!important;color:#d9cfe6!important}
[class*="st-key-up_"] [data-testid="stFileUploaderPagination"]{font-size:.66rem;color:#9b94a6;margin:.15rem 0 0}
[class*="st-key-up_"] [data-testid="stFileChips"]{gap:.3rem!important;align-items:center;flex-wrap:wrap!important}
[class*="st-key-up_"] [data-testid="stFileChip"]{min-width:0!important;background:rgba(192,107,224,.12)!important;border:1px solid rgba(192,107,224,.32)!important;border-radius:12px!important;padding:.2rem .4rem!important;gap:.4rem!important}
[class*="st-key-up_"] [data-testid="stFileChip"] img,[class*="st-key-up_"] [data-testid="stFileChipImagePreview"]{border-radius:7px!important;width:30px!important;height:30px!important;object-fit:cover}
[class*="st-key-up_"] [data-testid="stFileChipName"]{font-size:.74rem!important;color:#f2ecf9!important;max-width:130px}
[class*="st-key-up_"] [data-testid="stFileChipDeleteBtn"] button{display:flex!important;align-items:center;justify-content:center;width:20px!important;height:20px!important;min-height:20px!important;border-radius:50%!important;background:transparent!important;border:0!important;color:#d9cfe6!important;padding:0!important}
.ao-attach-note{color:#8b8497;font-size:.7rem;padding:.35rem .8rem .2rem;border-top:1px solid rgba(255,255,255,.09);margin-top:.3rem}
/* preview lampiran di atas kolom chat (di dalam kotak input) */
.st-key-attprev{position:relative!important;box-sizing:border-box;min-height:116px!important;padding:.45rem 0 .25rem!important;margin:-.6rem 0 .2rem!important;border-bottom:1px solid rgba(255,255,255,.08);transform:translateY(44px)}
.st-key-attprev [class*="st-key-remove_att_"]{position:absolute!important;width:1px!important;height:1px!important;min-height:0!important;margin:0!important;padding:0!important;overflow:hidden!important;opacity:0!important;pointer-events:none!important}
.ao-apv-row{display:flex;flex-wrap:wrap;gap:.45rem;align-items:flex-start;min-height:100px;box-sizing:border-box;padding:.05rem 0 .25rem}
.ao-apv{position:relative;display:flex;align-items:center;gap:.45rem;background:rgba(255,255,255,.06);border:1px solid rgba(255,255,255,.16);border-radius:12px;padding:.22rem .55rem .22rem .28rem;max-width:200px;animation:aoIn .22s both}
.ao-apv-image{padding:0;width:106px;height:94px;overflow:visible;border-radius:10px;background:rgba(255,255,255,.04);box-shadow:0 4px 12px rgba(0,0,0,.2)}
.ao-apv-img{width:102px;height:90px;border-radius:9px;object-fit:cover;display:block}
.ao-apv-x{position:absolute;top:-7px;right:-7px;z-index:6;display:flex;align-items:center;justify-content:center;width:19px;height:19px;padding:0;border:1px solid rgba(255,255,255,.3);border-radius:50%;background:rgba(8,6,14,.92);color:#e6dfed;font:500 14px/1 Inter,system-ui,sans-serif;cursor:pointer;box-shadow:0 2px 8px rgba(0,0,0,.42);transition:transform .16s ease,background .16s ease,border-color .16s ease}
.ao-apv-x:hover{transform:scale(1.08);background:#281b35;border-color:#c06be0;color:#fff}
.ao-apv-ic{width:40px;height:40px;border-radius:9px;background:rgba(192,107,224,.16);border:1px solid rgba(192,107,224,.35);display:flex;align-items:center;justify-content:center;font-size:.56rem;font-weight:600;color:#e6d6fb;letter-spacing:.03em}
.ao-apv-meta{display:flex;flex-direction:column;min-width:0}
.ao-apv-n{font-size:.72rem;color:#f2ecf9;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;max-width:120px}
.ao-apv-s{font-size:.63rem;color:#8d87a0}
/* popup mode otak: geser otak untuk pindah level */
.ao-mode-d{font-size:.7rem;color:#b9b1c6;line-height:1.35;margin-top:.25rem;text-align:center}
.ao-mode-d b{color:var(--c);font-weight:650}
.ao-mode-d.m-low{--c:#4fd1ff}.ao-mode-d.m-medium{--c:#a66bff}.ao-mode-d.m-max{--c:#ff4fa8}
.ao-mode-control{--mode-accent:#4fd1ff;position:relative;padding:.75rem .8rem .4rem;border:1px solid rgba(166,153,255,.2);border-radius:16px;background:radial-gradient(ellipse at 50% 115%,rgba(92,70,190,.18),transparent 65%),linear-gradient(145deg,rgba(30,24,48,.94),rgba(13,11,25,.97));box-shadow:inset 0 1px rgba(255,255,255,.06),0 12px 28px rgba(0,0,0,.28)}
.ao-mode-control.m-medium{--mode-accent:#a66bff}.ao-mode-control.m-max{--mode-accent:#ff4fa8}
.ao-mode-head{display:flex;align-items:center;justify-content:space-between;gap:.5rem}
.ao-mode-brand{display:flex;align-items:center;gap:.5rem;min-width:0}
.ao-mode-mark{width:27px;height:27px;display:grid;place-items:center;flex:none;border-radius:9px;color:#d8ccff;font-size:1.15rem;background:linear-gradient(145deg,rgba(116,91,255,.28),rgba(50,38,94,.36));border:1px solid rgba(173,154,255,.25);box-shadow:0 0 14px rgba(119,91,255,.18)}
.ao-mode-title{font-size:.78rem;font-weight:700;letter-spacing:.09em;text-transform:uppercase;color:#f4f0ff}
.ao-mode-caption{font-size:.56rem;color:#8e87a4;letter-spacing:.12em;text-transform:uppercase;margin-top:.08rem}
.ao-mode-current{flex:none;padding:.2rem .5rem;border-radius:999px;color:var(--mode-accent);font-size:.57rem;font-weight:700;letter-spacing:.1em;text-transform:uppercase;background:color-mix(in srgb,var(--mode-accent) 12%,transparent);border:1px solid color-mix(in srgb,var(--mode-accent) 35%,transparent)}
.ao-spectrum{position:relative;margin:.8rem .15rem .45rem;height:38px}
.ao-spectrum-rail{position:absolute;left:0;right:0;top:50%;height:7px;transform:translateY(-50%);border-radius:99px;background:linear-gradient(90deg,#35d8ff 0%,#6275ff 48%,#b34dff 72%,#ff5ac8 100%);box-shadow:0 0 14px rgba(102,91,255,.26)}
.ao-spectrum-progress{position:absolute;left:0;top:50%;height:7px;width:var(--progress);transform:translateY(-50%);border-radius:99px;background:linear-gradient(90deg,#a9f3ff,var(--mode-accent));box-shadow:0 0 13px color-mix(in srgb,var(--mode-accent) 72%,transparent);transition:width .32s cubic-bezier(.2,.8,.2,1)}
.ao-spectrum-dot{position:absolute;z-index:1;top:50%;width:8px;height:8px;border-radius:50%;transform:translate(-50%,-50%);background:#281e3a;border:1px solid rgba(235,224,255,.65);box-shadow:0 0 5px rgba(255,255,255,.14)}
.ao-spectrum-dot.p0{left:0}.ao-spectrum-dot.p1{left:50%}.ao-spectrum-dot.p2{left:100%}
.ao-spectrum-thumb{position:absolute;z-index:2;top:50%;left:var(--progress);width:30px;height:30px;transform:translate(-50%,-50%);border-radius:50%;background:radial-gradient(circle at 35% 28%,#fff 0,#c8d5ff 18%,var(--mode-accent) 53%,#17102c 100%);border:2px solid rgba(239,236,255,.92);box-shadow:0 0 0 3px rgba(19,14,35,.94),0 0 17px color-mix(in srgb,var(--mode-accent) 75%,transparent);transition:left .32s cubic-bezier(.2,.8,.2,1),box-shadow .25s ease}
.ao-spectrum-thumb::after{content:"";position:absolute;inset:0;background:url("__BRAIN__") center/17px no-repeat;filter:brightness(0) invert(1);opacity:.95}
.ao-spectrum-labels{display:flex;justify-content:space-between;margin:0 .05rem;color:#78718e;font-size:.53rem;font-weight:700;letter-spacing:.12em;text-transform:uppercase}
.st-key-mode_slider{position:absolute!important;z-index:5!important;top:52px!important;left:0!important;right:0!important;height:34px!important;margin:0!important;opacity:0!important;overflow:hidden!important;cursor:ew-resize!important}
.st-key-mode_slider [data-testid="stSlider"]{height:34px!important;padding:0!important;cursor:ew-resize!important}
.st-key-modecontrol{position:relative}
/* jawaban AO muncul bertahap dengan efek fade + blur */
@keyframes aoLineReveal{from{opacity:0;filter:blur(8px);transform:translateY(7px)}to{opacity:1;filter:blur(0);transform:translateY(0)}}
[data-testid="stChatMessage"]:has([aria-label="Chat message from assistant"]) [data-testid="stChatMessageContent"] .stMarkdown p,
[data-testid="stChatMessage"]:has([aria-label="Chat message from assistant"]) [data-testid="stChatMessageContent"] .stMarkdown h1,
[data-testid="stChatMessage"]:has([aria-label="Chat message from assistant"]) [data-testid="stChatMessageContent"] .stMarkdown h2,
[data-testid="stChatMessage"]:has([aria-label="Chat message from assistant"]) [data-testid="stChatMessageContent"] .stMarkdown h3,
[data-testid="stChatMessage"]:has([aria-label="Chat message from assistant"]) [data-testid="stChatMessageContent"] .stMarkdown li,
[data-testid="stChatMessage"]:has([aria-label="Chat message from assistant"]) [data-testid="stChatMessageContent"] [data-testid="stCodeBlock"]{animation:aoLineReveal .58s cubic-bezier(.2,.75,.25,1) both}
[data-testid="stChatMessage"]:has([aria-label="Chat message from assistant"]) [data-testid="stChatMessageContent"] .stMarkdown>*:nth-child(2){animation-delay:.08s}
[data-testid="stChatMessage"]:has([aria-label="Chat message from assistant"]) [data-testid="stChatMessageContent"] .stMarkdown>*:nth-child(3){animation-delay:.16s}
[data-testid="stChatMessage"]:has([aria-label="Chat message from assistant"]) [data-testid="stChatMessageContent"] .stMarkdown>*:nth-child(4){animation-delay:.24s}
[data-testid="stChatMessage"]:has([aria-label="Chat message from assistant"]) [data-testid="stChatMessageContent"] .stMarkdown>*:nth-child(n+5){animation-delay:.3s}
/* popover, dialog, menu, dan tooltip tampil lembut, bukan mendadak */
@keyframes aoPopupIn{from{opacity:0;filter:blur(5px)}to{opacity:1;filter:blur(0)}}
[data-baseweb="popover"],[role="dialog"],[data-testid="stTooltipContent"],[data-testid="stSelectboxVirtualDropdown"]{animation:aoPopupIn .24s cubic-bezier(.2,.8,.2,1) both;transform-origin:top center}
@media (prefers-reduced-motion:reduce){[data-testid="stChatMessage"]:has([aria-label="Chat message from assistant"]) [data-testid="stChatMessageContent"] .stMarkdown p,[data-testid="stChatMessage"]:has([aria-label="Chat message from assistant"]) [data-testid="stChatMessageContent"] .stMarkdown h1,[data-testid="stChatMessage"]:has([aria-label="Chat message from assistant"]) [data-testid="stChatMessageContent"] .stMarkdown h2,[data-testid="stChatMessage"]:has([aria-label="Chat message from assistant"]) [data-testid="stChatMessageContent"] .stMarkdown h3,[data-testid="stChatMessage"]:has([aria-label="Chat message from assistant"]) [data-testid="stChatMessageContent"] .stMarkdown li,[data-testid="stChatMessage"]:has([aria-label="Chat message from assistant"]) [data-testid="stChatMessageContent"] [data-testid="stCodeBlock"],[data-baseweb="popover"],[role="dialog"],[data-testid="stTooltipContent"],[data-testid="stSelectboxVirtualDropdown"]{animation:none!important}}
/* bola plasma */
.ao-orb{position:relative;width:128px;height:128px;margin:0 auto 1.5rem;border-radius:50%;background:radial-gradient(circle,#07040d 30%,#000 100%);overflow:hidden;isolation:isolate;box-shadow:0 0 40px 6px rgba(120,110,255,.38),0 0 90px 20px rgba(255,80,190,.2);animation:aoGlow 7s ease-in-out infinite}
.ao-orb-in{position:absolute;inset:0;animation:aoBreath 7s ease-in-out infinite}
.ao-orb-in i{position:absolute;border-radius:50%;mix-blend-mode:screen}
.ao-orb-in i:nth-child(1){inset:-35%;background:conic-gradient(from 0deg at 42% 58%,rgba(0,0,0,0) 0%,#4cc9ff 14%,#fff 24%,rgba(0,0,0,0) 38%,#ff3fa4 54%,#6a4bff 68%,rgba(0,0,0,0) 84%);filter:blur(13px);animation:aoSpin 8s linear infinite}
.ao-orb-in i:nth-child(2){inset:-15%;background:radial-gradient(ellipse 42% 26% at 34% 64%,#ff2f9c 0%,rgba(255,47,156,0) 70%),radial-gradient(ellipse 38% 20% at 44% 36%,#7fe3ff 0%,rgba(127,227,255,0) 70%);filter:blur(9px);animation:aoSpin 12s linear infinite reverse}
.ao-orb-in i:nth-child(3){inset:-10%;background:linear-gradient(125deg,rgba(255,255,255,0) 38%,rgba(255,255,255,.95) 50%,rgba(255,255,255,0) 62%);filter:blur(7px);animation:aoSwirl 9s ease-in-out infinite alternate}
.ao-orb::after{content:"";position:absolute;inset:0;border-radius:50%;z-index:2;box-shadow:inset 0 0 5px 1px rgba(255,255,255,.95),inset 0 0 20px 3px rgba(255,160,225,.6),inset 0 0 46px 8px rgba(100,110,255,.4);animation:aoBreath 7s ease-in-out infinite}
@keyframes aoSpin{to{transform:rotate(360deg)}}
@keyframes aoSwirl{0%{transform:rotate(-40deg) scale(.9)}100%{transform:rotate(60deg) scale(1.15)}}
@keyframes aoBreath{0%,100%{filter:brightness(1)}50%{filter:brightness(.36)}}
@keyframes aoGlow{0%,100%{box-shadow:0 0 40px 6px rgba(120,110,255,.38),0 0 90px 20px rgba(255,80,190,.2)}50%{box-shadow:0 0 18px 2px rgba(120,110,255,.14),0 0 50px 8px rgba(255,80,190,.07)}}
@media (prefers-reduced-motion:reduce){.ao-orb,.ao-orb-in,.ao-orb-in i,.ao-orb::after{animation:none!important}}
.ao-hero h1{margin-bottom:3.4rem}
/* tombol komposer: hanya ikon */
.st-key-composer [data-testid="stPopover"] button p,.st-key-composer [data-testid="stPopover"] button [data-testid="stMarkdownContainer"]{display:none!important}
.st-key-composer [data-testid="stPopover"] button>:last-child:not(:first-child),.st-key-composer [data-testid="stPopover"] button>div>:last-child:not(:first-child){display:none!important}
.st-key-composer [data-testid="stPopover"] button{width:34px;height:34px;min-height:34px;padding:0!important;border-radius:50%!important;justify-content:center;gap:0}
"""


def _svg_uri(svg: str) -> str:
    return "data:image/svg+xml;utf8," + quote(svg, safe="/:=,' ")


_BRAIN = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="white" stroke-width="1.7" '
          'stroke-linecap="round" stroke-linejoin="round"><path d="M12 5a3 3 0 0 0-5.7-1.3A3.5 3.5 0 0 0 4 9a3.5 3.5 0 0 0 .5 6.5A3 3 0 0 0 9 19a3 3 0 0 0 3-1.5"/>'
          '<path d="M12 5a3 3 0 0 1 5.7-1.3A3.5 3.5 0 0 1 20 9a3.5 3.5 0 0 1-.5 6.5A3 3 0 0 1 15 19a3 3 0 0 1-3-1.5"/>'
          '<path d="M12 5v12.5M9 9.5h3M15 9.5h-3M9 14h3M15 14h-3"/></svg>')
_IMG = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="black" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'
        '<rect x="3" y="3" width="18" height="18" rx="2"/><circle cx="9" cy="9" r="2"/><path d="m21 15-3.1-3.1a2 2 0 0 0-2.8 0L6 21"/></svg>')
_CLIP = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="black" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'
         '<path d="m21.44 11.05-9.19 9.19a6 6 0 0 1-8.49-8.49l8.57-8.57A4 4 0 1 1 18 8.84l-8.59 8.57a2 2 0 0 1-2.83-2.83l8.49-8.48"/></svg>')
CSS += (EXTRA_CSS.replace("__BRAIN__", _svg_uri(_BRAIN)).replace("__ICON_IMG__", _svg_uri(_IMG))
        .replace("__ICON_FILE__", _svg_uri(_CLIP)))

MODES = {"Low": (0.30, 512), "Medium": (0.60, 1024), "Max": (1.20, 2048)}
MODE_INFO = {
    "Low": "Cepat dan fokus. Jawaban ringkas dan lebih konsisten.",
    "Medium": "Seimbang. Cocok untuk sebagian besar tugas sehari-hari.",
    "Max": "Mendalam dan kreatif. Jawaban panjang dan lebih variatif.",
}


CSS_CHAT_MODE = """
.st-key-composer{position:fixed;bottom:1rem;left:0;right:0;margin-left:auto;margin-right:auto;width:min(740px,calc(100vw - 1.5rem));z-index:50;background:rgba(18,12,25,.94)}
.block-container{padding-bottom:10rem}
"""

ENTER_JS = """<script>
const d = window.parent.document;
function bind(){
  d.querySelectorAll('.st-key-composer [data-testid="stPopover"] button *').forEach(n => {
    if(!n.children.length && /^(expand_more|expand_less|keyboard_arrow_down|keyboard_arrow_up)$/.test(n.textContent.trim())) n.style.display = 'none';
  });
  const ta = d.querySelector('.st-key-composer textarea');
  if(ta && !ta.dataset.aoHint){ ta.dataset.aoHint = '1'; ta.setAttribute('enterkeyhint', 'send'); }
  if(ta && !ta.dataset.aoAutoGrow){
    ta.dataset.aoAutoGrow = '1';
    const resize = () => {
      // Hindari scrollbar internal textarea: tingginya mengikuti isi, dibatasi ruang
      // yang tersedia di viewport, dan overflow tetap dipotong tanpa scrollbar.
      const maxHeight = Math.max(86, Math.floor(d.documentElement.clientHeight - 220));
      ta.style.setProperty('overflow', 'hidden', 'important');
      ta.style.setProperty('overflow-y', 'hidden', 'important');
      ta.style.setProperty('scrollbar-width', 'none', 'important');
      ta.style.setProperty('scrollbar-color', 'transparent transparent', 'important');
      // Streamlit/BaseWeb can recreate the textarea wrapper with its own scrolling.
      const wrapper = ta.closest('[data-baseweb="textarea"]');
      if(wrapper){
        wrapper.style.setProperty('overflow', 'hidden', 'important');
        wrapper.style.setProperty('scrollbar-width', 'none', 'important');
        wrapper.style.setProperty('scrollbar-color', 'transparent transparent', 'important');
      }
      ta.style.height = 'auto';
      ta.style.height = Math.min(maxHeight, Math.max(86, ta.scrollHeight)) + 'px';
    };
    ta.addEventListener('input', resize);
    ta.addEventListener('change', resize);
    requestAnimationFrame(resize);
  }
}
bind();
new MutationObserver(bind).observe(d.body, {childList:true, subtree:true});

// Delegasi di document tetap aktif saat Streamlit mengganti textarea setelah chat dimulai.
if(!d.__aoEnterBound){
  d.__aoEnterBound = true;
  d.addEventListener('keydown', e => {
    const ta = e.target;
    if(!ta || !ta.matches || !ta.matches('.st-key-composer textarea')) return;
    if((e.key !== 'Enter' && e.keyCode !== 13) || e.shiftKey || e.isComposing) return;
    const app = d.querySelector('.stApp');
    const state = app ? app.getAttribute('data-test-script-state') : '';
    if(state === 'running' || state === 'stopRequested' || state === 'rerunRequested'){
      e.preventDefault();
      return;
    }
    const send = d.querySelector('.st-key-send button');
    if(!send || send.disabled) return;
    e.preventDefault();
    ta.blur();
    // Streamlit menyimpan perubahan textarea saat blur; klik setelah flush widget state.
    setTimeout(() => {
      const currentSend = d.querySelector('.st-key-send button');
      if(currentSend && !currentSend.disabled) currentSend.click();
    }, 140);
  }, true);
}
if(!d.__aoAttachmentRemoveBound){
  d.__aoAttachmentRemoveBound = true;
  d.addEventListener('click', e => {
    const x = e.target.closest && e.target.closest('[data-ao-remove]');
    if(!x) return;
    e.preventDefault();
    e.stopPropagation();
    const key = x.getAttribute('data-ao-remove');
    const actual = d.querySelector('.st-key-' + key + ' button');
    if(actual && !actual.disabled) actual.click();
  }, true);
}

</script>"""


class AOError(Exception):
    """Kesalahan yang ditampilkan ramah di UI."""


def _yield_probe():
    """Titik yield untuk Streamlit: sentuh session_state supaya permintaan
    stop/rerun yang tertunda (dari klik tombol stop saat loading) langsung
    diproses lewat StopException / RerunException. Exception biasa ditelan
    agar aman dipanggil di luar konteks Streamlit (mis. pengujian)."""
    try:
        st.session_state.get("_ao_running")
    except Exception:
        pass


# --------------------------------------------------------------------------- #
# Util
# --------------------------------------------------------------------------- #
def _md(text: str) -> str:
    return re.sub(r"([\\`*_\[\]<>#|~])", r"\\\1", str(text))


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", str(text)).replace("[", "(").replace("]", ")").strip()


def _secret_url() -> str:
    try:
        return str(st.secrets.get("COLAB_API_URL", "") or "")
    except Exception:
        return ""


def fmt_duration(seconds: float) -> str:
    return f"{seconds:.1f}".replace(".", ",")


def fmt_size(n: float) -> str:
    n = float(n or 0)
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}".replace(".", ",")
        n /= 1024
    return f"{n:.1f} GB"


def _att_list(atts) -> list:
    out = []
    for a in atts or []:
        if isinstance(a, dict):
            out.append({"name": a.get("name", "file"), "size": a.get("size", 0)})
        else:
            out.append({"name": str(a), "size": 0})
    return out


def _chip_text(text: str) -> str:
    """Escape teks agar aman di dalam HTML st.markdown (tanpa memicu markdown)."""
    s = html.escape(str(text), quote=True)
    # '#' harus diproses duluan supaya entitas seperti &#95; tidak ikut ter-escape.
    for ch, ent in (("#", "&#35;"), ("$", "&#36;"), ("_", "&#95;"), ("*", "&#42;"),
                    ("`", "&#96;"), ("~", "&#126;"), ("|", "&#124;"), ("\\", "&#92;"),
                    ("[", "&#91;"), ("]", "&#93;")):
        s = s.replace(ch, ent)
    return s


def attachment_pills(atts) -> str:
    pills = "".join(
        f'<span class="ao-pill"><span class="ao-pill-n">{_chip_text(a["name"])}</span>'
        + (f'<span class="ao-pill-s">{fmt_size(a["size"])}</span>' if a.get("size") else "")
        + '</span>'
        for a in _att_list(atts)
    )
    return f'<div class="ao-pills">{pills}</div>' if pills else ""


def init_state():
    ss = st.session_state
    ss.setdefault("messages", [])
    ss.setdefault("mode", "Low")
    if not ss.get("_mode_slider_v2"):
        ss["mode_slider"] = list(MODES).index(ss.get("mode", "Low")) * 50
        ss["_mode_slider_v2"] = True
    ss.setdefault("files", {})
    ss.setdefault("sent_ids", set())
    ss.setdefault("removed_uploads", set())
    ss.setdefault("uploader_key", 0)
    ss.setdefault("simulate", True)
    ss.setdefault("client", None)
    ss.setdefault("client_url", "")
    ss.setdefault("_ao_running", False)
    ss.setdefault("_ao_live_steps", None)
    ss.setdefault("_ao_start", 0.0)
    if "colab_url" not in ss:
        ss["colab_url"] = _secret_url()


def sync_mode_from_slider():
    """Peta posisi slider 0–100 ke tiga profil model."""
    value = max(0, min(100, int(st.session_state.get("mode_slider", 0))))
    idx = 0 if value < 34 else 1 if value < 67 else 2
    st.session_state["mode"] = list(MODES)[idx]


# --------------------------------------------------------------------------- #
# Koneksi ke Colab
# --------------------------------------------------------------------------- #
def normalize_url(raw: str) -> str:
    url = (raw or "").strip().rstrip("/")

    if not url:
        raise AOError("URL Colab belum diisi. Buka Pengaturan lalu tempel URL .gradio.live "
                      "(atau isi `COLAB_API_URL` di Streamlit secrets).")
    if "://" not in url:
        url = "https://" + url
    if not url.startswith(("http://", "https://")):
        raise AOError("URL Colab harus diawali http:// atau https://.")
    return url


def get_client(raw_url: str) -> Client:
    url = normalize_url(raw_url)
    ss = st.session_state
    if ss.client is not None and ss.client_url == url:
        return ss.client
    try:
        client = Client(url, verbose=False)
    except Exception as exc:
        ss.client = None
        raise AOError("Tidak bisa terhubung ke Colab. Pastikan server Colab masih berjalan dan URL "
                      f"masih berlaku (URL .gradio.live berubah setiap sesi). Detail: {exc}")
    ss.client, ss.client_url = client, url
    return client


def call_ao(client, messages, image_path, temperature, max_tokens, timeout=CALL_TIMEOUT) -> str:
    job = None
    try:
        job = client.submit(
            messages_json=json.dumps(messages, ensure_ascii=False),
            image_file=handle_file(image_path) if image_path else None,
            temperature=float(temperature),
            max_new_tokens=int(max_tokens),
            api_name="/chat",
        )
        # tunggu hasil sambil tetap memberi Streamlit kesempatan memproses
        # permintaan stop (klik tombol segitiga saat loading)
        deadline = time.time() + float(timeout)
        got = False
        try:
            while True:
                try:
                    out = job.result(timeout=0.25)
                    got = True
                    break
                except (cf.TimeoutError, TimeoutError):
                    if time.time() >= deadline:
                        raise
                    _yield_probe()
        finally:
            if not got:
                try:
                    job.cancel()   # batalkan juga di sisi Colab bila mungkin
                except Exception:
                    pass
    except (cf.TimeoutError, TimeoutError):
        st.session_state.client = None
        raise AOError(f"AO tidak menjawab dalam {timeout} detik. Sesi Colab mungkin terputus atau "
                      "GPU sedang sibuk. Coba lagi, atau jalankan ulang server Colab.")
    except Exception as exc:
        st.session_state.client = None
        raise AOError("Panggilan ke AO gagal (sesi Colab mungkin terputus atau kedaluwarsa). "
                      f"Detail: {exc}")
    if isinstance(out, (list, tuple)):
        out = out[0] if out else ""
    out = re.sub(r"<think>.*?</think>", "", str(out or ""), flags=re.DOTALL)
    return out.strip()


# --------------------------------------------------------------------------- #
# Tool calling
# --------------------------------------------------------------------------- #
def parse_tool_calls(text: str) -> list:
    calls = []
    for raw in TOOL_RE.findall(text):
        try:
            obj = json.loads(raw.strip())
            name = obj["name"]
            args = obj.get("arguments") or {}
            if not isinstance(args, dict):
                raise ValueError("'arguments' harus berupa objek")
            calls.append({"name": name, "arguments": args})
        except Exception as exc:
            calls.append({"name": None, "error": f"JSON <tool_call> rusak ({exc})."})
    return calls


def strip_tool_calls(text: str) -> str:
    return TOOL_RE.sub("", text).strip()


def format_results(results: list) -> str:
    blocks = [
        f"[HASIL_TOOL name={r['name']}]\n{json.dumps(r['payload'], ensure_ascii=False)}\n[/HASIL_TOOL]"
        for r in results
    ]
    return ("\n".join(blocks) + "\n\nGunakan hasil alat di atas untuk menjawab permintaan pengguna "
            "dalam bahasa Indonesia yang alami dan ringkas. Jujur bila ada alat yang gagal. "
            "Jangan memanggil alat lagi kecuali benar-benar perlu.")


# --------------------------------------------------------------------------- #
# Jejak langkah (animasi thinking nyata)
# --------------------------------------------------------------------------- #
def _log_href(url: str) -> str:
    u = str(url or "").strip()
    return u if u.startswith(("http://", "https://")) else "#"


def _log_sub_html(kind, content) -> str:
    """Satu baris detail log (tanpa kotak)."""
    if kind == "sources":
        out = []
        for r in content:
            title = _clean(r.get("title") or r.get("url"))
            snippet = _clean(r.get("snippet", ""))[:140]
            out.append(f'<div class="ao-log-sub">↳ <a href="{html.escape(_log_href(r.get("url", "")))}" '
                       f'target="_blank" rel="noopener">{html.escape(title)}</a>'
                       + (f" — {html.escape(snippet)}" if snippet else "") + "</div>")
        return "".join(out)
    if kind == "page":
        return (f'<div class="ao-log-sub">↳ <b>{html.escape(_clean(content.get("title", "")))}</b>'
                f' — {html.escape(str(content.get("summary", "")))}</div>')
    if kind == "diff":
        return f'<div class="ao-log-pre">{html.escape(str(content))}</div>'
    if kind == "error":
        return f'<div class="ao-log-err">⚠ {html.escape(str(content))}</div>'
    return f'<div class="ao-log-sub">{html.escape(str(content))}</div>'


def steps_html(steps) -> str:
    """Render log aktivitas lengkap (semua baris selesai)."""
    parts = []
    for step in steps or []:
        parts.append(f'<div class="ao-log-row done"><span class="ao-log-ic">{_CHECK}</span>'
                     f'<span class="ao-log-tx">{html.escape(step["label"])}</span></div>')
        for kind, content in step.get("details", []):
            parts.append(_log_sub_html(kind, content))
    return "".join(parts)


def _loader_html() -> str:
    """Loader: pakai video assets/loading.* bila tersedia, kalau tidak pakai animasi SVG
    berurutan (2 busur tumbuh dari bawah -> tetesan naik -> putar 2x -> menutup -> jatuh)."""
    uri, ext = loader_video_uri()
    if uri:
        return '<div class="ao-ld-mini">' + _loader_video_html(uri, ext) + '</div>'
    return ('<div class="ao-ld-mini">'
            '<span class="ao-ld"><span class="ao-ld-bloom"></span>'
            '<svg class="ao-ld-svg" viewBox="0 0 64 64" aria-hidden="true">'
            '<defs>'
            '<linearGradient id="aoRg" x1="0" y1="1" x2="0" y2="0">'
            '<stop offset="0" stop-color="#8fb6ff"/><stop offset=".45" stop-color="#ffffff"/>'
            '<stop offset="1" stop-color="#a6c8ff"/></linearGradient>'
            '<filter id="aoGl" x="-50%" y="-50%" width="200%" height="200%">'
            '<feGaussianBlur stdDeviation="1.5" result="b"/>'
            '<feMerge><feMergeNode in="b"/><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge>'
            '</filter>'
            '</defs>'
            '<g class="ao-ld-rot" filter="url(#aoGl)">'
            '<path class="ao-ld-arc" d="M 35 57.5 A 26 26 0 0 0 35 6.5" pathLength="100"/>'
            '<path class="ao-ld-arc" d="M 29 57.5 A 26 26 0 0 1 29 6.5" pathLength="100"/>'
            '</g>'
            '<circle class="ao-ld-dot" cx="32" cy="32" r="4.4"/>'
            '</svg></span></div>')


# Video loader (opsional): taruh file di assets/loading.(webm|mp4|gif).
# Jika ada, animasi loading memakai video itu; jika tidak, pakai animasi SVG bawaan.
# Urutan prioritas: webm (mendukung latar transparan/alpha) -> mp4 -> gif.
LOADER_VIDEO_EXTS = ("webm", "mp4", "gif")
LOADER_VIDEO_MIME = {"mp4": "video/mp4", "webm": "video/webm", "gif": "image/gif"}
_LOADER_VIDEO_CACHE = {}


MAX_LOADER_VIDEO_BYTES = 12 * 1024 * 1024


def loader_video_path():
    """Cari file video loader di assets/ (dipakai untuk animasi loading).
    Format dicek berurutan LOADER_VIDEO_EXTS (webm dulu karena bisa transparan)."""
    here = globals().get("__file__")
    if not here:
        cand = os.path.join(os.getcwd(), "app.py")
        here = cand if os.path.isfile(cand) else os.getcwd()
    base = os.path.join(os.path.dirname(os.path.abspath(here)), "assets")
    for name in ("loading", "loader"):
        for ext in LOADER_VIDEO_EXTS:
            path = os.path.join(base, f"{name}.{ext}")
            if os.path.isfile(path):
                return path
    return ""


def loader_video_uri() -> tuple[str, str]:
    """Kembalikan (data_uri, ext) video loader, atau ("", "") kalau tidak ada."""
    path = loader_video_path()
    if not path:
        return "", ""
    try:
        stamp = os.path.getmtime(path)
    except OSError:
        return "", ""
    cached = _LOADER_VIDEO_CACHE.get(path)
    if cached and cached[0] == stamp:
        return cached[1], cached[2]
    try:
        if os.path.getsize(path) > MAX_LOADER_VIDEO_BYTES:
            return "", ""   # terlalu besar untuk ditanam sebagai data-URI -> pakai animasi SVG
        with open(path, "rb") as fh:
            raw = fh.read()
    except OSError:
        return "", ""
    ext = path.rsplit(".", 1)[-1].lower()
    mime = LOADER_VIDEO_MIME.get(ext, "video/mp4")
    uri = f"data:{mime};base64," + base64.b64encode(raw).decode("ascii")
    _LOADER_VIDEO_CACHE[path] = (stamp, uri, ext)
    return uri, ext


def _loader_video_html(uri: str, ext: str) -> str:
    if ext == "gif":
        return (f'<span class="ao-ld ao-ld-media"><img class="ao-ld-vid" src="{uri}" alt="">'
                '</span>')
    return ('<span class="ao-ld ao-ld-media"><video class="ao-ld-vid" src="' + uri + '" '
            'autoplay muted loop playsinline preload="auto"></video></span>')


# Aturan loader diambil dari CSS global supaya iframe orb punya gaya yang sama persis.
_LOADER_RULES = CSS[CSS.index("/* loader: 2 busur"):CSS.index("/* teks glow warna-warni")]
LOADER_CSS = ('<style>'
              'html,body{margin:0;padding:0;background:transparent;border:0;overflow:hidden;'
              'width:100%;height:100%}'
              '::-webkit-scrollbar{width:0;height:0;display:none}'
              + _LOADER_RULES +
              '</style>')


LOADER_JS = """
<script>
(function(){
  var v = document.querySelector('video.ao-ld-vid');
  if (!v) return;
  v.muted = true; v.loop = true; v.playsInline = true;
  var p = v.play();
  if (p && p.catch) p.catch(function(){ try { v.setAttribute('controls', ''); } catch(e) {} });
})();
</script>"""


class Trace:
    """Log aktivitas live: iframe orb (dibuat sekali, animasi tak pernah restart) +
    baris log native di luar iframe, jadi label fase bisa berganti mulus."""

    def __init__(self, holder, height: int = 0):
        self.holder = holder          # slot untuk baris loader (orb + label fase)
        self.steps = []
        self.finished = False
        self._orb_slot = None
        self._log_slot = None
        self._ly = None
        self._root = None
        self._rowc = None

    # ---- html --------------------------------------------------------------
    def _row(self, label: str) -> str:
        return (f'<div class="ao-log-row done"><span class="ao-log-ic">{_CHECK}</span>'
                f'<span class="ao-log-tx">{html.escape(label)}</span></div>')

    def _body(self) -> str:
        """Baris log selesai + detail (baris aktif ditampilkan oleh baris loader)."""
        parts = []
        for i, step in enumerate(self.steps):
            is_active = (i == len(self.steps) - 1) and not self.finished
            if is_active:
                for kind, content in step.get("details", []):
                    parts.append(_log_sub_html(kind, content))
                continue
            parts.append(self._row(step["label"]))
            for kind, content in step.get("details", []):
                parts.append(_log_sub_html(kind, content))
        return "".join(parts)

    # ---- render ------------------------------------------------------------
    def _ensure(self):
        """Buat iframe orb sekali saja; animasi tidak di-restart saat label berganti.
        Baris loader (orb + label fase) sejajar horizontal; baris log di bawahnya (di luar baris)."""
        if self._orb_slot is None:
            self._root = self.holder.container()
            with self._root:
                self._rowc = st.container(key="ldrow", horizontal=True, vertical_alignment="center")
                self._log_slot = st.empty()
            with self._rowc:
                self._orb_slot = st.empty()
                with self._orb_slot:
                    components.html(LOADER_CSS + _loader_html() + LOADER_JS, height=40)
                self._ly = st.empty()
                with self._ly:
                    self._cap()

    def _cap(self):
        label = self.steps[-1]["label"] if self.steps else "Memproses..."
        self._ly.markdown(f'<span class="ao-ld-cap"><span class="ao-glow">'
                          f'{html.escape(label)}</span></span>', unsafe_allow_html=True)

    def _sync_state(self):
        """Simpan langkah live ke session_state supaya bisa dirender ulang
        oleh run berikutnya bila proses dihentikan di tengah jalan."""
        try:
            st.session_state["_ao_live_steps"] = [
                {"label": st_.get("label", ""), "details": list(st_.get("details", []))}
                for st_ in self.steps
            ]
        except Exception:
            pass

    def _paint(self):
        if not self.steps:
            return
        self._ensure()
        self._sync_state()
        if self.finished:
            # bersihkan baris loader (orb + label), sisakan log ringkas
            try:
                if self._orb_slot is not None:
                    self._orb_slot.empty()
                if self._ly is not None:
                    self._ly.empty()
            except Exception:
                pass
        else:
            self._cap()
        body = self._body()
        if body:
            self._log_slot.markdown(f'<div class="ao-log">{body}</div>', unsafe_allow_html=True)
        else:
            self._log_slot.empty()

    def clear_loader(self):
        """Hapus area loader (dipanggil main() sebelum menampilkan expander ringkas)."""
        try:
            self.holder.empty()
        except Exception:
            pass
        self._orb_slot = self._ly = self._log_slot = None
        self._root = self._rowc = None

    # ---- API ---------------------------------------------------------------
    def phase(self, label: str):
        if self.finished:
            return
        self.steps.append({"label": label, "details": []})
        self._paint()

    def detail(self, kind, content):
        if not self.steps:
            self.phase("Memproses...")
        self.steps[-1]["details"].append((kind, content))
        self._paint()

    def finish(self):
        """Semua baris jadi centang, loader hilang."""
        if self.finished:
            return
        self.finished = True
        self._paint()


def _steps_block(m: dict, expanded: bool = False):
    """Log aktivitas yang sudah selesai: ditampilkan langsung tanpa kolom/kotak."""
    if not m.get("steps"):
        return
    head = m.get("duration_label", "Selesai")
    if not expanded:
        ic = "⏹" if m.get("stopped") else _CHECK
        cls = "ao-done-ic ao-stop-ic" if m.get("stopped") else "ao-done-ic"
        head = f'<span class="{cls}">{ic}</span><span>{_md(head)}</span>'
    st.markdown(f'<div class="ao-log ao-log-open">{steps_html(m["steps"])}'
                f'</div><div class="ao-done">{head}</div>', unsafe_allow_html=True)


def execute_tool(call: dict, trace: Trace, ctx: dict, edited: dict) -> dict:
    name, args = call.get("name"), call.get("arguments", {})
    if call.get("error") or name not in ("web_search", "read_url", "edit_file"):
        msg = call.get("error") or f"Alat tidak dikenal: {name}."
        trace.phase("Perintah alat tidak valid...")
        trace.detail("error", msg)
        return {"name": name or "tool_call", "payload": {"ok": False, "error": msg}}

    if name == "web_search":
        query = str(args.get("query", "")).strip()
        trace.phase(f"Mencari di web: {query}...")
        res = tools.web_search(query)
        if res["ok"]:
            trace.detail("sources", res["results"])
            return {"name": name, "payload": res}
        trace.detail("error", res["error"])
        return {"name": name, "payload": res}

    if name == "read_url":
        url = str(args.get("url", "")).strip()
        trace.phase(f"Membaca halaman: {url}...")
        res = tools.read_url(url)
        if res["ok"]:
            trace.detail("page", {"title": res["title"], "summary": res["summary"]})
            return {"name": name, "payload": {"ok": True, "url": res["url"], "title": res["title"],
                                              "content": res["text"][:4000]}}
        trace.detail("error", res["error"])
        return {"name": name, "payload": res}

    path = str(args.get("file_path", "")).strip()
    trace.phase(f"Mengedit file: {path}...")
    res = tools.edit_file(
        path, str(args.get("instruction", "")), st.session_state.files,
        generate=lambda prompt, mt: call_ao(ctx["client"], [{"role": "user", "content": prompt}],
                                            None, 0.2, mt))
    if res["ok"]:
        edited[res["file_name"]] = res["new_bytes"]
        trace.detail("text", f"{res['file_name']} · {res['summary']}")
        trace.detail("diff", res["diff"])
        return {"name": name, "payload": {"ok": True, "file": res["file_name"],
                                          "ringkasan": res["summary"],
                                          "cuplikan_diff": "\n".join(res["diff"].splitlines()[:40])}}
    trace.detail("error", res["error"])
    return {"name": name, "payload": res}


def prepare_image(data: bytes):
    img = Image.open(io.BytesIO(data)).convert("RGB")
    size = img.size
    img.thumbnail((1280, 1280))
    tmp = tempfile.NamedTemporaryFile(suffix=".jpg", delete=False)
    img.save(tmp, "JPEG", quality=90)
    tmp.close()
    return tmp.name, size


def run_agent(trace: Trace, history: list, prompt: str, uploads: list, ctx: dict):
    ss = st.session_state
    trace.phase("Menghubungkan ke AO di Google Colab...")
    client = get_client(ctx["url"])
    ctx["client"] = client
    image_path, blocks, edited = None, [], {}
    try:
        images = [u for u in uploads if tools.file_ext(u[0]) in tools.IMAGE_EXTS]
        others = [u for u in uploads if tools.file_ext(u[0]) not in tools.IMAGE_EXTS]
        if images:
            name, data = images[-1]
            trace.phase("Membaca gambar...")
            try:
                image_path, (w, h) = prepare_image(data)
                note = f" (hanya gambar terakhir yang dipakai dari {len(images)})" if len(images) > 1 else ""
                trace.detail("text", f"{name} · {w}×{h} px{note}")
            except Exception as exc:
                trace.detail("error", f"Gambar {name} tidak bisa dibuka: {exc}")
        for name, data in others:
            trace.phase(f"Menganalisis isi file {name}...")
            text, note = tools.extract_file_text(name, data)
            ss.files[name] = {"data": data, "text": text,
                              "editable": text is not None and tools.file_ext(name) != "pdf"}
            if text is None:
                trace.detail("error", note)
                blocks.append(f"\n\n[File terlampir: {name} — isi tidak dapat dibaca]")
            else:
                cut = text[:MAX_FILE_CHARS]
                trace.detail("text", f"{len(text)} karakter terbaca"
                                     + (f" (dipotong ke {MAX_FILE_CHARS})" if len(text) > MAX_FILE_CHARS else ""))
                blocks.append(f"\n\n[File terlampir: {name}]\n```\n{cut}\n```")

        user_text = prompt + "".join(blocks)
        messages = history + [{"role": "user", "content": user_text}]
        raw = call_ao(client, messages, image_path, ctx["temperature"], ctx["max_tokens"])

        rounds = 0
        while True:
            calls = parse_tool_calls(raw)
            if not calls or rounds >= MAX_ROUNDS:
                break
            rounds += 1
            results = [execute_tool(c, trace, ctx, edited) for c in calls[:3]]
            messages += [{"role": "assistant", "content": raw},
                         {"role": "user", "content": format_results(results)}]
            trace.phase("Menyusun jawaban akhir...")
            raw = call_ao(client, messages, image_path, ctx["temperature"], ctx["max_tokens"])
    finally:
        if image_path and os.path.exists(image_path):
            os.remove(image_path)

    answer = strip_tool_calls(raw) or "(AO tidak menghasilkan jawaban. Coba ulangi atau naikkan max_new_tokens.)"
    return answer, user_text, list(edited.items())


# --------------------------------------------------------------------------- #
# Mode simulasi (tanpa Colab)
# --------------------------------------------------------------------------- #
SIM_NOTE = "_Simulasi lokal · balasan dibuat tanpa model Colab._"
SIM_RE = re.compile(r"^\s*(AF|A|C|S)(?=$|[\s:.,!?/\-])", re.IGNORECASE)
SIM_GREETINGS = [
    "Halo juga! 👋 Aku **AO**, siap nemenin kamu ngobrol. Mau lanjut ke kode, gambar, atau file?",
    "Hai! 👋 Senang ketemu lagi. Aku **AO** dari AOGI — ada yang bisa aku bantu hari ini?",
    "Halo! ✨ AO di sini. Mau ngobrol santai dulu atau langsung kerja? Tinggal bilang saja.",
]
SIM_HELP = (
    "Mode **Simulasi** aktif — belum terhubung ke Colab.\n\n"
    "Awali pesan dengan salah satu perintah:\n\n"
    "| Kode | Fungsi | Contoh |\n|---|---|---|\n"
    "| **S** | Sapaan ramah | `S halo AO` |\n"
    "| **C** | Buatkan kode | `C buatkan fungsi palindrom` |\n"
    "| **A** | Analisa gambar | `A baca gambar ini` + lampirkan gambar |\n"
    "| **AF** | Analisa file | `AF ringkas file ini` + lampirkan file |"
)
SIM_CODE = [
    {
        "keys": ("palindrom", "palindrome"),
        "title": "Fungsi pengecek palindrom",
        "file": "palindrom.py",
        "code": '''def is_palindrome(text: str) -> bool:
    """Cek apakah `text` palindrom (abaikan huruf besar/kecil & tanda baca)."""
    cleaned = "".join(ch.lower() for ch in text if ch.isalnum())
    return cleaned == cleaned[::-1]


if __name__ == "__main__":
    for sample in ["Kasur rusak", "Halo dunia", "Radar", "12321"]:
        print(f"{sample!r:>14} -> {is_palindrome(sample)}")''',
        "notes": ["Teks dibersihkan dulu dari spasi dan tanda baca.",
                  "String dibalik dengan slicing `[::-1]` lalu dibandingkan.",
                  "Kompleksitas waktu O(n), memori O(n)."],
    },
    {
        "keys": ("fibonacci", "deret"),
        "title": "Deret Fibonacci",
        "file": "fibonacci.py",
        "code": '''def fibonacci(n: int) -> list[int]:
    """Kembalikan n angka Fibonacci pertama."""
    if n <= 0:
        return []
    deret = [0]
    if n == 1:
        return deret
    deret.append(1)
    while len(deret) < n:
        deret.append(deret[-1] + deret[-2])
    return deret


if __name__ == "__main__":
    print(fibonacci(10))  # [0, 1, 1, 2, 3, 5, 8, 13, 21, 34]''',
        "notes": ["Iteratif, jadi aman untuk `n` besar tanpa rekursi berlebih.",
                  "Menangani `n <= 0` dengan list kosong.",
                  "Contoh output ditulis di blok `__main__`."],
    },
    {
        "keys": ("faktorial", "factorial"),
        "title": "Fungsi faktorial",
        "file": "faktorial.py",
        "code": '''def faktorial(n: int) -> int:
    """Hitung n! secara iteratif. Melempar ValueError untuk n negatif."""
    if n < 0:
        raise ValueError("n harus bilangan bulat >= 0")
    hasil = 1
    for i in range(2, n + 1):
        hasil *= i
    return hasil


if __name__ == "__main__":
    print(faktorial(5))   # 120
    print(faktorial(10))  # 3628800''',
        "notes": ["Memakai loop sederhana, mudah dibaca.",
                  "Validasi input negatif dengan `ValueError`.",
                  "Untuk angka sangat besar, pertimbangkan `math.factorial`."],
    },
    {
        "keys": ("urut", "sort", "sorting", "bubble"),
        "title": "Fungsi pengurutan (bubble sort)",
        "file": "urutkan.py",
        "code": '''def urutkan(data: list[int]) -> list[int]:
    """Urutkan list naik dengan bubble sort (contoh edukasi)."""
    hasil = list(data)
    n = len(hasil)
    for i in range(n):
        swapped = False
        for j in range(n - i - 1):
            if hasil[j] > hasil[j + 1]:
                hasil[j], hasil[j + 1] = hasil[j + 1], hasil[j]
                swapped = True
        if not swapped:
            break
    return hasil


if __name__ == "__main__":
    print(urutkan([5, 2, 9, 1, 5, 6]))  # [1, 2, 5, 5, 6, 9]''',
        "notes": ["Berhenti lebih awal bila tidak ada pertukaran (`swapped`).",
                  "Tidak mengubah list asli karena menyalin dulu ke `hasil`.",
                  "Untuk data besar, `sorted()` bawaan Python lebih cepat."],
    },
    {
        "keys": ("kalkulator", "calculator", "hitung"),
        "title": "Kalkulator sederhana",
        "file": "kalkulator.py",
        "code": '''def hitung(a: float, operator: str, b: float) -> float:
    """Operasi aritmetika dasar: +, -, *, /."""
    operasi = {
        "+": lambda x, y: x + y,
        "-": lambda x, y: x - y,
        "*": lambda x, y: x * y,
        "/": lambda x, y: x / y,
    }
    if operator not in operasi:
        raise ValueError(f"Operator tidak dikenal: {operator!r}")
    if operator == "/" and b == 0:
        raise ZeroDivisionError("Tidak bisa membagi dengan nol")
    return operasi[operator](a, b)


if __name__ == "__main__":
    print(hitung(8, "*", 7))   # 56
    print(hitung(9, "/", 2))   # 4.5''',
        "notes": ["Dispatch operator lewat dictionary agar mudah ditambah.",
                  "Menolak operator tak dikenal dan pembagian nol secara eksplisit.",
                  "Tipe `float` mengembalikan hasil matematis yang akurat."],
    },
    {
        "keys": (),
        "title": "Fungsi hitung kata",
        "file": "hitung_kata.py",
        "code": '''def hitung_kata(teks: str) -> dict[str, int]:
    """Hitung jumlah kata, karakter, dan karakter tanpa spasi dari sebuah teks."""
    kata = teks.split()
    return {
        "kata": len(kata),
        "karakter": len(teks),
        "karakter_tanpa_spasi": len("".join(kata)),
    }


if __name__ == "__main__":
    contoh = "AO siap membantu kamu belajar Python"
    print(hitung_kata(contoh))''',
        "notes": ["`split()` tanpa argumen otomatis memecah berdasarkan spasi/baris.",
                  "Mengembalikan dictionary yang mudah diolah lebih lanjut.",
                  "Contoh pemakaian ada di blok `__main__`."],
    },
]


def _sim_sleep(seconds: float):
    try:
        speed = float(os.environ.get("AO_SIM_SPEED", "1") or 1)
    except ValueError:
        speed = 1.0
    total = max(0.0, seconds * speed)
    # tidur dalam potongan kecil sambil memberi titik yield ke Streamlit,
    # supaya klik tombol stop langsung menghentikan proses
    end = time.time() + total
    while True:
        _yield_probe()
        left = end - time.time()
        if left <= 0:
            return
        time.sleep(min(0.2, left))


def _sim_step(trace: "Trace", label: str, detail: str | None = None, delay: float = 3.0):
    """Satu langkah log aktivitas: update fase animasi, opsional detail, lalu jeda 3 detik."""
    trace.phase(label)
    if detail:
        trace.detail("text", detail)
    _sim_sleep(delay)


def sim_command(prompt: str, uploads: list) -> tuple[str, str]:
    """Kenali perintah simulasi: S / C / A / AF (dengan fallback cerdas)."""
    text = (prompt or "").strip()
    m = SIM_RE.match(text)
    if m:
        return m.group(1).upper(), text[m.end():].strip(" :.,!?-\n\t")
    exts = [tools.file_ext(n) for n, _ in (uploads or [])]
    low = text.lower()
    if any(e in tools.IMAGE_EXTS for e in exts):
        return "A", text
    if exts:
        return "AF", text
    if re.search(r"\b(halo+|hai+|hi|hello|pagi|siang|sore|malam|assalamualaikum|apa\s+kabar)\b", low):
        return "S", text
    if re.search(r"\b(kode|code|coding|fungsi|function|script|skrip|python|program|"
                 r"algoritma|palindrom|fibonacci|faktorial|sorting|urut|kalkulator|buatkan)\b", low):
        return "C", text
    return "", text


def _sim_greeting(rest: str, trace: "Trace") -> str:
    _sim_step(trace, "Thinking...", None, 3.0)
    answer = random.choice(SIM_GREETINGS)
    if rest:
        answer += f"\n\nKamu bilang: _“{rest[:160]}_” — aku catat ya. 😊"
    return f"{answer}\n\n{SIM_NOTE}"


def _sim_pick_code(topic: str) -> dict:
    low = (topic or "").lower()
    for item in SIM_CODE:
        if item["keys"] and any(k in low for k in item["keys"]):
            return item
    return SIM_CODE[0] if not low else SIM_CODE[-1]


def _sim_code(topic: str, trace: "Trace") -> str:
    item = _sim_pick_code(topic)
    code = item["code"]
    n_lines = code.count("\n") + 1
    _sim_step(trace, "Thinking...", f"Memahami permintaan: {(topic or 'contoh kode')[:120]}", 3.0)
    _sim_step(trace, "Menyusun struktur kode...", item["title"], 3.0)
    trace.phase("Writing...")
    lines = code.splitlines()
    diff = "\n".join(["--- /dev/null", f"+++ b/{item['file']}",
                      f"@@ -0,0 +1,{len(lines)} @@"] + [f"+{ln}" for ln in lines])
    trace.detail("diff", diff)
    _sim_sleep(3.0)
    _sim_step(trace, f"Menulis {n_lines} baris kode ({item['file']})...", None, 3.0)
    _sim_step(trace, "Merapikan format & mengecek sintaks...", None, 3.0)
    bullets = "\n".join(f"- {n}" for n in item["notes"])
    answer = (f"Berikut **{item['title'].lower()}** yang siap dipakai:\n\n"
              f"```python\n{code}\n```\n\n**Penjelasan singkat:**\n{bullets}\n\n{SIM_NOTE}")
    return answer, (item["file"], code.encode("utf-8"))


def _sim_image_stats(data: bytes) -> dict:
    img = Image.open(io.BytesIO(data))
    fmt = (img.format or "?").upper()
    w, h = img.size
    mode = img.mode
    rgb = img.convert("RGB")
    raw = rgb.resize((48, 48)).tobytes()
    n = max(1, len(raw) // 3)
    avg = tuple(sum(raw[i::3]) // n for i in range(3))
    bright = round((0.299 * avg[0] + 0.587 * avg[1] + 0.114 * avg[2]) / 255 * 100)
    q = rgb.resize((64, 64)).quantize(colors=4)
    palette = q.getpalette() or []
    colors = []
    for i in range(0, min(len(palette), 12), 3):
        r, g, b = palette[i:i + 3]
        colors.append(f"#{r:02x}{g:02x}{b:02x}")
    orient = "lanskap" if w > h * 1.05 else ("potret" if h > w * 1.05 else "persegi")
    ratio = (w / h) if h else 0.0
    return {"format": fmt, "width": w, "height": h, "mode": mode, "bright": bright,
            "colors": colors, "orient": orient, "ratio": ratio}


def _sim_image(prompt: str, uploads: list, trace: "Trace") -> str:
    images = [(n, d) for n, d in uploads if tools.file_ext(n) in tools.IMAGE_EXTS]
    _sim_step(trace, "Reading...", None, 3.0)
    if not images:
        _sim_step(trace, "Mencari gambar terlampir...", None, 3.0)
        trace.detail("error", "Tidak ada gambar terlampir pada pesan ini.")
        return ("Aku belum menemukan gambar di pesan ini. 🤔 Lampirkan lewat tombol **Gambar** "
                "di kolom input, lalu kirim lagi dengan awalan **A**.\n\n" + SIM_NOTE)
    name, data = images[-1]
    _sim_step(trace, f"Reading gambar {name}...", None, 3.0)
    try:
        info = _sim_image_stats(data)
    except Exception as exc:
        trace.detail("error", f"Gambar tidak bisa dibuka: {exc}")
        return f"Gambar `{name}` tidak bisa dibaca ({exc}). Coba unggah ulang format JPG/PNG.\n\n{SIM_NOTE}"
    dims = f"{info['width']}×{info['height']} px"
    trace.detail("page", {"title": name, "summary": f"{dims} · {info['format']} · {info['mode']}"})
    _sim_step(trace, "Mengenali komposisi visual...", None, 3.0)
    ratio = f"{info['ratio']:.2f}".replace(".", ",")
    trace.detail("text", f"orientasi {info['orient']} (rasio {ratio}) · kecerahan ~{info['bright']}%")
    _sim_step(trace, "Menyusun analisis...", None, 3.0)

    bright = info["bright"]
    mood = "terang dan bersih" if bright >= 70 else ("seimbang" if bright >= 40 else "gelap dan dramatis")
    colors = ", ".join(f"`{c}`" for c in info["colors"][:3]) or "tidak terdeteksi"
    extra = (f"\n_Hanya gambar terakhir yang dianalisis dari {len(images)} gambar._"
             if len(images) > 1 else "")
    return (
        f"Sudah kubaca gambarnya, **{name}** 🖼️\n\n"
        f"- **Dimensi:** {dims} — orientasi **{info['orient']}** (rasio {ratio})\n"
        f"- **Format:** {info['format']} · mode {info['mode']}\n"
        f"- **Warna dominan:** {colors}\n"
        f"- **Kecerahan rata-rata:** ~{bright}%\n\n"
        f"Secara keseluruhan gambar ini terlihat **{mood}** dengan palet warna di atas. "
        f"Kalau ada bagian tertentu yang mau dianalisis lebih detail, sebutkan saja area atau objeknya."
        f"{extra}\n\n{SIM_NOTE}"
    )


_SIM_LANG = {
    "md": "markdown", "py": "python", "js": "javascript", "ts": "typescript", "json": "json",
    "html": "html", "css": "css", "yaml": "yaml", "yml": "yaml", "toml": "toml", "csv": "csv",
    "sql": "sql", "sh": "bash", "java": "java", "c": "c", "cpp": "cpp", "go": "go",
    "rs": "rust", "php": "php", "xml": "xml", "ini": "ini", "txt": "text",
}


def _sim_file(prompt: str, uploads: list, trace: "Trace") -> str:
    docs = [(n, d) for n, d in uploads]
    non_img = [(n, d) for n, d in docs if tools.file_ext(n) not in tools.IMAGE_EXTS]
    _sim_step(trace, "Reading...", None, 3.0)
    targets = non_img or docs
    if not targets:
        _sim_step(trace, "Mencari file terlampir...", None, 3.0)
        trace.detail("error", "Tidak ada file terlampir pada pesan ini.")
        return ("Aku belum menemukan file di pesan ini. 🤔 Lampirkan lewat tombol **File** "
                "di kolom input, lalu kirim lagi dengan awalan **AF**.\n\n" + SIM_NOTE)
    name, data = targets[-1]
    _sim_step(trace, f"Reading file {name}...", None, 3.0)
    text, note = tools.extract_file_text(name, data)
    if text is None:
        trace.detail("error", note or "File tidak bisa dibaca.")
        return f"File **{name}** tidak bisa dibaca sebagai teks: {note}\n\n{SIM_NOTE}"
    st.session_state.files[name] = {"data": data, "text": text,
                                    "editable": tools.file_ext(name) != "pdf"}
    lines = text.splitlines()
    words = len(text.split())
    ext = tools.file_ext(name)
    _sim_step(trace, "Mengekstrak teks...", None, 3.0)
    trace.detail("text", f"{len(text)} karakter · {len(lines)} baris · {words} kata")
    _sim_step(trace, "Meringkas isi file...", None, 3.0)
    trace.detail("page", {"title": name,
                          "summary": f"{len(lines)} baris · {words} kata · {fmt_size(len(data))}"})

    preview_lines = lines[:12]
    preview = "\n".join(preview_lines)
    if len(lines) > len(preview_lines):
        preview += f"\n… ({len(lines) - len(preview_lines)} baris lagi)"
    fence = "````" if "```" in preview else "```"
    lang = _SIM_LANG.get(ext, "")
    headings = [ln.strip("# ").strip() for ln in lines if ln.strip().startswith("#")][:3]
    defs = re.findall(r"^(?:def|class)\s+(\w+)", text, re.M)[:4]
    if headings:
        ringkas = "Dokumen ini dibuka dengan heading: " + ", ".join(f"**{h}**" for h in headings) + "."
    elif defs:
        ringkas = "Di dalamnya ada definisi: " + ", ".join(f"`{d}`" for d in defs) + "."
    else:
        first = next((ln.strip() for ln in lines if ln.strip()), "")
        ringkas = f"Isi file diawali dengan: “{first[:140]}”."
    return (
        f"Sudah kubaca file **{name}** 📄\n\n"
        f"- **Ukuran:** {fmt_size(len(data))} · {len(lines)} baris · {words} kata\n"
        f"- **Tipe:** {ext or 'tanpa ekstensi'} · {len(text)} karakter teks\n\n"
        f"**Cuplikan awal:**\n{fence}{lang}\n{preview}\n{fence}\n\n"
        f"{ringkas}\n\n{SIM_NOTE}"
    )


def run_simulation(trace: "Trace", prompt: str, uploads: list, ctx: dict):
    """Jalankan balasan simulasi lokal berdasarkan perintah S / C / A / AF."""
    cmd, rest = sim_command(prompt, uploads)
    downloads = []
    if cmd == "S":
        answer = _sim_greeting(rest, trace)
    elif cmd == "C":
        answer, dl = _sim_code(rest, trace)
        downloads = [dl]
    elif cmd == "A":
        answer = _sim_image(prompt, uploads, trace)
    elif cmd == "AF":
        answer = _sim_file(prompt, uploads, trace)
    else:
        _sim_step(trace, "Thinking...", None, 3.0)
        _sim_step(trace, "Menyiapkan panduan simulasi...", None, 3.0)
        answer = f"{SIM_HELP}\n\n{SIM_NOTE}"
    return answer, prompt, downloads


# --------------------------------------------------------------------------- #
# Tampilan
# --------------------------------------------------------------------------- #
def render_message(m: dict, idx: int):
    with st.chat_message(m["role"], avatar=None if m["role"] == "assistant" else ":material/person:"):
        if m.get("image"):
            st.image(m["image"], width=240)
        if m.get("attachments"):
            st.markdown(attachment_pills(m["attachments"]), unsafe_allow_html=True)
        if m["role"] == "assistant":
            _steps_block(m)
        if m.get("stopped") and m["role"] == "assistant":
            st.markdown('<div class="ao-stopped">⏹ Proses dihentikan oleh pengguna.</div>',
                        unsafe_allow_html=True)
        else:
            st.markdown(m["content"])
        for j, (name, data) in enumerate(m.get("downloads", [])):
            st.download_button(f"⬇️ Unduh {name}", data, file_name=name, key=f"dl_{idx}_{j}")
        if m["role"] == "assistant" and m.get("duration_label") and not m.get("steps"):
            st.markdown(f'<div class="ao-done"><span class="ao-done-ic">{_CHECK}</span>'
                        f'<span>{_md(m["duration_label"])}</span></div>',
                        unsafe_allow_html=True)


def build_history(msgs: list) -> list:
    items = [{"role": m["role"], "content": m["model"]}
             for m in msgs if not m.get("skip") and not m.get("error") and not m.get("stopped")]
    out, total = [], 0
    for item in reversed(items):
        total += len(item["content"])
        if total > MAX_HISTORY_CHARS and out:
            break
        out.append(item)
    out.reverse()
    while out and out[0]["role"] != "user":
        out.pop(0)
    return out


def reset_chat():
    ss = st.session_state
    ss.messages, ss.files, ss.sent_ids = [], {}, set()
    ss.pending_files = []
    ss.removed_uploads = set()
    ss.uploader_key += 1
    ss["_ao_running"] = False


def _upload_uid(f) -> str:
    """ID stabil per lampiran untuk tombol hapus individual."""
    name = getattr(f, "name", "")
    file_id = getattr(f, "file_id", None)
    if file_id:
        raw = name.encode("utf-8", "replace") + b"\\0" + str(file_id).encode()
    else:
        data = f.getvalue() if hasattr(f, "getvalue") else b""
        raw = name.encode("utf-8", "replace") + b"\\0" + data
    return hashlib.sha1(raw).hexdigest()[:16]


def _raw_uploads() -> list:
    ss = st.session_state
    out = []
    for k in (f"up_img_{ss.uploader_key}", f"up_file_{ss.uploader_key}"):
        try:
            val = ss.get(k)
        except Exception:
            val = None
        if val:
            out.extend(list(val) if isinstance(val, (list, tuple)) else [val])
    return out


def _current_uploads() -> list:
    """Lampiran tray yang belum dihapus pengguna."""
    ss = st.session_state
    removed = ss.get("removed_uploads", set())
    return [f for f in _raw_uploads() if _upload_uid(f) not in removed]


def remove_upload(uid: str):
    """Tandai satu lampiran untuk dihapus tanpa mengosongkan file lain."""
    removed = set(st.session_state.get("removed_uploads", set()))
    removed.add(uid)
    st.session_state.removed_uploads = removed


def _take_uploads():
    """Pindahkan lampiran tersisa ke pending_files lalu kosongkan tray."""
    ss = st.session_state
    pending = _current_uploads()
    ss.pending_files = [{"name": f.name, "size": getattr(f, "size", 0),
                         "data": f.getvalue()} for f in pending]
    ss.uploader_key += 1
    ss.removed_uploads = set()


def set_pending(text: str):
    if not (text or "").strip():
        return
    _take_uploads()
    st.session_state.pending = text


def submit_draft():
    ss = st.session_state
    if ss.get("_ao_running"):
        # tombol yang sama sedang berperan sebagai tombol stop (segitiga):
        # klik ini memicu rerun Streamlit yang menghentikan proses berjalan.
        # Jangan kirim draft apa pun.
        return
    text = (ss.get("draft") or "").strip()
    if not text:
        return
    _take_uploads()
    ss.pending = text
    ss.draft = ""


def _thumb_uri(data: bytes) -> str:
    """Thumbnail data-URI untuk preview gambar di atas kolom chat."""
    try:
        img = Image.open(io.BytesIO(data)).convert("RGB")
        img.thumbnail((180, 126))
        buf = io.BytesIO()
        img.save(buf, "JPEG", quality=78)
        return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode("ascii")
    except Exception:
        return ""


def attachment_preview(files, remove_keys=None) -> str:
    cards = []
    remove_keys = remove_keys or []
    for i, f in enumerate(files or []):
        name = getattr(f, "name", str(f))
        data = f.getvalue() if hasattr(f, "getvalue") else b""
        size = getattr(f, "size", len(data))
        ext = tools.file_ext(name)
        remove = ""
        if i < len(remove_keys):
            key = html.escape(remove_keys[i], quote=True)
            remove = (f'<button type="button" class="ao-apv-x" data-ao-remove="{key}" '
                      'aria-label="Hapus lampiran" title="Hapus lampiran">×</button>')
        if ext in tools.IMAGE_EXTS:
            uri = _thumb_uri(data)
            if uri:
                cards.append(f'<div class="ao-apv ao-apv-image"><img class="ao-apv-img" '
                             f'src="{uri}" alt="Lampiran gambar">{remove}</div>')
            else:
                cards.append(f'<div class="ao-apv ao-apv-image"><span class="ao-apv-ic">'
                             f'{html.escape((ext or "img").upper())}</span>{remove}</div>')
            continue
        left = f'<span class="ao-apv-ic">{html.escape((ext or "file")[:4].upper())}</span>'
        cards.append(f'<div class="ao-apv">{left}<span class="ao-apv-meta">'
                     f'<span class="ao-apv-n">{html.escape(name)}</span>'
                     f'<span class="ao-apv-s">{fmt_size(size)}</span></span>{remove}</div>')
    return f'<div class="ao-apv-row">{"".join(cards)}</div>' if cards else ""


def render_composer():
    """Kotak input bergaya kaca: preview lampiran, teks, Lampirkan / Pengaturan / Opsi, mic, kirim."""
    ss = st.session_state
    with st.container(key="composer"):
        tray = _current_uploads()
        if tray:
            remove_keys = [f"remove_att_{_upload_uid(f)}_{i}" for i, f in enumerate(tray)]
            with st.container(key="attprev"):
                st.markdown(attachment_preview(tray, remove_keys), unsafe_allow_html=True)
                for f, key in zip(tray, remove_keys):
                    st.button("Hapus lampiran", key=key, on_click=remove_upload,
                              args=(_upload_uid(f),), help="Hapus lampiran ini")
        st.text_area("Pesan", key="draft", placeholder="Tanya apa saja...", height=64,
                     label_visibility="collapsed")
        c_att, c_set, _sp, c_opt, c_mic, c_send = st.columns(6, vertical_alignment="center")
        with c_att.popover("Lampirkan", icon=":material/attach_file:", help="Lampirkan"):
            imgs = st.file_uploader("Tambahkan gambar", type=sorted(tools.IMAGE_EXTS),
                                    accept_multiple_files=True, key=f"up_img_{ss.uploader_key}",
                                    label_visibility="collapsed")
            docs = st.file_uploader("Tambahkan file", type=sorted(tools.TEXT_EXTS | {"pdf"}),
                                    accept_multiple_files=True, key=f"up_file_{ss.uploader_key}",
                                    label_visibility="collapsed")
            st.markdown('<div class="ao-attach-note">Dikirim bersama pesan berikutnya · maks. 20 MB</div>',
                        unsafe_allow_html=True)
            if ss.files:
                st.caption("File di sesi: " + ", ".join(ss.files))
        uploaded = list(imgs or []) + list(docs or [])
        with c_set.popover("Pengaturan", icon=":material/settings:", help="Pengaturan"):
            st.toggle("Simulasi (tanpa Colab)", key="simulate",
                      help="Balasan lokal untuk mencoba tampilan chat & log aktivitas.")
            st.text_input("URL Colab (.gradio.live)", key="colab_url", placeholder="https://xxxx.gradio.live")
            if st.button("🔌 Tes koneksi", key="test_conn"):
                try:
                    get_client(ss.colab_url)
                    st.success("Terhubung ke AO.")
                except AOError as exc:
                    st.error(str(exc))
        with c_opt.popover("Opsi", icon=":material/neurology:", help="Mode otak: geser otak untuk mengganti level"):
            with st.container(key="modebox"):
                slider_pos = max(0, min(100, int(ss.get("mode_slider", 0))))
                idx = 0 if slider_pos < 34 else 1 if slider_pos < 67 else 2
                mode = list(MODES)[idx]
                pos = slider_pos
                with st.container(key="modecontrol"):
                    st.markdown(
                        f'<div class="ao-mode-control m-{mode.lower()}" style="--progress:{pos}%">'
                        '<div class="ao-mode-head"><div class="ao-mode-brand">'
                        '<span class="ao-mode-mark">✦</span><div><div class="ao-mode-title">AO · AI MODE</div>'
                        '<div class="ao-mode-caption">Adaptive response profile</div></div></div>'
                        f'<span class="ao-mode-current">{mode}</span></div>'
                        '<div class="ao-spectrum"><div class="ao-spectrum-rail"></div>'
                        '<div class="ao-spectrum-progress"></div>'
                        '<i class="ao-spectrum-dot p0"></i><i class="ao-spectrum-dot p1"></i>'
                        '<i class="ao-spectrum-dot p2"></i>'
                        '<span class="ao-spectrum-thumb"></span></div>'
                        '<div class="ao-spectrum-labels"><span>Low</span><span>Balanced</span><span>Max</span></div>'
                        '</div>', unsafe_allow_html=True)
                    st.slider("Mode", min_value=0, max_value=100, step=50, key="mode_slider",
                              on_change=sync_mode_from_slider, label_visibility="collapsed")
                st.markdown(f'<div class="ao-mode-d m-{mode.lower()}"><b>{mode}</b> · {MODE_INFO[mode]}</div>',
                            unsafe_allow_html=True)
        c_mic.button("Suara", key="mic", icon=":material/mic:", disabled=True,
                     help="Input suara belum tersedia.")
        c_send.button("Kirim", key="send", icon=":material/send:", on_click=submit_draft)
    return uploaded


def render_welcome():
    ss = st.session_state
    if ss.simulate:
        hint = ('<div class="ao-hint"><b>Mode Simulasi</b> aktif — coba kirim <b>S</b> (sapaan), '
                '<b>C</b> (kode), <b>A</b> (gambar), atau <b>AF</b> (file).</div>')
    elif ss.colab_url:
        hint = ""
    else:
        hint = '<div class="ao-hint">Atur URL Colab di Pengaturan sebelum mulai.</div>'
    st.markdown(
        '<div class="ao-hero"><div class="ao-orb"><div class="ao-orb-in"><i></i><i></i><i></i></div></div>'
        '<h1>Siap Membuat Sesuatu yang Baru?</h1>' + hint + '</div>', unsafe_allow_html=True)
    with st.container(key="chips"):
        cols = st.columns(4)
        chips = [("Cari di web", ":material/search:", "web"),
                 ("Brainstorm", ":material/lightbulb:", "brainstorm"),
                 ("Buat rencana", ":material/description:", "plan")]
        for col, (label, icon, key) in zip(cols, chips):
            col.button(label, key=f"chip_{key}", icon=icon,
                       on_click=set_pending, args=(QUICK_PROMPTS[key],))


def render_cards():
    cols = st.columns(3)
    for col, (key, icon, tag, title, desc) in zip(cols, CARDS):
        with col.container(key=f"card_{key}"):
            st.markdown(f'<div class="ao-card-ic">{icon}</div><div class="ao-card-t">{title}</div>'
                        f'<div class="ao-card-d">{desc}</div>', unsafe_allow_html=True)
            st.button(tag, key=f"cardbtn_{key}", on_click=set_pending, args=(QUICK_PROMPTS[key],))


def _finalize_interrupted(ss):
    """Run baru setelah proses dihentikan paksa: rapikan pesan terakhir jadi 'Dihentikan'.
    Hanya mengubah state (pesan akan dirender oleh loop render_message di main)."""
    live = ss.get("_ao_live_steps") or []
    dur = fmt_duration(max(0.0, time.time() - float(ss.get("_ao_start") or time.time())))
    label = f"Dihentikan setelah {dur} detik"
    steps = [dict(st_) for st_ in live]
    if ss.messages and ss.messages[-1].get("role") == "user":
        ss.messages.append({"role": "assistant", "content": "",
                            "model": "", "stopped": True, "steps": steps,
                            "duration_label": label})


def main():
    init_state()
    ss = st.session_state

    # --- proses sebelumnya dihentikan (tombol stop / interaksi saat loading) ---
    if ss.get("_ao_running"):
        ss["_ao_running"] = False
        _finalize_interrupted(ss)
        ss["_ao_live_steps"] = None

    prompt = ss.pop("pending", None)
    chat_mode = bool(ss.messages) or bool(prompt)
    st.markdown(f"<style>{CSS}{CSS_CHAT_MODE if chat_mode else ''}</style>", unsafe_allow_html=True)

    if not chat_mode:
        render_welcome()
    uploaded = render_composer()
    if not chat_mode:
        render_cards()
    components.html(ENTER_JS, height=0)

    for i, m in enumerate(ss.messages):
        render_message(m, i)

    if not prompt:
        return

    ss["_ao_running"] = True
    ss["_ao_start"] = time.time()
    ss["_ao_live_steps"] = []

    pending_files = ss.pop("pending_files", None) or []
    if pending_files:
        # File dikirim lewat tombol Kirim: sudah diambil dari tray di callback submit_draft.
        atts = [{"name": p["name"], "size": p.get("size", 0)} for p in pending_files]
        uploads = [(p["name"], p["data"]) for p in pending_files]
        img_data = next(
            (p["data"] for p in reversed(pending_files)
             if tools.file_ext(p["name"]) in tools.IMAGE_EXTS and len(p["data"]) < 5_000_000),
            None)
    else:
        new_files = [f for f in (uploaded or [])
                     if getattr(f, "file_id", f"{f.name}:{f.size}") not in ss.sent_ids]
        for f in new_files:
            ss.sent_ids.add(getattr(f, "file_id", f"{f.name}:{f.size}"))
        uploads = [(f.name, f.getvalue()) for f in new_files]
        atts = [{"name": f.name, "size": getattr(f, "size", 0)} for f in new_files]
        img = next((f for f in reversed(new_files) if tools.file_ext(f.name) in tools.IMAGE_EXTS
                    and f.size < 5_000_000), None)
        img_data = img.getvalue() if img is not None else None

    history = build_history(ss.messages)
    user_msg = {"role": "user", "content": prompt, "model": prompt, "attachments": atts}
    if img_data is not None:
        user_msg["image"] = img_data
    ss.messages.append(user_msg)
    render_message(user_msg, len(ss.messages) - 1)

    temp, tok = MODES[ss.get("mode", "Low")]
    ctx = {"url": ss.colab_url, "temperature": temp, "max_tokens": tok}
    start = time.time()
    error = None
    answer, downloads, model_user_text = "", [], prompt
    with st.chat_message("assistant"):
        trace = Trace(st.empty())
        try:
            if ss.simulate:
                answer, model_user_text, downloads = run_simulation(trace, prompt, uploads, ctx)
            else:
                answer, model_user_text, downloads = run_agent(trace, history, prompt, uploads, ctx)
        except AOError as exc:
            error = str(exc)
        except Exception as exc:  # jangan sampai aplikasi crash
            error = f"Terjadi kesalahan tak terduga: {exc}"
        duration = fmt_duration(time.time() - start)
        idx = len(ss.messages)
        if error:
            label = f"Gagal setelah {duration} detik"
            trace.clear_loader()
            _steps_block({"steps": trace.steps, "duration_label": label}, expanded=True)
            st.error(error)
            user_msg["skip"] = True
            ss.messages.append({"role": "assistant", "content": f"⚠️ {error}", "model": "",
                                "error": True, "steps": trace.steps, "duration_label": label})
        else:
            label = f"Selesai dalam {duration} detik"
            trace.clear_loader()
            _steps_block({"steps": trace.steps, "duration_label": label})
            st.markdown(answer)
            for j, (name, data) in enumerate(downloads):
                st.download_button(f"⬇️ Unduh {name}", data, file_name=name, key=f"dl_{idx}_{j}")
            user_msg["model"] = model_user_text
            ss.messages.append({"role": "assistant", "content": answer, "model": answer,
                                "steps": trace.steps, "duration_label": label,
                                "downloads": downloads})
    ss["_ao_running"] = False
    ss["_ao_live_steps"] = None


main()
