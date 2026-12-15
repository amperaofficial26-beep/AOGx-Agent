"""Alat mandiri AO (tanpa API pihak ketiga berbayar).

- web_search : pencarian web lewat `ddgs` (DuckDuckGo), tanpa API key.
- read_url   : ambil dan ringkas halaman web (requests + BeautifulSoup), hanya http/https.
- edit_file  : edit file teks/kode di memori sesi dengan bantuan model AO (callable `generate`).
"""
from __future__ import annotations

import difflib
import io
import ipaddress
import os
import re
import socket
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup

HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; AO-Agent/1.0; AOGI)"}
MAX_PAGE_BYTES = 1_500_000
MAX_PAGE_CHARS = 6000
MAX_EDIT_CHARS = 8000

IMAGE_EXTS = {"png", "jpg", "jpeg", "webp"}
TEXT_EXTS = {
    "txt", "md", "py", "js", "ts", "json", "csv", "html", "css", "yaml", "yml",
    "xml", "ini", "toml", "sql", "sh", "java", "c", "cpp", "h", "go", "rs", "php",
}
UPLOAD_TYPES = sorted(IMAGE_EXTS | TEXT_EXTS | {"pdf"})


def _err(message: str) -> dict:
    return {"ok": False, "error": message}


def file_ext(name: str) -> str:
    return name.rsplit(".", 1)[-1].lower() if "." in name else ""


# --------------------------------------------------------------------------- #
# web_search
# --------------------------------------------------------------------------- #
def web_search(query: str, max_results: int = 6) -> dict:
    q = (query or "").strip()
    if not q:
        return _err("Query pencarian kosong.")
    try:
        try:
            from ddgs import DDGS
        except ImportError:  # paket lama
            from duckduckgo_search import DDGS
        raw = DDGS().text(q, max_results=max_results, region="id-id") or []
    except Exception as exc:
        return _err(f"Pencarian web gagal: {exc}")
    results = []
    for item in raw:
        url = item.get("href") or item.get("url") or ""
        if not url:
            continue
        results.append({
            "title": (item.get("title") or url).strip(),
            "url": url,
            "snippet": (item.get("body") or "").strip(),
        })
    if not results:
        return _err("Tidak ada hasil yang ditemukan untuk pencarian ini.")
    return {"ok": True, "query": q, "results": results}


# --------------------------------------------------------------------------- #
# read_url
# --------------------------------------------------------------------------- #
def _is_public_host(host: str) -> bool:
    try:
        infos = socket.getaddrinfo(host, None)
    except OSError:
        return False
    for info in infos:
        addr = info[4][0].split("%")[0]
        try:
            ip = ipaddress.ip_address(addr)
        except ValueError:
            return False
        if (ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved
                or ip.is_multicast or ip.is_unspecified):
            return False
    return True


def read_url(url: str) -> dict:
    current = (url or "").strip()
    if not current:
        return _err("URL kosong.")
    try:
        resp = None
        for _ in range(4):  # maksimal 3 pengalihan, tiap hop divalidasi
            parsed = urlparse(current)
            if parsed.scheme not in ("http", "https") or not parsed.hostname:
                return _err("URL harus diawali http:// atau https://.")
            if not _is_public_host(parsed.hostname):
                return _err("Alamat tidak dapat diakses (host tidak ditemukan atau jaringan privat).")
            resp = requests.get(current, headers=HEADERS, timeout=15, stream=True,
                                allow_redirects=False)
            location = resp.headers.get("Location")
            if resp.status_code in (301, 302, 303, 307, 308) and location:
                resp.close()
                current = urljoin(current, location)
                resp = None
                continue
            break
        if resp is None:
            return _err("Terlalu banyak pengalihan (redirect).")
        resp.raise_for_status()
        ctype = resp.headers.get("Content-Type", "").lower()
        if ctype and not any(t in ctype for t in ("html", "text", "xml")):
            resp.close()
            return _err(f"Jenis konten tidak didukung: {ctype.split(';')[0]}.")
        raw = b""
        for chunk in resp.iter_content(65536):
            raw += chunk
            if len(raw) > MAX_PAGE_BYTES:
                break
        resp.close()
    except requests.RequestException as exc:
        return _err(f"Gagal mengambil halaman: {exc}")
    except Exception as exc:
        return _err(f"Terjadi kesalahan saat membaca halaman: {exc}")

    soup = BeautifulSoup(raw, "html.parser")
    title = (soup.title.string or "").strip() if soup.title and soup.title.string else ""
    for tag in soup(["script", "style", "noscript", "nav", "footer", "header", "aside", "form", "svg"]):
        tag.decompose()
    main = soup.find("main") or soup.find("article") or soup.body or soup
    lines = [ln.strip() for ln in main.get_text("\n").splitlines()]
    text = "\n".join(ln for ln in lines if ln)
    if not text:
        return _err("Halaman tidak berisi teks yang bisa dibaca.")
    truncated = len(text) > MAX_PAGE_CHARS
    text = text[:MAX_PAGE_CHARS]
    return {
        "ok": True, "url": current, "title": title or current, "text": text,
        "summary": text[:280].replace("\n", " ") + ("…" if len(text) > 280 else ""),
        "truncated": truncated,
    }


# --------------------------------------------------------------------------- #
# File upload helper
# --------------------------------------------------------------------------- #
def extract_file_text(name: str, data: bytes):
    """Kembalikan (teks | None, catatan_error)."""
    ext = file_ext(name)
    if ext == "pdf":
        try:
            from pypdf import PdfReader
            reader = PdfReader(io.BytesIO(data))
            text = "\n\n".join((p.extract_text() or "") for p in reader.pages[:40]).strip()
            if not text:
                return None, "PDF tidak berisi teks yang bisa dibaca (mungkin hasil pindai)."
            return text, ""
        except Exception as exc:
            return None, f"Gagal membaca PDF: {exc}"
    if b"\x00" in data[:4096]:
        return None, "File biner tidak dapat dibaca sebagai teks."
    for enc in ("utf-8-sig", "latin-1"):
        try:
            return data.decode(enc), ""
        except UnicodeDecodeError:
            continue
    return None, "Encoding file tidak dikenali."


# --------------------------------------------------------------------------- #
# edit_file
# --------------------------------------------------------------------------- #
def _extract_code(output: str) -> str:
    blocks = re.findall(r"```[\w.+-]*\n(.*?)```", output, flags=re.DOTALL)
    if blocks:
        return max(blocks, key=len)
    open_block = re.search(r"```[\w.+-]*\n(.*)", output, flags=re.DOTALL)
    if open_block:
        return open_block.group(1)
    return output


def edit_file(file_path: str, instruction: str, files: dict, generate) -> dict:
    """Edit file di `files` (dict nama -> {"data","text","editable"}).

    `generate(prompt, max_tokens) -> str` memanggil model AO.
    """
    name = os.path.basename(str(file_path or "").replace("\\", "/")).strip()
    if not name:
        return _err("Nama file kosong.")
    key = next((k for k in files if k.lower() == name.lower()), None)
    if key is None:
        available = ", ".join(files) or "belum ada file yang diunggah"
        return _err(f"File '{name}' tidak ditemukan di sesi ini. Tersedia: {available}.")
    entry = files[key]
    text = entry.get("text")
    if text is None or not entry.get("editable"):
        return _err(f"'{key}' bukan file teks/kode yang bisa diedit.")
    if len(text) > MAX_EDIT_CHARS:
        return _err(f"'{key}' terlalu panjang ({len(text)} karakter) untuk ditulis ulang utuh "
                    f"(batas {MAX_EDIT_CHARS}).")
    instruction = (instruction or "").strip()
    if not instruction:
        return _err("Instruksi edit kosong.")

    prompt = (
        "Kamu adalah editor file. Terapkan instruksi berikut pada file, lalu tulis ulang ISI FILE "
        "BARU secara UTUH dalam satu blok kode (```), tanpa penjelasan di luar blok kode.\n\n"
        f"Nama file: {key}\nInstruksi: {instruction}\n\nIsi file saat ini:\n```\n{text}\n```"
    )
    max_tokens = min(4096, len(text) // 2 + 768)
    try:
        output = generate(prompt, max_tokens)
    except Exception as exc:
        return _err(str(exc))
    new_text = _extract_code(output or "")
    if not new_text.strip():
        return _err("AO tidak menghasilkan isi file baru.")
    if text.endswith("\n") and not new_text.endswith("\n"):
        new_text += "\n"

    diff = list(difflib.unified_diff(
        text.splitlines(), new_text.splitlines(),
        fromfile=f"{key} (lama)", tofile=f"{key} (baru)", lineterm="", n=2))
    added = sum(1 for d in diff if d.startswith("+") and not d.startswith("+++"))
    removed = sum(1 for d in diff if d.startswith("-") and not d.startswith("---"))
    files[key] = {"data": new_text.encode("utf-8"), "text": new_text, "editable": True}
    return {
        "ok": True, "file_name": key, "new_bytes": new_text.encode("utf-8"),
        "diff": "\n".join(diff[:200]) if diff else "(tidak ada perubahan)",
        "summary": f"+{added} baris, -{removed} baris" if diff else "Tidak ada perubahan",
    }
