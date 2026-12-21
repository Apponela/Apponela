#!/usr/bin/env python3
"""Обновляет динамические числа в статичных SVG-карточках профиля:
звёзды AuraCases, Stars earned, число уникальных коммитов на публичных ветках за 24 часа,
Public repos, Followers, стрик и календарь последних 21 дней (календарь GitHub
за год + фактические коммиты всех публичных веток за последние 21 день).

Запускается локально (токен берётся из `gh auth token`) и каждые 15 минут
GitHub Action .github/workflows/update-stats.yml (токен — GITHUB_TOKEN).
Дизайн SVG не перерисовывается: правятся только числа и ячейки календаря.
"""

import datetime
import json
import os
import pathlib
import re
import subprocess
import sys
import urllib.parse
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
USER = "Apponela"
REPO = "AuraCases"

GRAPHQL = """
query {
  user(login: "Apponela") {
    contributionsCollection {
      contributionCalendar {
        totalContributions
        weeks { contributionDays { date contributionCount } }
      }
    }
  }
}
"""

THEMES = {
    "dark": {
        "empty": "#2e3036", "empty_text": "#c6cad4",
        "active": "#55407f", "active_text": "#c6cad4",
        "today": "#c4b5fd", "today_text": "#2e1065",
        "today_empty_text": "#c6cad4", "outline": "#c4b5fd",
    },
    "light": {
        "empty": "#dfe3e8", "empty_text": "#3a3f46",
        "active": "#c4b5fd", "active_text": "#3a3f46",
        "today": "#5b21b6", "today_text": "#ffffff",
        "today_empty_text": "#3a3f46", "outline": "#5b21b6",
    },
}

COL_X = [432.0, 487.1, 542.3, 597.4, 652.6, 707.7, 762.8]
LANG_LABEL = '<text class="fade" x="28" y="322"'


def get_token() -> str:
    for name in ("GITHUB_TOKEN", "GH_TOKEN"):
        if os.environ.get(name):
            return os.environ[name]
    try:
        out = subprocess.check_output(["gh", "auth", "token"], text=True).strip()
        if out:
            return out
    except Exception:
        pass
    raise SystemExit("Нет токена GitHub: задай GITHUB_TOKEN или залогинься через `gh auth login`")


TOKEN = get_token()


def api(path, method="GET", payload=None, authenticated=True):
    url = path if path.startswith("http") else "https://api.github.com" + path
    data = json.dumps(payload).encode() if payload else None
    headers = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "apponela-profile-stats",
    }
    if authenticated:
        headers["Authorization"] = f"Bearer {TOKEN}"
    req = urllib.request.Request(url, data=data, method=method, headers=headers)
    with urllib.request.urlopen(req, timeout=15) as res:
        return json.load(res)


def api_pages(path, api_call=api, authenticated=True):
    items = []
    page = 1
    while True:
        separator = "&" if "?" in path else "?"
        page_path = f"{path}{separator}per_page=100&page={page}"
        batch = api_call(page_path, authenticated=authenticated)
        if not isinstance(batch, list):
            raise SystemExit(f"Ожидался список GitHub API для {path}")
        items.extend(batch)
        if len(batch) < 100:
            return items
        page += 1


def parse_timestamp(value):
    return datetime.datetime.fromisoformat(value.replace("Z", "+00:00"))


def count_recent_public_commits(repos, since, until, api_call=api):
    start = parse_timestamp(since)
    end = parse_timestamp(until)
    if start >= end:
        raise ValueError("since must be earlier than until")

    seen = set()
    for repo in repos:
        if repo.get("private"):
            continue
        pushed_at = repo.get("pushed_at")
        if pushed_at and parse_timestamp(pushed_at) < start:
            continue
        full_name = repo["full_name"]
        branches = api_pages(
            f"/repos/{full_name}/branches", api_call=api_call, authenticated=False
        )
        for branch in branches:
            query = urllib.parse.urlencode(
                {
                    "sha": branch["name"],
                    "author": USER,
                    "since": since,
                    "until": until,
                }
            )
            commits = api_pages(
                f"/repos/{full_name}/commits?{query}",
                api_call=api_call,
                authenticated=False,
            )
            for commit in commits:
                author = commit.get("author") or {}
                committed_at = (commit.get("commit") or {}).get("committer", {}).get("date")
                if author.get("login", "").casefold() != USER.casefold() or not committed_at:
                    continue
                timestamp = parse_timestamp(committed_at)
                if start <= timestamp <= end:
                    seen.add(commit["sha"])
    return len(seen)


def count_public_commits_by_day(repos, start_date, end_date, api_call=api):
    """Уникальные коммиты автора по дням (UTC) на всех публичных ветках.

    Нужен, чтобы стрик/календарь за последние дни видели работу на
    незамерженных ветках сразу, а не только после того, как её учтёт
    официальный календарь контрибьюций GitHub.
    """
    start = datetime.datetime.combine(start_date, datetime.time.min, tzinfo=datetime.timezone.utc)
    end = datetime.datetime.combine(
        end_date + datetime.timedelta(days=1), datetime.time.min, tzinfo=datetime.timezone.utc
    )
    since = start.isoformat().replace("+00:00", "Z")
    until = end.isoformat().replace("+00:00", "Z")

    seen = {}
    for repo in repos:
        if repo.get("private"):
            continue
        pushed_at = repo.get("pushed_at")
        if pushed_at and parse_timestamp(pushed_at) < start:
            continue
        full_name = repo["full_name"]
        branches = api_pages(
            f"/repos/{full_name}/branches", api_call=api_call, authenticated=False
        )
        for branch in branches:
            query = urllib.parse.urlencode(
                {
                    "sha": branch["name"],
                    "author": USER,
                    "since": since,
                    "until": until,
                }
            )
            commits = api_pages(
                f"/repos/{full_name}/commits?{query}",
                api_call=api_call,
                authenticated=False,
            )
            for commit in commits:
                author = commit.get("author") or {}
                committed_at = (commit.get("commit") or {}).get("committer", {}).get("date")
                if author.get("login", "").casefold() != USER.casefold() or not committed_at:
                    continue
                timestamp = parse_timestamp(committed_at)
                if start <= timestamp < end:
                    seen[commit["sha"]] = timestamp.date().isoformat()

    by_day = {}
    for date_str in seen.values():
        by_day[date_str] = by_day.get(date_str, 0) + 1
    return by_day


def sub_once(pattern, repl, text, label):
    new, n = re.subn(pattern, repl, text, count=1)
    if n != 1:
        raise SystemExit(f"Не нашёл паттерн для {label} (замен: {n})")
    return new


def read_asset(name):
    path = ASSETS / name
    return path, path.read_text(encoding="utf-8")


def write_asset(path, text):
    path.write_text(text, encoding="utf-8")


def patch_project(theme, stars):
    path, text = read_asset(f"project-auracases-{theme}.svg")
    text = sub_once(
        r'(<text x="762" y="289"[^>]*>)\d+(</text>)',
        rf"\g<1>{stars}\g<2>",
        text,
        f"звёзды AuraCases ({theme})",
    )
    write_asset(path, text)


def patch_streak(theme, current, longest):
    path, text = read_asset(f"streak-{theme}.svg")
    for x_val, value in (("138", current), ("570", longest)):
        word = "day" if value == 1 else "days"
        text = sub_once(
            rf'(<text x="{x_val}" y="134"[^>]*>)\d+(\s*<tspan\b[^>]*>)(?:day|days)(</tspan>)',
            rf"\g<1>{value}\g<2>{word}\g<3>",
            text,
            f"стрик x={x_val} ({theme})",
        )
    write_asset(path, text)


def calendar_groups(theme, days, today):
    colors = THEMES[theme]
    start = today - datetime.timedelta(days=20)
    offset = (start.weekday() + 1) % 7  # воскресенье = колонка 0
    rows = (offset + 20) // 7 + 1
    if rows <= 3:
        cell_h = 46
        row_y = [136, 188, 240]
        text_dy = 28
    else:
        cell_h = 36
        row_y = [136 + r * (cell_h + 6) for r in range(rows)]
        text_dy = 24

    groups = []
    for i in range(21):
        day = start + datetime.timedelta(days=i)
        pos = offset + i
        row, col = divmod(pos, 7)
        x, y = COL_X[col], row_y[row]
        count = days.get(day.isoformat(), 0)
        is_today = day == today
        if is_today:
            fill = colors["today"] if count > 0 else colors["empty"]
            text_color = colors["today_text"] if count > 0 else colors["today_empty_text"]
        elif count > 0:
            fill, text_color = colors["active"], colors["active_text"]
        else:
            fill, text_color = colors["empty"], colors["empty_text"]
        outline = ""
        if is_today:
            outline = (
                f'<rect x="{x - 3:.1f}" y="{y - 3}" width="55.1" height="{cell_h + 6}" rx="17" '
                f'fill="none" stroke="{colors["outline"]}" stroke-width="2"/>'
            )
        delay = 0.200 + i * 0.025
        groups.append(
            f'<g class="pop" style="animation-delay:{delay:.3f}s">'
            f'<rect x="{x:.1f}" y="{y}" width="49.1" height="{cell_h}" rx="14" fill="{fill}"/>'
            f"{outline}"
            f'<text x="{x + 24.6:.1f}" y="{y + text_dy}" text-anchor="middle" font-size="14" '
            f'font-weight="600" fill="{text_color}">{day.day}</text></g>'
        )
    return "".join(groups)


def patch_stats(theme, stats, days, today):
    path, text = read_asset(f"stats-{theme}.svg")
    for x_val, y_val, key in (
        ("90", "132", "stars_total"),
        ("286", "132", "commits_24h"),
        ("90", "238", "public_repos"),
        ("286", "238", "followers"),
    ):
        text = sub_once(
            rf'(<text x="{x_val}" y="{y_val}"[^>]*>)\d+(</text>)',
            rf"\g<1>{stats[key]}\g<2>",
            text,
            f"{key} ({theme})",
        )

    # Календарь — pop-группы сразу после заголовка "Last 21 days" и до подписи языков.
    # (Искать первую ячейку нельзя: если окно начинается не с воскресенья,
    #  левого верхнего угла у календаря просто нет.)
    header_idx = text.find(">Last 21 days</text>")
    group_start = text.find('<g class="pop"', header_idx)
    lang_idx = text.find(LANG_LABEL, group_start)
    if group_start == -1 or lang_idx == -1:
        raise SystemExit(f"Не нашёл границы календаря в stats-{theme}.svg")
    text = text[:group_start] + calendar_groups(theme, days, today) + text[lang_idx:]
    write_asset(path, text)


def compute_streaks(days, today):
    def run_ending(end):
        n = 0
        day = end
        while days.get(day.isoformat(), 0) > 0:
            n += 1
            day -= datetime.timedelta(days=1)
        return n

    current = run_ending(today) or run_ending(today - datetime.timedelta(days=1))
    longest = 0
    run = 0
    for date_str in sorted(days):
        run = run + 1 if days[date_str] > 0 else 0
        longest = max(longest, run)
    return current, longest


def main():
    aura_stars = api(f"/repos/{USER}/{REPO}")["stargazers_count"]
    user = api(f"/users/{USER}")
    repos = api_pages(f"/users/{USER}/repos?type=owner", authenticated=False)
    stars_total = sum(r.get("stargazers_count", 0) for r in repos if not r.get("private"))

    gql = api("/graphql", method="POST", payload={"query": GRAPHQL})
    calendar = gql["data"]["user"]["contributionsCollection"]["contributionCalendar"]
    days = {
        d["date"]: d["contributionCount"]
        for week in calendar["weeks"]
        for d in week["contributionDays"]
    }
    # GitHub's contribution calendar supplies the user's current calendar date.
    today = max(datetime.date.fromisoformat(ds) for ds in days)
    # Официальный календарь отстаёт и не видит незамерженные ветки, поэтому
    # последние 21 день дополняем фактическими коммитами со всех публичных веток.
    window_start = today - datetime.timedelta(days=20)
    for date_str, count in count_public_commits_by_day(repos, window_start, today).items():
        days[date_str] = max(days.get(date_str, 0), count)
    current_streak, longest_streak = compute_streaks(days, today)

    now = datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0)
    until = now.isoformat().replace("+00:00", "Z")
    since = (now - datetime.timedelta(hours=24)).isoformat().replace("+00:00", "Z")
    commits_24h = count_recent_public_commits(repos, since, until)

    stats = {
        "stars_total": stars_total,
        "commits_24h": commits_24h,
        "public_repos": user["public_repos"],
        "followers": user["followers"],
    }

    for theme in ("dark", "light"):
        patch_project(theme, aura_stars)
        patch_streak(theme, current_streak, longest_streak)
        patch_stats(theme, stats, days, today)

    print(
        f"OK {today}: AuraCases stars={aura_stars}, stars_total={stars_total}, "
        f"commits_24h={stats['commits_24h']}, GitHub calendar contributions={calendar['totalContributions']}, "
        f"public_repos={stats['public_repos']}, followers={stats['followers']}, "
        f"streak current/longest={current_streak}/{longest_streak}"
    )


if __name__ == "__main__":
    sys.exit(main())
