# Breder Signal

Radar de sinais emergentes em IA, agentes, automação, design, educação e futuro do trabalho.
Lê fontes públicas, analisa cada item com Claude e gera um briefing em português com até 10 sinais,
cada um com link para a fonte e um "e daí?" voltado a negócios.

**Estado:** MVP. A demonstração usa dados fictícios. Ainda não há edição gerada com notícias reais.

Veja um exemplo: [exemplos/briefing-demo.md](exemplos/briefing-demo.md).

## Demonstração, sem chave e sem rede

Requer Python 3.10 ou mais recente.

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
python -m radar --demo      # grava briefings/demo.md
```

## Edição real

```bash
ant auth login   # or set ANTHROPIC_API_KEY, ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart
export SIGNAL_MODEL="<ID do modelo>"   # lista: https://platform.claude.com/docs/en/about-claude/models/overview
python -m radar             # grava briefings/AAAA-MM-DD.md
```

Cada edição faz chamadas pagas à API: uma a cada 15 itens, no máximo 4 com o limite padrão de 60 itens.
Use `--limit 15` para um primeiro teste barato e `--days` para mudar a janela.
A pasta `briefings/` fica fora do git, para que nenhuma edição seja publicada sem revisão.

## Como funciona

1. `radar/collect.py` lê as fontes de `sources.json` (Hacker News, arXiv, GitHub e RSS), descarta
   o que está fora da janela e remove repetições por link e por título.
2. `radar/analyze.py` pede ao Claude tema, relevância, novidade, resumo e "e daí?". Título e link
   vêm sempre da coleta, nunca do modelo.
3. `radar/report.py` exige relevância mínima 3, ordena por `2 × relevância + novidade` e monta o
   briefing. Em semana fraca saem menos sinais. Fontes que falharam e itens sem análise são informados.

Para acrescentar um feed, inclua em `sources.json`:

```json
{"name": "Nome", "type": "rss", "url": "https://..."}
```

## Limites atuais

- A análise lê só o título e o resumo de cada item, não o artigo completo.
- Repetições são detectadas dentro da mesma edição, não entre edições.
- Não há agendamento: a ideia é aprovar a qualidade das primeiras edições antes de automatizar.

## Testes

```bash
pytest
```
