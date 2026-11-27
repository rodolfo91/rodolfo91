#!/usr/bin/env python3
"""
Gera o card estilo "neofetch" do README (card/dark_mode.svg e card/light_mode.svg).

- Lê os campos de card/config.json e a arte de card/ascii_dark.txt / ascii_light.txt
- Se a variável de ambiente ACCESS_TOKEN existir, busca as estatísticas na API do
  GitHub (repos, stars, commits, followers, linhas de código) e salva em stats.json
- Sem token, reaproveita o último stats.json (útil para testar o layout localmente)

Uso:  python card/build_card.py            (só stdlib, Python 3.9+)
"""
from __future__ import annotations

import json
import os
import sys
import time
import urllib.error
import urllib.request
from datetime import date, datetime, timedelta, timezone
from html import escape
from pathlib import Path

HERE = Path(__file__).resolve().parent
API = "https://api.github.com"

THEMES = {
    "dark": {
        "bg": "#161b22", "border": "#30363d", "ascii": "#c9d1d9", "text": "#c9d1d9",
        "title": "#58a6ff", "key": "#ffa657", "value": "#c9d1d9", "cc": "#616e7f",
        "add": "#3fb950", "del": "#f85149",
    },
    "light": {
        "bg": "#f6f8fa", "border": "#d0d7de", "ascii": "#24292f", "text": "#24292f",
        "title": "#0969da", "key": "#953800", "value": "#24292f", "cc": "#8c959f",
        "add": "#1a7f37", "del": "#cf222e",
    },
}

# Layout (px). A fonte do card é monoespaçada; o Consolas recebe size-adjust para
# ficar com a mesma largura do DejaVu Sans Mono / Menlo.
WIDTH = 1030
PAD_Y = 32
PAD_X = 22
ASCII_FONT, ASCII_CHAR_W, ASCII_LINE_H = 13, 7.83, 13.5
TEXT_FONT, TEXT_LINE_H = 16, 20
TEXT_X = 420


# --------------------------------------------------------------------------- API
def _request(url: str, token: str, data: dict | None = None):
    body = json.dumps(data).encode() if data is not None else None
    req = urllib.request.Request(url, data=body, method="POST" if body else "GET")
    req.add_header("Authorization", f"bearer {token}")
    req.add_header("Accept", "application/vnd.github+json")
    req.add_header("User-Agent", "readme-card")
    with urllib.request.urlopen(req, timeout=60) as resp:
        raw = resp.read()
        return resp.status, (json.loads(raw) if raw else None)


def gql(token: str, query: str, **variables):
    _, payload = _request(f"{API}/graphql", token, {"query": query, "variables": variables})
    if payload.get("errors"):
        raise RuntimeError(json.dumps(payload["errors"], indent=2))
    return payload["data"]


REPOS_Q = """
query($login: String!, $aff: [RepositoryAffiliation], $cursor: String) {
  user(login: $login) {
    repositories(first: 100, after: $cursor, ownerAffiliations: $aff) {
      totalCount
      pageInfo { hasNextPage endCursor }
      nodes { nameWithOwner stargazerCount }
    }
  }
}"""

USER_Q = """
query($login: String!) {
  user(login: $login) { createdAt followers { totalCount } }
}"""

COMMITS_Q = """
query($login: String!, $from: DateTime!, $to: DateTime!) {
  user(login: $login) {
    contributionsCollection(from: $from, to: $to) { totalCommitContributions }
  }
}"""


def list_repos(token: str, login: str, aff: list[str]):
    repos, cursor, total = [], None, 0
    while True:
        data = gql(token, REPOS_Q, login=login, aff=aff, cursor=cursor)
        page = data["user"]["repositories"]
        total = page["totalCount"]
        repos += page["nodes"]
        if not page["pageInfo"]["hasNextPage"]:
            return total, repos
        cursor = page["pageInfo"]["endCursor"]


def count_commits(token: str, login: str, created_at: str) -> int:
    start_year = int(created_at[:4])
    now = datetime.now(timezone.utc)
    total = 0
    for year in range(start_year, now.year + 1):
        frm = f"{year}-01-01T00:00:00Z"
        to = now.strftime("%Y-%m-%dT%H:%M:%SZ") if year == now.year else f"{year}-12-31T23:59:59Z"
        data = gql(token, COMMITS_Q, login=login, **{"from": frm, "to": to})
        total += data["user"]["contributionsCollection"]["totalCommitContributions"]
    return total


def count_loc(token: str, login: str, repos: list[str]) -> tuple[int, int]:
    """Soma additions/deletions do usuário via /stats/contributors.
    O GitHub responde 202 enquanto calcula, por isso há algumas rodadas de retry."""
    pending, added, deleted = list(repos), 0, 0
    for attempt in range(8):
        still = []
        for nwo in pending:
            try:
                status, data = _request(f"{API}/repos/{nwo}/stats/contributors", token)
            except urllib.error.HTTPError as err:
                print(f"  ! {nwo}: HTTP {err.code} (ignorado)")
                continue
            if status == 202:
                still.append(nwo)
                continue
            for contrib in data or []:
                author = (contrib.get("author") or {}).get("login", "")
                if author.lower() == login.lower():
                    added += sum(w["a"] for w in contrib["weeks"])
                    deleted += sum(w["d"] for w in contrib["weeks"])
        pending = still
        if not pending:
            break
        time.sleep(4 + attempt * 2)
    if pending:
        print(f"  ! sem resposta de stats para: {', '.join(pending)}")
    return added, deleted


def fetch_stats(token: str, login: str) -> dict:
    user = gql(token, USER_Q, login=login)["user"]
    owned_total, owned = list_repos(token, login, ["OWNER"])
    contrib_total, contrib = list_repos(token, login, ["OWNER", "COLLABORATOR", "ORGANIZATION_MEMBER"])
    commits = count_commits(token, login, user["createdAt"])
    added, deleted = count_loc(token, login, [r["nameWithOwner"] for r in contrib])
    return {
        "repos": owned_total,
        "contributed": contrib_total,
        "stars": sum(r["stargazerCount"] for r in owned),
        "followers": user["followers"]["totalCount"],
        "commits": commits,
        "loc_add": added,
        "loc_del": deleted,
        "updated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }


# ------------------------------------------------------------------------ Uptime
def uptime(start_iso: str, today: date) -> str:
    start = date.fromisoformat(start_iso)
    months = (today.year - start.year) * 12 + today.month - start.month
    if today.day < start.day:
        months -= 1

    def add_months(d: date, n: int) -> date:
        y, m = divmod(d.month - 1 + n, 12)
        y, m = d.year + y, m + 1
        last = (date(y + m // 12, m % 12 + 1, 1) - timedelta(days=1)).day
        return date(y, m, min(d.day, last))

    d = (today - add_months(start, months)).days
    y, m = divmod(months, 12)

    def plural(n, word):
        return f"{n} {word}{'' if n == 1 else 's'}"

    return f"{plural(y, 'year')}, {plural(m, 'month')}, {plural(d, 'day')}"


# --------------------------------------------------------------------------- SVG
def span(cls: str, text: str) -> str:
    return f'<tspan class="{cls}">{escape(text)}</tspan>'


def dotted(key: str, value_spans: list[tuple[str, str]], width: int) -> str:
    """'Key: ....... value' ocupando exatamente `width` colunas."""
    value_len = sum(len(t) for _, t in value_spans)
    dots = width - len(key) - 2 - value_len - 1  # "Key:" + " " + dots + " " + value
    dots = max(dots, 1)
    out = span("key", key) + ":" + span("cc", " " + "." * dots + " ")
    return out + "".join(span(c, t) for c, t in value_spans)


def rule(title: str | None, width: int, header: bool = False) -> str:
    if header:
        label = title
        return span("title", label) + span("cc", " " + "—" * (width - len(label) - 1))
    label = f"— {title} "
    return span("title", label) + span("cc", "—" * (width - len(label)))


def fmt(n: int) -> str:
    return f"{n:,}"


def build_lines(cfg: dict, stats: dict, today: date) -> list[str]:
    W = cfg["line_width"]
    lines = [rule(cfg["header"], W, header=True)]
    for sec in cfg["sections"]:
        lines.append("")
        if sec.get("title"):
            lines.append(rule(sec["title"], W))
        for key, value in sec["rows"]:
            value = value.replace("{uptime}", uptime(cfg["career_start"], today))
            lines.append(dotted(key, [("value", value)], W))

    lines.append("")
    lines.append(rule("GitHub Stats", W))
    lw = cfg["stats_left_width"]
    rw = W - lw - 3
    sep = span("cc", " | ")
    lines.append(
        dotted("Repos", [("value", fmt(stats["repos"])), ("value", f" {{Contributed: {fmt(stats['contributed'])}}}")], lw)
        + sep + dotted("Stars", [("value", fmt(stats["stars"]))], rw)
    )
    lines.append(
        dotted("Commits", [("value", fmt(stats["commits"]))], lw)
        + sep + dotted("Followers", [("value", fmt(stats["followers"]))], rw)
    )
    net = stats["loc_add"] - stats["loc_del"]
    lines.append(dotted("Lines of Code", [
        ("value", fmt(net)), ("cc", " ( "),
        ("add", fmt(stats["loc_add"]) + "++"), ("cc", ", "),
        ("del", fmt(stats["loc_del"]) + "--"), ("cc", " )"),
    ], W))
    return lines


def render_svg(theme: str, ascii_lines: list[str], text_lines: list[str]) -> str:
    t = THEMES[theme]
    ascii_h = len(ascii_lines) * ASCII_LINE_H
    text_h = len(text_lines) * TEXT_LINE_H
    height = int(max(ascii_h, text_h) + 2 * PAD_Y)
    ascii_y0 = (height - ascii_h) / 2 + ASCII_FONT * 0.8
    text_y0 = (height - text_h) / 2 + TEXT_FONT * 0.8

    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" xml:space="preserve" width="{WIDTH}px" height="{height}px" '
        f'viewBox="0 0 {WIDTH} {height}" font-family="ConsolasFallback,Consolas,\'DejaVu Sans Mono\',Menlo,\'Liberation Mono\',monospace">',
        "<style>",
        "@font-face { src: local('Consolas'), local('Consolas Bold'); font-family: 'ConsolasFallback'; "
        "font-display: swap; -webkit-size-adjust: 109%; size-adjust: 109%; }",
        f".ascii {{ fill: {t['ascii']}; font-size: {ASCII_FONT}px; }}",
        f".txt {{ fill: {t['text']}; font-size: {TEXT_FONT}px; }}",
        f".title {{ fill: {t['title']}; }} .key {{ fill: {t['key']}; }} .value {{ fill: {t['value']}; }}",
        f".cc {{ fill: {t['cc']}; }} .add {{ fill: {t['add']}; }} .del {{ fill: {t['del']}; }}",
        "text, tspan { white-space: pre; }",
        "</style>",
        f'<rect x="0.5" y="0.5" width="{WIDTH - 1}" height="{height - 1}" rx="12" '
        f'fill="{t["bg"]}" stroke="{t["border"]}"/>',
        '<text class="ascii">',
    ]
    for i, line in enumerate(ascii_lines):
        out.append(f'<tspan x="{PAD_X}" y="{ascii_y0 + i * ASCII_LINE_H:.1f}">{escape(line)}</tspan>')
    out.append("</text>")
    out.append('<text class="txt">')
    for i, line in enumerate(text_lines):
        if line:
            out.append(f'<tspan x="{TEXT_X}" y="{text_y0 + i * TEXT_LINE_H:.1f}">{line}</tspan>')
    out.append("</text>")
    out.append("</svg>")
    return "\n".join(out) + "\n"


# -------------------------------------------------------------------------- main
def main() -> int:
    cfg = json.loads((HERE / "config.json").read_text(encoding="utf-8"))
    stats_file = HERE / "stats.json"
    token = os.environ.get("ACCESS_TOKEN", "").strip()
    login = os.environ.get("USER_NAME", cfg["github_user"]).strip()

    if token:
        print(f"Buscando estatísticas de @{login}...")
        stats = fetch_stats(token, login)
        stats_file.write_text(json.dumps(stats, indent=2) + "\n", encoding="utf-8")
    elif stats_file.exists():
        print("ACCESS_TOKEN ausente: usando o último stats.json")
        stats = json.loads(stats_file.read_text(encoding="utf-8"))
    else:
        print("ACCESS_TOKEN ausente e sem stats.json: usando zeros")
        stats = dict(repos=0, contributed=0, stars=0, followers=0, commits=0, loc_add=0, loc_del=0)
    print(json.dumps(stats, indent=2))

    tz = timezone(timedelta(hours=cfg.get("timezone_offset_hours", 0)))
    today = datetime.now(tz).date()
    text_lines = build_lines(cfg, stats, today)

    for theme in ("dark", "light"):
        art = (HERE / f"ascii_{theme}.txt").read_text(encoding="utf-8").rstrip("\n").split("\n")
        (HERE / f"{theme}_mode.svg").write_text(render_svg(theme, art, text_lines), encoding="utf-8")
        print(f"OK -> card/{theme}_mode.svg")
    return 0


if __name__ == "__main__":
    sys.exit(main())
