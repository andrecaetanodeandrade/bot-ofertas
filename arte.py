"""Gera a arte dos posts de oferta para o Instagram (1080x1350, formato retrato)."""
import io
import math
from pathlib import Path

import requests
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

RAIZ = Path(__file__).resolve().parent
FONTES = RAIZ / "fonts"

W, H = 1080, 1350
LARANJA = (255, 90, 31)
ROSA = (255, 46, 99)
AMARELO = (255, 210, 63)
AZUL = (27, 27, 58)
CREME = (255, 248, 240)
CINZA = (130, 130, 150)
BRANCO = (255, 255, 255)
CORES_LOJA = {"Shopee": (238, 77, 45), "Mercado Livre": (255, 230, 0)}


def fonte(peso, tam):
    return ImageFont.truetype(str(FONTES / f"Poppins-{peso}.ttf"), tam)


def brl(v):
    return f"R$ {v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def gradiente(w, h, c1=LARANJA, c2=ROSA):
    horiz = Image.linear_gradient("L").rotate(90).transpose(Image.FLIP_LEFT_RIGHT).resize((w, h))
    vert = Image.linear_gradient("L").resize((w, h))
    base = Image.blend(horiz, vert, 0.5)
    return Image.composite(Image.new("RGB", (w, h), c2), Image.new("RGB", (w, h), c1), base)


def baixar_imagem(url):
    if not url:
        return None
    try:
        r = requests.get(url, timeout=20, headers={"User-Agent": "Mozilla/5.0"})
        r.raise_for_status()
        return Image.open(io.BytesIO(r.content)).convert("RGB")
    except Exception as e:
        print(f"[arte] não consegui baixar a foto: {e}")
        return None


def quebrar(texto, f, largura, max_linhas):
    palavras, linhas, atual = texto.split(), [], ""
    d = ImageDraw.Draw(Image.new("RGB", (1, 1)))
    for p in palavras:
        teste = f"{atual} {p}".strip()
        if d.textlength(teste, font=f) <= largura:
            atual = teste
        else:
            linhas.append(atual)
            atual = p
            if len(linhas) == max_linhas:
                break
    if len(linhas) < max_linhas and atual:
        linhas.append(atual)
    if len(linhas) == max_linhas and " ".join(linhas) != texto.strip():
        ult = linhas[-1]
        while d.textlength(ult + "…", font=f) > largura and " " in ult:
            ult = ult.rsplit(" ", 1)[0]
        linhas[-1] = ult + "…"
    return linhas


def cartao_arredondado(img, caixa, raio, cor, sombra=True):
    x0, y0, x1, y1 = caixa
    if sombra:
        s = Image.new("RGBA", img.size, (0, 0, 0, 0))
        ImageDraw.Draw(s).rounded_rectangle((x0, y0 + 12, x1, y1 + 12), raio, fill=(80, 20, 30, 60))
        img.alpha_composite(s.filter(ImageFilter.GaussianBlur(18)))
    ImageDraw.Draw(img).rounded_rectangle(caixa, raio, fill=cor)


def gerar(oferta: dict, numero: int, mostrar_preco: bool = True) -> Image.Image:
    img = Image.new("RGBA", (W, H), CREME + (255,))
    d = ImageDraw.Draw(img)

    # Faixa superior em degradê
    topo = gradiente(W, 560).convert("RGBA")
    img.alpha_composite(topo, (0, 0))
    d = ImageDraw.Draw(img)

    # Cabeçalho: logo + nome + número
    logo = Image.open(RAIZ / "logo.png").convert("RGB").resize((86, 86))
    m = Image.new("L", (86, 86), 0)
    ImageDraw.Draw(m).ellipse((0, 0, 85, 85), fill=255)
    img.paste(logo, (54, 46), m)
    d.text((158, 60), "COMPRA", font=fonte("ExtraBold", 30), fill=BRANCO)
    d.text((158, 92), "INTELIGENTE", font=fonte("Medium", 24), fill=BRANCO)
    tag = f"OFERTA #{numero}"
    ft = fonte("Bold", 30)
    tw = d.textlength(tag, font=ft)
    d.rounded_rectangle((W - 54 - tw - 48, 58, W - 54, 122), 32, fill=AZUL)
    d.text((W - 54 - tw / 2 - 24, 90), tag, font=ft, fill=AMARELO, anchor="mm")

    # Cartão da foto
    cx0, cy0, cx1, cy1 = 60, 170, W - 60, 840
    cartao_arredondado(img, (cx0, cy0, cx1, cy1), 44, BRANCO)
    foto = baixar_imagem(oferta.get("imagem"))
    area = (cx1 - cx0 - 80, cy1 - cy0 - 80)
    if foto:
        foto = ImageOps.contain(foto, area, Image.LANCZOS)
        img.paste(foto, (cx0 + 40 + (area[0] - foto.width) // 2, cy0 + 40 + (area[1] - foto.height) // 2))
    else:
        d = ImageDraw.Draw(img)
        d.text(((cx0 + cx1) / 2, (cy0 + cy1) / 2), oferta["loja"], font=fonte("ExtraBold", 80), fill=(235, 225, 220), anchor="mm")
    d = ImageDraw.Draw(img)

    # Selo de desconto
    if oferta.get("desconto") and mostrar_preco:
        r = 118
        sx, sy = cx1 - 60, cy0 + 150
        selo = Image.new("RGBA", (r * 2 + 40, r * 2 + 40), (0, 0, 0, 0))
        ds = ImageDraw.Draw(selo)
        pts = []
        for i in range(32):
            rr = r if i % 2 == 0 else r * 0.88
            a = math.pi / 16 * i
            pts.append((r + 20 + rr * math.cos(a), r + 20 + rr * math.sin(a)))
        ds.polygon(pts, fill=AMARELO)
        ds.text((r + 20, r + 6), f"-{oferta['desconto']}%", font=fonte("ExtraBold", 66), fill=AZUL, anchor="mm")
        ds.text((r + 20, r + 62), "OFF", font=fonte("Bold", 30), fill=AZUL, anchor="mm")
        selo = selo.rotate(-12, resample=Image.BICUBIC)
        img.alpha_composite(selo, (int(sx - r - 20), int(sy - r - 20)))
        d = ImageDraw.Draw(img)

    # Etiqueta da loja
    loja = oferta["loja"]
    fl = fonte("Bold", 26)
    lw = d.textlength(loja, font=fl)
    cor_loja = CORES_LOJA.get(loja, AZUL)
    d.rounded_rectangle((cx0 + 30, cy1 - 76, cx0 + 30 + lw + 44, cy1 - 26), 25, fill=cor_loja)
    d.text((cx0 + 52 + lw / 2, cy1 - 51), loja, font=fl, fill=AZUL if loja == "Mercado Livre" else BRANCO, anchor="mm")

    # Título
    ftit = fonte("SemiBold", 40)
    y = 880
    for linha in quebrar(oferta["titulo"], ftit, W - 120, 2):
        d.text((60, y), linha, font=ftit, fill=AZUL)
        y += 54

    # Preços
    if not mostrar_preco:
        d.rounded_rectangle((60, 1040, W - 60, 1160), 40, fill=BRANCO)
        d.text((W / 2, 1080), "Preço atualizado no link da bio", font=fonte("Bold", 40), fill=AZUL, anchor="mm")
        d.text((W / 2, 1128), f"Busque a oferta #{numero}", font=fonte("SemiBold", 32), fill=ROSA, anchor="mm")
    else:
        y = 1000
        if oferta.get("preco_antigo"):
            de = f"De {brl(oferta['preco_antigo'])}"
            fde = fonte("Medium", 38)
            d.text((60, y), de, font=fde, fill=CINZA)
            dw = d.textlength(de, font=fde)
            d.line((60 + d.textlength('De ', font=fde), y + 29, 60 + dw, y + 29), fill=CINZA, width=4)
        if oferta.get("preco"):
            yp = 1060
            fp = fonte("ExtraBold", 104)
            preco_img = Image.new("RGBA", (W, 150), (0, 0, 0, 0))
            ImageDraw.Draw(preco_img).text((0, 0), brl(oferta["preco"]), font=fp, fill=BRANCO)
            grad = gradiente(W, 150).convert("RGBA")
            grad.putalpha(preco_img.split()[3])
            img.alpha_composite(grad, (148, yp))
            d = ImageDraw.Draw(img)
            d.text((60, yp + 56), "Por", font=fonte("Bold", 40), fill=AZUL)

    # Rodapé
    d.rounded_rectangle((60, 1210, W - 60, 1300), 45, fill=AZUL)
    d.text((W / 2, 1255), f"LINK NA BIO  •  OFERTA #{numero}", font=fonte("Bold", 34), fill=AMARELO, anchor="mm")
    d.text((W / 2, 1325), "Link de afiliado. Preço e estoque podem mudar.", font=fonte("Medium", 20), fill=CINZA, anchor="mm")
    return img.convert("RGB")


def salvar(oferta: dict, numero: int, destino: Path, mostrar_preco: bool = True) -> Path:
    destino.parent.mkdir(parents=True, exist_ok=True)
    gerar(oferta, numero, mostrar_preco).save(destino, "JPEG", quality=90)
    return destino


SW, SH = 1080, 1920


def story(imagem_post: Image.Image, numero=None, titulo_topo="OFERTA DO MOMENTO", rodape=None) -> Image.Image:
    """Story 1080x1920: a arte do post no centro, com chamada pro link da bio."""
    img = gradiente(SW, SH).convert("RGBA")
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((SW / 2 - 330, 150, SW / 2 + 330, 240), 45, fill=AZUL)
    d.text((SW / 2, 195), titulo_topo, font=fonte("Bold", 40), fill=AMARELO, anchor="mm")
    post = imagem_post.convert("RGB").resize((920, 1150), Image.LANCZOS)
    m = Image.new("L", post.size, 0)
    ImageDraw.Draw(m).rounded_rectangle((0, 0, post.width - 1, post.height - 1), 40, fill=255)
    sombra = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(sombra).rounded_rectangle((80, 310, 1000, 1460), 40, fill=(60, 10, 20, 90))
    img.alpha_composite(sombra.filter(ImageFilter.GaussianBlur(20)))
    img.paste(post, (80, 290), m)
    d = ImageDraw.Draw(img)
    d.text((SW / 2, 1560), "Toque no perfil e abra", font=fonte("SemiBold", 46), fill=BRANCO, anchor="mm")
    txt = f"o link da bio: oferta #{numero}" if numero else "o link da bio"
    d.text((SW / 2, 1630), txt, font=fonte("ExtraBold", 54), fill=AMARELO, anchor="mm")
    if rodape:
        d.text((SW / 2, 1740), rodape, font=fonte("SemiBold", 34), fill=BRANCO, anchor="mm")
    return img.convert("RGB")
