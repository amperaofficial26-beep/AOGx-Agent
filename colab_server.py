"""Server AO untuk Google Colab (GPU T4).

Jalankan di sel Colab:   %run colab_server.py
Salin URL publik `https://xxxx.gradio.live` yang muncul ke aplikasi Streamlit.

Kontrak API (harus sinkron dengan app.py):
    api_name = "/chat"
    input    = messages_json (str), image_file (filepath | None),
               temperature (float, 0.4), max_new_tokens (int, 512)
    output   = teks jawaban AO
"""
import json
import re
import subprocess
import sys

try:
    import unsloth  # noqa: F401
except ImportError:
    subprocess.run([sys.executable, "-m", "pip", "install", "-q", "unsloth", "gradio"], check=True)

from unsloth import FastVisionModel  # harus diimpor sebelum transformers

import gradio as gr
import torch
from PIL import Image

try:
    from google.colab import drive
    drive.mount("/content/drive")
except ImportError:
    pass

MODEL_PATH = "/content/drive/MyDrive/AO_Qwen3VL_Agent_v1"

model, tokenizer = FastVisionModel.from_pretrained(MODEL_PATH, load_in_4bit=True)
FastVisionModel.for_inference(model)

SPECIAL_RE = re.compile(r"<\|[a-z_]+\|>")


def chat(messages_json, image_file=None, temperature=0.4, max_new_tokens=512):
    try:
        messages = json.loads(messages_json)
        assert isinstance(messages, list) and messages
    except Exception:
        raise gr.Error("messages_json harus berupa JSON list [{'role','content'}].")

    FastVisionModel.for_inference(model)
    last_user = max((i for i, m in enumerate(messages) if m.get("role") == "user"), default=-1)

    image = None
    if image_file:
        image = Image.open(image_file).convert("RGB")

    chat_messages = []
    for i, m in enumerate(messages):
        parts = []
        if image is not None and i == last_user:
            parts.append({"type": "image"})
        parts.append({"type": "text", "text": str(m.get("content", ""))})
        chat_messages.append({"role": m["role"], "content": parts})

    prompt = tokenizer.apply_chat_template(chat_messages, add_generation_prompt=True)
    inputs = tokenizer(images=image, text=prompt, add_special_tokens=False,
                       return_tensors="pt").to("cuda")

    temperature = float(temperature)
    gen_kwargs = dict(
        max_new_tokens=min(int(max_new_tokens), 4096),
        use_cache=True,
        repetition_penalty=1.1,
    )
    if temperature > 0:
        gen_kwargs.update(do_sample=True, temperature=temperature, top_p=0.9)
    else:
        gen_kwargs.update(do_sample=False)

    with torch.inference_mode():
        output = model.generate(**inputs, **gen_kwargs)

    new_tokens = output[0][inputs["input_ids"].shape[1]:]
    text = tokenizer.decode(new_tokens, skip_special_tokens=False)
    text = SPECIAL_RE.sub("", text)  # buang <|im_end|> dll., tag <tool_call> tetap utuh
    if text.lstrip().startswith("assistant\n"):
        text = text.lstrip().split("assistant\n", 1)[1]
    torch.cuda.empty_cache()
    return text.strip()


demo = gr.Interface(
    fn=chat,
    inputs=[
        gr.Textbox(label="messages_json", lines=6),
        gr.Image(label="image_file", type="filepath"),
        gr.Slider(0.0, 1.5, value=0.4, step=0.05, label="temperature"),
        gr.Slider(64, 4096, value=512, step=1, label="max_new_tokens"),
    ],
    outputs=gr.Textbox(label="response", lines=10),
    api_name="chat",
    title="AO_Qwen3VL_Agent_v1 · AOGI",
)

if __name__ == "__main__" or "get_ipython" in globals():
    demo.queue(max_size=8).launch(share=True, debug=True)
