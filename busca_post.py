"""Arte do post fixo 'Busca de ofertas' (carrossel de 2 imagens)."""
import math

from PIL import Image, ImageDraw

import arte
from arte import AMARELO, AZUL, BRANCO, CREME, W, H, fonte, gradiente


def _cabecalho(img, cor=BRANCO):
    logo = Image.open(arte.RAIZ / "logo.png").convert("RGB").resize((86, 86))
    m = Image.new("L", (86, 86), 0)
    ImageDraw.Draw(m).ellipse((0, 0, 85, 85), fill=255)
    img.paste(logo, (54, 50), m)
    d = ImageDraw.Draw(img)
    d.text((158, 64), "COMPRA", font=fonte("ExtraBold", 30), fill=cor)
    d.text((158, 96), "INTELIGENTE", font=fonte("Medium", 24), fill=cor)
    return d


def _lupa(d, cx, cy, r, cor=BRANCO, w=34):
    d.ellipse((cx - r, cy - r, cx + r, cy + r), outline=cor, width=w)
    a = math.radians(45)
    x0, y0 = cx + r * math.cos(a) * 0.95, cy + r * math.sin(a) * 0.95
    d.line((x0, y0, x0 + r * 0.85, y0 + r * 0.85), fill=cor, width=int(w * 1.5))
    d.ellipse((x0 + r * 0.85 - w * 0.75, y0 + r * 0.85 - w * 0.75, x0 + r * 0.85 + w * 0.75, y0 + r * 0.85 + w * 0.75), fill=cor)


def _brilho(d, cx, cy, r, cor=AMARELO):
    pts = []
    for i in range(8):
        rr = r if i % 2 == 0 else r * 0.32
        a = math.pi / 4 * i - math.pi / 2
        pts.append((cx + rr * math.cos(a), cy + rr * math.sin(a)))
    d.polygon(pts, fill=cor)


def slide1():
    img = gradiente(W, H).convert("RGBA")
    d = _cabecalho(img)
    _lupa(d, W / 2 - 40, 400, 140)
    _brilho(d, 800, 250, 44)
    _brilho(d, 230, 560, 26)
    d.text((W / 2, 720), "Procurando", font=fonte("ExtraBold", 100), fill=BRANCO, anchor="mm")
    d.text((W / 2, 835), "algo?", font=fonte("ExtraBold", 100), fill=AMARELO, anchor="mm")
    d.text((W / 2, 960), "Comente aqui o produto", font=fonte("SemiBold", 48), fill=BRANCO, anchor="mm")
    d.text((W / 2, 1022), "que você quer comprar", font=fonte("SemiBold", 48), fill=BRANCO, anchor="mm")
    d.rounded_rectangle((120, 1110, W - 120, 1210), 50, fill=AZUL)
    d.text((W / 2, 1160), "e receba as promoções no direct", font=fonte("Bold", 38), fill=AMARELO, anchor="mm")
    d.text((W - 120, H - 70), "deslize", font=fonte("SemiBold", 30), fill=BRANCO, anchor="rm")
    x, y = W - 105, H - 70
    d.line((x, y, x + 34, y), fill=BRANCO, width=5)
    d.polygon([(x + 44, y), (x + 28, y - 12), (x + 28, y + 12)], fill=BRANCO)
    return img.convert("RGB")


def slide2():
    img = Image.new("RGBA", (W, H), CREME + (255,))
    d = _cabecalho(img, AZUL)
    d.text((W / 2, 260), "Como funciona", font=fonte("ExtraBold", 72), fill=AZUL, anchor="mm")
    passos = [("1", "Comente o que procura", "Quanto mais detalhe, melhor"),
              ("2", "A gente busca na Shopee", "Só produto bem avaliado"),
              ("3", "Chega no seu direct", "As 3 melhores ofertas com link")]
    y = 420
    for n, t, s in passos:
        g = gradiente(110, 110).convert("RGBA")
        m = Image.new("L", (110, 110), 0)
        ImageDraw.Draw(m).ellipse((0, 0, 109, 109), fill=255)
        img.paste(g, (90, y - 55), m)
        d = ImageDraw.Draw(img)
        d.text((145, y), n, font=fonte("ExtraBold", 56), fill=BRANCO, anchor="mm")
        d.text((235, y - 28), t, font=fonte("Bold", 42), fill=AZUL, anchor="lm")
        d.text((235, y + 26), s, font=fonte("Medium", 30), fill=(110, 110, 130), anchor="lm")
        y += 170
    # exemplo de comentário
    d.text((90, 940), "Exemplos de comentário:", font=fonte("Bold", 36), fill=AZUL)
    exemplos = ["mixer walita 800w", "air fryer mondial 4 litros", "fone jbl sem fio"]
    y = 1010
    for e in exemplos:
        tw = d.textlength(e, font=fonte("SemiBold", 34))
        d.rounded_rectangle((90, y, 90 + tw + 60, y + 70), 35, fill=BRANCO, outline=(240, 220, 210), width=3)
        d.text((120, y + 35), e, font=fonte("SemiBold", 34), fill=AZUL, anchor="lm")
        y += 90
    d.text((W / 2, 1310), "Links de afiliado. Preço e estoque podem mudar.", font=fonte("Medium", 24), fill=(140, 140, 160), anchor="mm")
    return img.convert("RGB")


LEGENDA = (
    "🔎 Procurando algo? A gente acha a promoção pra você!\n\n"
    "Comente aqui o produto que você quer, com marca e modelo se souber "
    "(ex.: \"mixer walita 800w\"), e receba no direct as 3 melhores ofertas da Shopee, "
    "com produto bem avaliado e o link pra comprar.\n\n"
    "💬 Pode comentar quantas vezes quiser, um produto por comentário.\n"
    "⚠️ Confira preço, prazo de entrega pro seu CEP e estoque na loja antes de comprar.\n\n"
    "Links de afiliado.\n\n"
    "#achadinhos #promoção #ofertas #shopee #compraInteligente #buscadeofertas"
)


def salvar(pasta):
    pasta.mkdir(parents=True, exist_ok=True)
    slide1().save(pasta / "busca-1.jpg", "JPEG", quality=92)
    slide2().save(pasta / "busca-2.jpg", "JPEG", quality=92)
    return ["busca-1.jpg", "busca-2.jpg"]
