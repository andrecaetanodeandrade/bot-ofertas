"""Carrosséis automáticos do Instagram: 'Achados até R$ 50' e 'Em alta' (tendências).

1 carrossel por dia, à noite. Capa + até 5 produtos (arte de oferta) + slide final.
Os produtos entram na vitrine com número, como as outras ofertas.
"""
import json
import math
import random
from pathlib import Path

from PIL import Image, ImageDraw

import arte
import shopee
import vitrine
from arte import AMARELO, AZUL, BRANCO, W, H, fonte, gradiente

TIPOS = {
    "natal": {"titulo": ["Presentes", "de Natal"], "selo": "NATAL",
              "legenda": "Presentes de Natal em promoção 🎄🎁"},
    "ate50": {"titulo": ["5 achadinhos", "baratinhos"], "selo": "PRA NÃO GASTAR MUITO",
              "legenda": "5 achadinhos baratinhos que valem a pena 💸"},
    "tendencias": {"titulo": ["Em alta", "com desconto"], "selo": "TENDÊNCIAS DA SEMANA",
                   "legenda": "O que está em alta, com desconto de verdade ✨"},
}


def _brilho(d, cx, cy, r, cor=AMARELO):
    pts = []
    for i in range(8):
        rr = r if i % 2 == 0 else r * 0.32
        a = math.pi / 4 * i - math.pi / 2
        pts.append((cx + rr * math.cos(a), cy + rr * math.sin(a)))
    d.polygon(pts, fill=cor)


def _cabecalho(img):
    logo = Image.open(arte.RAIZ / "logo.png").convert("RGB").resize((86, 86))
    m = Image.new("L", (86, 86), 0)
    ImageDraw.Draw(m).ellipse((0, 0, 85, 85), fill=255)
    img.paste(logo, (54, 50), m)
    d = ImageDraw.Draw(img)
    d.text((158, 64), "COMPRA", font=fonte("ExtraBold", 30), fill=BRANCO)
    d.text((158, 96), "INTELIGENTE", font=fonte("Medium", 24), fill=BRANCO)
    return d


def capa(tipo: str, itens: list[dict]) -> Image.Image:
    t = TIPOS[tipo]
    img = gradiente(W, H).convert("RGBA")
    d = _cabecalho(img)
    selo_txt = t["selo"]
    if tipo == "natal":
        import natal
        selo_txt = natal.selo()
    d.rounded_rectangle((W / 2 - 300, 300, W / 2 + 300, 380), 40, fill=AZUL)
    d.text((W / 2, 340), selo_txt, font=fonte("Bold", 32), fill=AMARELO, anchor="mm")
    tit0 = t["titulo"][0].replace("5 ", f"{len(itens)} ")
    d.text((W / 2, 520), tit0, font=fonte("ExtraBold", 110), fill=BRANCO, anchor="mm")
    d.text((W / 2, 650), t["titulo"][1], font=fonte("ExtraBold", 110), fill=AMARELO, anchor="mm")
    # miniaturas dos produtos
    fotos = [arte.baixar_imagem(o.get("imagem")) for o in itens[:3]]
    fotos = [f for f in fotos if f]
    lado, gap = 260, 30
    x0 = (W - (len(fotos) * lado + (len(fotos) - 1) * gap)) / 2
    for i, f in enumerate(fotos):
        x = int(x0 + i * (lado + gap))
        d.rounded_rectangle((x, 790, x + lado, 790 + lado), 34, fill=BRANCO)
        f2 = f.copy()
        f2.thumbnail((lado - 30, lado - 30))
        img.paste(f2, (x + (lado - f2.width) // 2, 790 + (lado - f2.height) // 2))
    d = ImageDraw.Draw(img)
    _brilho(d, 900, 450, 44)
    _brilho(d, 170, 720, 26)
    d.text((W - 120, H - 80), "deslize", font=fonte("SemiBold", 32), fill=BRANCO, anchor="rm")
    x, y = W - 105, H - 80
    d.line((x, y, x + 34, y), fill=BRANCO, width=5)
    d.polygon([(x + 44, y), (x + 28, y - 12), (x + 28, y + 12)], fill=BRANCO)
    return img.convert("RGB")


def final(numeros: list[int]) -> Image.Image:
    img = gradiente(W, H).convert("RGBA")
    d = _cabecalho(img)
    d.text((W / 2, 420), "Gostou de algum?", font=fonte("ExtraBold", 84), fill=BRANCO, anchor="mm")
    d.text((W / 2, 540), "Toque no link da bio", font=fonte("Bold", 52), fill=AMARELO, anchor="mm")
    d.text((W / 2, 610), "e busque o número da oferta", font=fonte("SemiBold", 40), fill=BRANCO, anchor="mm")
    nums = "  ".join(f"#{n}" for n in numeros)
    d.rounded_rectangle((90, 700, W - 90, 810), 55, fill=AZUL)
    d.text((W / 2, 755), nums, font=fonte("Bold", 42), fill=AMARELO, anchor="mm")
    d.text((W / 2, 930), "Salve este post e mande", font=fonte("SemiBold", 42), fill=BRANCO, anchor="mm")
    d.text((W / 2, 990), "pra quem vai gostar", font=fonte("SemiBold", 42), fill=BRANCO, anchor="mm")
    d.text((W / 2, 1250), "Links de afiliado. Preço e estoque podem mudar.", font=fonte("Medium", 24), fill=(255, 230, 225), anchor="mm")
    _brilho(d, 880, 320, 40)
    return img.convert("RGB")


def tipo_de_hoje(cfg: dict) -> str:
    import natal
    par = vitrine.agora().toordinal() % 2 == 0
    if natal.ativo(cfg):
        return "natal" if par else "tendencias"
    return "ate50" if par else "tendencias"


def ja_feito_hoje() -> bool:
    dados = vitrine.carregar()
    return dados.get("carrosseis", {}).get(vitrine.agora().date().isoformat()) is not None


def buscar_itens(tipo: str, cfg: dict, hist: dict) -> list[dict]:
    sc, cc = cfg["shopee"], cfg.get("carrossel", {})
    n = cc.get("itens", 5)
    if tipo == "tendencias":
        termos = list(sc.get("tendencias", []))
    elif tipo == "natal":
        pal = cfg["natal"]["palavras"]
        termos = random.sample(pal, min(8, len(pal)))
    else:
        termos = random.sample(sc["palavras_chave"], min(8, len(sc["palavras_chave"])))
    brutos = []
    for p in termos:
        try:
            res = shopee.buscar(p)
        except Exception as e:
            print(f"[carrossel] Shopee falhou em '{p}': {e}")
            continue
        if tipo == "ate50":
            res = [o for o in res if o["preco"] and o["preco"] <= cc.get("preco_max", 50)]
        brutos.append(res)
    # filtros do mais exigente ao mais flexível, até achar produtos suficientes
    niveis = [dict(sc, desconto_minimo=cc.get("desconto_minimo", 20)),
              dict(sc, desconto_minimo=10, vendas_minimas=50, comissao_minima=0.02),
              dict(sc, desconto_minimo=0, nota_minima=4.5, vendas_minimas=20, comissao_minima=0)]
    for filtros in niveis:
        por_termo = [[o for o in shopee.filtrar(res, filtros) if o["id"] not in hist and o.get("imagem")] for res in brutos]
        if sum(len(l) for l in por_termo) >= 3:
            break
    # variedade: pega a melhor de cada busca, depois a 2ª de cada, e assim por diante
    itens, vistos, nomes = [], set(), set()
    for rodada in range(10):
        for lista in por_termo:
            if rodada < len(lista):
                o = lista[rodada]
                chave = o["titulo"][:25].lower()
                if o["id"] in vistos or chave in nomes:
                    continue
                vistos.add(o["id"])
                nomes.add(chave)
                itens.append(o)
                if len(itens) >= n:
                    return itens
    return itens


def legenda(tipo: str, itens: list[dict], numeros: list[int], mostrar_preco: bool = False) -> str:
    linhas = [TIPOS[tipo]["legenda"].replace("5 ", f"{len(itens)} "), ""]
    for o, n in zip(itens, numeros):
        extra = f" · {arte.brl(o['preco'])} (-{o['desconto']}%)" if mostrar_preco else ""
        linhas.append(f"#{n} · {o['titulo'][:60]}{extra}")
    linhas += ["", "👉 Preço atualizado no link da bio: busque o número da oferta",
               "💬 Comente QUERO que a gente te manda o link no direct",
               "📲 Todas as ofertas na hora no Telegram (link na bio)",
               "💾 Salve pra não perder e mande pra quem vai gostar"]
    if tipo == "natal":
        import natal
        linhas += ["", natal.AVISO_ENTREGA]
    linhas += ["", "Links de afiliado. Preço e estoque podem mudar.", "",
               "#achadinhos #achadinhosshopee #promoção #ofertas #compraInteligente"
               + {"tendencias": " #bobbiegoods #canetapuff #colorir",
                  "natal": " #presentedenatal #natal2026 #amigosecreto"}.get(tipo, " #baratinhos")]
    return "\n".join(linhas)


def registrar_feito(tipo: str, numeros: list[int], media_id: str) -> None:
    dados = vitrine.carregar()
    dados.setdefault("carrosseis", {})[vitrine.agora().date().isoformat()] = {"tipo": tipo, "ofertas": numeros, "ig_id": media_id}
    vitrine.salvar(dados)
