"""Actualiza assets/stats.svg y assets/stats-mobile.svg con datos públicos de GitHub.

El diseño está en scripts/plantillas y se hizo una vez con https://github.com/Jrgil20/animated-readme-kit.
Aquí solo se rellenan los {{huecos}}: cifras, fecha, bloques de la ciudad y lenguajes.
Si algo falla, termina con error y no toca las imágenes: el README sigue mostrando las de la semana anterior.
"""

import datetime
import html
import json
import os
import pathlib
import re
import sys
import urllib.request
import xml.etree.ElementTree as ElementTree

USER = "Jrgil20"
TEMPLATES = pathlib.Path(__file__).resolve().parent / "plantillas"
OUT = pathlib.Path(__file__).resolve().parent.parent / "assets"
# Marcado, estilos y cuadernos inflan los bytes sin decir en qué se programa.
IGNORED = {"HTML", "CSS", "SCSS", "Jupyter Notebook"}
# Forks de hackathon o en equipo con trabajo propio sustancial. El resto de los forks no cuenta.
OWN_FORKS = {"mus3o", "live-presenter", "Root", "stack-up"}
TOP = 6
# GitHub da a Python un azul casi igual al de TypeScript y en la barra se confunden.
COLORS = {"Python": "#f0883e"}
OTHER = {"es": "Otros", "en": "Other"}
CARDS = {"stats.svg": {"width": 840, "margin": 44, "bar": 306, "columns": 4}, "stats-mobile.svg": {"width": 420, "margin": 26, "bar": 481.5, "columns": 2}}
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
                colors[name] = COLORS.get(name) or edge["node"]["color"] or "#8b949e"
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


def blocks(weeks):
    """Un bloque por semana, con altura proporcional a sus contribuciones.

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
    parts = []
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
    return "".join(parts)


def bar(languages, width, margin, bar, **_):
    parts, at, inner = [], margin, width - 2 * margin
    for _, share, color in languages:
        parts.append(f'<rect x="{at:.1f}" y="{bar:g}" width="{max(inner * share / 100, 0.5):.1f}" height="5" fill="{color}"/>')
        at += inner * share / 100
    return "\n".join(parts)


def legend(languages, lang, width, margin, bar, columns):
    parts = []
    for i, (name, share, color) in enumerate(languages):
        x, y = margin + i % columns * (width - 2 * margin) / columns, bar + 25 + i // columns * 20
        text = html.escape(name or OTHER[lang]) + f' {written(share, lang, 1)}{" %" if lang == "es" else "%"}'
        parts.append(f'<circle cx="{x + 4:.1f}" cy="{y - 4:g}" r="4" fill="{color}"/><text x="{x + 14:g}" y="{y:g}" font-size="12" fill="#98a2b3">{text}</text>')
    return "\n".join(parts)


def year(contributions):
    """Contribuciones de las últimas 52 semanas, de la más antigua a la actual."""
    weeks = [sum(day["contributionCount"] for day in week["contributionDays"]) for week in contributions["contributionCalendar"]["weeks"]]
    size = ROWS * COLUMNS
    return ([0] * size + weeks)[-size:]


def fill(name, contributions, repos, today):
    languages, layout = top_languages(repos), CARDS[name]
    values = {
        "weeks": blocks(year(contributions)),
        "repos": sum(not repo["isArchived"] and not repo["isFork"] for repo in repos),
        "bar": bar(languages, **layout),
        # La fecha va cifra a cifra porque se escribe sola, letra a letra.
        **dict(zip(("d1", "d2", "m1", "m2", "y1", "y2", "y3", "y4"), f"{today:%d%m%Y}")),
    }
    for lang in OTHER:
        values[f"total_{lang}"] = written(contributions["contributionCalendar"]["totalContributions"], lang)
        values[f"commits_{lang}"] = written(contributions["totalCommitContributions"], lang)
        values[f"pulls_{lang}"] = written(contributions["totalPullRequestContributions"], lang)
        values[f"legend_{lang}"] = legend(languages, lang, **layout)
    # Un hueco desconocido o un SVG mal formado detienen todo antes de escribir.
    svg = re.sub(r"{{(\w+)}}", lambda gap: str(values[gap[1]]), (TEMPLATES / name).read_text(encoding="utf-8"))
    ElementTree.fromstring(svg)
    return svg


def main():
    token = os.environ.get("GITHUB_TOKEN")
    if not token:
        sys.exit("Falta GITHUB_TOKEN")
    contributions, repos = load(token)
    today = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=-4)))
    # Se arman las dos antes de escribir: o se actualizan juntas o ninguna.
    cards = {name: fill(name, contributions, repos, today) for name in CARDS}
    OUT.mkdir(exist_ok=True)
    for name, svg in cards.items():
        (OUT / name).write_text(svg, encoding="utf-8")


if __name__ == "__main__":
    main()
