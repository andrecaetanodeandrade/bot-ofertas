"""Monta o texto dos posts."""
import html
import random

CHAMADAS = [
    "🔥 ACHADO DO DIA",
    "💥 BAIXOU O PREÇO",
    "⚡ OFERTA RELÂMPAGO",
    "🛒 VALE A PENA",
    "🤑 PREÇO BOM DEMAIS",
]

AVISO = "Link de afiliado."


def _brl(v) -> str:
    return f"R$ {v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _nota(v) -> str:
    return f"{v:.1f}".replace(".", ",")


def _linhas_preco(o: dict) -> list[str]:
    linhas = []
    if o.get("preco_antigo"):
        linhas.append(f"De {_brl(o['preco_antigo'])}")
    if o.get("preco"):
        linhas.append(f"Por {_brl(o['preco'])}" + (f"  (-{o['desconto']}%)" if o.get("desconto") else ""))
    return linhas


def telegram(o: dict, nome_canal: str) -> str:
    if o.get("natal"):
        import natal
        topo = f"<b>{natal.chamada_telegram()}</b>"
    else:
        topo = f"<b>{random.choice(CHAMADAS)}</b>"
    t = [topo, "", html.escape(o["titulo"][:150]), ""]
    t += [html.escape(l) for l in _linhas_preco(o)]
    if o.get("nota"):
        t.append(f"⭐ {_nota(o['nota'])}  ·  {o.get('vendas', 0)}+ vendidos")
    t += ["", f"🛍️ {o['loja']}: {o.get('link_tg') or o['link']}"]
    if o.get("natal"):
        import natal
        t.append(html.escape(natal.AVISO_ENTREGA))
    t += ["", f"<i>{AVISO}</i>", f"— {html.escape(nome_canal)}"]
    return "\n".join(t)


HASHTAGS = "#achadinhos #achadinhosshopee #achadinhosmercadolivre #promoção #ofertas #ofertasdodia #descontos #compraInteligente"


def instagram(o: dict, numero: int) -> str:
    # Link em legenda do Instagram não é clicável: a vitrine da bio tem todas as ofertas numeradas.
    t = [f"{random.choice(CHAMADAS)} | OFERTA #{numero}", "", o["titulo"][:180], ""]
    t += _linhas_preco(o)
    if o.get("nota"):
        t.append(f"⭐ {_nota(o['nota'])}" + (f"  ·  {o['vendas']}+ vendidos" if o.get("vendas") else ""))
    t += ["", f"👉 Link na bio: procure a oferta #{numero}",
          "💬 Comente QUERO que a gente te ajuda a achar",
          "📲 No Telegram você recebe tudo na hora (link na bio)", "",
          f"{o['loja']} · {AVISO} Preço e estoque podem mudar.", "", HASHTAGS]
    return "\n".join(t)
