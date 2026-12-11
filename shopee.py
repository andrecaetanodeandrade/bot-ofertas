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
      productLink
    }
  }
}
"""


def _chamar(payload: dict) -> dict:
    """Chama a API; a Shopee às vezes responde "System Error" momentâneo, então tenta de novo."""
    erro = None
    for tentativa in range(3):
        try:
            return _chamar_uma_vez(payload)
        except RuntimeError as e:
            erro = e
            if "System Error" not in str(e):
                raise
            time.sleep(1 + tentativa)
    raise erro


def _chamar_uma_vez(payload: dict) -> dict:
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


CAMPOS_COMPLETOS = """
      itemId productName priceMin priceDiscountRate commissionRate
      ratingStar sales shopName imageUrl offerLink productLink
"""
CAMPOS_MINIMOS = "itemId productName priceMin offerLink imageUrl"

_variante_ok = None  # lembra qual formato funcionou nesta execução


def _variantes(palavra: str, limite: int):
    kw = json.dumps(palavra, ensure_ascii=False)
    yield "A-variaveis", {"query": QUERY, "variables": {"keyword": palavra, "page": 1, "limit": limite}}
    yield "B-inline", {"query": f"{{ productOfferV2(keyword: {kw}, sortType: 2, page: 1, limit: {limite}) {{ nodes {{ {CAMPOS_COMPLETOS} }} }} }}"}
    yield "C-sem-ordem", {"query": f"{{ productOfferV2(keyword: {kw}, page: 1, limit: 20) {{ nodes {{ {CAMPOS_COMPLETOS} }} }} }}"}
    yield "D-minimo", {"query": f"{{ productOfferV2(keyword: {kw}, limit: 20) {{ nodes {{ {CAMPOS_MINIMOS} }} }} }}"}


def buscar(palavra: str, limite: int = 30) -> list[dict]:
    global _variante_ok
    erros = []
    variantes = list(_variantes(palavra, limite))
    if _variante_ok:
        variantes.sort(key=lambda v: v[0] != _variante_ok)
    dados = None
    for nome, payload in variantes:
        try:
            dados = _chamar(payload)
            if _variante_ok != nome:
                print(f"[shopee] formato que funcionou: {nome}")
            _variante_ok = nome
            break
        except Exception as e:
            erros.append(f"{nome}: {e}")
    if dados is None:
        raise RuntimeError(" | ".join(erros))
    ofertas = []
    for n in dados["productOfferV2"]["nodes"]:
        preco = float(n["priceMin"])
        desconto = int(float(n.get("priceDiscountRate") or 0))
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
            "link_produto": n.get("productLink"),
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


def link_com_origem(oferta: dict, origem: str) -> str:
    """Gera o link de afiliado marcado com a origem (subId), para ver no painel da Shopee
    qual canal vende mais. Se falhar, usa o link de afiliado normal."""
    url = oferta.get("link_produto")
    if not url or oferta.get("loja") != "Shopee":
        return oferta["link"]
    q = 'mutation { generateShortLink(input: {originUrl: %s, subIds: [%s]}) { shortLink } }' % (
        json.dumps(url), json.dumps(origem))
    try:
        return _chamar({"query": q})["generateShortLink"]["shortLink"]
    except Exception as e:
        print(f"[shopee] não consegui marcar a origem '{origem}': {e}")
        return oferta["link"]
