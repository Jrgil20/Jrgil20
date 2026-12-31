"""Genera assets/stats.svg y assets/stats-mobile.svg con datos públicos de GitHub.

Solo biblioteca estándar. Si la API falla, termina con error y no toca las imágenes:
el README sigue mostrando las de la semana anterior.
"""

import datetime
import json
import os
import pathlib
import sys
import urllib.request
from html import escape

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
        "year": "Último año en GitHub", "contributions": "Contribuciones", "repos": "Repositorios públicos activos", "languages": "Lenguajes",
        "other": "Otros", "footer": "Actualizado el {:%d/%m/%Y} · Lenguajes: repositorios activos, sin HTML, CSS ni cuadernos",
    },
    "en": {
        "year": "Past year on GitHub", "contributions": "Contributions", "repos": "Active public repositories", "languages": "Languages",
        "other": "Other", "footer": "Updated {:%Y-%m-%d} · Languages: active repositories, excluding HTML, CSS and notebooks",
    },
}
# Oscuro de base, por si el visor no entiende la consulta; en claro cambian solo los colores.
STYLE = (
    "text{font-family:'Segoe UI',Ubuntu,Helvetica,Arial,sans-serif;font-size:14px;fill:#e6edf3}"
    ".t{font-size:17px;font-weight:600;fill:#b392f0}.n{font-weight:600}.f{font-size:11px;fill:#8b949e}.c{fill:#0d1117}"
    "@media (prefers-color-scheme:light){text{fill:#1f2328}.t{fill:#6f42c1}.f{fill:#59636e}.c{fill:#fff;stroke:#d1d9e0}}"
)

QUERY = """
query($login: String!, $after: String) {
  user(login: $login) {
    contributionsCollection {
      totalCommitContributions
      totalPullRequestContributions
      totalPullRequestReviewContributions
      contributionCalendar { totalContributions }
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


def stats_panel(contributions, repos, lang):
    words = TEXTS[lang]
    active = sum(not repo["isArchived"] and not repo["isFork"] for repo in repos)
    rows = [
        (words["contributions"], contributions["contributionCalendar"]["totalContributions"]),
        ("Commits", contributions["totalCommitContributions"]),
        ("Pull requests", contributions["totalPullRequestContributions"]),
        (words["repos"], active),
    ]
    parts = [f'<text class="t" y="14">{words["year"]}</text>']
    for i, (label, value) in enumerate(rows):
        top = 48 + i * 27
        parts.append(f'<text y="{top}">{escape(label)}</text>')
        parts.append(f'<text class="n" x="372" y="{top}" text-anchor="end">{written(value, lang)}</text>')
    return "\n".join(parts)


def languages_panel(languages, lang):
    parts = [
        f'<text class="t" y="14">{TEXTS[lang]["languages"]}</text>',
        f'<clipPath id="b-{lang}"><rect y="30" width="372" height="10" rx="5"/></clipPath>',
        f'<g clip-path="url(#b-{lang})">',
    ]
    x = 0.0
    for _, share, color in languages:
        width = 372 * share / 100
        parts.append(f'<rect x="{x:.2f}" y="30" width="{width + 0.5:.2f}" height="10" fill="{escape(color)}"/>')
        x += width
    parts.append("</g>")
    for i, (name, share, color) in enumerate(languages):
        left, top = (i % 2) * 196, 66 + (i // 2) * 24
        percent = written(share, lang, 1) + (" %" if lang == "es" else "%")
        parts.append(f'<circle cx="{left + 5}" cy="{top - 5}" r="5" fill="{escape(color)}"/>')
        parts.append(f'<text x="{left + 18}" y="{top}">{escape(name or TEXTS[lang]["other"])} {percent}</text>')
    return "\n".join(parts)


def content(stats, languages, today, lang, stacked):
    """Un solo panel: lado a lado en escritorio, apilado en el teléfono."""
    height = 400 if stacked else 204
    second = "translate(24 196)" if stacked else "translate(444 24)"
    footer = TEXTS[lang]["footer"].format(today)
    lines = footer.split(" · ") if stacked else [footer]
    foot = "\n".join(
        f'<text class="f" x="24" y="{height - 18 - 15 * (len(lines) - 1 - i)}">{escape(line)}</text>'
        for i, line in enumerate(lines)
    )
    return f'<g transform="translate(24 24)">\n{stats}\n</g>\n<g transform="{second}">\n{languages}\n</g>\n{foot}'


def card(contributions, repos, today, stacked):
    width, height = (420, 400) if stacked else (840, 204)
    languages = top_languages(repos)
    drawn = {lang: content(stats_panel(contributions, repos, lang), languages_panel(languages, lang), today, lang, stacked) for lang in TEXTS}
    options = [f'<g systemLanguage="{lang}">\n{body}\n</g>' for lang, body in drawn.items()]
    # Con otro idioma, o si el visor no entiende la condición, queda el del README.
    options.append(f"<g>\n{drawn['es']}\n</g>")
    body = "\n".join(options)
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-label="Actividad y lenguajes de {USER} en GitHub">
<style>{STYLE}</style>
<rect class="c" x=".5" y=".5" width="{width - 1}" height="{height - 1}" rx="8"/>
<switch>
{body}
</switch>
</svg>
"""


def main():
    token = os.environ.get("GITHUB_TOKEN")
    if not token:
        sys.exit("Falta GITHUB_TOKEN")
    contributions, repos = load(token)
    today = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=-4)))
    # Se arman las dos antes de escribir: o se actualizan juntas o ninguna.
    cards = {
        "stats.svg": card(contributions, repos, today, stacked=False),
        "stats-mobile.svg": card(contributions, repos, today, stacked=True),
    }
    OUT.mkdir(exist_ok=True)
    for name, svg in cards.items():
        (OUT / name).write_text(svg, encoding="utf-8")


if __name__ == "__main__":
    main()
