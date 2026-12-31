"""Seleção dos sinais e geração do briefing em Markdown."""

import re
from datetime import datetime, timedelta
from urllib.parse import quote

from .models import Signal

MAX_SIGNALS = 10
MIN_RELEVANCE = 3


def select(signals: list[Signal]) -> list[Signal]:
    """Os mais fortes. Em semana fraca saem menos sinais, sem completar com itens ruins."""
    eligible = [
        s for s in signals
        if s.analysis.theme != "Fora do radar" and s.analysis.relevance >= MIN_RELEVANCE
    ]
    eligible.sort(key=lambda s: (s.score, s.item.published), reverse=True)
    return eligible[:MAX_SIGNALS]


def escape(text: str) -> str:
    """Impede que texto de terceiros vire link, imagem ou HTML no briefing."""
    return re.sub(r"([\\`*_\[\]<>|#])", r"\\\1", " ".join(text.split()))


def render(
    signals: list[Signal], *, now: datetime, days: int, analyzed: int,
    not_analyzed: int = 0, failed_sources: list[str] = (), demo: bool = False,
) -> str:
    start = now - timedelta(days=days)
    lines = [f"# Breder Signal: {start:%d/%m/%Y} a {now:%d/%m/%Y}", ""]
    if demo:
        lines += ["> **Demonstração.** Notícias, links e análises abaixo são fictícios.", ""]
    lines += [f"{len(signals)} sinais selecionados entre {analyzed} itens analisados.", ""]
    if failed_sources:
        lines += [f"> Fontes que falharam nesta edição: {escape(', '.join(failed_sources))}.", ""]
    if not_analyzed:
        lines += [f"> Itens coletados que ficaram sem análise: {not_analyzed}.", ""]
    if not signals:
        lines += ["Nenhum item atingiu a relevância mínima neste período.", ""]
    for position, signal in enumerate(signals, 1):
        item, analysis = signal.item, signal.analysis
        lines += [
            f"## {position}. {escape(analysis.title_pt)}",
            "",
            f"**{analysis.theme}** · relevância {analysis.relevance}/5 · novidade {analysis.novelty}/5",
            "",
            escape(analysis.summary),
            "",
            f"**E daí?** {escape(analysis.so_what)}",
            "",
            f"Fonte: [{escape(item.source)}](<{quote(item.url, safe=':/?&=#%+,;@~!$')}>), "
            f"{item.published:%d/%m/%Y}",
            "",
        ]
        if analysis.title_pt != item.title:
            lines[-1:] = ["", f"Título original: {escape(item.title)}", ""]
    return "\n".join(lines)
