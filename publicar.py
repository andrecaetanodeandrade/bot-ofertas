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


def instagram(legenda: str, imagem: str | None) -> None:
    """Posta no feed. Precisa de conta profissional ligada a uma Página do Facebook."""
    if not imagem:
        return  # Instagram não aceita post sem imagem
    ig_id = os.environ["IG_USER_ID"]
    token = os.environ["IG_TOKEN"]
    base = "https://graph.facebook.com/v21.0"
    r = requests.post(f"{base}/{ig_id}/media",
                      data={"image_url": imagem, "caption": legenda, "access_token": token}, timeout=60)
    if not r.ok:
        raise RuntimeError(f"Instagram (criar): {r.text}")
    criacao = r.json()["id"]
    time.sleep(5)
    r = requests.post(f"{base}/{ig_id}/media_publish",
                      data={"creation_id": criacao, "access_token": token}, timeout=60)
    if not r.ok:
        raise RuntimeError(f"Instagram (publicar): {r.text}")
