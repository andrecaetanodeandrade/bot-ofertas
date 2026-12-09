"""Publica no Telegram e no Instagram pelas APIs oficiais."""
import os
import time

import requests


def telegram(texto: str, imagem: str | None) -> None:
    token = os.environ["TELEGRAM_TOKEN"].strip()
    canal = os.environ["TELEGRAM_CANAL"].strip()  # ex.: @achadinhosdodia
    base = f"https://api.telegram.org/bot{token}"
    r = None
    if imagem and len(texto) <= 1024:
        r = requests.post(f"{base}/sendPhoto", data={
            "chat_id": canal, "photo": imagem, "caption": texto, "parse_mode": "HTML"}, timeout=30)
        if not r.ok:
            print(f"[aviso] Foto recusada pelo Telegram, postando só o texto: {r.text}")
    if r is None or not r.ok:
        r = requests.post(f"{base}/sendMessage", data={
            "chat_id": canal, "text": texto, "parse_mode": "HTML"}, timeout=30)
    if not r.ok:
        raise RuntimeError(f"Telegram: {r.status_code} {r.text}")


def instagram(legenda: str, image_url: str) -> str:
    """Publica uma foto no feed do Instagram. Retorna o id do post."""
    ig_id = os.environ["IG_USER_ID"].strip()
    token = os.environ["IG_TOKEN"].strip()
    erros = []
    for base in ("https://graph.facebook.com/v22.0", "https://graph.instagram.com/v22.0"):
        r = requests.post(f"{base}/{ig_id}/media",
                          data={"image_url": image_url, "caption": legenda, "access_token": token}, timeout=60)
        if not r.ok:
            erros.append(f"{base}: {r.text}")
            continue
        criacao = r.json()["id"]
        # espera o Instagram processar a imagem
        for _ in range(12):
            st = requests.get(f"{base}/{criacao}", params={"fields": "status_code", "access_token": token}, timeout=30)
            if st.ok and st.json().get("status_code") == "FINISHED":
                break
            if st.ok and st.json().get("status_code") == "ERROR":
                raise RuntimeError(f"Instagram recusou a imagem: {st.text}")
            time.sleep(5)
        r = requests.post(f"{base}/{ig_id}/media_publish",
                          data={"creation_id": criacao, "access_token": token}, timeout=60)
        if not r.ok:
            raise RuntimeError(f"Instagram (publicar): {r.text}")
        return r.json()["id"]
    raise RuntimeError("Instagram (criar): " + " | ".join(erros))


def instagram_carrossel(legenda: str, image_urls: list[str]) -> str:
    """Publica um carrossel (2 a 10 imagens). Retorna o id do post."""
    ig_id = os.environ["IG_USER_ID"].strip()
    token = os.environ["IG_TOKEN"].strip()
    base = "https://graph.facebook.com/v22.0"

    def esperar(cid):
        for _ in range(15):
            st = requests.get(f"{base}/{cid}", params={"fields": "status_code", "access_token": token}, timeout=30)
            code = st.json().get("status_code") if st.ok else None
            if code == "FINISHED":
                return
            if code == "ERROR":
                raise RuntimeError(f"Instagram recusou uma imagem: {st.text}")
            time.sleep(4)

    filhos = []
    for url in image_urls:
        r = requests.post(f"{base}/{ig_id}/media", data={"image_url": url, "is_carousel_item": "true",
                                                         "access_token": token}, timeout=60)
        if not r.ok:
            raise RuntimeError(f"Instagram (item do carrossel): {r.text}")
        filhos.append(r.json()["id"])
    for cid in filhos:
        esperar(cid)
    r = requests.post(f"{base}/{ig_id}/media", data={"media_type": "CAROUSEL", "children": ",".join(filhos),
                                                     "caption": legenda, "access_token": token}, timeout=60)
    if not r.ok:
        raise RuntimeError(f"Instagram (carrossel): {r.text}")
    cid = r.json()["id"]
    esperar(cid)
    r = requests.post(f"{base}/{ig_id}/media_publish", data={"creation_id": cid, "access_token": token}, timeout=60)
    if not r.ok:
        raise RuntimeError(f"Instagram (publicar carrossel): {r.text}")
    return r.json()["id"]


def instagram_story(image_url: str) -> str:
    ig_id = os.environ["IG_USER_ID"].strip()
    token = os.environ["IG_TOKEN"].strip()
    base = "https://graph.facebook.com/v22.0"
    r = requests.post(f"{base}/{ig_id}/media", data={"image_url": image_url, "media_type": "STORIES",
                                                     "access_token": token}, timeout=60)
    if not r.ok:
        raise RuntimeError(f"Instagram (story): {r.text}")
    cid = r.json()["id"]
    for _ in range(12):
        st = requests.get(f"{base}/{cid}", params={"fields": "status_code", "access_token": token}, timeout=30)
        if st.ok and st.json().get("status_code") == "FINISHED":
            break
        time.sleep(4)
    r = requests.post(f"{base}/{ig_id}/media_publish", data={"creation_id": cid, "access_token": token}, timeout=60)
    if not r.ok:
        raise RuntimeError(f"Instagram (publicar story): {r.text}")
    return r.json()["id"]


def instagram_reel(legenda: str, video_url: str, capa_url: str | None = None) -> str:
    """Publica um Reel (também aparece no feed). Retorna o id do post."""
    ig_id = os.environ["IG_USER_ID"].strip()
    token = os.environ["IG_TOKEN"].strip()
    base = "https://graph.facebook.com/v22.0"
    dados = {"media_type": "REELS", "video_url": video_url, "caption": legenda,
             "share_to_feed": "true", "access_token": token}
    if capa_url:
        dados["cover_url"] = capa_url
    r = requests.post(f"{base}/{ig_id}/media", data=dados, timeout=60)
    if not r.ok:
        raise RuntimeError(f"Instagram (reel): {r.text}")
    cid = r.json()["id"]
    for _ in range(40):  # vídeo demora a processar (até ~6 min)
        st = requests.get(f"{base}/{cid}", params={"fields": "status_code,status", "access_token": token}, timeout=30)
        info = st.json() if st.ok else {}
        if info.get("status_code") == "FINISHED":
            break
        if info.get("status_code") == "ERROR":
            raise RuntimeError(f"Instagram recusou o vídeo: {info}")
        time.sleep(10)
    else:
        raise RuntimeError("Instagram demorou demais para processar o Reel")
    r = requests.post(f"{base}/{ig_id}/media_publish", data={"creation_id": cid, "access_token": token}, timeout=60)
    if not r.ok:
        raise RuntimeError(f"Instagram (publicar reel): {r.text}")
    return r.json()["id"]
