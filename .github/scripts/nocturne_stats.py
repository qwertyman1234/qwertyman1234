"""Draw monochrome profile analytics as SVG, from GitHub's own API. Standard library only.
Without GITHUB_TOKEN it writes 'awaiting first sync' panels, never made-up numbers."""
import datetime as dt
import html
import json
import os
import sys
import urllib.request

USER = os.environ.get("PROFILE_USER", "qwertyman1234")
TOKEN = os.environ.get("GITHUB_TOKEN")
OUT = sys.argv[1] if len(sys.argv) > 1 else "dist"
SERIF = "'Cormorant Garamond',Garamond,Georgia,serif"
SANS = "-apple-system,BlinkMacSystemFont,'Segoe UI',Helvetica,Arial,sans-serif"


def api(url, body=None):
    req = urllib.request.Request(url, data=json.dumps(body).encode() if body else None,
                                 headers={"Authorization": f"Bearer {TOKEN}", "User-Agent": "nocturne"})
    with urllib.request.urlopen(req, timeout=30) as res:
        return json.load(res)


def text(x, y, s, size, fill="#929292", font=SANS, anchor="start", spacing=0):
    return (f'<text x="{x}" y="{y}" font-family="{font}" font-size="{size}" fill="{fill}" '
            f'text-anchor="{anchor}" letter-spacing="{spacing}">{html.escape(str(s))}</text>')


def save(name, height, body, label):
    with open(os.path.join(OUT, name), "w", encoding="utf-8") as f:
        f.write(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 {height}" width="1200" height="{height}" '
                f'role="img" aria-label="{html.escape(label)}">'
                f'<rect x=".5" y=".5" width="1199" height="{height - 1}" rx="12" fill="#0B0B0B" stroke="#252525"/>'
                f"{body}</svg>")


def fetch():
    query = """query($u:String!){user(login:$u){
      contributionsCollection{contributionCalendar{totalContributions weeks{contributionDays{date contributionCount}}}}
      repositories(first:100,ownerAffiliations:OWNER,isFork:false,privacy:PUBLIC){totalCount nodes{
        languages(first:20){edges{size node{name}}}}}}}"""
    data = api("https://api.github.com/graphql", {"query": query, "variables": {"u": USER}})
    if data.get("errors"):
        raise SystemExit(data["errors"])
    return data["data"]["user"], api(f"https://api.github.com/users/{USER}/events/public?per_page=100")


def streaks(days):
    longest = run = 0
    for day in days:
        run = run + 1 if day["contributionCount"] else 0
        longest = max(longest, run)
    # An empty today does not end a streak until the day is over.
    tail = days[:-1] if days and not days[-1]["contributionCount"] else days
    current = 0
    for day in reversed(tail):
        if not day["contributionCount"]:
            break
        current += 1
    return current, longest


def stats(figures):
    body = ""
    for i, (value, label) in enumerate(figures):
        x = 150 + i * 300
        body += text(x, 112, value, 72, "#FFFFFF", SERIF, "middle")
        body += text(x, 156, label, 16, anchor="middle", spacing=3)
        if i:
            body += f'<path d="M{i * 300} 50V150" stroke="#252525"/>'
    save("stats.svg", 200, body, ", ".join(f"{label}: {value}" for value, label in figures))


def calendar(weeks):
    peak = max((d["contributionCount"] for w in weeks for d in w["contributionDays"]), default=0)
    body = text(40, 44, "CONTRIBUTION SKY · PAST YEAR", 15, spacing=4)
    for i, week in enumerate(weeks):
        for day in week["contributionDays"]:
            row = dt.date.fromisoformat(day["date"]).isoweekday() % 7
            n = day["contributionCount"]
            level = n / peak if peak else 0
            if not n:
                radius, fill = 2, "#2b2b2b"
            else:
                radius = 3.5 + 4.5 * level ** .5
                fill = "#FFFFFF" if level > .5 else "#C7C7C7" if level > .2 else "#8a8a8a"
            body += (f'<circle cx="{46 + i * 21}" cy="{78 + row * 21}" r="{radius:.1f}" fill="{fill}">'
                     f'<title>{day["date"]}: {n}</title></circle>')
    save("calendar.svg", 240, body, "Contribution calendar for the past year")


def languages(repos):
    # Every repository counts equally, so one large bundled file cannot dominate.
    share, counted = {}, 0
    for repo in repos:
        edges = repo["languages"]["edges"]
        total = sum(e["size"] for e in edges)
        if total:
            counted += 1
            for e in edges:
                share[e["node"]["name"]] = share.get(e["node"]["name"], 0) + e["size"] / total
    top = sorted(share.items(), key=lambda kv: -kv[1])[:6]
    tones = ["#FFFFFF", "#D4D4D4", "#ABABAB", "#858585", "#626262", "#454545"]
    body = text(40, 46, "LANGUAGES · PUBLIC REPOSITORIES, WEIGHTED EQUALLY", 15, spacing=4)
    x = 40.0
    for i, (name, value) in enumerate(top):
        width = 1120 * value / counted
        body += f'<rect x="{x:.1f}" y="72" width="{max(width - 3, 1):.1f}" height="8" fill="{tones[i]}"/>'
        x += width
        col, row = i % 3, i // 3
        body += f'<circle cx="{46 + col * 380}" cy="{122 + row * 36}" r="6" fill="{tones[i]}"/>'
        body += text(64 + col * 380, 128 + row * 36, f"{name}  {100 * value / counted:.1f}%", 19, "#C7C7C7")
    save("languages.svg", 190, body, "Most used languages")


def activity(events):
    verbs = {"PushEvent": "Pushed to", "PullRequestEvent": "Pull request in", "IssuesEvent": "Issue in",
             "CreateEvent": "Created in", "ReleaseEvent": "Released", "ForkEvent": "Forked",
             "WatchEvent": "Starred"}
    rows, seen = [], set()
    for e in events:
        repo = e["repo"]["name"]
        key = (e["type"], repo, e["created_at"][:10])
        if e["type"] not in verbs or key in seen or repo.lower() == f"{USER}/{USER}".lower():
            continue
        seen.add(key)
        rows.append((e["created_at"][:10], f"{verbs[e['type']]}  {repo}"))
        if len(rows) == 5:
            break
    body = text(40, 46, "RECENT PUBLIC ACTIVITY", 15, spacing=4)
    if not rows:
        body += text(40, 96, "No recent public events.", 19)
    else:
        body += f'<path d="M46 86V{86 + (len(rows) - 1) * 34}" stroke="#3a3a3a"/>'
    for i, (date, line) in enumerate(rows):
        y = 92 + i * 34
        body += f'<circle cx="46" cy="{y - 6}" r="4" fill="#C7C7C7"/>'
        body += text(68, y, date, 17) + text(200, y, line, 19, "#C7C7C7")
    save("activity.svg", 260, body, "Recent public activity")


def main():
    os.makedirs(OUT, exist_ok=True)
    if not TOKEN:
        for name, height in [("stats", 200), ("calendar", 240), ("languages", 190), ("activity", 260),
                             ("snake", 200)]:
            waiting = text(600, height / 2 + 6, "AWAITING FIRST SYNC", 18, anchor="middle", spacing=5)
            save(f"{name}.svg", height, waiting, "Awaiting first sync")
        return
    user, events = fetch()
    cal = user["contributionsCollection"]["contributionCalendar"]
    days = [d for w in cal["weeks"] for d in w["contributionDays"]]
    current, longest = streaks(days)
    stats([(cal["totalContributions"], "CONTRIBUTIONS · 1 YEAR"), (current, "CURRENT STREAK · DAYS"),
           (longest, "LONGEST · PAST YEAR"), (user["repositories"]["totalCount"], "PUBLIC REPOSITORIES")])
    calendar(cal["weeks"])
    languages(user["repositories"]["nodes"])
    activity(events)


if __name__ == "__main__":
    main()
