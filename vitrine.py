"""Vitrine 'Ofertas do Dia' (link da bio) e controle das postagens no Instagram.

Tudo fica em docs/ (publicado pelo GitHub Pages):
  docs/ofertas.json  -> lista das ofertas numeradas
  docs/img/          -> artes geradas para o Instagram
"""
import json
import os
import subprocess
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

RAIZ = Path(__file__).resolve().parent
DOCS = RAIZ / "docs"
ARQ = DOCS / "ofertas.json"
BRASILIA = ZoneInfo("America/Sao_Paulo")
MAX_OFERTAS = 300


def agora():
    return datetime.now(BRASILIA)


def carregar() -> dict:
    if ARQ.exists():
        return json.loads(ARQ.read_text(encoding="utf-8"))
    return {"ultimo_numero": 0, "ofertas": []}


def salvar(dados: dict) -> None:
    DOCS.mkdir(exist_ok=True)
    dados["ofertas"] = dados["ofertas"][-MAX_OFERTAS:]
    dados["atualizado"] = agora().strftime("%d/%m/%Y %H:%M")
    ARQ.write_text(json.dumps(dados, ensure_ascii=False, indent=1), encoding="utf-8")


def registrar(oferta: dict) -> int:
    """Dá um número à oferta e coloca na vitrine. Retorna o número."""
    dados = carregar()
    dados["ultimo_numero"] += 1
    n = dados["ultimo_numero"]
    dados["ofertas"].append({
        "numero": n,
        "data": agora().isoformat(timespec="minutes"),
        "loja": oferta["loja"],
        "titulo": oferta["titulo"],
        "preco": oferta.get("preco"),
        "preco_antigo": oferta.get("preco_antigo"),
        "desconto": oferta.get("desconto"),
        "nota": oferta.get("nota"),
        "vendas": oferta.get("vendas"),
        "imagem": oferta.get("imagem"),
        "link": oferta["link"],
        "instagram": False,
        "natal": bool(oferta.get("natal")),
    })
    salvar(dados)
    return n


def escolher_para_instagram(cfg_ig: dict, manual: bool = False):
    """Escolhe a melhor oferta de hoje que ainda não foi pro Instagram, respeitando
    o limite diário e o intervalo mínimo entre posts. Retorna o dict da oferta ou None."""
    dados = carregar()
    hoje = agora().date().isoformat()
    do_dia = [o for o in dados["ofertas"] if o["data"].startswith(hoje)]
    postadas = [o for o in do_dia if o.get("instagram") and o.get("ig_tipo") == "story"]
    if len(postadas) >= cfg_ig.get("max_por_dia", 5):
        print("[instagram] limite diário atingido")
        return None
    hora = agora().hour
    if not manual and not (cfg_ig.get("hora_inicio", 9) <= hora <= cfg_ig.get("hora_fim", 21)):
        return None
    if postadas and not manual:
        ultima = max(datetime.fromisoformat(o["ig_em"]) for o in postadas if o.get("ig_em"))
        intervalo = cfg_ig.get("intervalo_minutos", 90)
        # atrasado em relação ao ritmo do dia? encurta o intervalo para recuperar
        ini, fim = cfg_ig.get("hora_inicio", 9), cfg_ig.get("hora_fim", 22)
        esperado = cfg_ig.get("max_por_dia", 8) * (hora - ini + 1) / max(1, fim - ini + 1)
        if len(postadas) < esperado - 1:
            intervalo = min(intervalo, 40)
        if agora() - ultima < timedelta(minutes=intervalo):
            return None
    candidatas = [o for o in do_dia if not o.get("instagram") and o.get("imagem")]
    if not candidatas:
        print("[instagram] nenhuma oferta de hoje com foto disponível")
        return None
    return max(candidatas, key=lambda o: (o.get("desconto") or 0, o.get("vendas") or 0))


def marcar_instagram(numero: int, media_id: str, tipo: str = "story") -> None:
    dados = carregar()
    for o in dados["ofertas"]:
        if o["numero"] == numero:
            o["instagram"] = True
            o["ig_em"] = agora().isoformat(timespec="minutes")
            o["ig_id"] = media_id
            o["ig_tipo"] = tipo
    salvar(dados)


def repo_atual() -> str:
    return os.environ.get("GITHUB_REPOSITORY", "comprainteligentepromo/ofertas")


def url_site(caminho: str = "") -> str:
    """Endereço do site (GitHub Pages), calculado a partir do dono/nome do repositório."""
    dono, nome = repo_atual().split("/")
    base = f"https://{dono.lower()}.github.io/" if nome.lower() == f"{dono.lower()}.github.io" \
        else f"https://{dono.lower()}.github.io/{nome}/"
    return base + caminho


def url_publica(caminho_rel: str) -> str:
    return f"https://raw.githubusercontent.com/{repo_atual()}/main/{caminho_rel}"


def enviar_para_github(msg: str) -> None:
    """Commita e envia agora (a arte precisa estar online antes de ir pro Instagram)."""
    def git(*args):
        return subprocess.run(["git", "-c", "user.name=bot-ofertas",
                               "-c", "user.email=bot@users.noreply.github.com", *args],
                              cwd=RAIZ, capture_output=True, text=True)
    git("add", "-A")
    git("commit", "-m", msg)
    for _ in range(3):
        if git("push", "origin", "HEAD:main").returncode == 0:
            return
        git("pull", "--rebase", "origin", "main")
    raise RuntimeError("não consegui enviar a arte para o GitHub")
