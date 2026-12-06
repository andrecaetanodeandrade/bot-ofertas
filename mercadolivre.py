"""Lê a fila de ofertas do Mercado Livre que você preenche à mão.

Arquivo: fila_mercadolivre.csv
Colunas: link,titulo,preco,preco_antigo,imagem
- link: seu link de afiliado (gerado na Central de Afiliados)
- imagem: opcional (endereço da foto do produto)
"""
import csv
from pathlib import Path

FILA = Path(__file__).resolve().parent / "fila_mercadolivre.csv"
CAMPOS = ["link", "titulo", "preco", "preco_antigo", "imagem"]


def _num(txt: str):
    txt = (txt or "").strip().replace("R$", "").replace(".", "").replace(",", ".")
    return float(txt) if txt else None


def ler_fila() -> list[dict]:
    if not FILA.exists():
        return []
    with FILA.open(encoding="utf-8") as f:
        linhas = [l for l in csv.DictReader(f) if (l.get("link") or "").strip()]
    ofertas = []
    for l in linhas:
        preco, antigo = _num(l["preco"]), _num(l.get("preco_antigo"))
        desconto = round((1 - preco / antigo) * 100) if preco and antigo and antigo > preco else 0
        ofertas.append({
            "id": "ml-" + l["link"].strip(),
            "loja": "Mercado Livre",
            "titulo": l["titulo"].strip(),
            "preco": preco,
            "preco_antigo": antigo,
            "desconto": desconto,
            "imagem": (l.get("imagem") or "").strip() or None,
            "link": l["link"].strip(),
            "_linha": l,
        })
    return ofertas


def remover_da_fila(publicadas: list[dict]) -> None:
    """Tira da fila o que já foi publicado."""
    feitos = {o["link"] for o in publicadas}
    restantes = [o["_linha"] for o in ler_fila() if o["link"] not in feitos]
    with FILA.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=CAMPOS, extrasaction="ignore")
        w.writeheader()
        w.writerows(restantes)
