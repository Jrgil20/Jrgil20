"""Genera assets/stats.svg y assets/stats-mobile.svg con datos públicos de GitHub.

Dibuja con las piezas de https://github.com/Jrgil20/animated-readme-kit, que debe estar en PYTHONPATH.
Si la API o el kit fallan, termina con error y no toca las imágenes: el README sigue mostrando las de la semana anterior.
"""

import datetime
import json
import os
import pathlib
import sys
import urllib.request

from readme_kit.scenes import INK, MUTED, DIM, NARROW, PALETTE, RISE, WIDE, compose, document, label, place_art, renamed, typing
from readme_kit.verify import check_art, check_files

USER = "Jrgil20"
OUT = pathlib.Path(__file__).resolve().parent.parent / "assets"
# Marcado, estilos y cuadernos inflan los bytes sin decir en qué se programa.
IGNORED = {"HTML", "CSS", "SCSS", "Jupyter Notebook"}
# Forks de hackathon o en equipo con trabajo propio sustancial. El resto de los forks no cuenta.
OWN_FORKS = {"mus3o", "live-presenter", "Root", "stack-up"}
TOP = 6
# El navegador de quien mira elige el idioma. El español va delante: Chrome muestra el primero que la persona entienda.
TEXTS = {
    "es": {
        "badge": "Último año en GitHub · {:%d/%m/%Y}", "contributions": "contribuciones, semana a semana", "repos": "Repos públicos",
        "other": "Otros", "notes": ["Cada bloque es una semana; la más reciente, en verde", "Lenguajes de repositorios activos, sin HTML, CSS ni cuadernos"],
    },
    "en": {
        "badge": "Past year on GitHub · {:%Y-%m-%d}", "contributions": "contributions, week by week", "repos": "Public repos",
        "other": "Other", "notes": ["Each block is one week; the latest is green", "Languages from active repositories, excluding HTML, CSS and notebooks"],
    },
}
ACCENT = PALETTE["violet"]
ROWS, COLUMNS = 4, 13  # 52 semanas: cada fila es un trimestre

QUERY = """
query($login: String!, $after: String) {
  user(login: $login) {
    contributionsCollection {
      totalCommitContributions
      totalPullRequestContributions
      totalPullRequestReviewContributions
      contributionCalendar { totalContributions weeks { contributionDays { contributionCount } } }
    }
    repositories(first: 100, after: $after, ownerAffiliations: OWNER, privacy: PUBLIC) {
      pageInfo { hasNextPage endCursor }
      nodes {
        name
        isFork
        isArchived
        languages(first: 20, orderBy: {field: SIZE, direction: DESC}) {
          edges { size node { name color } }
        }
      }
    }
  }
}
"""


def fetch(token, after=None):
    body = json.dumps({"query": QUERY, "variables": {"login": USER, "after": after}}).encode()
    request = urllib.request.Request(
        "https://api.github.com/graphql",
        data=body,
        headers={"Authorization": f"Bearer {token}", "User-Agent": f"{USER}-stats"},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        payload = json.load(response)
    if payload.get("errors") or not (payload.get("data") or {}).get("user"):
        raise RuntimeError(f"Respuesta inválida de GitHub: {payload.get('errors')}")
    return payload["data"]["user"]


def load(token):
    user = fetch(token)
    repos = list(user["repositories"]["nodes"])
    page = user["repositories"]["pageInfo"]
    while page["hasNextPage"]:
        more = fetch(token, page["endCursor"])["repositories"]
        repos += more["nodes"]
        page = more["pageInfo"]
    return user["contributionsCollection"], repos


def top_languages(repos):
    """Porcentaje por bytes en los repositorios activos; lo que no entra en el top va aparte, sin nombre."""
    sizes, colors = {}, {}
    for repo in repos:
        if repo["isArchived"] or (repo["isFork"] and repo["name"] not in OWN_FORKS):
            continue
        for edge in repo["languages"]["edges"]:
            name = edge["node"]["name"]
            if name not in IGNORED:
                sizes[name] = sizes.get(name, 0) + edge["size"]
                colors[name] = edge["node"]["color"] or "#8b949e"
    total = sum(sizes.values())
    if not total:
        raise RuntimeError("GitHub no devolvió lenguajes")
    ranked = sorted(sizes.items(), key=lambda item: (-item[1], item[0]))
    result = [(name, 100 * size / total, colors[name]) for name, size in ranked[:TOP]]
    rest = 100 - sum(share for _, share, _ in result)
    if rest >= 0.05:
        result.append((None, rest, "#6e7681"))
    return result


def written(number, lang, decimals=0):
    text = f"{number:,.{decimals}f}"
    return text if lang == "en" else text.translate(str.maketrans(",.", ".,"))


def city(weeks):
    """La ilustración: un bloque por semana, con altura proporcional a sus contribuciones.

    El trimestre más reciente va al fondo. Así los bloques altos no tapan a los demás.
    """
    side, inset, start = 22, 2.6, 67
    most = max(weeks) or 1
    place = lambda i: (i % COLUMNS, ROWS - 1 - i // COLUMNS)
    # La escala es una sola para todos: la mayor con la que ningún bloque se sale por arriba.
    tallest = min([118, *((start + sum(place(i)) * side / 2 - 8) * most / count for i, count in enumerate(weeks) if count)])
    point = lambda x, y, z=0: (181 - side * (COLUMNS - ROWS) / 2 * 0.866 + (x - y) * side * 0.866, start + (x + y) * side * 0.5 - z)
    shape = lambda points, fill, extra="": f'<polygon points="{" ".join(f"{x:.1f},{y:.1f}" for x, y in points)}" fill="{fill}"{extra}/>'

    def box(x0, y0, x1, y1, low, high, left, right, top):
        return (
            shape([point(x0, y1, low), point(x1, y1, low), point(x1, y1, high), point(x0, y1, high)], left)
            + shape([point(x1, y1, low), point(x1, y0, low), point(x1, y0, high), point(x1, y1, high)], right)
            + shape([point(x0, y0, high), point(x1, y0, high), point(x1, y1, high), point(x0, y1, high)], top)
        )

    # Tonos: izquierda, derecha y techo. De menos a más actividad.
    levels = [("#6d4fd0", "#523aa3", "#8f74e8"), ("#7f61e0", "#5f45b8", "#a78bfa"), ("#9478ee", "#6d4fd0", "#c4b1ff"), ("#a78bfa", "#7c5ce0", "#e0d6ff")]
    empty, latest = ("#aab2c0", "#98a2b3", "#c6cedb"), ("#3ecf8e", "#23895c", "#a9efcf")
    parts = [box(-0.35, -0.35, COLUMNS + 0.35, ROWS + 0.35, -8, 0, "#7d8696", "#5b6475", "#e4e9f1")]
    gap = inset / side
    for row in range(ROWS):
        for column in range(COLUMNS):
            i = (ROWS - 1 - row) * COLUMNS + column
            count = weeks[i]
            high = 2 + tallest * count / most
            tone = latest if i == len(weeks) - 1 else levels[min(3, int(4 * count / most))] if count else empty
            corners = column + gap, row + gap, column + 1 - gap, row + 1 - gap
            x0, y0, x1, y1 = corners
            roof = [point(x0, y0, high), point(x1, y0, high), point(x1, y1, high), point(x0, y1, high)]
            # Una luz recorre el año, de la primera semana a la última.
            parts.append(box(*corners, 0, high, *tone) + shape(roof, "#ffffff", f' class="art-glow" opacity="0" style="animation-delay:{i * 0.09:.2f}s"'))
    style = "@keyframes art-glow{0%,9%,100%{opacity:0}3%{opacity:.85}}.art-glow{animation:art-glow 8s ease-out infinite}"
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 360 270"><style>{style}</style>{"".join(parts)}</svg>'


def panel(contributions, repos, languages, today, lang, narrow):
    """Las piezas de la tarjeta en un idioma, con la misma composición que las portadas de proyectos."""
    words, w, pad = TEXTS[lang], *((NARROW, 26) if narrow else (WIDE, 44))
    inner, y = w - 2 * pad, 58 if narrow else 66
    badge, size = words["badge"].format(today), 13
    step = size * 0.62
    body = [
        f'<text class="key k{i}" x="{pad + i * step:.1f}" y="{y}" font-size="{size}" fill="{ACCENT}" font-family="Consolas,\'DejaVu Sans Mono\',Menlo,monospace">{ch}</text>'
        for i, ch in enumerate(badge) if ch != " "
    ]
    caret = f'x="{pad + len(badge) * step + 4:.1f}" y="{y - 11}" width="7" height="14" fill="{ACCENT}"/>'
    body.append(f'<g class="pen"><rect class="caret" {caret}<rect class="busy" {caret}</g>')
    y += 58
    body.append(label(pad, y, written(contributions["contributionCalendar"]["totalContributions"], lang), 44, INK, "rise", weight="700"))
    y += 30
    body.append(label(pad, y, words["contributions"], 19 if not narrow else 17, MUTED, "rise"))
    y += 46
    active = sum(not repo["isArchived"] and not repo["isFork"] for repo in repos)
    facts = [("Commits", contributions["totalCommitContributions"]), ("Pull requests", contributions["totalPullRequestContributions"]), (words["repos"], active)]
    for i, (name, value) in enumerate(facts):
        x = pad + i * 122
        body.append(f'<g class="rise" style="animation-delay:{300 + i * 160}ms">{label(x, y, written(value, lang), 22, INK, weight="700")}{label(x, y + 21, name, 13, MUTED)}</g>')
    top = y + 34 if narrow else 16
    picture = place_art(city(year(contributions)), w, top, 1 if narrow else 1.1)
    y = top + 270 * 0.85 + 26 if narrow else 306
    body.append('<g class="grow">')
    at = pad
    for _, share, color in languages:
        body.append(f'<rect x="{at:.1f}" y="{y:g}" width="{max(inner * share / 100, 0.5):.1f}" height="5" fill="{color}"/>')
        at += inner * share / 100
    body.append("</g>")
    columns = 2 if narrow else 4
    for i, (name, share, color) in enumerate(languages):
        x, line = pad + i % columns * inner / columns, y + 25 + i // columns * 20
        percent = written(share, lang, 1) + (" %" if lang == "es" else "%")
        body.append(f'<circle cx="{x + 4:.1f}" cy="{line - 4:g}" r="4" fill="{color}"/>' + label(x + 14, line, f'{name or words["other"]} {percent}', 12, MUTED))
    y += 25 + (len(languages) - 1) // columns * 20 + 26
    notes = words["notes"] if narrow else [". ".join(words["notes"])]
    for i, note in enumerate(notes):
        body.append(label(pad, y + i * 16, note, 11, DIM))
    style = (
        RISE + typing(badge, step) + "@keyframes caret{50%{opacity:0}}.caret{animation:caret 1.1s steps(1) infinite}"
        f"@keyframes grow{{from{{transform:scaleX(0)}}}}.grow{{transform-origin:{pad}px 0;animation:grow 1.4s .5s ease-out backwards}}"
    )
    title = f'{badge}: {facts_text(contributions, active, words, lang)}'
    return document(w, round(y + (len(notes) - 1) * 16 + 22), title, style, "\n".join(body), picture=picture).parts


def facts_text(contributions, active, words, lang):
    total = written(contributions["contributionCalendar"]["totalContributions"], lang)
    return (
        f'{total} {words["contributions"]}. Commits: {written(contributions["totalCommitContributions"], lang)}. '
        f'Pull requests: {written(contributions["totalPullRequestContributions"], lang)}. {words["repos"]}: {active}'
    )


def year(contributions):
    """Contribuciones de las últimas 52 semanas, de la más antigua a la actual."""
    weeks = [sum(day["contributionCount"] for day in week["contributionDays"]) for week in contributions["contributionCalendar"]["weeks"]]
    size = ROWS * COLUMNS
    return ([0] * size + weeks)[-size:]


def card(contributions, repos, today, narrow):
    languages = top_languages(repos)
    parts = {lang: panel(contributions, repos, languages, today, lang, narrow) for lang in TEXTS}
    return compose({lang: part if lang == "es" else renamed(part, f"-{lang}") for lang, part in parts.items()})


def main():
    token = os.environ.get("GITHUB_TOKEN")
    if not token:
        sys.exit("Falta GITHUB_TOKEN")
    contributions, repos = load(token)
    today = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=-4)))
    # Se arman las dos antes de escribir: o se actualizan juntas o ninguna.
    cards = {
        "stats.svg": card(contributions, repos, today, narrow=False),
        "stats-mobile.svg": card(contributions, repos, today, narrow=True),
    }
    check_art(city(year(contributions)))
    check_files(cards)
    OUT.mkdir(exist_ok=True)
    for name, svg in cards.items():
        (OUT / name).write_text(svg, encoding="utf-8")


if __name__ == "__main__":
    main()
