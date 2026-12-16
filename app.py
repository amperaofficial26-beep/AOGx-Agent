"""AO — asisten AI buatan AOGI (Ampera Official Group Indonesia, Palembang).

Satu halaman chat Streamlit yang terhubung ke model AO_Qwen3VL_Agent_v1 di Google Colab
lewat URL publik Gradio (.gradio.live), lengkap dengan tool calling
(web_search, read_url, edit_file).
"""
import concurrent.futures as cf
import html
import io
import json
import os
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
.st-key-composer textarea{padding:.4rem .2rem .4rem 2.3rem!important;font-size:.95rem;color:var(--text)!important;min-height:64px}
.st-key-composer textarea::placeholder{color:#7d7589}
.st-key-composer [data-testid="InputInstructions"]{display:none}
.st-key-composer [data-testid="stHorizontalBlock"]:not(.st-key-attach){flex-wrap:nowrap!important;align-items:center;gap:.15rem}
.st-key-composer [data-testid="stHorizontalBlock"]:not(.st-key-attach) [data-testid="stColumn"],.st-key-composer [data-testid="stHorizontalBlock"]:not(.st-key-attach) [data-testid="column"]{flex:0 0 auto!important;width:auto!important;min-width:0!important;position:relative}
.st-key-composer [data-testid="stHorizontalBlock"]:not(.st-key-attach)>div:nth-child(2){flex:1 1 auto!important}
.st-key-composer [data-testid="stPopover"] button{background:transparent;border:0;color:#d4ccdd;font-size:.75rem;padding:.3rem .55rem;min-height:0;gap:.35rem;box-shadow:none}
.st-key-composer [data-testid="stPopover"] button:hover{color:#fff;background:rgba(255,255,255,.06)}
.st-key-composer [data-testid="stPopover"] button p{font-size:.75rem}
.st-key-composer [data-testid="stPopover"] button>div>[data-testid="stIconMaterial"]:last-child,.st-key-composer [data-testid="stPopover"] button svg:last-child:not(:first-child){display:none}
.st-key-composer .stButton>button{padding:0}
.st-key-mic button,.st-key-send button{width:34px;height:34px;min-height:34px;border-radius:50%!important;padding:0!important;display:flex;align-items:center;justify-content:center}
.st-key-mic button p,.st-key-send button p{display:none}
.st-key-mic button{background:#26222d;border:0;color:#d9d2e2}
.st-key-send button{background:linear-gradient(180deg,#b13fdc,#7d22b8);border:0;color:#fff;box-shadow:0 4px 16px rgba(160,60,210,.45)}
.st-key-send button:hover{filter:brightness(1.12);transform:none;background:linear-gradient(180deg,#bd4de6,#8a2cc6);color:#fff}
.st-key-mic,.st-key-send{display:flex;justify-content:flex-end}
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
[data-testid="stChatMessage"]:has([data-testid="stChatMessageContent"][aria-label="Chat message from user"]) [data-testid="stChatMessageAvatarCustom"]{background:linear-gradient(135deg,#b13fdc,#7d22b8)!important;color:#fff!important}
[data-testid="stChatMessageContent"] img{border-radius:10px}
.ao-pills{display:flex;flex-wrap:wrap;gap:.35rem;margin:0 0 .5rem}
.ao-pill{display:inline-flex;align-items:center;gap:.3rem;font-size:.7rem;font-weight:500;padding:.16rem .55rem;border-radius:999px;background:rgba(255,255,255,.14);border:1px solid rgba(255,255,255,.22);color:#f6f0fc;max-width:100%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.ao-pill-s{opacity:.65;font-weight:400}
.ao-pill-n{max-width:160px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.stMarkdown pre,[data-testid="stCode"] pre{border-radius:12px;border:1px solid var(--line);background:#0a0710!important}
code{font-family:'JetBrains Mono',ui-monospace,monospace!important;font-size:.86em}
[data-testid="stExpander"],[data-testid="stStatus"]{border:1px solid var(--line)!important;border-radius:14px!important;background:rgba(18,12,25,.6)!important;margin-bottom:.5rem}
.ao-live{display:flex;align-items:center;gap:.7rem;font-size:.93rem;padding:.25rem 0 .45rem}
.ao-think{position:relative;display:inline-flex;align-items:center;gap:5px;flex:none;height:20px;padding:0 2px}
.ao-think::before{content:"";position:absolute;inset:-6px -8px;border-radius:999px;background:radial-gradient(closest-side,rgba(192,107,224,.35),transparent 78%);filter:blur(2px);animation:aoHalo 1.9s ease-in-out infinite;z-index:0}
.ao-think i{position:relative;z-index:1;width:7px;height:7px;border-radius:50%;background:linear-gradient(135deg,#4fd1ff 0%,#c06be0 55%,#ff4fa8 100%);box-shadow:0 0 8px rgba(192,107,224,.55);animation:aoBounce 1.2s cubic-bezier(.45,0,.55,1) infinite}
.ao-think i:nth-child(2){animation-delay:.15s}
.ao-think i:nth-child(3){animation-delay:.3s}
@keyframes aoBounce{0%,70%,100%{transform:translateY(0) scale(.72);opacity:.4;box-shadow:0 0 8px rgba(192,107,224,.35)}30%{transform:translateY(-6px) scale(1.12);opacity:1;box-shadow:0 0 16px rgba(255,79,168,.9)}}
@keyframes aoHalo{0%,100%{opacity:.35;transform:scale(.92)}50%{opacity:.85;transform:scale(1.08)}}
@media (prefers-reduced-motion:reduce){.ao-think i,.ao-think::before,.ao-shimmer{animation:none!important}}
.ao-shimmer{background:linear-gradient(90deg,#9b94a6 0%,#f4f0f8 42%,#c06be0 58%,#9b94a6 100%);background-size:220% 100%;-webkit-background-clip:text;background-clip:text;color:transparent;animation:aoShimmer 2.1s linear infinite}
@keyframes aoShimmer{to{background-position:-220% 0}}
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
.st-key-composer [data-testid="stTextArea"]{margin:0}
.st-key-composer [data-testid="stPopover"] button [data-testid="stIconMaterial"]:not(:first-child),.st-key-composer [data-testid="stPopover"] button svg:not(:first-child){display:none!important}
/* popup umum */
[data-testid="stPopoverBody"]{background:#150e1d!important;border:1px solid rgba(255,255,255,.12)!important;border-radius:18px!important;box-shadow:0 18px 50px rgba(0,0,0,.55)!important;padding:.5rem!important}
[data-testid="stPopoverBody"]:has(.st-key-modebox){width:min(300px,94vw)!important;min-width:0!important;padding:.9rem 1rem!important}
/* lampiran: tombol kecil + tray chip langsung di dalam kolom chat (komposer) */
.st-key-attach{gap:.4rem!important;align-items:center;flex-wrap:wrap!important;padding:.05rem 0 .15rem!important;margin:0!important;overflow:visible!important}
.st-key-attach [data-testid="stElementContainer"]{flex:0 0 auto!important;width:auto!important;min-width:0!important;max-width:100%}
.st-key-attach [data-testid="stFileUploader"]{width:auto!important;max-width:100%}
.st-key-attach [data-testid="stWidgetLabel"],.st-key-attach label{display:none!important}
[class*="st-key-up_"]{--lbl:"";--ic:none;position:relative}
[class*="st-key-up_img"]{--lbl:"Gambar";--ic:url("__ICON_IMG__")}
[class*="st-key-up_file"]{--lbl:"File";--ic:url("__ICON_FILE__")}
[class*="st-key-up_"] [data-testid="stFileUploaderDropzone"]{position:relative;display:inline-flex!important;align-items:center!important;gap:.35rem!important;padding:.3rem .62rem!important;background:rgba(255,255,255,.05)!important;border:1px solid rgba(255,255,255,.16)!important;border-radius:999px!important;min-height:0!important;height:auto!important;min-width:0!important;cursor:pointer;transition:border-color .15s,background .15s;overflow:visible!important}
[class*="st-key-up_"] [data-testid="stFileUploaderDropzone"]:hover{border-color:#c06be0!important;background:rgba(192,107,224,.12)!important}
[class*="st-key-up_"] [data-testid="stFileUploaderDropzone"]:not(:has([data-testid="stFileChips"])) button{display:none!important}
[class*="st-key-up_"] [data-testid="stFileUploaderDropzoneInstructions"]{display:none!important}
[class*="st-key-up_"] [data-testid="stFileUploaderDropzone"]::before{content:"";flex:none;width:15px;height:15px;background:currentColor;color:#cfc6da;-webkit-mask:var(--ic) center/contain no-repeat;mask:var(--ic) center/contain no-repeat;pointer-events:none}
[class*="st-key-up_"] [data-testid="stFileUploaderDropzone"]::after{content:var(--lbl);font-size:.74rem;color:#cfc6da;pointer-events:none;white-space:nowrap}
[class*="st-key-up_"] [data-testid="stFileUploaderDropzone"]>span{display:none!important}
/* saat file sudah dipilih: dropzone berubah jadi tray chip (di kolom chat), label disembunyikan */
[class*="st-key-up_"] [data-testid="stFileUploaderDropzone"]:has([data-testid="stFileChips"]){display:block!important;padding:0!important;border:0!important;background:transparent!important;width:100%!important}
[class*="st-key-up_"] [data-testid="stFileUploaderDropzone"]:has([data-testid="stFileChips"])::before,[class*="st-key-up_"] [data-testid="stFileUploaderDropzone"]:has([data-testid="stFileChips"])::after{display:none!important}
[class*="st-key-up_"] [data-testid="stFileChips"]{gap:.4rem!important;align-items:center}
[class*="st-key-up_"] [data-testid="stFileChip"]{min-width:0!important;background:rgba(192,107,224,.12)!important;border:1px solid rgba(192,107,224,.34)!important;border-radius:14px!important;padding:.25rem .45rem!important;gap:.45rem!important}
[class*="st-key-up_"] [data-testid="stFileChip"] img,[class*="st-key-up_"] [data-testid="stFileChipImagePreview"]{border-radius:8px!important;width:36px!important;height:36px!important;object-fit:cover}
[class*="st-key-up_"] [data-testid="stFileChipName"]{font-size:.76rem!important;color:#f4eefb!important;max-width:150px}
[class*="st-key-up_"] [data-testid="stFileChipDeleteBtn"]{display:flex!important;align-items:center}
[class*="st-key-up_"] [data-testid="stFileChipDeleteBtn"] button{display:flex!important;align-items:center;justify-content:center;color:#d9cfe6!important;width:22px!important;height:22px!important;min-height:22px!important;border-radius:50%!important;background:transparent!important;border:0!important;padding:0!important}
[class*="st-key-up_"] [data-testid="stFileChipDeleteBtn"] button:hover{background:rgba(255,255,255,.14)!important;color:#fff!important}
[class*="st-key-up_"] [data-testid="stFileUploaderDropzone"] [aria-label="Add files"]{display:inline-flex!important;align-items:center;justify-content:center;width:28px!important;height:28px!important;min-height:28px!important;padding:0!important;border-radius:50%!important;background:rgba(255,255,255,.07)!important;border:1px solid rgba(255,255,255,.18)!important;color:#d9cfe6!important}
[class*="st-key-up_"] [data-testid="stFileUploaderDropzone"] [aria-label="Add files"]:hover{border-color:#c06be0!important;color:#fff!important}
/* Streamlit 1.48–1.5x: daftar file lama (di luar dropzone) tetap digaya jadi chip di kolom chat */
[class*="st-key-up_"] [data-testid="stFileUploaderFile"]{background:rgba(192,107,224,.12)!important;border:1px solid rgba(192,107,224,.34)!important;border-radius:14px!important;padding:.25rem .45rem!important;margin:.3rem 0 0!important;gap:.45rem!important;width:auto!important}
[class*="st-key-up_"] [data-testid="stFileUploaderFile"] img{border-radius:8px!important;width:34px!important;height:34px!important;object-fit:cover}
[class*="st-key-up_"] [data-testid="stFileUploaderFileName"]{font-size:.76rem!important;color:#f4eefb!important;max-width:150px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
[class*="st-key-up_"] [data-testid="stFileUploaderDeleteBtn"] button{display:flex!important;align-items:center;justify-content:center;color:#d9cfe6!important;width:22px!important;height:22px!important;min-height:22px!important;border-radius:50%!important;background:transparent!important;border:0!important;padding:0!important}
[class*="st-key-up_"] [data-testid="stFileUploaderPagination"]{font-size:.66rem;color:#9b94a6;margin:.2rem 0 0}
/* popup mode otak: geser otak untuk pindah level */
@property --p{syntax:'<percentage>';inherits:true;initial-value:16.667%}
@property --mc{syntax:'<color>';inherits:true;initial-value:#4fd1ff}
.st-key-moderadio{position:absolute!important;width:1px!important;height:1px!important;overflow:hidden!important;opacity:0!important;pointer-events:none!important;margin:0!important;padding:0!important}
.ao-mode-d{font-size:.8rem;color:#b9b1c6;line-height:1.5;margin-top:.55rem;text-align:center}
.ao-mode-d b{color:var(--c);font-weight:600}
.ao-mode-d.m-low{--c:#4fd1ff}.ao-mode-d.m-medium{--c:#a66bff}.ao-mode-d.m-max{--c:#ff4fa8}
.ao-track{position:relative;height:44px;width:100%;cursor:grab;touch-action:none;user-select:none;-webkit-user-select:none;--p:16.667%;--mc:#4fd1ff;--d1:var(--mc);--d2:rgba(255,255,255,.2);--d3:rgba(255,255,255,.2);transition:--p .6s cubic-bezier(.65,0,.25,1),--mc .6s ease}
.ao-track.t-1{--p:50%;--mc:#a66bff;--d2:var(--mc)}
.ao-track.t-2{--p:83.333%;--mc:#ff4fa8;--d2:var(--mc);--d3:var(--mc)}
.ao-track.ao-drag{transition:none!important;cursor:grabbing}
.ao-track::before{content:"";position:absolute;top:16px;left:calc(16.667% - 6px);right:calc(16.667% - 6px);height:12px;padding:0 6px;box-sizing:border-box;background:radial-gradient(circle,var(--d1) 0 4.5px,transparent 5px) 0 50%/12px 12px no-repeat,radial-gradient(circle,var(--d2) 0 4.5px,transparent 5px) 50% 50%/12px 12px no-repeat,radial-gradient(circle,var(--d3) 0 4.5px,transparent 5px) 100% 50%/12px 12px no-repeat,linear-gradient(90deg,#4fd1ff 0,var(--mc) calc((var(--p) - 16.667%) * 1.5),rgba(255,255,255,.1) calc((var(--p) - 16.667%) * 1.5)) 0 50%/100% 4px no-repeat;background-origin:border-box,border-box,border-box,content-box;background-clip:border-box}
.ao-track::after{content:"";position:absolute;top:4px;left:var(--p);width:36px;height:36px;transform:translateX(-50%);border-radius:50%;pointer-events:none;z-index:3;background:url("__BRAIN__") center/20px no-repeat,radial-gradient(circle at 35% 30%,color-mix(in srgb,var(--mc) 70%,#fff) 0%,var(--mc) 55%,color-mix(in srgb,var(--mc) 55%,#000) 100%);box-shadow:0 0 0 4px #150e1d,0 0 22px 2px var(--mc)}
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
.st-key-composer [data-testid="stHorizontalBlock"]:not(.st-key-attach) [data-testid="stColumn"]:nth-child(2){flex:1 1 auto!important}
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
.st-key-composer{position:fixed;bottom:1rem;left:50%;transform:translateX(-50%);width:min(740px,calc(100vw - 1.5rem));z-index:50;margin:0;background:rgba(18,12,25,.94)}
.block-container{padding-bottom:10rem}
"""

ENTER_JS = """<script>
const d = window.parent.document;
const COLORS = ['#4fd1ff', '#a66bff', '#ff4fa8'];
const RGB = [[79,209,255],[166,107,255],[255,79,168]];
function colorAt(t){
  const x = Math.max(0, Math.min(1, t)) * 2, i = Math.min(1, Math.floor(x)), f = x - i;
  const c = RGB[i].map((v, k) => Math.round(v + (RGB[i+1][k] - v) * f));
  return 'rgb(' + c.join(',') + ')';
}
function bind(){
  d.querySelectorAll('.st-key-composer [data-testid="stPopover"] button *').forEach(n => {
    if(!n.children.length && /^(expand_more|expand_less|keyboard_arrow_down|keyboard_arrow_up)$/.test(n.textContent.trim())) n.style.display = 'none';
  });
  const ta = d.querySelector('.st-key-composer textarea');
  if(!ta || ta.dataset.aoBound) return;
  ta.dataset.aoBound = '1';
  ta.addEventListener('keydown', e => {
    if(e.key === 'Enter' && !e.shiftKey && !e.isComposing){
      e.preventDefault(); ta.blur();
      setTimeout(() => { const b = d.querySelector('.st-key-send button'); if(b) b.click(); }, 90);
    }
  }, true);
}
bind();
new MutationObserver(bind).observe(d.body, {childList:true, subtree:true});

if(!d.__aoDrag){
  d.__aoDrag = true;
  d.addEventListener('pointerdown', e => {
    const rg = e.target.closest && e.target.closest('.ao-track');
    if(!rg || e.button > 0) return;
    e.preventDefault();
    const r = rg.getBoundingClientRect();
    let pct = 16.667;
    rg.classList.add('ao-drag');
    try{ rg.setPointerCapture(e.pointerId); }catch(_){}
    const upd = ev => {
      pct = Math.max(16.667, Math.min(83.333, (ev.clientX - r.left) / r.width * 100));
      rg.style.setProperty('--p', pct + '%');
      rg.style.setProperty('--mc', colorAt((pct - 16.667) / 66.667));
    };
    const done = () => {
      rg.removeEventListener('pointermove', upd);
      rg.removeEventListener('pointerup', done);
      rg.removeEventListener('pointercancel', done);
      rg.classList.remove('ao-drag');
      const idx = Math.max(0, Math.min(2, Math.round((pct - 16.667) / 33.333)));
      rg.style.setProperty('--p', (16.667 + idx * 33.333) + '%');
      rg.style.setProperty('--mc', COLORS[idx]);
      const inp = d.querySelectorAll('.st-key-moderadio input[type="radio"]')[idx];
      if(inp) (inp.closest('label') || inp).click();
      setTimeout(() => { rg.style.removeProperty('--p'); rg.style.removeProperty('--mc'); }, 900);
    };
    rg.addEventListener('pointermove', upd);
    rg.addEventListener('pointerup', done);
    rg.addEventListener('pointercancel', done);
    upd(e);
  }, true);
}
</script>"""


class AOError(Exception):
    """Kesalahan yang ditampilkan ramah di UI."""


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
    ss.setdefault("files", {})
    ss.setdefault("sent_ids", set())
    ss.setdefault("uploader_key", 0)
    ss.setdefault("client", None)
    ss.setdefault("client_url", "")
    if "colab_url" not in ss:
        ss["colab_url"] = _secret_url()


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
    try:
        job = client.submit(
            messages_json=json.dumps(messages, ensure_ascii=False),
            image_file=handle_file(image_path) if image_path else None,
            temperature=float(temperature),
            max_new_tokens=int(max_tokens),
            api_name="/chat",
        )
        out = job.result(timeout=timeout)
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
def render_detail(kind, content):
    if kind == "sources":
        for r in content:
            title = _clean(r.get("title") or r.get("url"))
            snippet = _clean(r.get("snippet", ""))[:140]
            st.markdown(f"- [{title}]({r.get('url', '')})" + (f" — {_md(snippet)}" if snippet else ""))
    elif kind == "page":
        st.markdown(f"**{_md(_clean(content.get('title', '')))}**")
        st.caption(content.get("summary", ""))
    elif kind == "diff":
        st.code(content, language="diff")
    elif kind == "error":
        st.warning(content)
    else:
        st.caption(str(content))


def render_steps(steps):
    for step in steps:
        st.markdown(f"**{_md(step['label'])}**")
        for kind, content in step["details"]:
            render_detail(kind, content)


class Trace:
    def __init__(self, status, live):
        self.status, self.live, self.steps = status, live, []

    def phase(self, label: str):
        self.steps.append({"label": label, "details": []})
        self.status.update(label=label, state="running")
        self.live.markdown(
            f'<div class="ao-live"><span class="ao-think"><i></i><i></i><i></i></span>'
            f'<span class="ao-shimmer">{html.escape(label)}</span></div>',
            unsafe_allow_html=True)
        st.markdown(f"**{_md(label)}**")

    def detail(self, kind, content):
        if not self.steps:
            self.phase("Memproses...")
        self.steps[-1]["details"].append((kind, content))
        render_detail(kind, content)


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
# Tampilan
# --------------------------------------------------------------------------- #
def render_message(m: dict, idx: int):
    with st.chat_message(m["role"], avatar=":material/auto_awesome:" if m["role"] == "assistant" else ":material/person:"):
        if m.get("image"):
            st.image(m["image"], width=240)
        if m.get("attachments"):
            st.markdown(attachment_pills(m["attachments"]), unsafe_allow_html=True)
        if m["role"] == "assistant" and m.get("steps"):
            with st.status(m.get("duration_label", "Selesai"),
                           state="error" if m.get("error") else "complete", expanded=False):
                render_steps(m["steps"])
        st.markdown(m["content"])
        for j, (name, data) in enumerate(m.get("downloads", [])):
            st.download_button(f"⬇️ Unduh {name}", data, file_name=name, key=f"dl_{idx}_{j}")


def build_history(msgs: list) -> list:
    items = [{"role": m["role"], "content": m["model"]}
             for m in msgs if not m.get("skip") and not m.get("error")]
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
    ss.uploader_key += 1


def _current_uploads() -> list:
    """Ambil file yang sedang menempel di tray lampiran komposer."""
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


def _take_uploads():
    """Pindahkan file tray ke `pending_files` lalu kosongkan tray (file masuk gelembung chat)."""
    ss = st.session_state
    pending = _current_uploads()
    if not pending:
        ss.pending_files = []
        return
    ss.pending_files = [{"name": f.name, "size": getattr(f, "size", 0),
                         "data": f.getvalue()} for f in pending]
    ss.uploader_key += 1


def set_pending(text: str):
    if not (text or "").strip():
        return
    _take_uploads()
    st.session_state.pending = text


def submit_draft():
    ss = st.session_state
    text = (ss.get("draft") or "").strip()
    if not text:
        return
    _take_uploads()
    ss.pending = text
    ss.draft = ""


def render_composer():
    """Kotak input bergaya kaca: teks, tray lampiran, Pengaturan / Opsi, mic, kirim."""
    ss = st.session_state
    with st.container(key="composer"):
        st.text_area("Pesan", key="draft", placeholder="Tanya apa saja...", height=68,
                     label_visibility="collapsed")
        with st.container(key="attach", horizontal=True, vertical_alignment="center", gap="small"):
            imgs = st.file_uploader("Gambar", type=sorted(tools.IMAGE_EXTS), accept_multiple_files=True,
                                    key=f"up_img_{ss.uploader_key}", label_visibility="collapsed")
            docs = st.file_uploader("File", type=sorted(tools.TEXT_EXTS | {"pdf"}),
                                    accept_multiple_files=True, key=f"up_file_{ss.uploader_key}",
                                    label_visibility="collapsed")
        uploaded = list(imgs or []) + list(docs or [])
        c_set, _sp, c_opt, c_mic, c_send = st.columns(5, vertical_alignment="center")
        with c_set.popover("Pengaturan", icon=":material/settings:", help="Pengaturan"):
            st.text_input("URL Colab (.gradio.live)", key="colab_url", placeholder="https://xxxx.gradio.live")
            if st.button("🔌 Tes koneksi", key="test_conn"):
                try:
                    get_client(ss.colab_url)
                    st.success("Terhubung ke AO.")
                except AOError as exc:
                    st.error(str(exc))
        with c_opt.popover("Opsi", icon=":material/neurology:", help="Mode otak: geser otak untuk mengganti level"):
            with st.container(key="modebox"):
                mode = ss.get("mode", "Low")
                idx = list(MODES).index(mode)
                st.markdown(f'<div class="ao-track t-{idx}"></div>', unsafe_allow_html=True)
                with st.container(key="moderadio"):
                    st.radio("Mode", list(MODES), key="mode", horizontal=True, label_visibility="collapsed")
                st.markdown(f'<div class="ao-mode-d m-{mode.lower()}"><b>{mode}</b> · {MODE_INFO[mode]}</div>',
                            unsafe_allow_html=True)
        c_mic.button("Suara", key="mic", icon=":material/mic:", disabled=True,
                     help="Input suara belum tersedia.")
        c_send.button("Kirim", key="send", icon=":material/arrow_upward:", on_click=submit_draft)
    return uploaded


def render_welcome():
    ss = st.session_state
    hint = "" if ss.colab_url else '<div class="ao-hint">Atur URL Colab di Pengaturan sebelum mulai.</div>'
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


def main():
    init_state()
    ss = st.session_state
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
    with st.chat_message("assistant", avatar=":material/auto_awesome:"):
        status = st.status("Menghubungkan ke AO di Google Colab...", expanded=True)
        with status:
            live = st.empty()
            trace = Trace(status, live)
            try:
                answer, model_user_text, downloads = run_agent(trace, history, prompt, uploads, ctx)
            except AOError as exc:
                error = str(exc)
            except Exception as exc:  # jangan sampai aplikasi crash
                error = f"Terjadi kesalahan tak terduga: {exc}"
        live.empty()
        duration = fmt_duration(time.time() - start)
        idx = len(ss.messages)
        if error:
            label = f"Gagal setelah {duration} detik"
            status.update(label=label, state="error", expanded=True)
            st.error(error)
            user_msg["skip"] = True
            ss.messages.append({"role": "assistant", "content": f"⚠️ {error}", "model": "",
                                "error": True, "steps": trace.steps, "duration_label": label})
        else:
            label = f"Selesai dalam {duration} detik"
            status.update(label=label, state="complete", expanded=False)
            st.markdown(answer)
            for j, (name, data) in enumerate(downloads):
                st.download_button(f"⬇️ Unduh {name}", data, file_name=name, key=f"dl_{idx}_{j}")
            user_msg["model"] = model_user_text
            ss.messages.append({"role": "assistant", "content": answer, "model": answer,
                                "steps": trace.steps, "duration_label": label,
                                "downloads": downloads})


main()
