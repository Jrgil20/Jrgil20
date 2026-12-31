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
    """Porcentaje por bytes en los repositorios activos; lo que no entra en el top va a «Otros»."""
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
        result.append(("Otros", rest, "#6e7681"))
    return result


def thousands(number):
    return f"{number:,}".replace(",", ".")


def stats_panel(contributions, repos):
    active = sum(not repo["isArchived"] and not repo["isFork"] for repo in repos)
    rows = [
        ("Contribuciones", contributions["contributionCalendar"]["totalContributions"]),
        ("Commits", contributions["totalCommitContributions"]),
        ("Pull requests", contributions["totalPullRequestContributions"]),
        ("Repositorios públicos activos", active),
    ]
    parts = ['<text class="t" y="14">Último año en GitHub</text>']
    for i, (label, value) in enumerate(rows):
        top = 48 + i * 27
        parts.append(f'<text y="{top}">{escape(label)}</text>')
        parts.append(f'<text class="n" x="372" y="{top}" text-anchor="end">{thousands(value)}</text>')
    return "\n".join(parts)


def languages_panel(languages):
    parts = [
        '<text class="t" y="14">Lenguajes</text>',
        '<clipPath id="b"><rect y="30" width="372" height="10" rx="5"/></clipPath>',
        '<g clip-path="url(#b)">',
    ]
    x = 0.0
    for _, share, color in languages:
        width = 372 * share / 100
        parts.append(f'<rect x="{x:.2f}" y="30" width="{width + 0.5:.2f}" height="10" fill="{escape(color)}"/>')
        x += width
    parts.append("</g>")
    for i, (name, share, color) in enumerate(languages):
        left, top = (i % 2) * 196, 66 + (i // 2) * 24
        percent = f"{share:.1f}".replace(".", ",")
        parts.append(f'<circle cx="{left + 5}" cy="{top - 5}" r="5" fill="{escape(color)}"/>')
        parts.append(f'<text x="{left + 18}" y="{top}">{escape(name)} {percent} %</text>')
    return "\n".join(parts)


def card(stats, languages, today, stacked):
    """Un solo panel: lado a lado en escritorio, apilado en el teléfono."""
    width, height = (420, 400) if stacked else (840, 204)
    second = "translate(24 196)" if stacked else "translate(444 24)"
    footer = f"Actualizado el {today} · Lenguajes: repositorios activos, sin HTML, CSS ni cuadernos"
    lines = footer.split(" · ") if stacked else [footer]
    foot = "\n".join(
        f'<text class="f" x="24" y="{height - 18 - 15 * (len(lines) - 1 - i)}">{escape(line)}</text>'
        for i, line in enumerate(lines)
    )
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-label="Actividad y lenguajes de {USER} en GitHub">
<style>{STYLE}</style>
<rect class="c" x=".5" y=".5" width="{width - 1}" height="{height - 1}" rx="8"/>
<g transform="translate(24 24)">
{stats}
</g>
<g transform="{second}">
{languages}
</g>
{foot}
</svg>
"""


def main():
    token = os.environ.get("GITHUB_TOKEN")
    if not token:
        sys.exit("Falta GITHUB_TOKEN")
    contributions, repos = load(token)
    today = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=-4))).strftime("%d/%m/%Y")
    panels = stats_panel(contributions, repos), languages_panel(top_languages(repos))
    # Se arman las dos antes de escribir: o se actualizan juntas o ninguna.
    cards = {
        "stats.svg": card(*panels, today, stacked=False),
        "stats-mobile.svg": card(*panels, today, stacked=True),
    }
    OUT.mkdir(exist_ok=True)
    for name, svg in cards.items():
        (OUT / name).write_text(svg, encoding="utf-8")


if __name__ == "__main__":
    main()
