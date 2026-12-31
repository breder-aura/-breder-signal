"""Coleta de fontes públicas. Cada fonte falha sozinha, sem derrubar as outras."""

import json
import re
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from html import unescape
from http.client import HTTPException
from itertools import zip_longest
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from .models import Item

SUMMARY_CHARS = 2000
MAX_BYTES = 5_000_000
FETCH_ERRORS = (OSError, ValueError, HTTPException)
ATOM = "{http://www.w3.org/2005/Atom}"


def fetch(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "signal-radar/0.1"})
    with urllib.request.urlopen(request, timeout=15) as response:
        return response.read(MAX_BYTES)


def clean(text: str | None) -> str:
    text = unescape(re.sub(r"<[^>]+>", " ", text or ""))
    return " ".join(text.split())


def parse_date(text: str) -> datetime:
    text = text.strip()
    try:
        date = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        date = parsedate_to_datetime(text)
    return date if date.tzinfo else date.replace(tzinfo=timezone.utc)


def make_item(title, url, source, published, summary="") -> Item | None:
    """Devolve None quando falta algo essencial ou o link não é http(s)."""
    title, url = clean(title), (url or "").strip()
    if not title or not published or urlsplit(url).scheme not in ("http", "https"):
        return None
    try:
        date = parse_date(published)
    except (ValueError, TypeError):
        return None
    return Item(
        title=title, url=url, source=source, published=date,
        summary=clean(summary)[:SUMMARY_CHARS],
    )


def parse_feed(data: bytes, source: str) -> list[Item]:
    """Lê RSS 2.0 e Atom (o formato do arXiv)."""
    root = ET.fromstring(data)
    items = []
    for node in root.iter("item"):
        items.append(make_item(
            node.findtext("title"), node.findtext("link"), source,
            node.findtext("pubDate"), node.findtext("description"),
        ))
    for node in root.iter(f"{ATOM}entry"):
        links = {link.get("rel", "alternate"): link.get("href") for link in node.iter(f"{ATOM}link")}
        items.append(make_item(
            node.findtext(f"{ATOM}title"), links.get("alternate"), source,
            node.findtext(f"{ATOM}published") or node.findtext(f"{ATOM}updated"),
            node.findtext(f"{ATOM}summary") or node.findtext(f"{ATOM}content"),
        ))
    return [item for item in items if item]


def parse_hackernews(data: bytes, source: str) -> list[Item]:
    items = []
    for hit in json.loads(data)["hits"]:
        item = make_item(
            hit.get("title"),
            hit.get("url") or f"https://news.ycombinator.com/item?id={hit['objectID']}",
            source, hit.get("created_at"),
            f"{hit.get('points') or 0} pontos, {hit.get('num_comments') or 0} comentários. "
            f"{hit.get('story_text') or ''}",
        )
        if item:
            # Publicações com texto próprio já trazem contexto suficiente.
            item.hn_id = None if hit.get("story_text") else hit["objectID"]
            items.append(item)
    return items


def page_text(data: bytes) -> str:
    html = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", data.decode("utf-8", "replace"))
    return clean(" ".join(re.findall(r"(?is)<p[\s>].*?</p>", html)))


def comments_text(data: bytes) -> str:
    comments = [clean(child.get("text")) for child in json.loads(data)["children"]]
    return " / ".join(comment[:400] for comment in comments if comment)


def enrich(items: list[Item], fetch=fetch) -> None:
    """Completa links do Hacker News com o texto da página ou, sem ela, com os comentários."""
    for item in items:
        if not item.hn_id:
            continue
        attempts = [
            ("Texto da página", item.url, page_text),
            ("Comentários de leitores, que são opiniões",
             f"https://hn.algolia.com/api/v1/items/{item.hn_id}", comments_text),
        ]
        for label, url, read in attempts:
            try:
                text = read(fetch(url))
            except (*FETCH_ERRORS, KeyError):
                continue
            if len(text) >= 200:
                item.summary = f"{item.summary} {label}: {text}"[:SUMMARY_CHARS]
                break


def parse_github(data: bytes, source: str) -> list[Item]:
    items = [
        make_item(
            repo["full_name"], repo["html_url"], source, repo["created_at"],
            f"{repo['stargazers_count']} estrelas. {repo.get('description') or ''}",
        )
        for repo in json.loads(data)["items"]
    ]
    return [item for item in items if item]


def request_for(config: dict, since: datetime):
    """Monta a URL e escolhe o leitor de uma fonte de sources.json."""
    kind = config["type"]
    if kind == "rss":
        return config["url"], parse_feed
    if kind == "hackernews":
        filters = f"created_at_i>{int(since.timestamp())},points>{config.get('min_points', 20)}"
        params = {"query": config["query"], "tags": "story", "numericFilters": filters, "hitsPerPage": config.get("max", 30)}
        return f"https://hn.algolia.com/api/v1/search?{urlencode(params)}", parse_hackernews
    if kind == "arxiv":
        params = {
            "search_query": config["query"], "sortBy": "submittedDate",
            "sortOrder": "descending", "max_results": config.get("max", 30),
        }
        return f"https://export.arxiv.org/api/query?{urlencode(params)}", parse_feed
    if kind == "github":
        params = {
            "q": f"{config['query']} created:>={since:%Y-%m-%d}",
            "sort": "stars", "order": "desc", "per_page": config.get("max", 30),
        }
        return f"https://api.github.com/search/repositories?{urlencode(params)}", parse_github
    raise ValueError(f"tipo de fonte desconhecido: {kind}")


def url_key(url: str) -> str:
    """Chave de comparação: ignora www, barra final, âncora e parâmetros de rastreio."""
    parts = urlsplit(url)
    query = [
        (key, value) for key, value in parse_qsl(parts.query)
        if not key.lower().startswith("utm_") and key.lower() not in ("ref", "fbclid", "gclid")
    ]
    host = parts.netloc.lower().removeprefix("www.")
    path = parts.path.rstrip("/")
    if host == "github.com":  # o GitHub não diferencia maiúsculas em nomes de repositório
        path = path.lower()
    return urlunsplit(("", host, path, urlencode(sorted(query)), ""))


def dedupe(items: list[Item]) -> list[Item]:
    """Mantém a primeira ocorrência de cada link e de cada título."""
    seen, unique = set(), []
    for item in items:
        keys = {("url", url_key(item.url)), ("title", re.sub(r"\W+", "", item.title.casefold()))}
        if not keys & seen:
            unique.append(item)
        seen |= keys
    return unique


def recent(items: list[Item], now: datetime, days: int) -> list[Item]:
    return [item for item in items if now - timedelta(days=days) <= item.published <= now]


def collect(sources: list[dict], now: datetime, days: int, fetch=fetch) -> tuple[list[Item], list[str]]:
    """Devolve os itens da janela, sem repetição, e os nomes das fontes que falharam."""
    per_source, failed = [], []
    for config in sources:
        url, parse = request_for(config, now - timedelta(days=days))
        try:
            found = parse(fetch(url), config["name"])
        except (*FETCH_ERRORS, ET.ParseError, KeyError) as error:
            failed.append(config["name"])
            print(f"aviso: {config['name']} falhou: {error}")
            continue
        per_source.append(recent(found, now, days))
    # Intercala as fontes para que o limite de itens não favoreça a primeira da lista.
    mixed = [item for group in zip_longest(*per_source) for item in group if item]
    return dedupe(mixed), failed
