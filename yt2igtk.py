"""
YT → IG + TT  (lote via TXT – posta nos dois simultaneamente)
-------------------------------------------------------------
pip install -U yt-dlp instagrapi selenium webdriver-manager moviepy imageio-ffmpeg
"""
import os, re, random, threading, time, pickle, traceback, json, subprocess
import PIL.Image
from moviepy.editor import *
from instagrapi import Client as IGClient

from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.chrome.service import Service
from webdriver_manager.chrome import ChromeDriverManager
from selenium.webdriver.chrome.options import Options

# ---------- CONFIG ----------
BG_IMG   = "assets/fundo.png"
CTA_LIST = [f"assets/{f}" for f in os.listdir("assets")
            if f.lower().startswith("cta") and f.lower().endswith(('.png','.jpg'))]
LIST_FILE = "lista.txt"

IG_USER   = "**********"
IG_PASS   = "**********"

TIK_USER  = "**********"
TIK_PASS  = "**********"

COOK_IG   = "ig_session.pkl"
COOK_TIK  = "tiktok_cookies.pkl"

# ---------- yt-dlp externo + PO Token ----------
YTDLP_EXE   = "yt-dlp"                 # ou caminho completo para yt-dlp.exe
PO_TOKEN    = "web+XXX:YYY"            # <-- gere com: yt-dlp --write-pages URL
COOKIE_FILE = "cookies.txt"            # opcional – exporte do seu navegador

def baixa(url: str, idx: int) -> str:
    out = f"raw_{idx}.mp4"
    cmd = [
        YTDLP_EXE,
        "--ffmpeg-location", r"D:\Trabalho\NaCenaDoCorte\ffmpeg\bin",   # <-- aqui
        "--no-part", "--no-mtime",
        "-f", "bestvideo[height<=1080]+bestaudio/best[height<=1080]",
        "--merge-output-format", "mp4",
        "--extractor-args", f"youtube:po_token={PO_TOKEN}",
        "--cookies", COOKIE_FILE,
        "-o", out,          # <-- agora sem máscara nenhuma
        url
    ]
    print(f"[{idx}] ▶️   baixando…")
    subprocess.run(cmd, check=True)
    return out
# ------------------------------------------------

if not hasattr(PIL.Image, 'ANTIALIAS'):
    PIL.Image.ANTIALIAS = PIL.Image.LANCZOS

def ajusta_legenda(nome, tags):
    tags_lst = [t.strip() for t in tags.split() if t.startswith("#")][:30]
    return f"{nome}\n" + " ".join(tags_lst)[:2200]

def edita(raw, idx):
    print(f"[{idx}] 📐  Ajustando 9:16…")
    with VideoFileClip(raw) as vid:
        fundo = ImageClip(BG_IMG, duration=vid.duration).resize((1080, 1920))
        mid   = vid.resize(width=700).set_position("center")
        comp  = CompositeVideoClip([fundo, mid], size=(1080, 1920))

        outro_bg  = ImageClip(BG_IMG, duration=5).resize((1080, 1920))
        outro_cta = ImageClip(random.choice(CTA_LIST), duration=5)\
                     .resize(width=900).set_position("center")
        outro = CompositeVideoClip([outro_bg, outro_cta])

        final = concatenate_videoclips([comp, outro])
        final_path = f"final_{idx}.mp4"
        final.write_videofile(final_path,
                              codec="libx264",
                              audio_codec="aac",
                              fps=30,
                              logger=None,
                              threads=2)
        final.close()
    return final_path

# ---------- Instagram ----------
def ig_client_com_cookies():
    cl = IGClient()
    if os.path.exists(COOK_IG):
        cl.load_settings(COOK_IG)
    cl.login(IG_USER, IG_PASS)
    cl.dump_settings(COOK_IG)
    return cl

def posta_ig(arq, legenda):
    print("📲  Postando no Instagram…")
    ig_client_com_cookies().video_upload(arq, caption=legenda)
    print("✅  Instagram OK")

# ---------- TikTok ----------
def driver_com_cookies(headless=False):
    opts = Options()
    opts.add_argument("--disable-blink-features=AutomationControlled")
    opts.add_argument("--disable-dev-shm-usage")
    opts.add_argument("--no-sandbox")
    if headless:
        opts.add_argument("--headless=new")
    drv = webdriver.Chrome(service=Service(ChromeDriverManager().install()), options=opts)
    drv.execute_cdp_cmd("Page.addScriptToEvaluateOnNewDocument", {
        "source": "Object.defineProperty(navigator,'webdriver',{get:()=>undefined})"
    })
    if os.path.exists(COOK_TIK):
        drv.get("https://www.tiktok.com")
        with open(COOK_TIK, "rb") as f:
            for c in pickle.load(f):
                try:
                    drv.add_cookie(c)
                except:
                    pass
    return drv

def salva_cookies(drv):
    with open(COOK_TIK, "wb") as f:
        pickle.dump(drv.get_cookies(), f)

def posta_tt(video_path, caption):
    drv = driver_com_cookies(headless=False)
    if not os.path.exists(COOK_TIK):
        drv.get("https://www.tiktok.com/login")
        input("🔐 Faça login manualmente e pressione ENTER…")
        salva_cookies(drv)

    drv.get("https://www.tiktok.com/tiktokstudio/upload")
    w = WebDriverWait(drv, 120)

    # upload
    w.until(lambda d: d.find_element(By.CSS_SELECTOR, 'input[type=file]'))\
      .send_keys(os.path.abspath(video_path))

    # aguarda vídeo carregar
    w.until(lambda d: d.execute_script('return document.querySelector("video")?.readyState === 4'))

    # legenda
    cap = w.until(EC.presence_of_element_located((By.CSS_SELECTOR, '[data-text="true"]')))
    drv.execute_script("arguments[0].scrollIntoView(true);", cap)
    drv.execute_script("arguments[0].click();", cap)          # abre o campo
    drv.execute_script("arguments[0].innerHTML = '';", cap)     # limpa
    cap.send_keys(caption)         

    # publicar
    post_btn = w.until(EC.element_to_be_clickable((By.CSS_SELECTOR, '[data-e2e="post_video_button"]')))
    w.until(lambda d: post_btn.get_attribute('disabled') is None)
    drv.execute_script("arguments[0].click();", post_btn)

    # modal extra (se aparecer)
    try:
        w.until(EC.element_to_be_clickable((By.XPATH, '//div[text()="Publicar agora"]'))).click()
    except:
        pass

    print("✅  TikTok OK")
    time.sleep(3)
    drv.quit()

# ---------- Pipeline ----------
def processa_linha(linha, idx):
    partes = [p.strip() for p in linha.strip().split(";")]
    if len(partes) < 3:
        print(f"[IGNORADO] Linha {idx} incompleta: {linha}")
        return

    url, nome, tags = partes[0], partes[1], " ".join(partes[2:])
    nome = re.sub(r'([🔥👍🔄👉])', r'\1\n', nome)
    legenda = ajusta_legenda(nome, tags)

    if url.startswith("raw_"):
        raw  = url
    else: 
        raw   = baixa(url, idx)
    
    final = edita(raw, idx)

    t1 = threading.Thread(target=posta_ig, args=(final, legenda))
    t2 = threading.Thread(target=posta_tt, args=(final, legenda))
    t1.start() 
    t2.start()
    t1.join()
    t2.join()

def main():
    if not os.path.exists(LIST_FILE):
        exit("Crie lista.txt com: url;título;#tag1 #tag2 ...")
    with open(LIST_FILE, encoding="utf-8") as f:
        for idx, linha in enumerate(f, 1):
            if linha.strip():
                try:
                    processa_linha(linha, idx)
                except Exception as e:
                    print(f"[ERRO] Linha {idx}: {e}")
                    traceback.print_exc()

if __name__ == "__main__":
    main()
