"""Avisos para o André no Telegram (chat particular com o bot): erros e resumo do dia."""
import os

import requests

import vitrine

_avisados: set = set()


def avisar(texto: str) -> None:
    """Manda uma mensagem particular. Silencioso se TELEGRAM_ADMIN não estiver configurado."""
    chat = (os.environ.get("TELEGRAM_ADMIN") or "").strip()
    token = (os.environ.get("TELEGRAM_TOKEN") or "").strip()
    if not chat or not token or texto in _avisados:
        return
    _avisados.add(texto)
    try:
        requests.post(f"https://api.telegram.org/bot{token}/sendMessage",
                      data={"chat_id": chat, "text": texto[:3500]}, timeout=20)
    except Exception as e:
        print(f"[alerta] não consegui avisar: {e}")


def erro(onde: str, detalhe: str = "") -> None:
    hora = vitrine.agora().strftime("%H:%M")
    avisar(f"⚠️ Bot Compra Inteligente ({hora})\nFalhou: {onde}\n{detalhe[:400]}\n"
           "Vou tentar de novo nas próximas rodadas.")


def coletar_metricas() -> dict:
    """Seguidores do Instagram e membros do canal do Telegram (números públicos)."""
    m = {}
    try:
        ig, tok = os.environ["IG_USER_ID"].strip(), os.environ["IG_TOKEN"].strip()
        r = requests.get(f"https://graph.facebook.com/v22.0/{ig}",
                         params={"fields": "followers_count,media_count", "access_token": tok}, timeout=20)
        if r.ok:
            m["ig_seguidores"] = r.json().get("followers_count")
            m["ig_posts"] = r.json().get("media_count")
    except Exception as e:
        print(f"[metricas] Instagram: {e}")
    try:
        tok, canal = os.environ["TELEGRAM_TOKEN"].strip(), os.environ["TELEGRAM_CANAL"].strip()
        r = requests.get(f"https://api.telegram.org/bot{tok}/getChatMemberCount", params={"chat_id": canal}, timeout=20)
        if r.ok:
            m["tg_membros"] = r.json().get("result")
    except Exception as e:
        print(f"[metricas] Telegram: {e}")
    return m


def _variacao(atual, anterior) -> str:
    if atual is None:
        return "?"
    if anterior is None:
        return f"{atual}"
    d = atual - anterior
    return f"{atual} ({'+' if d >= 0 else ''}{d} hoje)"


def resumo_do_dia(cfg: dict) -> None:
    """Uma vez por dia, a partir das 22h: resumo do que saiu."""
    dados = vitrine.carregar()
    hoje = vitrine.agora().date().isoformat()
    if vitrine.agora().hour < 22 or dados.get("resumos", {}).get(hoje):
        return
    do_dia = [o for o in dados["ofertas"] if o["data"].startswith(hoje)]
    tg = len(do_dia)
    stories = sum(1 for o in do_dia if o.get("ig_tipo") == "story")
    natal_n = sum(1 for o in do_dia if o.get("natal"))
    carrossel = "✅" if dados.get("carrosseis", {}).get(hoje) else "❌ não saiu"
    reel = "✅" if dados.get("reels", {}).get(hoje) else "❌ não saiu"
    meta_st = cfg.get("instagram", {}).get("max_por_dia", 8)
    meta_tg = cfg.get("limite_diario", 16)
    linhas = [
        f"📊 Resumo de hoje ({vitrine.agora().strftime('%d/%m')})",
        f"• Ofertas no Telegram/vitrine: {tg} (meta até {meta_tg})" + (f", {natal_n} de Natal" if natal_n else ""),
        f"• Stories: {stories} (meta até {meta_st})",
        f"• Carrossel do feed: {carrossel}",
        f"• Reel: {reel}",
    ]
    # crescimento
    m = coletar_metricas()
    hist_m = dados.setdefault("metricas", {})
    ant = hist_m[sorted(hist_m)[-1]] if hist_m else {}
    hist_m[hoje] = m
    linhas.insert(1, f"👥 Instagram: {_variacao(m.get('ig_seguidores'), ant.get('ig_seguidores'))} seguidores")
    linhas.insert(2, f"📲 Telegram: {_variacao(m.get('tg_membros'), ant.get('tg_membros'))} membros")
    alertas = []
    if tg < meta_tg * 0.5:
        alertas.append("poucas ofertas no Telegram")
    if stories < meta_st * 0.5:
        alertas.append("poucos stories")
    if alertas:
        linhas.append("⚠️ Atenção: " + ", ".join(alertas) + ". Vale me chamar para eu olhar.")
    else:
        linhas.append("Tudo dentro do esperado 👍")
    avisar("\n".join(linhas))
    dados.setdefault("resumos", {})[hoje] = True
    vitrine.salvar(dados)
