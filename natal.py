"""Especial de Natal: período da campanha, contagem regressiva e textos."""
from datetime import date

from vitrine import agora


def _data(txt: str) -> date:
    return date.fromisoformat(str(txt))


def ativo(cfg: dict) -> bool:
    n = cfg.get("natal", {})
    if not n.get("ativo"):
        return False
    hoje = agora().date()
    return _data(n.get("inicio", "2026-12-01")) <= hoje <= _data(n.get("fim", "2026-12-20"))


def dias_para_natal() -> int:
    hoje = agora().date()
    return (date(hoje.year, 12, 25) - hoje).days


def selo() -> str:
    d = dias_para_natal()
    return "ESPECIAL DE NATAL" if d <= 0 else f"NATAL · FALTAM {d} DIAS" if d > 1 else "NATAL · FALTA 1 DIA"


AVISO_ENTREGA = "📦 Confira o prazo de entrega pro seu CEP antes de comprar."


def chamada_telegram() -> str:
    d = dias_para_natal()
    falta = "é Natal!" if d <= 0 else ("falta 1 dia" if d == 1 else f"faltam {d} dias")
    return f"🎄 ESPECIAL DE NATAL · {falta}"
