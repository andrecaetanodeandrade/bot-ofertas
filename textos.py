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

AVISO = "📌 Link de afiliado: posso receber comissão, sem custo extra pra você."


def _brl(v) -> str:
    return f"R$ {v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _linhas_preco(o: dict) -> list[str]:
    linhas = []
    if o.get("preco_antigo"):
        linhas.append(f"De {_brl(o['preco_antigo'])}")
    if o.get("preco"):
        linhas.append(f"Por {_brl(o['preco'])}" + (f"  (-{o['desconto']}%)" if o.get("desconto") else ""))
    return linhas


def telegram(o: dict, nome_canal: str) -> str:
    t = [f"<b>{random.choice(CHAMADAS)}</b>", "", html.escape(o["titulo"][:150]), ""]
    t += [html.escape(l) for l in _linhas_preco(o)]
    if o.get("nota"):
        t.append(f"⭐ {o['nota']:.1f}  ·  {o.get('vendas', 0)}+ vendidos")
    t += ["", f"🛍️ {o['loja']}: {o['link']}", "", f"<i>{AVISO}</i>", f"— {html.escape(nome_canal)}"]
    return "\n".join(t)


def instagram(o: dict, nome_canal: str) -> str:
    # Link em legenda do Instagram não é clicável: mandamos pro Telegram/bio.
    t = [random.choice(CHAMADAS), "", o["titulo"][:150], ""]
    t += _linhas_preco(o)
    t += ["", "🔗 Link na bio (canal do Telegram com todas as ofertas)", "", AVISO, "",
          f"#achadinhos #promoção #{o['loja'].replace(' ', '').lower()} #ofertas #publi"]
    return "\n".join(t)
