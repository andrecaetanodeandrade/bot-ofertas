"""Busca ofertas na API oficial de afiliados da Shopee Brasil."""
import hashlib
import json
import os
import time

import requests

URL = "https://open-api.affiliate.shopee.com.br/graphql"

QUERY = """
query Busca($keyword: String, $page: Int, $limit: Int) {
  productOfferV2(keyword: $keyword, sortType: 2, page: $page, limit: $limit) {
    nodes {
      itemId
      productName
      priceMin
      priceDiscountRate
      commissionRate
      ratingStar
      sales
      shopName
      imageUrl
      offerLink
    }
  }
}
"""


def _chamar(payload: dict) -> dict:
    app_id = os.environ["SHOPEE_APP_ID"].strip()
    secret = os.environ["SHOPEE_SECRET"].strip()
    corpo = json.dumps(payload, separators=(",", ":"), ensure_ascii=False)
    ts = str(int(time.time()))
    assinatura = hashlib.sha256(f"{app_id}{ts}{corpo}{secret}".encode()).hexdigest()
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"SHA256 Credential={app_id}, Timestamp={ts}, Signature={assinatura}",
    }
    r = requests.post(URL, data=corpo.encode(), headers=headers, timeout=30)
    r.raise_for_status()
    dados = r.json()
    if dados.get("errors"):
        raise RuntimeError(f"Shopee respondeu com erro: {dados['errors']}")
    return dados["data"]


def buscar(palavra: str, limite: int = 30) -> list[dict]:
    dados = _chamar({"query": QUERY, "variables": {"keyword": palavra, "page": 1, "limit": limite}})
    ofertas = []
    for n in dados["productOfferV2"]["nodes"]:
        preco = float(n["priceMin"])
        desconto = int(n.get("priceDiscountRate") or 0)
        preco_antigo = round(preco / (1 - desconto / 100), 2) if 0 < desconto < 100 else None
        ofertas.append({
            "id": f"shopee-{n['itemId']}",
            "loja": "Shopee",
            "titulo": n["productName"],
            "preco": preco,
            "preco_antigo": preco_antigo,
            "desconto": desconto,
            "comissao": float(n.get("commissionRate") or 0),
            "nota": float(n.get("ratingStar") or 0),
            "vendas": int(n.get("sales") or 0),
            "imagem": n.get("imageUrl"),
            "link": n["offerLink"],  # já é o seu link de afiliado
        })
    return ofertas


def filtrar(ofertas: list[dict], cfg: dict) -> list[dict]:
    boas = [
        o for o in ofertas
        if o["desconto"] >= cfg["desconto_minimo"]
        and o["nota"] >= cfg["nota_minima"]
        and o["vendas"] >= cfg["vendas_minimas"]
        and o["comissao"] >= cfg["comissao_minima"]
    ]
    # melhores primeiro: desconto e comissão pesam mais
    return sorted(boas, key=lambda o: (o["desconto"] * 2 + o["comissao"] * 100), reverse=True)
