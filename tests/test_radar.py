import json
from datetime import datetime, timezone
from types import SimpleNamespace

from radar.__main__ import demo_briefing
from radar.analyze import analyze
from radar.collect import collect, dedupe, enrich, make_item, on_topic, parse_feed, parse_github, parse_hackernews
from radar.models import Analysis, AnalysisBatch, Item, Signal
from radar.report import render, select

NOW = datetime(2026, 1, 15, 12, tzinfo=timezone.utc)


def item(title="T", url="https://example.com/a", published=NOW):
    return Item(title=title, url=url, source="S", published=published)


def analysis(id=0, theme="IA", relevance=4, novelty=3):
    return Analysis(id=id, title_pt="Título", theme=theme, relevance=relevance, novelty=novelty, summary="s", so_what="e")


RSS = b"""<rss><channel>
<item><title>Um &amp;amp; dois</title><link>https://example.com/1</link>
<pubDate>Wed, 14 Jan 2026 10:00:00 GMT</pubDate><description>&lt;p&gt;Oi&lt;/p&gt;</description></item>
<item><title>Antigo</title><link>https://example.com/2</link><pubDate>Wed, 01 Jan 2025 10:00:00 GMT</pubDate></item>
<item><title>Sem data</title><link>https://example.com/3</link></item>
<item><title>Link ruim</title><link>javascript:alert(1)</link><pubDate>Wed, 14 Jan 2026 10:00:00 GMT</pubDate></item>
</channel></rss>"""

ATOM = b"""<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>Artigo
 longo</title><link href="https://example.com/pdf" rel="related"/><link href="https://example.com/abs"/>
<published>2026-01-14T10:00:00Z</published><summary>Resumo</summary></entry></feed>"""


def test_rss_drops_items_without_date_or_safe_link():
    items = parse_feed(RSS, "R")
    assert [i.title for i in items] == ["Um & dois", "Antigo"]
    assert items[0].summary == "Oi"


def test_atom_uses_alternate_link():
    [entry] = parse_feed(ATOM, "arXiv")
    assert (entry.title, entry.url) == ("Artigo longo", "https://example.com/abs")


def test_hackernews_text_post_links_to_discussion():
    hit = {"title": "Ask", "objectID": "7", "created_at": "2026-01-14T10:00:00Z", "points": 30, "url": None}
    [post] = parse_hackernews(json.dumps({"hits": [hit]}).encode(), "HN")
    assert post.url == "https://news.ycombinator.com/item?id=7"


def test_github():
    repo = {"full_name": "a/b", "html_url": "https://github.com/a/b", "stargazers_count": 9,
            "created_at": "2026-01-14T10:00:00Z", "description": None}
    [found] = parse_github(json.dumps({"items": [repo]}).encode(), "GH")
    assert found.title == "a/b"


def test_invalid_date_is_dropped():
    assert make_item("T", "https://example.com", "S", "ontem") is None


def test_dedupe_by_url_and_title():
    items = [
        item("Um", "https://www.example.com/a/?utm_source=x"),
        item("Outro", "https://example.com/a"),
        item("UM!", "https://example.com/b"),
        item("Dois", "https://example.com/a?id=2"),
    ]
    assert [i.title for i in dedupe(items)] == ["Um", "Dois"]


def test_dedupe_ignores_case_only_on_github():
    pair = lambda host: [item("Um", f"https://{host}/a/Radar"), item("Dois", f"https://{host}/a/radar")]
    assert len(dedupe(pair("github.com"))) == 1
    assert len(dedupe(pair("example.com"))) == 2


def test_enrich_reads_page_and_falls_back_to_comments():
    long = "texto " * 50
    page = f"<script><p>lixo</p></script><p>Menu</p><p>Página {long}</p>".encode()
    comments = json.dumps({"children": [{"text": f"<p>Comentário {long}"}, {"text": None}]}).encode()

    def fetch(url):
        if "bloqueada" in url:
            raise OSError("bloqueada")
        return comments if "algolia" in url else page

    items = [item("A", "https://example.com/a"), item("B", "https://bloqueada.example"), item("C")]
    items[0].hn_id, items[1].hn_id = "1", "2"
    items.append(item("D"))
    items[3].read_page = True
    enrich(items, fetch)
    assert "Texto da página: Página" in items[0].summary and "lixo" not in items[0].summary
    assert "Menu" not in items[0].summary
    assert "opiniões: Comentário" in items[1].summary
    assert items[2].summary == ""
    assert "Texto da página" in items[3].summary


def test_topic_filter():
    for title in ("Startup usa IA no varejo", "Robôs na fábrica", "AI will get cheaper", "Edtech capta", "Sindicato contesta demissões"):
        assert on_topic(item(title)), title
    for title in ("Ela ia ao mercado", "GPA reduz dívida tributária", "Hedge funds captam mais"):
        assert not on_topic(item(title)), title


def test_filter_only_applies_to_marked_sources():
    source = {"name": "R", "type": "rss", "url": "https://r.example"}
    assert len(collect([source], NOW, 7, lambda _: RSS)[0]) == 1
    assert collect([{**source, "filter": True}], NOW, 7, lambda _: RSS) == ([], [])


def test_failed_source_does_not_stop_the_others():
    def fetch(url):
        if "quebrada" in url:
            raise OSError("fora do ar")
        return RSS

    sources = [
        {"name": "Quebrada", "type": "rss", "url": "https://quebrada.example"},
        {"name": "Boa", "type": "rss", "url": "https://boa.example"},
    ]
    items, failed = collect(sources, NOW, 7, fetch)
    assert [i.title for i in items] == ["Um & dois"]
    assert failed == ["Quebrada"]


def fake_client(*responses):
    calls = iter(responses)
    parse = lambda **_: next(calls)
    return SimpleNamespace(beta=SimpleNamespace(messages=SimpleNamespace(parse=parse)))


def response(analyses, stop_reason="end_turn"):
    return SimpleNamespace(stop_reason=stop_reason, parsed_output=AnalysisBatch(analyses=analyses))


def test_analysis_ignores_unknown_and_repeated_ids():
    client = fake_client(response([analysis(0), analysis(0), analysis(99)]))
    signals, missing = analyze(client, "m", [item("A"), item("B")])
    assert [s.item.title for s in signals] == ["A"]
    assert missing == 1


def test_unusable_batch_is_counted_and_next_batch_continues():
    client = fake_client(response([], "refusal"), response([analysis(15)]))
    signals, missing = analyze(client, "m", [item(str(i)) for i in range(16)])
    assert [s.item.title for s in signals] == ["15"]
    assert missing == 15


def test_select_filters_orders_and_limits():
    weak = Signal(item=item("fraco"), analysis=analysis(relevance=2, novelty=5))
    off = Signal(item=item("fora"), analysis=analysis(theme="Fora do radar", relevance=5))
    good = [Signal(item=item(str(i)), analysis=analysis(relevance=3)) for i in range(11)]
    best = Signal(item=item("melhor"), analysis=analysis(relevance=5))
    chosen = select([weak, off, *good, best])
    assert len(chosen) == 10
    assert chosen[0].item.title == "melhor"
    assert not {"fraco", "fora"} & {s.item.title for s in chosen}


def test_render_escapes_third_party_text_and_reports_gaps():
    signal = Signal(item=item("<img> [x](y)", "https://example.com/a>b"), analysis=analysis())
    text = render([signal], now=NOW, days=7, analyzed=1, not_analyzed=2, failed_sources=["HN"])
    assert r"Título original: \<img\> \[x\](y)" in text
    assert "## 1. Título" in text
    assert "(<https://example.com/a%3Eb>)" in text
    assert "sem análise: 2" in text and "falharam nesta edição: HN" in text


def test_demo_matches_published_example():
    text = demo_briefing()
    assert text.count("Agente fictício concilia") == 1
    assert "6 sinais selecionados entre 8 itens" in text
    with open("exemplos/briefing-demo.md", encoding="utf-8") as example:
        assert example.read() == text
