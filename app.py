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

import streamlit as st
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

QUICK_PROMPTS = [
    ("💬", "Ngobrol santai", "Halo AO! Ceritakan siapa kamu dan apa saja yang bisa kamu bantu."),
    ("🧑‍💻", "Tulis kode", "Tuliskan fungsi Python untuk mengecek apakah sebuah string adalah palindrom, lengkap dengan contoh pemakaian."),
    ("🔎", "Cari di web", "Cari berita terbaru tentang perkembangan AI open source dan rangkum poin pentingnya."),
    ("📎", "Analisis / edit file", "Aku akan mengunggah sebuah file. Jelaskan apa saja yang bisa kamu lakukan untuk menganalisis dan mengeditnya."),
]

CSS = """
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=JetBrains+Mono:wght@400;500&display=swap');
:root{--bg:#0a0f1c;--panel:#121a2e;--panel2:#18223a;--line:#243050;--text:#e6edf7;--muted:#8fa0bd;--accent:#5cc8e8;--accent2:#3b82f6}
html,body,.stApp{font-family:'Inter',system-ui,-apple-system,sans-serif}
.stApp{background:radial-gradient(1100px 560px at 50% -8%,#15244a 0%,var(--bg) 62%);color:var(--text)}
#MainMenu,footer,[data-testid="stToolbar"],[data-testid="stDecoration"]{display:none!important}
header[data-testid="stHeader"]{background:transparent}
.block-container{max-width:820px;padding-top:1.2rem;padding-bottom:6.5rem}
.ao-brand{display:flex;align-items:center;gap:.55rem;font-weight:700;font-size:1.15rem;letter-spacing:.2px}
.ao-brand small{font-weight:500;color:var(--muted);font-size:.78rem}
/* gelembung */
[data-testid="stChatMessage"]{background:transparent;padding:.3rem 0;gap:.65rem;animation:aoIn .38s cubic-bezier(.2,.8,.2,1) both}
[data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"],[data-testid="chatAvatarIcon-user"]){flex-direction:row-reverse}
[data-testid="stChatMessageContent"]{flex:0 1 auto;width:auto;max-width:88%;padding:.75rem 1rem;border-radius:18px;line-height:1.6;background:var(--panel);border:1px solid var(--line);border-bottom-left-radius:6px}
[data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"],[data-testid="chatAvatarIcon-user"]) [data-testid="stChatMessageContent"]{background:linear-gradient(135deg,#1c4f93,#2a7bc4);border-color:#2f6fb3;border-bottom-left-radius:18px;border-bottom-right-radius:6px;max-width:80%}
@keyframes aoIn{from{opacity:0;transform:translateY(10px)}to{opacity:1;transform:none}}
/* kode */
.stMarkdown pre,[data-testid="stCode"] pre{border-radius:12px;border:1px solid var(--line);background:#0a1122!important}
code{font-family:'JetBrains Mono',ui-monospace,monospace!important;font-size:.86em}
/* status / thinking */
[data-testid="stExpander"]{border:1px solid var(--line)!important;border-radius:14px!important;background:rgba(18,26,46,.55)!important;margin-bottom:.5rem}
.ao-live{display:flex;align-items:center;gap:.65rem;font-size:.93rem;padding:.2rem 0 .4rem}
.ao-dot{flex:none;width:10px;height:10px;border-radius:50%;background:var(--accent);animation:aoPulse 1.4s infinite}
@keyframes aoPulse{0%{box-shadow:0 0 0 0 rgba(92,200,232,.6)}70%{box-shadow:0 0 0 10px rgba(92,200,232,0)}100%{box-shadow:0 0 0 0 rgba(92,200,232,0)}}
.ao-shimmer{background:linear-gradient(90deg,#8fa0bd 0%,#e6edf7 42%,#5cc8e8 58%,#8fa0bd 100%);background-size:220% 100%;-webkit-background-clip:text;background-clip:text;color:transparent;animation:aoShimmer 2.1s linear infinite}
@keyframes aoShimmer{to{background-position:-220% 0}}
/* input & tombol */
[data-testid="stChatInput"]{border-radius:16px;border:1px solid var(--line);background:var(--panel);transition:border-color .2s,box-shadow .2s}
[data-testid="stChatInput"]:focus-within{border-color:var(--accent);box-shadow:0 0 0 3px rgba(92,200,232,.15)}
[data-testid="stBottom"]>div{background:transparent}
.stButton>button,.stDownloadButton>button{background:var(--panel2);color:var(--text);border:1px solid var(--line);border-radius:14px;padding:.7rem 1rem;transition:transform .15s,border-color .2s,background .2s}
.stButton>button:hover,.stDownloadButton>button:hover{border-color:var(--accent);background:#1d2a48;transform:translateY(-1px);color:#fff}
.stButton>button{width:100%}
/* sambutan */
.ao-hero{text-align:center;padding:12vh 0 1.6rem;animation:aoIn .6s both}
.ao-logo{font-size:3.2rem;filter:drop-shadow(0 6px 22px rgba(92,200,232,.35))}
.ao-hero h1{font-size:2rem;margin:.3rem 0 .2rem;font-weight:700}
.ao-hero h1 span{background:linear-gradient(90deg,var(--accent),var(--accent2));-webkit-background-clip:text;background-clip:text;color:transparent}
.ao-hero p{color:var(--muted);margin:.1rem auto;max-width:34rem;font-size:.95rem}
.ao-chip{display:inline-block;margin-top:.8rem;padding:.25rem .75rem;border:1px solid var(--line);border-radius:999px;color:var(--muted);font-size:.8rem}
@media (max-width:640px){
  .block-container{padding-left:.75rem;padding-right:.75rem}
  [data-testid="stChatMessageContent"],[data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"],[data-testid="chatAvatarIcon-user"]) [data-testid="stChatMessageContent"]{max-width:94%}
  .ao-hero{padding-top:6vh}.ao-hero h1{font-size:1.6rem}
}
"""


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


def init_state():
    ss = st.session_state
    ss.setdefault("messages", [])
    ss.setdefault("files", {})
    ss.setdefault("seen", set())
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
        raise AOError("URL Colab belum diisi. Buka ⚙️ Kontrol lalu tempel URL .gradio.live "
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
            f'<div class="ao-live"><span class="ao-dot"></span>'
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
    with st.chat_message(m["role"], avatar="🦊" if m["role"] == "assistant" else "🙂"):
        if m.get("image"):
            st.image(m["image"], width=220)
        if m.get("attachments"):
            st.caption("📎 " + ", ".join(m["attachments"]))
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
    ss.messages, ss.files, ss.seen = [], {}, set()
    ss.uploader_key += 1


def main():
    init_state()
    ss = st.session_state
    st.markdown(f"<style>{CSS}</style>", unsafe_allow_html=True)

    left, right = st.columns([5, 2])
    left.markdown('<div class="ao-brand">🦊 AO <small>by AOGI</small></div>', unsafe_allow_html=True)
    with right.popover("⚙️ Kontrol"):
        st.text_input("URL Colab (.gradio.live)", key="colab_url", placeholder="https://xxxx.gradio.live")
        st.slider("temperature", 0.0, 1.2, 0.4, 0.05, key="temperature")
        st.slider("max_new_tokens", 128, 2048, 512, 64, key="max_tokens")
        uploaded = st.file_uploader("Unggah gambar / file", type=tools.UPLOAD_TYPES,
                                    accept_multiple_files=True, key=f"up_{ss.uploader_key}",
                                    help="Dikirim bersama pesan berikutnya.")
        if ss.files:
            st.caption("File di sesi: " + ", ".join(ss.files))
        c1, c2 = st.columns(2)
        if c1.button("🔌 Tes koneksi"):
            try:
                get_client(ss.colab_url)
                st.success("Terhubung ke AO.")
            except AOError as exc:
                st.error(str(exc))
        if c2.button("🗑️ Reset"):
            reset_chat()
            st.rerun()

    prompt = st.chat_input("Tanyakan apa saja ke AO...") or ss.pop("pending", None)

    if not ss.messages and not prompt:
        st.markdown(
            '<div class="ao-hero"><div class="ao-logo">🦊</div>'
            '<h1>Halo, aku <span>AO</span></h1>'
            '<p>Asisten AI buatan AOGI — Ampera Official Group Indonesia, Palembang. '
            'Aku bisa ngobrol, menulis kode, mencari di web, serta menganalisis dan mengedit file.</p>'
            + ('' if ss.colab_url else '<span class="ao-chip">Atur URL Colab di ⚙️ Kontrol</span>')
            + '</div>', unsafe_allow_html=True)
        cols = st.columns(2)
        for i, (icon, label, text) in enumerate(QUICK_PROMPTS):
            if cols[i % 2].button(f"{icon} {label}", key=f"quick_{i}"):
                ss.pending = text
                st.rerun()

    for i, m in enumerate(ss.messages):
        render_message(m, i)

    if not prompt:
        return

    new_files = [f for f in (uploaded or []) if f"{f.name}:{f.size}" not in ss.seen]
    uploads = [(f.name, f.getvalue()) for f in new_files]
    for f in new_files:
        ss.seen.add(f"{f.name}:{f.size}")

    history = build_history(ss.messages)
    user_msg = {"role": "user", "content": prompt, "model": prompt,
                "attachments": [f.name for f in new_files]}
    img = next((f for f in reversed(new_files) if tools.file_ext(f.name) in tools.IMAGE_EXTS), None)
    if img is not None and img.size < 5_000_000:
        user_msg["image"] = img.getvalue()
    ss.messages.append(user_msg)
    render_message(user_msg, len(ss.messages) - 1)

    ctx = {"url": ss.colab_url, "temperature": ss.get("temperature", 0.4),
           "max_tokens": ss.get("max_tokens", 512)}
    start = time.time()
    error = None
    answer, downloads, model_user_text = "", [], prompt
    with st.chat_message("assistant", avatar="🦊"):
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
