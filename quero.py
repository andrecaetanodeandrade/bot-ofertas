"""Responde comentários "QUERO" nos posts do Instagram.

- Sempre: responde o comentário publicamente.
- Com o direct liberado pela Meta (config: quero.direct_liberado: true): manda o link da
  oferta no direct de quem comentou (resposta privada, permitida até 7 dias após o comentário).

Guarda só um código (hash) de cada comentário já respondido, sem nomes nem textos.
"""
import hashlib
import os
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests
import yaml

import vitrine

RAIZ = Path(__file__).resolve().parent
RESPONDIDOS = RAIZ / "quero_respondidos.txt"
BASE = "https://graph.facebook.com/v22.0"
VITRINE_URL = "https://andrecaetanodeandrade.github.io/bot-ofertas/"
PALAVRAS = re.compile(r"\b(quero|eu quero|quero!+|link|manda|valor|preço|preco)\b", re.I)


def _h(cid: str) -> str:
    return hashlib.sha256(cid.encode()).hexdigest()[:16]


def carregar_respondidos() -> set:
    return set(RESPONDIDOS.read_text().split()) if RESPONDIDOS.exists() else set()


def api(metodo, caminho, **kw):
    token = os.environ["IG_TOKEN"].strip()
    if metodo == "GET":
        kw.setdefault("params", {})["access_token"] = token
        r = requests.get(f"{BASE}/{caminho}", timeout=30, **kw)
    else:
        kw.setdefault("params", {})["access_token"] = token
        r = requests.post(f"{BASE}/{caminho}", timeout=30, **kw)
    if not r.ok:
        raise RuntimeError(f"{caminho}: {r.status_code} {r.text}")
    return r.json()


def ofertas_do_post(media_id: str) -> list[dict]:
    dados = vitrine.carregar()
    return [o for o in dados["ofertas"] if o.get("ig_id") == media_id]


def _curto(t: str, n: int = 70) -> str:
    t = t.strip()
    return t if len(t) <= n else t[:n].rsplit(" ", 1)[0].rstrip(" |-·,") + "…"


def texto_direct(ofertas: list[dict]) -> str:
    if not ofertas:
        return (f"Oi! 😊 Todas as nossas ofertas estão aqui, numeradas: {VITRINE_URL}\n"
                "Links de afiliado. Preço e estoque podem mudar.")
    linhas = ["Oi! 😊 Aqui está o link que você pediu:"]
    for o in ofertas[:5]:
        linhas.append(f"\n#{o['numero']} · {_curto(o['titulo'])}\n{o['link']}")
    linhas.append("\n" + ("Link de afiliado." if len(ofertas) == 1 else "Links de afiliado.") + " Preço e estoque podem mudar.")
    return "\n".join(linhas)


def texto_publico(ofertas: list[dict], direct: bool) -> str:
    if direct:
        return "Te mandei o link no direct! 📩"
    if len(ofertas) == 1:
        return f"Tá no link da bio! Busque a oferta #{ofertas[0]['numero']} 😉"
    if ofertas:
        return "Tá no link da bio! Busque os números " + ", ".join(f"#{o['numero']}" for o in ofertas[:5]) + " 😉"
    return "Todas as ofertas estão no link da bio 😉"


def main() -> None:
    cfg = yaml.safe_load((RAIZ / "config.yaml").read_text(encoding="utf-8")).get("quero", {})
    if not cfg.get("ativo", True):
        return
    direct = cfg.get("direct_liberado", False)
    ig = os.environ["IG_USER_ID"].strip()
    feitos = carregar_respondidos()
    novos = []
    limite = datetime.now(timezone.utc) - timedelta(days=7)

    posts = api("GET", f"{ig}/media", params={"fields": "id,timestamp", "limit": 30}).get("data", [])
    busca_id = vitrine.carregar().get("busca_post_id")
    for p in posts:
        if p["id"] == busca_id:
            continue  # o post de busca é atendido pelo robô da Cloudflare
        if datetime.fromisoformat(p["timestamp"].replace("+0000", "+00:00")) < limite:
            continue
        try:
            comentarios = api("GET", f"{p['id']}/comments", params={"fields": "id,text,timestamp", "limit": 50}).get("data", [])
        except Exception as e:
            print(f"[quero] não consegui ler comentários de {p['id']}: {e}")
            continue
        for c in comentarios:
            if _h(c["id"]) in feitos or not PALAVRAS.search(c.get("text", "")):
                continue
            ofs = ofertas_do_post(p["id"])
            enviou_direct = False
            if direct:
                try:
                    api("POST", f"{ig}/messages", json={"recipient": {"comment_id": c["id"]},
                                                        "message": {"text": texto_direct(ofs)}})
                    enviou_direct = True
                except Exception as e:
                    print(f"[quero] direct falhou: {e}")
            try:
                api("POST", f"{c['id']}/replies", params={"message": texto_publico(ofs, enviou_direct)})
            except Exception as e:
                print(f"[quero] resposta pública falhou: {e}")
            novos.append(_h(c["id"]))
            print(f"[quero] respondido ({'direct' if enviou_direct else 'público'})")

    if novos:
        with RESPONDIDOS.open("a") as f:
            f.write("\n".join(novos) + "\n")
        vitrine.enviar_para_github(f"QUERO: {len(novos)} resposta(s)")
    else:
        print("[quero] nenhum comentário novo")


if __name__ == "__main__":
    sys.exit(main())
