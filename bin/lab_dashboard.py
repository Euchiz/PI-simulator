"""Read models for the terminal and plain reports. No background process."""
import calendar
from collections import Counter
from dataclasses import dataclass, field
from datetime import date, datetime
import os
import re
import sqlite3
import subprocess
import unicodedata

import lab_decision
import lab_portal_feeds as feeds
import lab_slurm_queue
from lab_store import inventory, number, orders

VIEWS = ("overview","jobs","calendar","agents","knowledge","data","supply","bookshelf","tasks","decisions")
TITLES = ("Overview","Jobs","Calendar","Agents","Knowledge","Data store","Supply rack","Bookshelf","Tasks","Decisions")
SECTIONS = ("Stock","Order sheet","History")


def clean(value):
    return "".join(c if c.isprintable() else " " for c in str(value))


def cell_width(c):
    if unicodedata.category(c) in ("Mn", "Me"):
        return 0
    return 2 if unicodedata.east_asian_width(c) in ("W", "F") else 1


def display_width(text):
    return sum(map(cell_width, text))


def clip(value, width):
    out = []
    for c in clean(value):
        width -= cell_width(c)
        if width < 0:
            break
        out.append(c)
    return "".join(out)


def fit(value, width):
    """Fit one value into terminal cells, marking truncated text."""
    text = clean(value)
    size = display_width(text)
    if size > width:
        text = clip(text, width-1).rstrip() + "…"
        size = display_width(text)
    return text + " " * (width-size)


def table_line(cells, widths):
    return "  ".join(fit(value, width) for value, width in zip(cells, widths)).rstrip()


def display_time(iso):
    return datetime.fromisoformat(iso).astimezone().strftime("%b %d %H:%M")


def plot(jobs):
    counts = Counter((j["partition"], j["state"]) for j in jobs)
    partitions = sorted({j["partition"] for j in jobs})
    total = Counter(j["partition"] for j in jobs)
    result = []
    for p in partitions:
        active, waiting = counts[p,"RUNNING"], counts[p,"PENDING"]
        scale = 16 / max(total.values())
        bar = ("█"*round(scale*active) + "░"*round(scale*waiting))[:16]
        result.append(f"{p or 'Unknown':<12} {bar:<16}  {active} run  {waiting} wait  {total[p]} total")
    return result


def month_grid(year, month, events):
    days = {int(r["on_date"][-2:]) for r in events}
    grid = [f"{calendar.month_name[month]} {year}    * scheduled"," Mo  Tu  We  Th  Fr  Sa  Su"]
    for week in calendar.Calendar().monthdayscalendar(year, month):
        grid.append("".join(f"{day:3}{'*' if day in days else ' '}" if day else "    " for day in week))
    return grid


# (heading, minimum cells, share of extra space). At 48 columns the row has
# 44 usable cells including the three two-cell gaps.
DATA = (("ID", 10, 3), ("Check", 5, 0), ("Study / accession", 12, 4), ("Status", 11, 3))
STOCK = (("Item", 12, 5), ("Lot", 5, 2), ("Location", 8, 2), ("Balance", 13, 1))
ORDERS = (("Status", 9, 0), ("Quantity", 9, 2), ("Item", 12, 5), ("Vendor", 8, 3))


@dataclass
class Row:
    label: str
    data: dict
    kind: str = "record"
    cells: tuple = ()

    @classmethod
    def tabular(cls, cells, data, kind="record"):
        # Search, details and edit confirmation use the full text.
        return cls("  ".join(cells), data, kind, cells)


@dataclass
class Page:
    lines: list = field(default_factory=list)
    rows: list = field(default_factory=list)
    header: str = ""
    hint: str = ""
    warnings: list = field(default_factory=list)
    refreshed: str = field(default_factory=lambda: datetime.now().strftime("%H:%M:%S"))
    columns: tuple = ()

    def layout(self, width=None):
        """Use the same column boundaries for the header and every visible row."""
        if not self.columns:
            return self.header, ()
        titles, minimum, weights = zip(*self.columns)
        if width is None:  # Plain reports retain complete values.
            widths = [max(display_width(clean(v)) for v in column)
                      for column in zip(titles, *(r.cells for r in self.rows))]
        else:
            usable = width - 2*(len(titles)-1)
            spare = usable - sum(minimum)
            widths = [size + spare*weight//sum(weights) for size,weight in zip(minimum,weights)]
            widths[-1] += usable - sum(widths)
            if self.columns == DATA and widths[2] < len(titles[2]):
                titles = (*titles[:2], "Study", titles[3])
        return table_line(titles, widths), widths


def natural(key):
    return tuple((0,int(n)) if n.isdecimal() else (1,n) for n in re.split(r"(\d+)",key))


def tree(records, collapsed):
    aims = {r["id"]:r for r in records if r["kind"]=="aim"}
    groups = {}
    for r in records:
        parent = r["parent"] if r["parent"] in aims else ""
        groups.setdefault(parent, []).append(r)
    def walk(parent, level):
        for r in sorted(groups.get(parent, []),key=lambda r:(r["kind"]!="aim",natural(r["id"]))):
            aim = r["kind"]=="aim"
            key = r["id"]
            marker = " " if aim else "·"
            if aim and key in groups:
                marker = "▸" if key in collapsed else "▾"
            yield Row("  "*level + f"{marker} {r['title']}", r, r["kind"])
            if aim and key not in collapsed:
                yield from walk(key, level+1)
    return list(walk("",0))


def page(home, view, *, section=0, month=None, collapsed=(), all_rows=False):
    p = Page()
    def get(label, fetch, fallback=None):
        try:
            return fetch(home)
        except (sqlite3.Error,OSError,ValueError,KeyError,TypeError,subprocess.SubprocessError):
            p.warnings.append(label+" unavailable")
            return [] if fallback is None else fallback

    overview = view=="overview"
    if overview or view=="jobs":
        if os.getenv("LAB_PROFILE")=="slurm":
            jobs = get("Slurm",lambda _:lab_slurm_queue.collect(timeout=4)[1])
            job_status = "Slurm unavailable" if p.warnings else f"{len(jobs)} jobs"
        else:
            jobs, job_status = [], "Slurm off"
    if overview or view=="agents":
        agents = get("Agents",feeds.agents)
    if overview or view=="tasks":
        tasks = get("Tasks",feeds.tasks)
        active = [r for r in tasks if r["status"] in ("open","taken")]
    if overview or view=="calendar":
        events = [r for r in get("Calendar",feeds.calendar) if r["status"]=="open"]
    if overview or view=="decisions":
        reminders = get("Decisions",lab_decision.pending)
    if overview or view=="supply":
        meta, items = get("Supply",inventory,({},[]))
        lots = [(i,l) for i in items for l in i["lots"] if not l["archived"]]
        purchases = orders(items)
        pending = [o for o in purchases if o["status"] in ("planned","ordered")]
    if overview:
        low = len({i["id"] for i,_ in lots if i["low"]})
        def count(label,n):
            return "—" if label+" unavailable" in p.warnings else n
        p.lines = [f"Agents  {count('Agents',len(agents))}    {job_status}    Tasks  {count('Tasks',len(active))}    Decisions  {count('Decisions',len(reminders))}",
                   f"Low stock  {count('Supply',low)}    Open orders  {count('Supply',len(pending))}    Calendar  {count('Calendar',len(events))}",
                   *plot(jobs)[:3], "ON THE CALENDAR"]
        p.lines += [f"{r['on_date']}  {r['at_time']} {r['tz']}  {r['title']}" for r in events[:3]] or ["Unavailable" if "Calendar unavailable" in p.warnings else "No open dates"]
    if overview or view=="decisions":
        p.header = "DECISIONS     /  Agent         Question"
        p.hint = "d clear selected    0 all reminders"
        p.rows = [Row(f"{display_time(r['requested_at'])}   {r['agent']:<14} {r['question']}",r,"decision") for r in reminders]
    elif view=="jobs":
        p.lines = [job_status, *plot(jobs)]
        p.header = "ID          Partition    State      Agent         Elapsed    Name"
        p.rows = [Row(f"{r['id']:<11} {r['partition']:<12} {r['state']:<10} {r['agent'] or '—':<13} {r['elapsed']:<10} {r['name']}",r) for r in jobs]
    elif view=="agents":
        p.header = "Name                   Runtime      State       Last observed"
        p.rows = [Row(f"{r['id']:<22} {r['kind']:<12} {r['status']:<11} {r['seen'] or 'Unknown'}",r) for r in agents]
    elif view=="calendar":
        year, m = month or (date.today().year,date.today().month)
        if not all_rows:
            events = [r for r in events if r["on_date"].startswith(f"{year:04}-{m:02}-")]
            p.lines = month_grid(year,m,events)
        p.header = "Date         Time    Zone    Owner          Title"
        p.hint = "[ ] month    a toggle all open dates"
        p.rows = [Row(f"{r['on_date']}   {r['at_time']:<7} {r['tz']:<7} {r['owner']:<14} {r['title']}",r) for r in events]
    elif view=="knowledge":
        records = get("Knowledge",lambda root: feeds.knowledge(root,include_claims=all_rows))
        p.header = "AIMS & CLAIMS" if all_rows else "AIMS"
        p.hint = ("c hide claims" if all_rows else "c show claims") + "   Space fold   Enter details"
        p.rows = tree(records, collapsed)
    elif view=="data":
        p.columns = DATA
        p.rows = [Row.tabular((r["id"], "yes" if r["verified"]=="1" else "—",
                               r["study_name"] or r["accession"], r["status_line"]), r)
                  for r in get("Data",feeds.datasets)]
    elif view=="bookshelf":
        papers = get("Bookshelf",feeds.bookshelf)
        by_kind = Counter(r["kind"] or "Other" for r in papers)
        p.lines = ["   ".join(f"{k}  {v}" for k,v in sorted(by_kind.items()))] if papers else []
        p.header = "Shelf             Year    Title"
        p.rows = [Row(f"{r['kind'] or 'Other':<17} {r['year']:<7} {r['title']}",r)
                  for r in sorted(papers,key=lambda r:(r["kind"],r["title"]))]
    elif view=="tasks":
        p.header = "#     State       Owner           Title"
        p.hint = "n new   t take   f finish   x release   a toggle history"
        p.rows = [Row(f"{r['id']:<5} {r['status']:<11} {r['taken_by'] or '—':<15} {r['title']}",r,"task") for r in (tasks if all_rows else active)]
    elif view=="supply":
        p.lines = ["    ".join(f"[{v}]" if n==section else v for n,v in enumerate(SECTIONS)) + f"    rev {meta.get('revision','—')}"]
        if not section:
            p.columns = STOCK
            p.hint = "o orders  n new  p plan  b reorder  u use  + stock  a lot  e edit  x archive"
            for i,l in lots:
                data = {k:v for k,v in i.items() if k not in ("lots","orders")}
                data.update(lot_id=l["id"],lot=l["label"],location=l["location"],balance=l["balance"],expiry=l["expiry"])
                balance = f"{number(l['balance'])} {i['unit']}" + ("  LOW" if i["low"] else "")
                p.rows.append(Row.tabular((i["name"], l["label"] or "—", l["location"], balance), data, "lot"))
        else:
            p.columns = ORDERS
            p.hint = "o tabs  p plan  e edit  b ordered  v receive  x cancel" if section==1 else "o stock   b reorder"
            group = pending if section==1 else [o for o in purchases if o["status"] in ("received","cancelled")]
            for o in sorted(group,key=lambda o:(o["status"],o["name"].casefold())):
                qty = number(o["amount"])+" "+o["unit"]
                p.rows.append(Row.tabular((o["status"], qty, o["name"], o["vendor"]), o, "order"))
    return p
