"""Render assets/activity.svg — a contribution heatmap + streak stats card that
matches the rest of the profile. Runs daily from .github/workflows/activity.yml.
Standard library only."""
import datetime as dt
import html
import json
import os
import random
import urllib.request

USER = os.environ.get("GH_USER", "ljamesrojas")
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
OUT = os.path.join(ROOT, "assets", "activity.svg")
FONTS = json.load(open(os.path.join(HERE, "fonts.json")))

W, P, R = 1000, 44, 18
C = dict(bg="#0A0A0A", stroke="#1E1E1E", fg="#F2F2F2", muted="#8C8C8C", faint="#5A5A5A",
         line="#1F1F1F")
LEVELS = ["#161616", "#363636", "#6A6A6A", "#ADADAD", "#F2F2F2"]


def gql(query, variables):
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": query, "variables": variables}).encode(),
        headers={"Authorization": f"bearer {os.environ['GITHUB_TOKEN']}",
                 "Content-Type": "application/json", "User-Agent": "profile-activity"})
    with urllib.request.urlopen(req) as r:
        data = json.load(r)
    if data.get("errors"):
        raise SystemExit(data["errors"])
    return data["data"]


Q = """query($login:String!,$from:DateTime!,$to:DateTime!){user(login:$login){
contributionsCollection(from:$from,to:$to){contributionCalendar{weeks{contributionDays{date contributionCount}}}}}}"""


def fetch():
    created = gql("query($login:String!){user(login:$login){createdAt}}", {"login": USER})["user"]["createdAt"]
    start = dt.datetime.fromisoformat(created.replace("Z", "+00:00"))
    now = dt.datetime.now(dt.timezone.utc)
    start = max(start, now - dt.timedelta(days=365 * 5))
    days = {}
    while start < now:
        end = min(start + dt.timedelta(days=364), now)
        d = gql(Q, {"login": USER, "from": start.isoformat(), "to": end.isoformat()})
        for w in d["user"]["contributionsCollection"]["contributionCalendar"]["weeks"]:
            for day in w["contributionDays"]:
                days[dt.date.fromisoformat(day["date"])] = day["contributionCount"]
        start = end
    return days


def fake():
    today = dt.date.today()
    rnd = random.Random(4)
    return {today - dt.timedelta(days=i): (rnd.choice([0, 0, 1, 2, 3, 5, 8, 13]) if i < 380 else 0)
            for i in range(400)}


def stats(days):
    today = max(days)
    total = sum(days.values())
    # current streak (today may still be empty)
    cur, d = 0, today
    if days.get(d, 0) == 0:
        d -= dt.timedelta(days=1)
    while days.get(d, 0) > 0:
        cur += 1
        d -= dt.timedelta(days=1)
    cur_start = d + dt.timedelta(days=1)
    best, run, run_start, best_rng = 0, 0, None, (None, None)
    for day in sorted(days):
        if days[day] > 0:
            run_start = run_start if run else day
            run += 1
            if run > best:
                best, best_rng = run, (run_start, day)
        else:
            run = 0
    top = max(days, key=lambda k: (days[k], k))
    first = min((k for k, v in days.items() if v > 0), default=today)
    return dict(total=total, cur=cur, cur_start=cur_start, best=best, best_rng=best_rng,
                top=top, top_n=days[top], first=first, today=today)


def fmt(d):
    return d.strftime("%b %-d").upper() if d else "—"


class S:
    def __init__(self):
        self.p = []

    def t(self, x, y, s, f, size, fill, anchor="start", ls=0):
        lsa = f' letter-spacing="{ls}"' if ls else ""
        self.p.append(f'<text x="{x:.1f}" y="{y:.1f}" font-family="{f}" font-size="{size}" fill="{fill}" '
                      f'text-anchor="{anchor}"{lsa}>{html.escape(s)}</text>')

    def line(self, x1, y, x2):
        self.p.append(f'<line x1="{x1:.1f}" y1="{y}" x2="{x2:.1f}" y2="{y}" stroke="{C["line"]}" shape-rendering="crispEdges"/>')


def render(days):
    st = stats(days)
    H = 420
    s = S()
    s.p.append(f'<rect width="{W}" height="{H}" rx="{R}" fill="{C["bg"]}"/>')
    # header
    note = f"UPDATED {dt.date.today().strftime('%b %d, %Y').upper()}"
    s.t(P, 60, "03", "pixel", 20, C["faint"])
    s.t(P + 38, 60, "Activity", "sansm", 22, C["fg"], ls=-0.4)
    s.t(W - P, 58, note, "mono", 10.5, C["faint"], "end", ls=1.4)
    s.line(P + 38 + 92 + 20, 53.5, W - P - len(note) * 7.7 - 20)
    # stats
    cols = [("CONTRIBUTIONS", f"{st['total']:,}", f"{fmt(st['first'])} — PRESENT"),
            ("CURRENT STREAK", f"{st['cur']} day{'s' if st['cur'] != 1 else ''}",
             f"{fmt(st['cur_start'])} — {fmt(st['today'])}" if st["cur"] else "START ONE TODAY"),
            ("LONGEST STREAK", f"{st['best']} day{'s' if st['best'] != 1 else ''}",
             f"{fmt(st['best_rng'][0])} — {fmt(st['best_rng'][1])}"),
            ("BEST DAY", f"{st['top_n']}", fmt(st["top"]) if st["top_n"] else "—")]
    cw = (W - 2 * P) / 4
    for i, (k, v, sub) in enumerate(cols):
        x = P + i * cw
        if i:
            s.p.append(f'<line x1="{x - 18:.1f}" y1="96" x2="{x - 18:.1f}" y2="176" stroke="{C["line"]}"/>')
        s.t(x, 108, k, "mono", 10.5, C["faint"], ls=1.4)
        s.t(x - 1, 150, v, "sanssb", 34, C["fg"], ls=-1)
        s.t(x, 172, sub, "mono", 10, C["muted"], ls=1)
    s.line(P, 200.5, W - P)
    # heatmap: 53 weeks, Sunday-first columns, ending this week
    today = st["today"]
    end = today + dt.timedelta(days=(5 - today.weekday()) % 7)  # Saturday of this week
    start = end - dt.timedelta(days=53 * 7 - 1)
    vals = [v for k, v in days.items() if k >= start and v > 0]
    mx = max(vals) if vals else 1
    pitch = (W - 2 * P) / 53
    cell = pitch - 4
    gy = 244
    last_month, last_col = None, -9
    for i in range((end - start).days + 1):
        d = start + dt.timedelta(days=i)
        col, row = i // 7, i % 7
        x, y = P + col * pitch, gy + row * pitch
        if row == 0 and d.month != last_month and col < 51 and col - last_col >= 3:
            s.t(x, gy - 12, d.strftime("%b").upper(), "mono", 9.5, C["faint"], ls=1)
            last_month, last_col = d.month, col
        if d > today:
            continue
        v = days.get(d, 0)
        lvl = 0 if v == 0 else min(4, 1 + int(3.999 * (v / mx) ** 0.6))
        s.p.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{cell:.1f}" height="{cell:.1f}" rx="2" fill="{LEVELS[lvl]}"/>')
        if d == today:
            s.p.append(f'<rect x="{x - 2.5:.1f}" y="{y - 2.5:.1f}" width="{cell + 5:.1f}" height="{cell + 5:.1f}" rx="3.5" '
                       f'stroke="{C["fg"]}" fill="none"><animate attributeName="opacity" values="1;.15;1" dur="2s" repeatCount="indefinite"/></rect>')
    # legend
    ly = gy + 7 * pitch + 30
    s.t(P, ly, "LAST 12 MONTHS", "mono", 10, C["faint"], ls=1.2)
    lx = W - P - 5 * 16 - 40
    s.t(lx - 10, ly, "LESS", "mono", 10, C["faint"], "end", ls=1.2)
    for i, c in enumerate(LEVELS):
        s.p.append(f'<rect x="{lx + i * 16:.1f}" y="{ly - 10}" width="11" height="11" rx="2" fill="{c}"/>')
    s.t(lx + 5 * 16 + 4, ly, "MORE", "mono", 10, C["faint"], ls=1.2)
    s.p.append(f'<rect x=".5" y=".5" width="{W - 1}" height="{H - 1}" rx="{R - .5}" stroke="{C["stroke"]}" fill="none"/>')
    title = f"{USER} — {st['total']} contributions, current streak {st['cur']} days, longest {st['best']} days"
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" role="img" aria-label="{html.escape(title)}">'
            f'<title>{html.escape(title)}</title><style>{"".join(FONTS.values())}</style>{"".join(s.p)}</svg>')


if __name__ == "__main__":
    data = fake() if os.environ.get("FAKE") else fetch()
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    open(OUT, "w").write(render(data))
    print("wrote", OUT, stats(data)["total"], "contributions")
