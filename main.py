"""Rodada do bot: busca ofertas, filtra, publica e registra.

Uso:
  python main.py            -> publica de verdade
  python main.py --teste    -> só mostra na tela o que publicaria
"""
import csv
import json
import os
import random
import sys
import time
import traceback
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

BRASILIA = ZoneInfo("America/Sao_Paulo")
from pathlib import Path

import yaml

import arte
import mercadolivre
import publicar
import shopee
import textos
import vitrine

RAIZ = Path(__file__).resolve().parent
HISTORICO = RAIZ / "historico.json"
REGISTRO = RAIZ / "publicacoes.csv"
TESTE = "--teste" in sys.argv


def carregar_historico() -> dict:
    return json.loads(HISTORICO.read_text()) if HISTORICO.exists() else {}


def salvar_historico(h: dict, dias: int) -> None:
    limite = datetime.now(timezone.utc) - timedelta(days=dias)
    h = {k: v for k, v in h.items() if datetime.fromisoformat(v) > limite}
    HISTORICO.write_text(json.dumps(h, indent=1, ensure_ascii=False))


def registrar(o: dict) -> None:
    novo = not REGISTRO.exists()
    with REGISTRO.open("a", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        if novo:
            w.writerow(["data", "loja", "titulo", "preco", "desconto", "link"])
        w.writerow([datetime.now(BRASILIA).strftime("%Y-%m-%d %H:%M"), o["loja"], o["titulo"],
                    o.get("preco"), o.get("desconto"), o["link"]])


def posts_hoje() -> int:
    if not REGISTRO.exists():
        return 0
    hoje = datetime.now(BRASILIA).strftime("%Y-%m-%d")
    with REGISTRO.open(encoding="utf-8") as f:
        return sum(1 for l in csv.DictReader(f) if (l.get("data") or "").startswith(hoje))


def postar_ofertas(cfg: dict) -> None:
    hist = carregar_historico()
    escolhidas: list[dict] = []

    # Quantas ofertas nesta hora (sorteado) respeitando o teto do dia
    lo, hi = cfg.get("ofertas_por_rodada_min", 1), cfg.get("ofertas_por_rodada_max", 2)
    opcoes = list(range(lo, hi + 1))
    pesos = [1 if n == 0 else 2 for n in opcoes]  # pular a hora é menos provável
    qtd = random.choices(opcoes, weights=pesos)[0]
    if os.environ.get("GITHUB_EVENT_NAME") == "workflow_dispatch":
        qtd = max(qtd, 1)  # rodada manual (botão Run workflow) sempre posta
    restante = cfg.get("limite_diario", 99) - posts_hoje()
    qtd = max(0, min(qtd, restante))
    print(f"Meta desta rodada: {qtd} oferta(s) | já postadas hoje: {posts_hoje()}")
    if qtd == 0 and not TESTE:
        print("Rodada pulada (sorteio ou limite diário).")
        return
    qtd = qtd or 1

    # Shopee
    if cfg["shopee"]["ativo"]:
        sc = cfg["shopee"]
        palavras = random.sample(sc["palavras_chave"], min(sc["palavras_por_rodada"], len(sc["palavras_chave"])))
        tendencia = None
        if sc.get("tendencias") and random.random() < sc.get("chance_tendencia", 0):
            tendencia = random.choice(sc["tendencias"])

        def buscar_boas(termos):
            cand = []
            for p in termos:
                try:
                    cand += shopee.buscar(p)
                except Exception as e:
                    print(f"[aviso] Shopee falhou em '{p}': {e}")
            return [o for o in shopee.filtrar(cand, sc) if o["id"] not in hist]

        # Tendência primeiro (se a busca dela trouxer promoção boa, ganha a vaga)
        boas = (buscar_boas([tendencia]) if tendencia else []) + buscar_boas(palavras)
        vistos = set()
        for o in boas:
            if o["id"] not in vistos:
                vistos.add(o["id"])
                escolhidas.append(o)
            if len(escolhidas) >= qtd:
                break

    # Mercado Livre (fila manual)
    ml_publicadas = []
    if cfg["mercadolivre"]["ativo"]:
        fila = [o for o in mercadolivre.ler_fila() if o["id"] not in hist]
        n_ml = min(cfg["mercadolivre"]["por_rodada"], qtd)
        # Rodada de 1 oferta: alterna as lojas (se a última foi ML e a Shopee tem oferta, vez da Shopee)
        ultimas = vitrine.carregar()["ofertas"][-1:]
        if qtd == 1 and escolhidas and ultimas and ultimas[0]["loja"] == "Mercado Livre":
            n_ml = 0
        ml_publicadas = fila[:n_ml]
        if ml_publicadas:
            # ML entra no lugar de uma oferta da Shopee, sem passar da meta da hora
            escolhidas = escolhidas[: max(0, qtd - len(ml_publicadas))] + ml_publicadas

    if not escolhidas:
        print("Nenhuma oferta passou nos filtros nesta rodada.")
        return

    for o in escolhidas:
        tg = textos.telegram(o, cfg["nome_canal"])
        if TESTE:
            print("=" * 60, "\n[TELEGRAM]\n" + tg)
            continue
        try:
            if cfg["telegram"]["ativo"]:
                publicar.telegram(tg, o.get("imagem"))
            hist[o["id"]] = datetime.now(timezone.utc).isoformat()
            registrar(o)
            n = vitrine.registrar(o)
            print(f"Publicado: #{n} {o['loja']} | {o['titulo'][:60]}")
        except Exception:
            print(f"[erro] Falha ao publicar {o['titulo'][:60]}")
            traceback.print_exc()

    if not TESTE:
        salvar_historico(hist, cfg["dias_sem_repetir"])
        mercadolivre.remover_da_fila([o for o in ml_publicadas if o["id"] in hist])


def postar_instagram(cfg: dict) -> None:
    cig = cfg.get("instagram", {})
    if not cig.get("ativo") or TESTE:
        return
    manual = os.environ.get("GITHUB_EVENT_NAME") == "workflow_dispatch"
    # As artes precisam estar num endereço público (repositório público)
    try:
        import requests
        if requests.head(vitrine.url_publica("docs/logo.png"), timeout=15).status_code != 200:
            print("[instagram] repositório ainda não está público: pulando o Instagram")
            return
    except Exception as e:
        print(f"[instagram] não consegui checar o endereço público: {e}")
        return
    o = vitrine.escolher_para_instagram(cig, manual=manual)
    if not o:
        return
    n = o["numero"]
    try:
        rel = f"docs/img/oferta-{n}.jpg"
        arte.salvar(o, n, RAIZ / rel)
        vitrine.enviar_para_github(f"Arte da oferta #{n}")
        url = vitrine.url_publica(rel)
        time.sleep(10)  # dá tempo do GitHub servir o arquivo
        media_id = publicar.instagram(textos.instagram(o, n), url)
        vitrine.marcar_instagram(n, media_id)
        print(f"Instagram: oferta #{n} publicada ({o['titulo'][:50]})")
    except Exception:
        print(f"[erro] Instagram falhou na oferta #{n}")
        traceback.print_exc()


def main() -> None:
    cfg = yaml.safe_load((RAIZ / "config.yaml").read_text(encoding="utf-8"))
    try:
        postar_ofertas(cfg)
    finally:
        postar_instagram(cfg)


if __name__ == "__main__":
    main()
