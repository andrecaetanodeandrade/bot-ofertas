"""Rodada do bot: busca ofertas, filtra, publica e registra.

Uso:
  python main.py            -> publica de verdade
  python main.py --teste    -> só mostra na tela o que publicaria
"""
import csv
import json
import random
import sys
import traceback
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

BRASILIA = ZoneInfo("America/Sao_Paulo")
from pathlib import Path

import yaml

import mercadolivre
import publicar
import shopee
import textos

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


def main() -> None:
    cfg = yaml.safe_load((RAIZ / "config.yaml").read_text(encoding="utf-8"))
    hist = carregar_historico()
    escolhidas: list[dict] = []

    # Shopee
    if cfg["shopee"]["ativo"]:
        palavras = random.sample(cfg["shopee"]["palavras_chave"],
                                 min(cfg["shopee"]["palavras_por_rodada"], len(cfg["shopee"]["palavras_chave"])))
        candidatas = []
        for p in palavras:
            try:
                candidatas += shopee.buscar(p)
            except Exception as e:
                print(f"[aviso] Shopee falhou em '{p}': {e}")
        boas = [o for o in shopee.filtrar(candidatas, cfg["shopee"]) if o["id"] not in hist]
        vistos = set()
        for o in boas:
            if o["id"] not in vistos:
                vistos.add(o["id"])
                escolhidas.append(o)
            if len(escolhidas) >= cfg["ofertas_por_rodada"]:
                break

    # Mercado Livre (fila manual)
    ml_publicadas = []
    if cfg["mercadolivre"]["ativo"]:
        fila = [o for o in mercadolivre.ler_fila() if o["id"] not in hist]
        ml_publicadas = fila[: cfg["mercadolivre"]["por_rodada"]]
        escolhidas += ml_publicadas

    if not escolhidas:
        print("Nenhuma oferta passou nos filtros nesta rodada.")
        return

    for o in escolhidas:
        tg = textos.telegram(o, cfg["nome_canal"])
        ig = textos.instagram(o, cfg["nome_canal"])
        if TESTE:
            print("=" * 60, "\n[TELEGRAM]\n" + tg, "\n\n[INSTAGRAM]\n" + ig)
            continue
        try:
            if cfg["telegram"]["ativo"]:
                publicar.telegram(tg, o.get("imagem"))
            if cfg["instagram"]["ativo"]:
                publicar.instagram(ig, o.get("imagem"))
            hist[o["id"]] = datetime.now(timezone.utc).isoformat()
            registrar(o)
            print(f"Publicado: {o['loja']} | {o['titulo'][:60]}")
        except Exception:
            print(f"[erro] Falha ao publicar {o['titulo'][:60]}")
            traceback.print_exc()

    if not TESTE:
        salvar_historico(hist, cfg["dias_sem_repetir"])
        mercadolivre.remover_da_fila([o for o in ml_publicadas if o["id"] in hist])


if __name__ == "__main__":
    main()
