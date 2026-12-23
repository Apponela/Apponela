"""Build the linked, theme-aware repository cards in the profile README."""

import re
import textwrap
from html import escape


COLORS = {
    # Background, heading, description, button, badge, accent
    "dark": ("#17181a", "#f4f4f5", "#abb1ba", "#242629", "#34235e", "#c4b5fd"),
    "light": ("#edf1f3", "#15181c", "#525e69", "#dfe6ec", "#dccfff", "#6d28d9"),
}


def card_svg(repo, theme):
    bg, fg, muted, button, badge, accent = COLORS[theme]
    name = repo["name"]
    heading = name if len(name) <= 24 else name[:23] + "…"
    description = " ".join((repo.get("description") or "").split())
    lines = textwrap.wrap(description, width=44, max_lines=2, placeholder="…")
    body = "".join(
        f'<text x="24" y="{141 + i * 19}">{escape(line)}</text>'
        for i, line in enumerate(lines)
    )
    language = repo.get("language") or "Other"
    width = 26 + 8 * len(language)
    stars = str(repo["stargazers_count"])
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="414" height="234" viewBox="0 0 414 234" role="img">
<title>{escape(name)}</title><desc>{escape(description)}</desc>
<style>
text {{font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif}}
@media (prefers-reduced-motion: no-preference) {{
  .seal {{transform-origin:52px 52px; animation:spin 26s linear infinite reverse}}
  @keyframes spin {{to {{transform:rotate(360deg)}}}}
}}
</style>
<rect width="414" height="234" rx="27" fill="{bg}"/>
<path class="seal" fill="{badge}" d="M52 22l6 6 9-2 3 8 8 3-2 9 6 6-6 6 2 9-8 3-3 8-9-2-6 6-6-6-9 2-3-8-8-3 2-9-6-6 6-6-2-9 8-3 3-8 9 2Z"/>
<path fill="{accent}" d="M52 38l12 7v14l-12 7-12-7V45Z"/>
<path d="M52 66V52L40 45M52 52l12-7" stroke="{badge}" stroke-width="2" fill="none"/>
<circle cx="374" cy="40" r="18" fill="{button}"/>
<path d="M368 46l12-12m-9 0h9v9" stroke="{fg}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" fill="none"/>
<clipPath id="copy"><rect x="22" y="86" width="370" height="88"/></clipPath>
<g clip-path="url(#copy)">
<text x="24" y="116" font-size="23" font-weight="700" fill="{fg}">{escape(heading)}</text>
<g font-size="14.5" fill="{muted}">{body}</g>
</g>
<rect x="24" y="186" width="{width}" height="28" rx="11" fill="{badge}"/>
<text x="{24 + width / 2:g}" y="205" text-anchor="middle" font-size="13.5" font-weight="600" fill="{accent}">{escape(language)}</text>
<path transform="translate({378 - len(stars) * 9} 200)" d="M0-9L2.6-3 9-2.5 4 2 5.5 8 0 5-5.5 8-4 2-9-2.5-2.6-3Z" fill="{accent}"/>
<text x="390" y="205" text-anchor="end" font-size="14" font-weight="600" fill="{fg}">{stars}</text>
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
    stale = set(re.findall(r'assets/projects/([A-Za-z0-9_.-]+-(?:dark|light)\.svg)"', previous))
    links = []
    # The stats bot pushes to the profile itself. Keep it after actual projects.
    active = [r for r in repos if not r.get("archived") and not r.get("disabled")]
    active.sort(key=lambda r: r.get("pushed_at") or "", reverse=True)
    active.sort(key=lambda r: r["name"].casefold() == r["full_name"].split("/")[0].casefold())
    for repo in active:
        name = repo["name"]
        if not re.fullmatch(r"[A-Za-z0-9_.-]+", name):
            raise ValueError("Invalid repository name")
        for theme in COLORS:
            path = directory / f"{name}-{theme}.svg"
            path.write_text(card_svg(repo, theme), encoding="utf-8")
            stale.discard(path.name)
        links.append(
            f'<a href="https://github.com/{escape(repo["full_name"])}"><picture>'
            f'<source media="(prefers-color-scheme: dark)" srcset="assets/projects/{name}-dark.svg">'
            f'<img src="assets/projects/{name}-light.svg" width="49%" alt="{name}"></picture></a>'
        )

    for filename in stale:
        (directory / filename).unlink(missing_ok=True)
    grid = "\n\n".join(" ".join(links[i:i + 2]) for i in range(0, len(links), 2))
    readme.write_text(f"{before}{start}\n\n{grid}\n\n{end}{after}", encoding="utf-8")
