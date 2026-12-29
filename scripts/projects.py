"""Build the linked, theme-aware repository cards in the profile README."""

import hashlib
import re
import textwrap
from html import escape
from pathlib import Path


COLORS = {
    # Background, heading, description, button, badge, accent
    "dark": ("#242529", "#f0eff5", "#c1c2cd", "#313237", "#443270", "#c4b5fd"),
    "light": ("#edf1f3", "#15181c", "#525e69", "#dfe6ec", "#dccfff", "#6d28d9"),
}

# Keep the profile's Manrope subset embedded: GitHub renders each SVG in isolation.
STACK = Path(__file__).resolve().parents[1] / 'assets' / 'stack-dark.svg'
FONT = next((line for line in STACK.read_text().splitlines() if line.startswith('@font-face')), '')

CAPTIONS = {
    'portfolio-site': 'Interactive WebGL portfolio',
    'miette': 'Café menu and shopping cart',
    'rml-landing': 'Website for Rust Minecraft Launcher',
    'Apponela': 'GitHub profile and activity cards',
}

ICONS = {
    'portfolio-site': '<circle r="10"/><ellipse rx="4.5" ry="10"/><path d="M-10 0h20M-8-6H8M-8 6H8"/>',
    'miette': '<path d="M-9-4H6v5a7 7 0 0 1-7 7h-1a7 7 0 0 1-7-7ZM6-3h2a3 3 0 0 1 0 6H6M-5-10v2m4-2v2m4-2v2M-10 11H8"/>',
    'Apponela': '<circle cy="-5" r="4.5"/><path d="M-9 9a9 8 0 0 1 18 0Z"/>',
}
CUBE = '<path d="M0-11 10-5V6L0 11-10 6V-5ZM0 11V0L-10-5M0 0l10-5"/>'


def card_svg(repo, theme, compact=False):
    bg, fg, muted, button, badge, accent = COLORS[theme]
    name = repo["name"]
    limit = 15 if compact else 24
    heading = name if len(name) <= limit else name[:limit - 1] + "…"
    description = CAPTIONS.get(name) or " ".join((repo.get("description") or "").split())
    lines = textwrap.wrap(description, width=21 if compact else 44, max_lines=2, placeholder="…")
    w, h, pad = (192, 164, 16) if compact else (414, 234, 24)
    baseline, line_height = (94, 16) if compact else (141, 19)
    body = "".join(
        f'<text x="{pad}" y="{baseline + i * line_height}">{escape(line)}</text>'
        for i, line in enumerate(lines)
    )
    language = repo.get("language") or "Other"
    width = 28 + 7 * len(language)
    stars = str(repo["stargazers_count"])
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img">
<title>{escape(name)}</title><desc>{escape(description)}</desc>
<style>
{FONT}
text {{font-family: P, -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif}}
@media (prefers-reduced-motion: no-preference) {{
  .seal {{transform-origin:52px 52px; animation:spin 26s linear infinite reverse}}
  @keyframes spin {{to {{transform:rotate(360deg)}}}}
}}
</style>
<rect width="{w}" height="{h}" rx="{18 if compact else 28}" fill="{bg}"/>
<g transform="scale({.64 if compact else 1})">
<path class="seal" fill="{badge}" d="M46 25Q52 18 58 25Q61 28 67 27Q77 26 77 37Q76 43 79 46Q86 52 79 58Q76 61 77 67Q78 77 67 77Q61 76 58 79Q52 86 46 79Q43 76 37 77Q26 78 27 67Q28 61 25 58Q18 52 25 46Q28 43 27 37Q26 26 37 27Q43 28 46 25Z"/>
<g transform="translate(52 52)" fill="none" stroke="{accent}" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">{ICONS.get(name, CUBE)}</g>
</g>
<g transform="translate({w} 0) scale({.72 if compact else 1}) translate(-414 0)">
<circle cx="374" cy="40" r="18" fill="{button}"/>
<path d="M369 45l10-10m-9 0h9v9" stroke="{muted}" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" fill="none"/>
</g>
<clipPath id="copy"><rect x="{pad-2}" y="{55 if compact else 86}" width="{w-2*pad+4}" height="{65 if compact else 88}"/></clipPath>
<g clip-path="url(#copy)">
<text x="{pad}" y="{74 if compact else 116}" font-size="{17 if compact else 22}" font-weight="800" fill="{fg}">{escape(heading)}</text>
<g font-size="{13 if compact else 14.5}" font-weight="500" fill="{muted}">{body}</g>
</g>
<g transform="translate({pad} {h - (27 if compact else 34)})">
<rect y="-14" width="{width}" height="28" rx="9" fill="{badge}"/>
<text x="{width / 2:g}" y="5" text-anchor="middle" font-size="13" font-weight="600" fill="{accent}">{escape(language)}</text>
<path transform="translate({w - 2*pad - 12 - len(stars) * 9} 0) scale(.86)" d="M0-9L2.6-3 9-2.5 4 2 5.5 8 0 5-5.5 8-4 2-9-2.5-2.6-3Z" fill="{accent}"/>
<text x="{w-2*pad}" y="5" text-anchor="end" font-size="14" font-weight="600" fill="{muted}">{stars}</text>
</g>
</svg>
'''


def update_projects(root, repos):
    readme = root / "README.md"
    before, start, rest = readme.read_text(encoding="utf-8").partition("<!-- projects:start -->")
    previous, end, after = rest.partition("<!-- projects:end -->")
    if not start or not end:
        raise ValueError("Missing README project markers")

    directory = root / "assets" / "projects"
    directory.mkdir(exist_ok=True)
    stale = set(re.findall(
        r'assets/projects/([A-Za-z0-9_.-]+-(?:dark|light)(?:-compact)?(?:-[0-9a-f]{16})?\.svg)"', previous
    ))
    links = []
    # The stats bot pushes to the profile itself. Keep it after actual projects.
    active = [r for r in repos if not r.get("archived") and not r.get("disabled")]
    active.sort(key=lambda r: r.get("pushed_at") or "", reverse=True)
    active.sort(key=lambda r: r["name"].casefold() == r["full_name"].split("/")[0].casefold())
    for repo in active:
        name = repo["name"]
        if not re.fullmatch(r"[A-Za-z0-9_.-]+", name):
            raise ValueError("Invalid repository name")
        files = {}
        for theme in COLORS:
            for size in ('', '-compact'):
                data = card_svg(repo, theme, compact=bool(size)).encode('utf-8')
                # GitHub caches raw SVG URLs even after the branch has advanced.
                version = hashlib.sha256(data).hexdigest()[:16]
                path = directory / f"{name}-{theme}{size}-{version}.svg"
                path.write_bytes(data)
                files[theme + size] = f'assets/projects/{path.name}'
                stale.discard(path.name)
        links.append(
            f'<a href="https://github.com/{escape(repo["full_name"])}"><picture>'
            f'<source media="(max-width: 920px) and (prefers-color-scheme: dark)" srcset="{files["dark-compact"]}">'
            f'<source media="(max-width: 920px) and (prefers-color-scheme: light)" srcset="{files["light-compact"]}">'
            f'<source media="(prefers-color-scheme: dark)" srcset="{files["dark"]}">'
            f'<img src="{files["light"]}" width="49%" alt="{name}"></picture></a>'
        )

    for filename in stale:
        (directory / filename).unlink(missing_ok=True)
    grid = "\n\n".join(" ".join(links[i:i + 2]) for i in range(0, len(links), 2))
    readme.write_text(f"{before}{start}\n\n{grid}\n\n{end}{after}", encoding="utf-8")
