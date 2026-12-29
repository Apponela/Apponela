"""Generate responsive repository links and the public contribution graph."""

import datetime
import re
import textwrap
from html import escape


CAPTIONS = {
    'portfolio-site': 'WebGL sculptures and a scroll-driven gallery.',
    'miette': 'A café menu with a persistent cart.',
    'rml-landing': 'A bilingual site for the RML launcher.',
    'Apponela': 'Scripts and artwork for this profile.',
}


def card_svg(repo, compact=False):
    name = repo['name']
    title_length = 16 if compact else 24
    heading = name if len(name) <= title_length else name[:title_length - 1] + '…'
    caption = CAPTIONS.get(name) or ' '.join((repo.get('description') or '').split())
    lines = textwrap.wrap(caption, width=23 if compact else 46, max_lines=2, placeholder='…')
    language = repo.get('language') or 'Other'
    stars = str(repo['stargazers_count'])
    width, height = (192, 121) if compact else (422, 108)
    margin = 4 if compact else 9
    left, right = margin + 1, width - margin - 1
    x = left + (13 if compact else 21)
    y = height - 20
    body_x = x if compact else x + 31
    body_y = 53 if compact else (52 if len(lines) > 1 else 58)
    body = ''.join(f'<text x="{body_x}" y="{body_y + i * 17}">{escape(line)}</text>'
                   for i, line in enumerate(lines))
    cube = '' if compact else f'''<path transform="translate({x} 19)" stroke="#ced1ec" fill="none"
      stroke-width="1.35" stroke-linejoin="round" d="M9 0l9 5v10l-9 5-9-5V5Zm0 20V10L0 5m9 5 9-5"/>'''
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img">
<title>{escape(name)}</title><desc>{escape(caption)}</desc>
<rect x="{left}" y="1" width="{right-left}" height="{height-2}" rx="9" stroke="#636782" fill="#07080e"/>
<path d="M{right-21} 1l-19 19" stroke="#464b66"/>
{cube}
<g font-family="-apple-system,BlinkMacSystemFont,'Segoe UI',Arial,sans-serif">
  <text x="{body_x}" y="{31 if compact else 35}" fill="#eef0ff" font-size="{16 if compact else 18}" font-weight="600">{escape(heading)}</text>
  <g font-size="{13 if compact else 14.5}" fill="#b6bbd4">{body}</g>
  <circle cx="{x+5}" cy="{y-4}" r="4.5" fill="#899ef7"/>
  <text x="{x+17}" y="{y}" font-size="13" fill="#c3c9e4">{escape(language)}</text>
  <path transform="translate({right-32-len(stars)*8} {y-5})" d="M0-7.5L2.3-2.4 7.6-2 3.6 1.7 4.7 7 0 4.3-4.7 7-3.6 1.7-7.6-2-2.3-2.4Z" fill="none" stroke="#bdc4df" stroke-width="1.25" stroke-linejoin="round"/>
  <text x="{right-17}" y="{y}" fill="#c3c9e4" font-size="13" text-anchor="end">{stars}</text>
</g>
</svg>
'''


def update_projects(root, repos):
    readme = root / 'README.md'
    before, start, rest = readme.read_text(encoding='utf-8').partition('<!-- projects:start -->')
    previous, end, after = rest.partition('<!-- projects:end -->')
    if not start or not end:
        raise ValueError('Missing README project markers')
    directory = root / 'assets' / 'projects'
    directory.mkdir(exist_ok=True)
    stale = set(re.findall(r'assets/projects/([A-Za-z0-9_.-]+-(?:wide|compact)\.svg)"', previous))
    links = []
    active = [r for r in repos if not r.get('archived') and not r.get('disabled')]
    active.sort(key=lambda r: r.get('pushed_at') or '', reverse=True)
    active.sort(key=lambda r: r['name'].casefold() == r['full_name'].split('/')[0].casefold())
    for repo in active:
        name = repo['name']
        if not re.fullmatch(r'[A-Za-z0-9_.-]+', name):
            raise ValueError('Invalid repository name')
        for size in ('wide', 'compact'):
            path = directory / f'{name}-{size}.svg'
            path.write_text(card_svg(repo, compact=size == 'compact'), encoding='utf-8')
            stale.discard(path.name)
        caption = CAPTIONS.get(name) or repo.get('description') or ''
        label = escape(f'{name}: {caption}'.rstrip(': '))
        links.append(
            f'<a href="https://github.com/{escape(repo["full_name"])}"><picture>'
            f'<source media="(max-width: 920px)" srcset="assets/projects/{name}-compact.svg">'
            f'<img src="assets/projects/{name}-wide.svg" width="49%" alt="{label}"></picture></a>'
        )
    for filename in stale:
        (directory / filename).unlink(missing_ok=True)
    grid = '\n\n'.join(' '.join(links[i:i + 2]) for i in range(0, len(links), 2))
    readme.write_text(f'{before}{start}\n\n{grid}\n\n{end}{after}', encoding='utf-8')


def activity_svg(calendar):
    """Keep GitHub's public week boundaries and colour levels, including partial weeks."""
    palette = {'NONE': '#171927', 'FIRST_QUARTILE': '#3f508d', 'SECOND_QUARTILE': '#586cc2',
               'THIRD_QUARTILE': '#839aff', 'FOURTH_QUARTILE': '#bdcaff'}
    weeks = calendar['weeks']
    cells = []
    for column, week in enumerate(weeks):
        x = 414 - (len(weeks)-1)*7 + column*14
        for day in week['contributionDays']:
            row = (datetime.date.fromisoformat(day['date']).weekday() + 1) % 7
            level = day.get('contributionLevel', 'NONE')
            cells.append(f'<use href="#day" x="{x}" y="{22+row*14}" fill="{palette[level]}"/>')
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="828" height="128" viewBox="0 0 828 128" role="img">
<title>{calendar['totalContributions']} GitHub contributions in the last year</title>
<defs><rect id="day" width="11" height="11" x="-5.5" y="-5.5" rx="2"/></defs>
<path d="M10 1H817L827 11V117L817 127H11L1 117V10Z" stroke="#666b89" fill="#07080e"/>
<path d="M17 22h12m-6-6v12m776-6h12m-6-6v12" stroke="#9da3cd"/>
{''.join(cells)}
</svg>
'''
