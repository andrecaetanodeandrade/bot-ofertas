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

import alerta
import arte
import carrossel
import reels
import mercadolivre
import natal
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
    # Recupera atraso: se o dia está abaixo do ritmo esperado (rodadas puladas), posta mais agora
    hora = vitrine.agora().hour
    if 8 <= hora <= 22:
        esperado = cfg.get("limite_diario", 16) * (hora - 7) / 15
        deficit = int(esperado - posts_hoje())
        if deficit >= 2:
            qtd = max(qtd, min(3, deficit))
            print(f"Atrasado em {deficit} oferta(s): recuperando com {qtd} nesta rodada")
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

        # Natal primeiro (na campanha), depois tendência, depois achadinhos variados
        de_natal = []
        if natal.ativo(cfg) and random.random() < cfg["natal"].get("chance_por_rodada", 0.5):
            termo = random.choice(cfg["natal"]["palavras"])
            de_natal = buscar_boas([termo])
            for o in de_natal:
                o["natal"] = True
        boas = de_natal + (buscar_boas([tendencia]) if tendencia else []) + buscar_boas(palavras)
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
        if o.get("loja") == "Shopee" and not TESTE:
            # links marcados por origem: no painel da Shopee dá pra ver qual canal vende
            o["link_tg"] = shopee.link_com_origem(o, "telegram")
            o["link"] = shopee.link_com_origem(o, "instagram")  # vitrine/stories/direct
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
        if not cig.get("feed_ofertas", False):
            # Só story: some em 24h, sem risco de preço desatualizado no feed
            titulo = natal.selo() if o.get("natal") else "OFERTA DO MOMENTO"
            rodape = "Confira o prazo de entrega pro seu CEP" if o.get("natal") else None
            sid = postar_story(RAIZ / rel, f"docs/img/story-{n}.jpg", numero=n, titulo=titulo, rodape=rodape)
            if sid:
                vitrine.marcar_instagram(n, sid)
            return
        vitrine.enviar_para_github(f"Arte da oferta #{n}")
        url = vitrine.url_publica(rel)
        time.sleep(10)  # dá tempo do GitHub servir o arquivo
        media_id = publicar.instagram(textos.instagram(o, n), url)
        vitrine.marcar_instagram(n, media_id, "feed")
        print(f"Instagram: oferta #{n} publicada ({o['titulo'][:50]})")
        postar_story(RAIZ / rel, f"docs/img/story-{n}.jpg", numero=n)
    except Exception:
        print(f"[erro] Instagram falhou na oferta #{n}")
        traceback.print_exc()


def postar_story(arte_post: Path, rel_story: str, numero=None, titulo="OFERTA DO MOMENTO", rodape=None):
    if not cfg_global.get("instagram", {}).get("stories", True):
        return None
    try:
        from PIL import Image
        arte.story(Image.open(arte_post), numero, titulo, rodape).save(RAIZ / rel_story, "JPEG", quality=90)
        vitrine.enviar_para_github(f"Story {rel_story}")
        time.sleep(8)
        sid = publicar.instagram_story(vitrine.url_publica(rel_story))
        print(f"Instagram: story publicado ({rel_story})")
        return sid
    except Exception:
        print("[erro] story falhou")
        traceback.print_exc()
        alerta.erro("story do Instagram", traceback.format_exc(limit=1))
        return None


def postar_fixados() -> None:
    """Publica os 2 posts que ficam fixados no perfil (rodar uma vez, pelo botão)."""
    base = "docs/img/fixos/"
    leg1 = ("Pare de pagar caro no que você já ia comprar 💸\n\n"
            "Todo dia a gente garimpa ofertas na Shopee e no Mercado Livre e só posta o que tem desconto de verdade, "
            "nota alta e muita gente comprando.\n\n"
            "👉 Siga o perfil e ative as notificações pra não perder nenhuma.\n"
            "🔢 Viu uma oferta? Busque o número no link da bio.\n"
            "📲 Tudo em tempo real no nosso Telegram (link na bio).\n\n"
            "Links de afiliado.\n\n#achadinhos #promoção #ofertas #shopee #mercadolivre #compraInteligente")
    leg2 = ("Promoção boa acaba rápido ⚡\n\n"
            "No Telegram você recebe cada oferta na hora, de graça. Toque no link da bio e entre no canal "
            "Compra Inteligente.\n\n#achadinhos #promoções #telegram #ofertasdodia")
    urls = [vitrine.url_publica(base + f"fixado1-como-funciona-{i}.jpg") for i in (1, 2, 3)]
    print("Fixado 1:", publicar.instagram_carrossel(leg1, urls))
    time.sleep(5)
    print("Fixado 2:", publicar.instagram(leg2, vitrine.url_publica(base + "fixado2-telegram.jpg")))


def postar_busca() -> None:
    """Publica o post fixo 'Busca de ofertas' e guarda o id para o robô de comentários."""
    import busca_post
    nomes = busca_post.salvar(RAIZ / "docs/img/fixos")
    vitrine.enviar_para_github("Arte do post de busca")
    time.sleep(10)
    mid = publicar.instagram_carrossel(busca_post.LEGENDA,
                                       [vitrine.url_publica("docs/img/fixos/" + n) for n in nomes])
    dados = vitrine.carregar()
    dados["busca_post_id"] = mid
    vitrine.salvar(dados)
    vitrine.enviar_para_github("Post de busca publicado")
    print("Post de busca publicado:", mid)


def repo_publico() -> bool:
    try:
        import requests
        return requests.head(vitrine.url_publica("docs/logo.png"), timeout=15).status_code == 200
    except Exception:
        return False


def postar_carrossel(cfg: dict) -> bool:
    """Publica o carrossel do dia, se for a hora. Retorna True se publicou."""
    cc = cfg.get("carrossel", {})
    forcar = os.environ.get("ACAO") == "carrossel"
    if not cc.get("ativo") or TESTE or not cfg.get("instagram", {}).get("ativo"):
        return False
    hora = vitrine.agora().hour
    if not forcar and (carrossel.ja_feito_hoje() or not (cc.get("hora_inicio", 19) <= hora <= cc.get("hora_fim", 21))):
        return False
    if not repo_publico():
        print("[carrossel] repositório não está público")
        return False
    tipo = carrossel.tipo_de_hoje(cfg)
    hist = carregar_historico()
    itens = carrossel.buscar_itens(tipo, cfg, hist)
    if len(itens) < 3:
        print(f"[carrossel] só achei {len(itens)} produto(s) bons para '{tipo}': fica pra próxima rodada")
        return False
    try:
        for o in itens:
            o["link"] = shopee.link_com_origem(o, "instagram")
        numeros = [vitrine.registrar(o) for o in itens]
        rels = [f"docs/img/carrossel-{numeros[0]}-capa.jpg"]
        carrossel.capa(tipo, itens).save(RAIZ / rels[0], "JPEG", quality=90)
        for o, n in zip(itens, numeros):
            rel = f"docs/img/oferta-{n}.jpg"
            arte.salvar(o, n, RAIZ / rel, mostrar_preco=cc.get("mostrar_preco", True))
            rels.append(rel)
        rel = f"docs/img/carrossel-{numeros[0]}-fim.jpg"
        carrossel.final(numeros).save(RAIZ / rel, "JPEG", quality=90)
        rels.append(rel)
        for o in itens:
            hist[o["id"]] = datetime.now(timezone.utc).isoformat()
        salvar_historico(hist, cfg["dias_sem_repetir"])
        vitrine.enviar_para_github(f"Carrossel {tipo} (ofertas #{numeros[0]}-#{numeros[-1]})")
        time.sleep(10)
        media_id = publicar.instagram_carrossel(carrossel.legenda(tipo, itens, numeros, cc.get("mostrar_preco", False)),
                                                [vitrine.url_publica(r) for r in rels])
        carrossel.registrar_feito(tipo, numeros, media_id)
        for n in numeros:
            vitrine.marcar_instagram(n, media_id, "carrossel")
        print(f"Instagram: carrossel '{tipo}' publicado com as ofertas {numeros}")
        postar_story(RAIZ / rels[0], f"docs/img/story-carrossel-{numeros[0]}.jpg",
                     titulo="NOVO POST NO FEED")
        return True
    except Exception:
        print("[erro] carrossel falhou")
        traceback.print_exc()
        alerta.erro("carrossel do Instagram", traceback.format_exc(limit=1))
        return False


cfg_global: dict = {}


def postar_reel(cfg: dict) -> bool:
    """Publica o Reel do dia, se for a hora. Retorna True se publicou."""
    cr = cfg.get("reels", {})
    forcar = os.environ.get("ACAO") == "reel"
    if not cr.get("ativo") or TESTE or not cfg.get("instagram", {}).get("ativo"):
        return False
    hoje = vitrine.agora().date().isoformat()
    hora = vitrine.agora().hour
    feito = vitrine.carregar().get("reels", {}).get(hoje)
    if not forcar and (feito or not (cr.get("hora_inicio", 19) <= hora <= cr.get("hora_fim", 21))):
        return False
    if not repo_publico():
        return False
    tipo = "natal" if natal.ativo(cfg) else carrossel.tipo_de_hoje(cfg)
    hist = carregar_historico()
    itens = carrossel.buscar_itens(tipo, cfg, hist)[: cr.get("itens", 5)]
    if len(itens) < 3:
        print(f"[reel] só achei {len(itens)} produto(s) para '{tipo}': fica pra próxima rodada")
        return False
    try:
        for o in itens:
            o["link"] = shopee.link_com_origem(o, "instagram")
        numeros = [vitrine.registrar(o) for o in itens]
        # limpa vídeos antigos (o Instagram já guardou a cópia dele)
        pasta = RAIZ / "docs" / "reels"
        pasta.mkdir(parents=True, exist_ok=True)
        for velho in sorted(pasta.glob("reel-*.mp4"))[:-2]:
            velho.unlink()
        rel = f"docs/reels/reel-{numeros[0]}.mp4"
        selo = natal.selo() if tipo == "natal" else None
        reels.gerar(itens, numeros, tipo, selo, RAIZ / rel)
        capa_rel = f"docs/reels/reel-{numeros[0]}-capa.jpg"
        reels.capa(tipo, selo, len(itens)).save(RAIZ / capa_rel, "JPEG", quality=90)
        for o in itens:
            hist[o["id"]] = datetime.now(timezone.utc).isoformat()
        salvar_historico(hist, cfg["dias_sem_repetir"])
        vitrine.enviar_para_github(f"Reel {tipo} (ofertas #{numeros[0]}-#{numeros[-1]})")
        # o vídeo vai pelo GitHub Pages (entrega o arquivo como vídeo); espera o site atualizar
        import requests
        url = vitrine.url_site(f"reels/reel-{numeros[0]}.mp4")
        capa_url = vitrine.url_site(f"reels/reel-{numeros[0]}-capa.jpg")
        for _ in range(30):
            if requests.head(url, timeout=15).status_code == 200:
                break
            time.sleep(10)
        else:
            raise RuntimeError("o vídeo não ficou disponível no site a tempo")
        media_id = publicar.instagram_reel(reels.legenda(tipo, itens, numeros), url, capa_url)
        dados = vitrine.carregar()
        dados.setdefault("reels", {})[hoje] = {"tipo": tipo, "ofertas": numeros, "ig_id": media_id}
        vitrine.salvar(dados)
        for n in numeros:
            vitrine.marcar_instagram(n, media_id, "reel")
        print(f"Instagram: Reel '{tipo}' publicado com as ofertas {numeros}")
        return True
    except Exception:
        print("[erro] Reel falhou")
        traceback.print_exc()
        alerta.erro("Reel do Instagram", traceback.format_exc(limit=1))
        return False


def main() -> None:
    cfg = yaml.safe_load((RAIZ / "config.yaml").read_text(encoding="utf-8"))
    cfg_global.update(cfg)
    acao = os.environ.get("ACAO") or "normal"
    evento = os.environ.get("GITHUB_EVENT_NAME", "")
    automatico = evento == "schedule" or os.environ.get("ORIGEM") == "cloudflare"
    if acao == "normal" and automatico and not TESTE:
        ultima = vitrine.carregar().get("ultima_rodada")
        if ultima and vitrine.agora() - datetime.fromisoformat(ultima) < timedelta(minutes=40):
            print(f"Já rodou às {ultima[11:16]}: pulando para não repetir o horário.")
            return
    if acao == "teste":
        m = alerta.coletar_metricas()
        print("métricas:", m)
        try:
            o = shopee.buscar("garrafa termica")[0]
            print("link_produto:", bool(o.get("link_produto")), "| com origem:", shopee.link_com_origem(o, "teste"))
        except Exception as e:
            print("teste de link falhou:", e)
        alerta.avisar(f"✅ Teste do bot Compra Inteligente\nInstagram: {m.get('ig_seguidores')} seguidores\n"
                      f"Telegram: {m.get('tg_membros')} membros")
        return
    if os.environ.get("ACAO") == "fixados":
        postar_fixados()
        return
    if os.environ.get("ACAO") == "busca":
        postar_busca()
        return
    try:
        if os.environ.get("ACAO") not in ("carrossel", "reel"):
            postar_ofertas(cfg)
    finally:
        acao = os.environ.get("ACAO")
        fez = False
        if acao in (None, "", "normal", "carrossel"):
            fez = postar_carrossel(cfg)
        if acao in (None, "", "normal", "reel"):
            fez = postar_reel(cfg) or fez
        if not fez and acao in (None, "", "normal"):
            postar_instagram(cfg)
        if acao in (None, "", "normal") and not TESTE:
            dados = vitrine.carregar()
            dados["ultima_rodada"] = vitrine.agora().isoformat(timespec="minutes")
            vitrine.salvar(dados)
            alerta.resumo_do_dia(cfg)


if __name__ == "__main__":
    main()
