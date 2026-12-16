"""PI-simulator local portal. The terminal dashboard is the default."""
import argparse
import contextlib
import curses
import datetime as dt
import io
import os
from pathlib import Path
import runpy
import sqlite3
import sys
import textwrap
from types import SimpleNamespace

import lab_decision
import lab_store
from lab_dashboard import TITLES, VIEWS, clean, clip, fit, page, table_line
from lab_identity import LAB

ENTER = ("\n","\r",curses.KEY_ENTER)
HELP = [
    "NAVIGATION", "1 Overview   2 Jobs   3 Calendar   4 Agents   5 Knowledge",
    "6 Data store   7 Supply rack   8 Bookshelf   9 Tasks   0 Decisions",
    "Tab / arrows left and right switch views. Up and down select a row.",
    "Enter opens details. Use / to filter. Esc returns. R refreshes.",
    "In forms use Enter to accept a field, Ctrl-U to erase it, Esc to cancel.",
    "Save requires S on the review screen. No edits are submitted while typing.",
    "SUPPLY RACK", "O cycles through Stock, Order sheet and History.",
    "N adds stock. P plans a new item. B reorders a selected stock item.",
    "A adds a lot. U uses stock. + restocks. E edits. X archives an empty lot.",
    "On the order sheet B marks ordered, V receives and X cancels.",
    "OTHER VIEWS", "D clears just the selected decision on Overview or Decisions.",
    "[ and ] change calendar month. A switches to all open dates.",
    "Space folds an aim. C toggles claims. Search includes hidden claims.",
    "Enter opens the full record and linked evidence.",
    "Tasks use N to add, T to take, X to release, F to finish and A for history.",
    "Task edits from the terminal save locally without sending messages.",
    "Q quits the dashboard. No portal service runs in the background."
]
LABELS = dict(name="Item name",unit="Unit",category="Category",threshold="Low at",qty="Quantity",
              location="Location",lot="Lot label",expiry="Expiry YYYY-MM-DD",vendor="Vendor",
              catalog="Catalog",note="Note",title="Title",desc="Description",priority="Priority")
LOT = ("location","lot","expiry")
ORDER = ("qty","vendor","catalog","note")
FORMS = {
    "add": ("name","unit","qty",*LOT,"category","threshold"), "add-lot": ("qty",*LOT),
    "edit": ("name","category","threshold",*LOT), "use": ("qty",), "restock": ("qty",),
    "plan": ("name","unit",*ORDER), "reorder": ORDER, "edit-order": ORDER,
    "receive": LOT, "new task": ("title","desc","priority"), "finish": ("note",)
}


def task_edit(action, data, values):
    api = runpy.run_path(str(Path(__file__).with_name("lab-task")), run_name="lab_terminal_tasks")
    args = SimpleNamespace(id=data.get("id"),tag=[],**values)
    fn = api[{"new task":"cmd_add","take":"cmd_take","finish":"cmd_done","release":"cmd_drop"}[action]]
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()) as error:
        try:
            fn(args)
        except SystemExit as exc:
            if exc.code:
                raise ValueError(error.getvalue() or "Task change refused.") from None


def save(action, row, values):
    data = row.data if row else {}
    if action == "clear":
        lab_decision.clear(LAB,data["id"])
    elif action in ("new task","take","finish","release"):
        task_edit(action,data,values)
    else:
        args = dict(values)
        if action not in ("add","plan"):
            args["expected"] = data["revision"]
            if row.kind=="order" and action!="reorder":
                args["order_id"] = data["id"]
            else:
                args["item"] = data.get("itemId",data["id"])
                if action not in ("reorder","add-lot"):
                    args["lot_id"] = data["lot_id"]
        result = lab_store.change(LAB,"plan" if action=="reorder" else action,**args)
        return f"Saved {action} · stock revision {result['revision']}"
    return f"Saved · {action}"


def action_for(view, key, row, section):
    if view in ("overview","decisions") and row and key=="d":
        return "clear"
    if view=="tasks":
        if key=="n":
            return "new task"
        return {"t":"take","x":"release","f":"finish"}.get(key) if row else None
    if view!="supply":
        return
    if key in ("n","p"):
        return "add" if key=="n" else "plan"
    if not row:
        return
    if section==0:
        return {"u":"use","+":"restock","a":"add-lot","e":"edit","x":"archive","b":"reorder"}.get(key)
    if section==1:
        return {"e":"edit-order","b":"ordered","v":"receive","x":"cancel-order"}.get(key)
    return "reorder" if key=="b" else None


class Cancel(Exception):
    pass


def wrap_detail(value, width):
    """Keep word wrapping, splitting again if wide glyphs exceed the viewport."""
    for line in textwrap.wrap(clean(value), width=width) or [""]:
        while True:
            chunk = clip(line, width)
            yield chunk
            if len(chunk) == len(line):
                break
            line = line[len(chunk):]


class Dashboard:
    def __init__(self, win, view):
        self.win = win
        self.win.keypad(True)
        curses.set_escdelay(40)
        self.colors = [0,curses.A_BOLD,curses.A_REVERSE,curses.A_BOLD,curses.A_DIM]
        if curses.has_colors():
            try:
                curses.start_color()
                curses.use_default_colors()
                rich = curses.COLORS >= 256
                # Keep selection in the terminal's own high-contrast reverse pair.
                # Bold black on green can become gray on bright green in tmux.
                for n,fg in ((1,42 if rich else 2),(3,215 if rich else 3),(4,110 if rich else 6)):
                    curses.init_pair(n,fg,-1)
                    self.colors[n] = curses.color_pair(n) | (curses.A_BOLD if n == 1 else 0)
            except curses.error:
                pass
        self.collapsed = set()
        self.select(view)

    def select(self, view):
        self.view, self.index, self.section = view,0,0
        self.query = self.message = ""
        self.all = False
        today = dt.date.today()
        self.month = (today.year,today.month)
        self.refresh()

    def refresh(self):
        searching_tree = self.view=="knowledge" and bool(self.query)
        self.screen = page(LAB,self.view,section=self.section,month=self.month,
                           collapsed=() if searching_tree else self.collapsed,
                           all_rows=self.all or searching_tree)
        if searching_tree:
            self.screen.hint = "Esc back   Enter details"
        self.filter()

    def filter(self):
        term = self.query.casefold()
        self.rows = [r for r in self.screen.rows if not term or term in r.label.casefold()
                     or any(term in str(v).casefold() for v in r.data.values())]
        self.index = max(0,min(self.index,len(self.rows)-1))

    def put(self, y, x, value, color=0, width=None):
        h,w = self.win.getmaxyx()
        if y<0 or y>=h or x>=w-1:
            return
        try:
            self.win.addstr(y,x,clip(value,min(width or w,w-x-1)),self.colors[color])
        except (curses.error, UnicodeError):
            pass

    def draw(self):
        h,w = self.win.getmaxyx()
        self.win.erase()
        if h<14 or w<48:
            self.put(0,0,"Enlarge to 48 × 14 or press Q.",3)
            self.win.refresh()
            return False
        p = self.screen
        left = 19 if w>=94 else 1
        self.put(0,1," PI simulator   /   "+TITLES[VIEWS.index(self.view)],1)
        self.put(0,w-20,"REFRESHED "+p.refreshed,4)
        if left>1:
            self.put(1,0,"─"*(w-1),1)
            for n,title in enumerate(TITLES):
                self.put(n+2,1,f" {(n+1)%10}  {title:<12}",2 if VIEWS[n]==self.view else 4)
        else:
            menu = "1 Home 2 Jobs 3 Dates 4 Agents 5 Map 6 Data 7 Stock 8 Books 9 Tasks 0 PI"
            self.put(1,1,menu if w>=75 else "Tab switches views   ? lists all keys",4)
        # Preserve room for at least three selectable rows on compact terminals.
        lines = p.lines[:max(0,h-10)]
        for y,line in enumerate(lines,2):
            self.put(y,left," "+line,1 if y==2 or line.isupper() else 0)
        top = 2+len(lines)
        width = w-left-3  # cursor prefix and the last terminal cell
        header, widths = p.layout(width)
        self.put(top,left+2,header,4)
        top += 1
        capacity = h-top-3
        first = max(0,min(self.index-capacity//2,len(self.rows)-capacity))
        for y,r in enumerate(self.rows[first:first+capacity],top):
            selected = y-top+first==self.index
            label = table_line(r.cells,widths) if widths else r.label
            self.put(y,left,("› " if selected else "  ")+fit(label,width),
                     2 if selected else 3 if r.kind=="decision" else 0)
        if not self.rows:
            self.put(top+1,left,"  No matches" if self.query else
                     "  Decisions unavailable" if "Decisions unavailable" in p.warnings else
                     "  No pending decisions" if self.view in ("overview","decisions") else "  No entries",4)
        count = f"{self.index+1 if self.rows else 0}/{len(self.rows)}"
        self.put(h-3,1,(" /"+self.query+"  " if self.query else "")+p.hint,4,w-14)
        self.put(h-3,w-12,count,1)
        self.put(h-2,1,self.message or "   ".join(p.warnings),3)
        footer = " Tab next   Enter open   / search   R refresh   ? help   Q quit" if w>=66 else " Tab next  Enter open  / find  R  ?  Q quit"
        self.put(h-1,0,footer.ljust(w),2)
        self.win.refresh()
        return True

    def modal(self, title, lines, footer="↑↓ scroll   Esc return", confirm=False):
        offset = 0
        while True:
            h,w = self.win.getmaxyx()
            chunks = [l for s in lines for l in wrap_detail(s,max(8,w-7))]
            capacity = max(1,h-6)
            offset = max(0,min(offset,len(chunks)-capacity))
            self.win.erase()
            self.put(1,2,title,1)
            for n,s in enumerate(chunks[offset:offset+capacity],3):
                self.put(n,3,s)
            self.put(h-2,2,footer,2)
            self.win.refresh()
            k = self.win.get_wch()
            if k in ("q","Q","\x1b") or (not confirm and k in ENTER):
                if confirm:
                    raise Cancel()
                return
            if confirm and k in ("s","S"):
                return
            offset += {curses.KEY_UP:-1,curses.KEY_DOWN:1,"j":1,"k":-1,
                       curses.KEY_NPAGE:capacity,curses.KEY_PPAGE:-capacity}.get(k,0)

    def prompt(self, label, value="", title="Filter rows"):
        buf = value
        while True:
            h,w = self.win.getmaxyx()
            self.win.erase()
            self.put(1,2,title,1)
            self.put(3,2,label,4)
            self.put(5,2,"› "+buf[-max(1,(w-8)//2):]+"▏",1)
            self.put(h-2,1,"Enter accept   Ctrl-U clear   Esc cancel",2)
            self.win.refresh()
            k = self.win.get_wch()
            if k in ENTER:
                return buf.strip()
            if k=="\x1b":
                raise Cancel()
            if k=="\x15":
                buf = ""
            elif k in ("\b","\x7f",curses.KEY_BACKSPACE):
                buf = buf[:-1]
            elif isinstance(k,str) and k.isprintable() and len(buf)<2048:
                buf += k

    def edit(self, action, row):
        if action in ("plan","add","new task"):
            row = None
        data = row.data if row else {}
        fields = FORMS.get(action,())
        values = {}
        for index,name in enumerate(fields,1):
            value = ""
            if action in ("edit","edit-order"):
                old = data.get("amount" if name=="qty" else name)
                if old is not None:
                    value = lab_store.number(old) if name in ("qty","threshold") else str(old)
            values[name] = self.prompt(LABELS[name],value,
                f"{action.upper()}    {index}/{len(fields)}    {data.get('name','')}")
        summary = [row.label,""] if row else []
        if row and row.kind=="decision":
            summary.append("Clear only this request from the local dashboard.")
        if row and row.kind=="task":
            summary.append("Local update only. No message will be sent.")
        summary.extend(LABELS[k]+"   "+(v or "—") for k,v in values.items())
        self.modal("Review  /  "+action.upper(),summary,"S save   Esc discard",True)
        self.message = save(action,row,values)
        if action in ("reorder","plan"):
            self.section = 1
        elif action in ("receive","add"):
            self.section = 0
        self.refresh()

    def key(self,k):
        row = self.rows[self.index] if self.rows else None
        v = self.view
        if isinstance(k,str) and len(k)==1 and k in "1234567890":
            self.select(VIEWS[int(k)-1])
        elif k in ("\t",curses.KEY_RIGHT,curses.KEY_LEFT,curses.KEY_BTAB):
            self.select(VIEWS[(VIEWS.index(v)+(-1 if k in (curses.KEY_LEFT,curses.KEY_BTAB) else 1))%len(VIEWS)])
        elif k=="?":
            self.modal("Keys  /  PI simulator",HELP)
        elif k in ENTER and row:
            self.modal(row.label,[f"{name}    {value}" for name,value in row.data.items() if value not in (None,"")])
        elif k in ("/","\x1b"):
            self.query = self.prompt("Search this view",self.query) if k=="/" else ""
            self.index = 0
            if v=="knowledge":
                self.refresh()
            else:
                self.filter()
        elif k in ("r","R"):
            self.refresh()
        elif k=="o" and v=="supply":
            self.section = (self.section+1)%3
            self.index = 0
            self.refresh()
        elif k=="a" and v in ("calendar","tasks"):
            self.all = not self.all
            self.index = 0
            self.refresh()
        elif k in ("[","]") and v=="calendar":
            year,m = self.month
            value = year*12+m-1+(1 if k=="]" else -1)
            if 12<=value<120000:
                self.month = value//12,value%12+1
                self.index,self.all = 0,False
                self.refresh()
        elif k in ("c","C") and v=="knowledge" and not self.query:
            self.all = not self.all
            self.refresh()
            if row:
                target = row.data["id" if row.kind=="aim" else "parent"]
                self.index = next((i for i,r in enumerate(self.rows)
                                   if r.kind=="aim" and r.data["id"]==target),0)
        elif k==" " and row and row.kind=="aim" and not self.query:
            self.collapsed.symmetric_difference_update([row.data["id"]])
            self.refresh()
        elif (action := action_for(v,k,row,self.section)):
            self.edit(action,row)
        else:
            step = max(1,self.win.getmaxyx()[0]-10)
            self.index += {curses.KEY_DOWN:1,"j":1,curses.KEY_UP:-1,"k":-1,
                           curses.KEY_HOME:-len(self.rows),curses.KEY_END:len(self.rows),
                           curses.KEY_NPAGE:step,curses.KEY_PPAGE:-step}.get(k,0)
            self.index = max(0,min(self.index,len(self.rows)-1))

    def run(self):
        try:
            curses.curs_set(0)
        except curses.error:
            pass
        while True:
            usable = self.draw()
            k = self.win.get_wch()
            if k in ("q","Q"):
                return
            if not usable:
                continue
            self.message = ""
            try:
                self.key(k)
            except Cancel:
                self.message = "Cancelled"
            except (ValueError,OSError,sqlite3.Error) as error:
                self.message = str(error)


def build_parser():
    parser = argparse.ArgumentParser(prog="lab portal",description=__doc__)
    parser.add_argument("view",choices=(*VIEWS,"status","stop"),nargs="?",default="overview")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--browser",action="store_true",help="confirm on this desktop and open a signed-in local tab")
    mode.add_argument("--serve",action="store_true",help="show a local URL and one-time code without opening a browser")
    mode.add_argument("--plain",action="store_true",help="print a single local report")
    parser.add_argument("--foreground",action="store_true",help="keep a new browser server attached to this terminal")
    parser.add_argument("--orders",action="store_true",help="open the order sheet in Supply Rack")
    return parser


def main():
    os.umask(0o077)
    if sys.argv[1:]==["--initialize"]:
        lab_store.initialize(LAB)
        lab_decision.initialize(LAB)
        return
    parser = build_parser()
    a = parser.parse_args()
    if a.foreground and not (a.browser or a.serve):
        parser.error("--foreground requires --browser or --serve")
    if a.orders and a.view!="supply":
        parser.error("--orders requires the supply view")
    if a.view in ("status","stop") and (a.plain or a.browser or a.serve):
        parser.error("Use status or stop on its own.")
    if a.view=="stop":
        import lab_browser
        lab_browser.stop(LAB)
        return
    if a.view=="status" or a.browser or a.serve:
        import lab_browser
        with contextlib.closing(lab_store.read_db(LAB,"supply")) as db:
            revision = db.execute("SELECT coalesce(max(revision),0) FROM inventory_event").fetchone()[0]
        lab_decision.pending(LAB)
        if a.browser or a.serve:
            return lab_browser.launch(LAB,a.browser,a.view,a.orders,task_edit,foreground=a.foreground)
        print(f"Terminal portal ready · local stock revision {revision} · web sync disabled")
        print(lab_browser.status(LAB))
    elif a.plain:
        p = page(LAB,a.view,section=int(a.orders),all_rows=a.view=="knowledge")
        print(TITLES[VIEWS.index(a.view)]," · ",p.refreshed)
        header, widths = p.layout()
        for line in [*p.warnings,*p.lines,header]:
            print(clean(line))
        for row in p.rows:
            print(table_line(row.cells,widths) if widths else clean(row.label))
        return int(bool(p.warnings))
    elif not (sys.stdin.isatty() and sys.stdout.isatty()):
        parser.error("Use an interactive terminal, or explicitly request a report with --plain.")
    else:
        def start(win):
            ui = Dashboard(win,a.view)
            if a.orders:
                ui.section = 1
                ui.refresh()
            ui.run()
        curses.wrapper(start)


if __name__=="__main__":
    try:
        sys.exit(main())
    except (ValueError,OSError,sqlite3.Error,curses.error) as error:
        sys.exit("lab portal: "+clean(error))
    except KeyboardInterrupt:
        sys.exit(130)
