import argparse
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

import anthropic

from .analyze import analyze
from .collect import collect, dedupe, enrich, recent
from .models import Analysis, Item, Signal
from .report import render, select

ROOT = Path(__file__).resolve().parent.parent


def demo_briefing() -> str:
    """Roda deduplicação, seleção e briefing com dados fictícios, sem rede e sem chave."""
    data = json.loads((ROOT / "samples/demo.json").read_text(encoding="utf-8"))
    now = datetime.fromisoformat(data["now"])
    entries = [(Item(**entry["item"]), entry.get("analysis")) for entry in data["entries"]]
    analyses = {item.url: analysis for item, analysis in entries if analysis}
    items = recent(dedupe([item for item, _ in entries]), now, 7)
    signals = [
        Signal(item=item, analysis=Analysis(id=i, **analyses[item.url]))
        for i, item in enumerate(items)
    ]
    return render(select(signals), now=now, days=7, analyzed=len(signals), demo=True)


def live_briefing(days: int, limit: int) -> str:
    model = os.environ.get("SIGNAL_MODEL")
    if not model:
        sys.exit("Defina SIGNAL_MODEL com o ID do modelo Claude (veja o README).")
    now = datetime.now(timezone.utc)
    sources = json.loads((ROOT / "sources.json").read_text(encoding="utf-8"))
    items, failed = collect(sources, now, days)
    if not items:
        sys.exit("Nenhum item coletado. Verifique os avisos acima e o acesso à rede.")
    print(f"{len(items)} itens coletados; {min(len(items), limit)} serão analisados.")
    enrich(items[:limit])
    try:
        signals, missing = analyze(anthropic.Anthropic(), model, items[:limit])
    except anthropic.AuthenticationError:
        sys.exit("Credencial da API recusada. Verifique ANTHROPIC_API_KEY.")
    except anthropic.NotFoundError:
        sys.exit(f"Modelo não encontrado: {model}. Verifique SIGNAL_MODEL.")
    except anthropic.RateLimitError:
        sys.exit("Limite de uso da API atingido. Tente mais tarde.")
    except anthropic.APIStatusError as error:
        sys.exit(f"Erro da API ({error.status_code}): {error.message}")
    except anthropic.APIConnectionError:
        sys.exit("Sem conexão com a API.")
    if not signals:
        sys.exit("Nenhum item foi analisado; o briefing não foi gerado.")
    return render(
        select(signals), now=now, days=days, analyzed=len(signals),
        not_analyzed=missing + max(0, len(items) - limit), failed_sources=failed,
    )


def main() -> None:
    parser = argparse.ArgumentParser(prog="radar", description="Gera o briefing do Breder Signal.")
    parser.add_argument("--demo", action="store_true", help="usa dados fictícios, sem rede e sem chave")
    parser.add_argument("--days", type=int, default=7, help="janela da coleta, em dias (padrão: 7)")
    parser.add_argument("--limit", type=int, default=60, help="máximo de itens analisados (padrão: 60)")
    parser.add_argument("--out", type=Path, help="arquivo de saída")
    args = parser.parse_args()
    if args.days < 1 or args.limit < 1:
        parser.error("--days e --limit devem ser maiores que zero")

    text = demo_briefing() if args.demo else live_briefing(args.days, args.limit)
    name = "demo" if args.demo else f"{datetime.now(timezone.utc):%Y-%m-%d}"
    out = args.out or Path("briefings") / f"{name}.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")
    print(f"Briefing salvo em {out}")


if __name__ == "__main__":
    main()
