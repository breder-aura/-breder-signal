# Breder Signal

Radar de sinais emergentes em IA, agentes, automação, design, educação e futuro do trabalho.
Lê fontes públicas, analisa cada item com Claude e gera um briefing em português com até 10 sinais,
cada um com link para a fonte e um "e daí?" voltado a negócios.

**Estado:** MVP. A demonstração usa dados fictícios. A coleta foi testada com notícias reais; a chamada à API do
Claude, só com um servidor simulado.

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

1. `radar/collect.py` lê as fontes de `sources.json` (Startups, Brazil Journal, NeoFeed, TechCrunch, Product
   Hunt, Hacker News, arXiv, GitHub e outros), descarta o que está fora da janela e remove repetições
   por link e por título. Fontes de assunto geral passam por um filtro de palavras-chave dos temas.
   Notícias e links do Hacker News são completados com o texto da página; no Hacker News, se ela não
   abrir, com os comentários da discussão.
2. `radar/analyze.py` pede ao Claude título em português, tema, relevância, novidade, resumo e
   "e daí?". O link e o título original vêm sempre da coleta, nunca do modelo.
3. `radar/report.py` exige relevância mínima 3, ordena por `2 × relevância + novidade` e monta o
   briefing. Em semana fraca saem menos sinais. Fontes que falharam e itens sem análise são informados.

Para acrescentar um feed, inclua em `sources.json`:

```json
{"name": "Nome", "type": "rss", "url": "https://...", "filter": true, "read_page": true}
```

`filter` descarta itens sem palavras-chave dos temas (lista em `ON_TOPIC`, em `radar/collect.py`).
`read_page` lê a página da notícia, para feeds que trazem só a chamada. Os dois são opcionais.

## Limites atuais

- A análise lê o título e até 2.000 caracteres de cada item, não o artigo completo.
- A mesma notícia publicada por dois veículos com títulos diferentes aparece duas vezes na coleta.
- Repetições são detectadas dentro da mesma edição, não entre edições.
- Não há agendamento: a ideia é aprovar a qualidade das primeiras edições antes de automatizar.

## Testes

```bash
pytest
```
