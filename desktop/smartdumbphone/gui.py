"""The window, shaped like a phone app: a round lock button at the top and the apps below.

The list has two groups: the apps that are hidden while the phone is locked (switch on), and
the apps that are always visible (switch off). Round shapes are drawn as smooth images, see
drawing.py.
"""

import base64
import os
import queue
import threading
import time
import tkinter as tk
import traceback
import zlib
from tkinter import font, messagebox, ttk

from . import actions, drawing
from .phone import Phone, PhoneError, find_adb, program_dir

TITLE = "DumbSmartPhone"
RETRY_MS = 5000
NO_ADB = (
    "Programmet kan ikke finde adb. Installer Android Studio, eller læg mappen "
    "platform-tools ved siden af programmet, og tryk på Opdater-pilen øverst. Se docs\\pc-program.md."
)
OLD_PHONE_APP = (
    "Telefon-appen er for gammel til dette program. Byg og installer den nye version "
    "(se docs\\opsaetning.md, afsnittet Opdatering af telefon-appen), og tryk på Opdater-pilen øverst."
)
BUSY = "Vent et øjeblik, programmet taler med telefonen."
NO_CONNECTION = "Der er ikke forbindelse til telefon-appen."
CAPTION = "Slå kontakten til ved de apps, der skal skjules, når telefonen er låst."

# Colors.
BACKGROUND = "#F3F4F6"
CARD = "#FFFFFF"
TEXT = "#1C1F24"
TEXT_SOFT = "#3F454D"
MUTED = "#5B626C"
LINE = "#EEF0F2"
FAINT = "#B8BDC4"
HOVER = "#E5E7EB"
FOCUS = "#2563EB"
ROW_FOCUS = "#EEF3FF"
RISKY = "#B42318"
WARN = "#9A4A06"
GOOD = "#1B7F4B"
HINT_BACKGROUND, HINT_TEXT = "#FDECEA", "#9B1C1C"
SWITCH_ON, SWITCH_OFF = "#2563EB", "#8C939D"

# The lock button per state: its color, and its color under the mouse.
LOCK_COLORS = {
    "locked": ("#1B7F4B", "#166A3E"),
    "open": ("#B45309", "#964407"),
    "none": ("#8C939D", "#8C939D"),
}
TITLE_COLORS = {"locked": "#1B7F4B", "open": "#B45309", "none": TEXT}
# Letter circles in the list: (background, letter).
AVATARS = (
    ("#DCE8FF", "#1D4ED8"),
    ("#FDE7D3", "#9A4A06"),
    ("#DDF3E6", "#17663D"),
    ("#F1E3FB", "#6B2C91"),
    ("#FCE1E4", "#A1182F"),
    ("#DDEFF3", "#155E6B"),
)
FIXED_AVATAR = ("#ECEEF1", MUTED)
# Messenger's 'Bloker browser' button per tone: (background, text).
PILLS = {"on": ("#E3ECFF", "#1D4ED8"), "off": ("#ECEEF1", TEXT_SOFT), "warn": ("#FDE7D3", WARN)}


class Look:
    """Fonts, sizes and smooth images, scaled for the screen (e.g. 150 % on a laptop)."""

    def __init__(self, root):
        self.root = root
        self.scale = max(1.0, root.winfo_fpixels("1i") / 96.0)
        family = font.nametofont("TkDefaultFont").actual("family")

        def make(size, bold=False):
            return font.Font(root, family=family, size=size, weight="bold" if bold else "normal")

        self.heading_font = make(12, True)
        self.state_font = make(13, True)
        self.body_font = make(10)
        self.small_font = make(9)
        self.name_font = make(10, True)
        self.section_font = make(8, True)
        self.word_font = make(10, True)
        self.letter_font = make(10, True)
        self.button_font = make(9, True)
        self._images = {}

    def px(self, n):
        return int(round(n * self.scale))

    def image(self, key, width, height, layers):
        """A smooth image (see drawing.png) from layers(), made once and then reused."""
        if key not in self._images:
            data = base64.b64encode(drawing.png(width, height, layers())).decode("ascii")
            self._images[key] = tk.PhotoImage(master=self.root, data=data, format="png")
        return self._images[key]

    def circle(self, color, size):
        r = size / 2.0
        return self.image(("circle", color, size), size, size, lambda: [(color, drawing.circle(r, r, r))])

    def ring(self, color, size, width):
        r = size / 2.0
        return self.image(("ring", color, size, width), size, size,
                          lambda: [(color, drawing.outline(drawing.circle(r, r, r - width / 2.0), width))])

    def dot(self, color):
        """A small dot with room after it, to put in front of a text."""
        size, r = self.px(14), self.px(4)
        return self.image(("dot", color), size, size, lambda: [(color, drawing.circle(r, size / 2.0, r))])

    def icon(self, name, color, size):
        return self.image(("icon", name, color, size), size, size, lambda: [(color, drawing.icon(name, size))])

    def corner(self, color, radius, which):
        """One rounded corner of a box; which is 'nw', 'ne', 'sw' or 'se'."""
        cx = radius if "w" in which else 0
        cy = radius if "n" in which else 0
        return self.image(("corner", color, radius, which), radius, radius,
                          lambda: [(color, drawing.circle(cx, cy, radius))])

    def switch(self, on):
        width, height = self.px(48), self.px(28)
        r = height / 2.0
        knob = r - self.px(3)
        x = width - r if on else r
        return self.image(("switch", on), width, height, lambda: [
            (SWITCH_ON if on else SWITCH_OFF, drawing.rounded_rect(0, 0, width, height, r)),
            ("#FFFFFF", drawing.circle(x, r, knob)),
        ])

    def pill(self, color, width, height):
        return self.image(("pill", color, width, height), width, height,
                          lambda: [(color, drawing.rounded_rect(0, 0, width, height, height / 2.0))])

    def app_icon(self):
        """The window's icon: the green lock."""
        return self.image(("app",), 64, 64, lambda: [
            (LOCK_COLORS["locked"][0], drawing.circle(32, 32, 32)),
            ("#FFFFFF", drawing.icon("lock", 36, 14, 13, 2.2)),
        ])


class Card(tk.Frame):
    """A box with rounded corners (Tk's own frames are square). Put widgets in .inner.

    The corners are small images laid over the frame's square corners, so the padding must be
    at least the radius on one of the two sides.
    """

    def __init__(self, parent, look, fill, outer, radius, padx, pady):
        super().__init__(parent, bg=fill)
        self.inner = tk.Frame(self, bg=fill)
        self.inner.pack(fill="both", expand=True, padx=look.px(padx), pady=look.px(pady))
        r = look.px(radius)
        for which, relx, rely in (("nw", 0, 0), ("ne", 1, 0), ("sw", 0, 1), ("se", 1, 1)):
            corner = tk.Label(self, image=look.corner(fill, r, which), bg=outer, bd=0, highlightthickness=0,
                              padx=0, pady=0)
            corner.place(relx=relx, rely=rely, anchor=which)


class IconButton(tk.Canvas):
    """A small round button with an icon, like the ones at the top of a phone app."""

    def __init__(self, parent, look, icon, command):
        size = look.px(40)
        super().__init__(parent, width=size, height=size, bg=parent.cget("bg"), highlightthickness=0, bd=0,
                         takefocus=1, cursor="hand2")
        self.look, self.icon_name, self.command = look, icon, command
        self.enabled = True
        self._inside = False
        self._focused = False
        mid = size / 2.0
        self._back = self.create_image(mid, mid, image=look.circle(HOVER, size), state="hidden")
        self._icon = self.create_image(mid, mid)
        self.bind("<Enter>", lambda _e: self._set(inside=True))
        self.bind("<Leave>", lambda _e: self._set(inside=False))
        self.bind("<FocusIn>", lambda _e: self._set(focused=True))
        self.bind("<FocusOut>", lambda _e: self._set(focused=False))
        for sequence in ("<Button-1>", "<space>", "<Return>"):
            self.bind(sequence, self._press)
        self._paint()

    def set_enabled(self, enabled):
        self.enabled = enabled
        self._paint()

    def _press(self, _event):
        if self.enabled:
            self.command()
        return "break"

    def _set(self, inside=None, focused=None):
        if inside is not None:
            self._inside = inside
        if focused is not None:
            self._focused = focused
        self._paint()

    def _paint(self):
        show = self.enabled and (self._inside or self._focused)
        self.itemconfigure(self._back, state="normal" if show else "hidden")
        color = TEXT_SOFT if self.enabled else FAINT
        self.itemconfigure(self._icon, image=self.look.icon(self.icon_name, color, self.look.px(20)))
        self.configure(cursor="hand2" if self.enabled else "")


class LockButton(tk.Canvas):
    """The round lock button: green when locked, orange when open, grey without a phone."""

    def __init__(self, parent, look, command):
        self.diameter = look.px(104)
        full = self.diameter + 2 * look.px(4)  # room for the keyboard focus ring
        super().__init__(parent, width=full, height=full, bg=parent.cget("bg"), highlightthickness=0, bd=0,
                         takefocus=1)
        self.look, self.command = look, command
        self.kind, self.word, self.enabled = "none", "", False
        self._inside = False
        self._mid = full / 2.0
        self._ring = self.create_image(self._mid, self._mid, image=look.ring(FOCUS, full, look.px(2)),
                                       state="hidden")
        self._circle = self.create_image(self._mid, self._mid)
        self._icon = self.create_image(self._mid, self._mid)
        self._word = self.create_text(self._mid, self._mid + look.px(25), font=look.word_font, fill="#FFFFFF")
        self.bind("<Enter>", lambda _e: self._hover(True))
        self.bind("<Leave>", lambda _e: self._hover(False))
        self.bind("<FocusIn>", lambda _e: self.itemconfigure(self._ring, state="normal"))
        self.bind("<FocusOut>", lambda _e: self.itemconfigure(self._ring, state="hidden"))
        for sequence in ("<Button-1>", "<space>", "<Return>"):
            self.bind(sequence, self._press)
        self._paint()

    def show(self, kind, word):
        """kind is 'locked', 'open' or 'none'; word is the text under the padlock."""
        self.kind, self.word = kind, word
        self._paint()

    def set_enabled(self, enabled):
        self.enabled = enabled
        self._paint()

    def _press(self, _event):
        self.command()
        return "break"

    def _hover(self, inside):
        self._inside = inside
        self._paint()

    def _paint(self):
        color, hover = LOCK_COLORS[self.kind]
        look = self.look
        self.itemconfigure(self._circle, image=look.circle(hover if self._inside and self.enabled else color,
                                                                self.diameter))
        self.itemconfigure(self._icon, image=look.icon("unlock" if self.kind == "open" else "lock", "#FFFFFF",
                                                      look.px(40)))
        self.coords(self._icon, self._mid, self._mid - (look.px(10) if self.word else 0))
        self.itemconfigure(self._word, text=self.word)
        self.configure(cursor="hand2" if self.enabled else "")


class AppList:
    """The apps in two groups, drawn on a canvas, with a switch per app.

    on_toggle(package) is called when an app's switch is clicked (or Space is pressed on its
    row), on_extra(package) when Messenger's 'Bloker browser' button is clicked.
    """

    def __init__(self, parent, look, on_toggle, on_extra):
        self.look, self.on_toggle, self.on_extra = look, on_toggle, on_extra
        self.canvas = tk.Canvas(parent, bg=CARD, highlightthickness=0, bd=0, takefocus=1,
                                yscrollincrement=look.px(10))
        self.scrollbar = ttk.Scrollbar(parent, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=self._scrolled)
        self.canvas.pack(side="left", fill="both", expand=True)
        self.rows = []
        self.empty_text = ""
        self.searching = False
        self.focus = None  # the package the keyboard is on
        self.keyboard = False  # the keyboard's row is only marked after a key press
        self._hits = {}  # canvas item -> ("toggle" or "extra", package)
        self._names = {}  # package -> its name's canvas item
        self._spans = {}  # package -> (top, bottom) of its row
        self._order = []  # packages from top to bottom
        self._height = 0
        c = self.canvas
        c.bind("<Configure>", lambda _e: self.draw())
        c.bind("<Button-1>", self._click)
        c.bind("<Motion>", self._motion)
        c.bind("<Leave>", lambda _e: c.configure(cursor=""))
        c.bind("<Up>", lambda _e: self._move(-1))
        c.bind("<Down>", lambda _e: self._move(1))
        c.bind("<space>", self._space)
        c.bind("<FocusIn>", lambda _e: self.keyboard and self.draw())
        c.bind("<FocusOut>", lambda _e: self.keyboard and self.draw())

    def show(self, rows, empty_text="", searching=False):
        self.rows, self.empty_text, self.searching = rows, empty_text, searching
        self.draw()

    def packages(self):
        """The packages shown, from top to bottom."""
        return list(self._order)

    def row(self, package):
        return next((row for row in self.rows if row["package"] == package), None)

    def bbox(self, package, part):
        """Where part of an app's row is, in window coordinates; part is 'toggle', 'extra' or 'name'."""
        c = self.canvas
        if part == "name":
            items = [self._names[package]]
        else:
            items = [item for item, hit in self._hits.items() if hit == (part, package)]
        if not items:
            return None
        x0, y0, x1, y1 = c.bbox(*items)
        dx, dy = c.canvasx(0), c.canvasy(0)
        return x0 - dx, y0 - dy, x1 - dx, y1 - dy

    def see(self, package):
        """Scrolls so the app's row can be seen."""
        if package not in self._spans or not self._height:
            return
        c = self.canvas
        top, bottom = self._spans[package]
        view_top, view_height = c.canvasy(0), c.winfo_height()
        if top < view_top:
            c.yview_moveto(top / self._height)
        elif bottom > view_top + view_height:
            c.yview_moveto((bottom - view_height) / self._height)

    def draw(self):
        c, look = self.canvas, self.look
        px = look.px
        c.delete("all")
        self._hits.clear()
        self._names.clear()
        self._spans.clear()
        self._order = []
        width = max(c.winfo_width(), px(200))
        if not self.rows:
            if self.empty_text:
                c.create_text(width / 2.0, px(28), text=self.empty_text, anchor="n", justify="center",
                              font=look.body_font, fill=MUTED, width=width - px(40))
            self._height = 0
            c.configure(scrollregion=(0, 0, width, 1))
            c.yview_moveto(0)
            return
        marked, others = actions.group_rows(self.rows)
        groups = (
            ("SKJULES NÅR LÅST · %d" % len(marked), marked,
             "Ingen apps endnu. Slå kontakten til ved en app nedenfor."),
            ("ALTID SYNLIGE", others, ""),
        )
        y = 0
        for title, rows, empty in groups:
            if not rows and (self.searching or not empty):
                continue
            y += px(14) if y else px(4)
            item = c.create_text(px(16), y, anchor="nw", text=title, font=look.section_font, fill=MUTED)
            y = c.bbox(item)[3] + px(6)
            if not rows:
                c.create_line(0, y, width, y, fill=LINE)
                item = c.create_text(px(16), y + px(10), anchor="nw", text=empty, font=look.small_font,
                                     fill=MUTED, width=width - px(32))
                y = c.bbox(item)[3] + px(10)
            for row in rows:
                y = self._draw_row(row, y, width)
        self._height = y + px(8)
        c.configure(scrollregion=(0, 0, width, self._height))

    def _draw_row(self, row, top, width):
        c, look = self.canvas, self.look
        px = look.px
        package = row["package"]
        fixed = row["marked"] is None
        pad, left = px(8), px(16)
        avatar = px(32)
        text_x = left + avatar + px(12)
        text_width = max(px(80), width - left - px(48) - px(12) - text_x)

        # The texts first, as their height decides the row's.
        items = []
        y = top + pad
        color = MUTED if fixed else (RISKY if row["risky"] else TEXT)
        name = c.create_text(text_x, y, anchor="nw", text=row["name"], font=look.name_font, fill=color,
                             width=text_width)
        self._names[package] = name
        items.append(name)
        y = c.bbox(name)[3]
        if row["note"]:
            item = c.create_text(text_x, y + px(1), anchor="nw", text=row["note"], font=look.small_font,
                                 fill=RISKY if row["risky"] else MUTED, width=text_width)
            items.append(item)
            y = c.bbox(item)[3]
        extra = row.get("extra")
        if extra:
            pill_items, y = self._draw_pill(text_x, y + px(5), extra)
            for item in pill_items:
                self._hits[item] = ("extra", package)
            items += pill_items
            if extra["note"]:
                item = c.create_text(text_x, y + px(3), anchor="nw", text=extra["note"], font=look.small_font,
                                     fill=WARN, width=text_width)
                items.append(item)
                y = c.bbox(item)[3]

        content = y - (top + pad)
        height = max(avatar, px(28), content)
        if content < height:
            for item in items:
                c.move(item, 0, (height - content) / 2.0)
        bottom = top + height + 2 * pad
        middle = top + pad + height / 2.0

        if self.keyboard and self.focus == package and str(c.tk.call("focus")) == str(c):
            c.create_rectangle(0, top, width, bottom, fill=ROW_FOCUS, outline="")
        c.create_line(0, top, width, top, fill=LINE)
        back, letter = FIXED_AVATAR if fixed else AVATARS[zlib.crc32(package.encode()) % len(AVATARS)]
        c.create_image(left, middle, anchor="w", image=look.circle(back, avatar))
        c.create_text(left + avatar / 2.0, middle, text=_first_letter(row["name"]), font=look.letter_font,
                      fill=letter)
        for item in items:
            c.tag_raise(item)
        if not fixed:
            switch = c.create_image(width - left, middle, anchor="e", image=look.switch(bool(row["marked"])))
            self._hits[switch] = ("toggle", package)
        self._spans[package] = (top, bottom)
        self._order.append(package)
        return bottom

    def _draw_pill(self, x, y, extra):
        c, look = self.canvas, self.look
        px = look.px
        back, color = PILLS[extra["tone"]]
        height, pad, icon, gap = px(24), px(10), px(13), px(5)
        width = pad + icon + gap + look.button_font.measure(extra["text"]) + pad
        items = [
            c.create_image(x, y, anchor="nw", image=look.pill(back, width, height)),
            c.create_image(x + pad, y + height / 2.0, anchor="w", image=look.icon("shield", color, icon)),
            c.create_text(x + pad + icon + gap, y + height / 2.0, anchor="w", text=extra["text"],
                          font=look.button_font, fill=color),
        ]
        return items, y + height

    def _hit(self, event):
        c = self.canvas
        x, y = c.canvasx(event.x), c.canvasy(event.y)
        for item in reversed(c.find_overlapping(x, y, x, y)):
            if item in self._hits:
                return self._hits[item]
        return None

    def _click(self, event):
        self.canvas.focus_set()
        self.keyboard = False
        hit = self._hit(event)
        if hit is None:
            return None
        kind, package = hit
        self.focus = package
        (self.on_toggle if kind == "toggle" else self.on_extra)(package)
        return "break"

    def _motion(self, event):
        self.canvas.configure(cursor="hand2" if self._hit(event) else "")

    def _move(self, step):
        if self._order:
            self.keyboard = True
            if self.focus in self._order:
                index = min(max(self._order.index(self.focus) + step, 0), len(self._order) - 1)
            else:
                index = 0
            self.focus = self._order[index]
            self.draw()
            self.see(self.focus)
        return "break"

    def _space(self, _event):
        if self.focus in self._spans:
            self.keyboard = True
            self.on_toggle(self.focus)
        return "break"

    def _scrolled(self, first, last):
        # Show the scrollbar only when the list is longer than the room for it.
        if float(first) <= 0.0 and float(last) >= 1.0:
            self.scrollbar.pack_forget()
        elif not self.scrollbar.winfo_ismapped():
            self.scrollbar.pack(side="right", fill="y", before=self.canvas)
        self.scrollbar.set(first, last)


class App:
    def __init__(self, root, phone=None):
        self.root = root
        self.status = {}
        self.apps = []
        self.busy = False
        self.results = queue.Queue()
        self.phone = phone
        self._retry_job = None
        # An action's error, kept visible while the program re-reads the phone's state.
        self._action_error = None
        self._close_when_done = False
        # Switches clicked but not yet answered by the phone: package -> marked.
        self.pending = {}

        self._build()
        self._show_mode("none", "Forbinder …")
        self._update_buttons()
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        self.root.after(100, self._poll_results)
        self.refresh()

    # ----- Layout -----

    def _build(self):
        root = self.root
        look = self.look = Look(root)
        px = look.px
        root.title(TITLE)
        root.configure(bg=BACKGROUND)
        height = min(px(760), max(px(520), root.winfo_screenheight() - px(80)))
        root.geometry("%dx%d" % (px(430), height))
        root.minsize(px(360), px(480))
        root.iconphoto(True, look.app_icon())

        self.advanced_menu = tk.Menu(root, tearoff=False)
        self.advanced_menu.add_command(
            label="Gem Messengers skærm (til nye blokeringsregler) …", command=self.capture_screen
        )
        self.advanced_menu.add_separator()
        self.advanced_menu.add_command(label="Nødudgang: fjern det hele fra telefonen …", command=self.release)

        # The top: the program's name and the connection, with Opdater and the menu on the right.
        header = tk.Frame(root, bg=BACKGROUND)
        header.pack(fill="x", padx=(px(18), px(10)), pady=(px(10), 0))
        self.more_button = IconButton(header, look, "more", self._show_menu)
        self.more_button.pack(side="right")
        self.refresh_button = IconButton(header, look, "refresh", self.refresh)
        self.refresh_button.pack(side="right")
        names = tk.Frame(header, bg=BACKGROUND)
        names.pack(side="left", fill="x", expand=True)
        tk.Label(names, text=TITLE, font=look.heading_font, fg=TEXT, bg=BACKGROUND).pack(anchor="w")
        self.connection_var = tk.StringVar(value="Forbinder til telefonen …")
        self.connection_label = tk.Label(names, textvariable=self.connection_var, font=look.small_font, fg=MUTED,
                                         bg=BACKGROUND, image=look.dot(SWITCH_OFF), compound="left")
        self.connection_label.pack(anchor="w")

        # The lock, with what the state means next to it.
        lock_card = Card(root, look, CARD, BACKGROUND, radius=14, padx=14, pady=14)
        lock_card.pack(fill="x", padx=px(12), pady=(px(8), px(12)))
        self.lock_button = LockButton(lock_card.inner, look, self._lock_clicked)
        self.lock_button.pack(side="left")
        texts = tk.Frame(lock_card.inner, bg=CARD)
        texts.pack(side="left", fill="x", expand=True, padx=(px(14), 0))
        self.mode_var = tk.StringVar()
        self.detail_var = tk.StringVar()
        self.action_var = tk.StringVar()
        self.mode_label = tk.Label(texts, textvariable=self.mode_var, font=look.state_font, fg=TEXT, bg=CARD,
                                   anchor="w", justify="left")
        self.detail_label = tk.Label(texts, textvariable=self.detail_var, font=look.body_font, fg=TEXT_SOFT,
                                     bg=CARD, anchor="w", justify="left")
        self.action_label = tk.Label(texts, textvariable=self.action_var, font=look.small_font, fg=MUTED, bg=CARD,
                                     anchor="w", justify="left")
        _wrap(texts, self.mode_label, self.detail_label, self.action_label)

        # Messages from the program, at the bottom of the window.
        self.message_var = tk.StringVar()
        message = tk.Label(root, textvariable=self.message_var, font=look.small_font, fg=TEXT_SOFT,
                           bg=BACKGROUND, anchor="w", justify="left")
        message.pack(side="bottom", fill="x", padx=px(18), pady=(0, px(10)))
        _wrap(message, message)

        # The apps.
        list_card = Card(root, look, CARD, BACKGROUND, radius=14, padx=0, pady=14)
        list_card.pack(fill="both", expand=True, padx=px(12), pady=(0, px(8)))
        inner = list_card.inner
        caption = tk.Label(inner, text=CAPTION, font=look.small_font, fg=MUTED, bg=CARD, anchor="w",
                           justify="left")
        caption.pack(fill="x", padx=px(16), pady=(0, px(8)))
        _wrap(caption, caption)

        search = Card(inner, look, BACKGROUND, CARD, radius=10, padx=10, pady=7)
        search.pack(fill="x", padx=px(12))
        tk.Label(search.inner, image=look.icon("search", MUTED, px(16)), bg=BACKGROUND).pack(side="left")
        self.search_var = tk.StringVar()
        self.search_entry = tk.Entry(search.inner, textvariable=self.search_var, font=look.body_font, fg=TEXT,
                                     bg=BACKGROUND, insertbackground=TEXT, relief="flat", bd=0,
                                     highlightthickness=0)
        self.search_entry.pack(side="left", fill="x", expand=True, padx=(px(8), 0))
        self.search_hint = tk.Label(search.inner, text="Søg efter en app", font=look.body_font, fg=MUTED,
                                    bg=BACKGROUND, cursor="xterm", bd=0, padx=0, pady=0)
        self.search_hint.bind("<Button-1>", lambda _e: self.search_entry.focus_set())
        self.search_var.trace_add("write", lambda *_: self._search_changed())
        self._show_search_hint()

        self.hint_var = tk.StringVar()
        self.hint_card = Card(inner, look, HINT_BACKGROUND, CARD, radius=10, padx=12, pady=8)
        self.hint_label = tk.Label(self.hint_card.inner, textvariable=self.hint_var, font=look.small_font,
                                   fg=HINT_TEXT, bg=HINT_BACKGROUND, anchor="w", justify="left")
        self.hint_label.pack(fill="x")
        _wrap(self.hint_card.inner, self.hint_label)

        self.list_frame = tk.Frame(inner, bg=CARD)
        self.list_frame.pack(fill="both", expand=True, pady=(px(8), 0))
        self.app_list = AppList(self.list_frame, look, lambda package: self._toggle_marks([package]),
                                self._extra_clicked)
        for sequence in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            root.bind_all(sequence, self._on_wheel, add="+")

    # ----- Actions -----

    def refresh(self, busy_text="Henter status fra telefonen …"):
        if self.phone is None:
            adb = find_adb(program_dir())
            if adb is None:
                self._show_connection("adb blev ikke fundet", RISKY)
                self._show_mode("none", "Ingen forbindelse")
                self._message(NO_ADB)
                return
            self.phone = Phone(adb)
        self._run(self._fetch, self._show_state, busy_text, retry=True)

    def toggle_lock(self):
        status = self.status
        locking = not status.get("locked")

        def work():
            actions.toggle_lock(self.phone, status)
            return self._fetch()

        if locking:
            done_text = "Telefonen er låst."
        else:
            done_text = "Telefonen er åben. Husk at låse den igen, når du er færdig."
        self._run(work, lambda result: self._show_state(result, done_text),
                  "Låser telefonen …" if locking else "Åbner telefonen …")

    def lock(self):
        """Locks the phone if it is open (used when the window closes)."""
        if not self.status.get("locked"):
            self.toggle_lock()

    def set_marked(self, packages, marked):
        """Marks or unmarks the given apps, then shows the phone's new state."""
        packages = list(packages)

        def work():
            errors, answers = [], {}
            for package in packages:
                try:
                    answers[package] = actions.set_marked(self.phone, package, marked)
                except PhoneError as e:
                    errors.append(actions.friendly(e))
            # Only the status is read again; the list is updated from the phone's answers.
            return self.phone.call("status"), answers, errors

        def done(result):
            status, answers, errors = result
            for app in self.apps:
                answer = answers.get(app.get("package"))
                if answer:
                    app["marked"] = bool(answer.get("marked"))
                    app["hidden"] = bool(answer.get("hidden"))
                    app["installed"] = True
            text = None
            if answers and status.get("locked"):
                text = "Skjult med det samme, fordi telefonen er låst." if marked else "Vist igen."
            self._show_state((status, self.apps), _join(text, errors))

        if self._run(work, done, None):
            # Move the switches at once; the phone's answer then shows the real state.
            self.pending.update((package, marked) for package in packages)
            self._fill_list()

    def toggle_blocking(self, turn_on=None):
        """Turns Messenger browser blocking on or off (by default: the opposite of now)."""
        status = self.status
        if turn_on is None:
            turn_on = actions.blocking_turn_on(actions.blocking_state(status))

        def work():
            problems = []
            if turn_on:
                problems = actions.enable_blocking(self.phone, status)
            else:
                actions.disable_blocking(self.phone, status)
            # The phone starts (or stops) the blocking a moment later; wait a few seconds for it.
            settled = ("on", "always_on") if turn_on else ("off",)
            result = self._fetch()
            for _ in range(10):
                if actions.blocking_state(result[0]) in settled:
                    break
                time.sleep(0.5)
                result = self._fetch()
            return result, problems

        def done(answer):
            result, problems = answer
            status = result[0]
            state = actions.blocking_state(status)
            if turn_on and problems:
                text = actions.enable_problems_text(problems)
            elif turn_on and state == "disabled_on_phone":
                text = (
                    "Telefonen slog blokeringen fra igen med det samme. Det sker, når Android "
                    "spærrer for den (\"begrænsede indstillinger\").\n"
                    "Slå \"DumbSmartPhone (Messenger-blokering)\" til én gang i Indstillinger > "
                    "Tilgængelighed på telefonen (tryk Tillad), og klik på 'Bloker browser' igen."
                )
            else:
                text = actions.blocking_text(status)
            self._show_state(result, text)

        self._run(work, done, "Slår blokering til …" if turn_on else "Slår blokering fra …")

    def capture_screen(self):
        if not self.status.get("blockingEnabled"):
            self._message("Det kræver, at blokeringen i Messenger er slået til. Klik på 'Bloker browser' ved Messenger først.")
            return

        def work():
            answer = self.phone.call("capture")
            return answer.get("screen", {})

        def done(screen):
            path = program_dir() / "data" / "skaerm-dump.txt"
            try:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(actions.capture_text(screen), encoding="utf-8")
                self._message(
                    "Skærmen er gemt i %s.\nFilen viser kun skærmens opbygning, ingen tekst. "
                    "Send den til mig, så laver jeg en regel ud fra den." % path
                )
            except OSError as e:
                self._message("Kunne ikke gemme skærmen: %s" % e)

        if not self._run(work, done, "Gemmer skærmen …"):
            self._message(BUSY)

    def release(self):
        if self.busy:
            self._message("Programmet er i gang med noget andet. Vent, til det er færdigt, og vælg Nødudgang igen.")
            return
        if "deviceOwner" not in self.status:
            self._message(
                "Programmet har ingen forbindelse til telefon-appen. Sæt kablet i, og tryk på Opdater-pilen. "
                "Svarer appen stadig ikke, så se docs\\opsaetning.md, afsnittet Nødudgang."
            )
            return
        if not self.status.get("deviceOwner"):
            self._message("Appen styrer ikke telefonen lige nu, så der er intet at fjerne.")
            return
        confirmed = messagebox.askyesno(
            "Nødudgang",
            "Dette viser alle skjulte apps igen, fjerner alle spærringer og afinstallerer "
            "DumbSmartPhone-appen fra telefonen.\n\n"
            "Vil du bruge den igen bagefter, skal hele opsætningen laves om, og alle konti "
            "skal fjernes fra telefonen igen.\n\nVil du fortsætte?",
            icon="warning",
            default="no",
        )
        if not confirmed:
            return

        component = self.status.get("blockerComponent", "")

        def work():
            self.phone.call("release", "JA")
            # Turn the accessibility service off too, so nothing is left running if the
            # uninstall below should fail.
            if component:
                try:
                    self.phone.disable_blocker(component)
                except PhoneError:
                    pass
            return self.phone.uninstall_app()

        def done(uninstall_error):
            self.status, self.apps = {}, []
            self._show_mode("none", "Appen er fjernet fra telefonen")
            self._show_hint("")
            self._fill_list()
            self._update_buttons()
            if uninstall_error:
                self._message(
                    "Appen styrer ikke længere telefonen, men den kunne ikke afinstalleres: %s\n"
                    "Se docs\\opsaetning.md, afsnittet Nødudgang." % uninstall_error
                )
            else:
                self._message("Appen styrer ikke længere telefonen og er afinstalleret. Telefonen er almindelig igen.")

        if not self._run(work, done, "Fjerner det hele …"):
            self._message("Programmet er i gang med noget andet. Vent, til det er færdigt, og vælg Nødudgang igen.")

    def _on_close(self):
        if self.busy:
            # Closing now could stop e.g. a lock halfway; close as soon as the phone has answered.
            self._close_when_done = True
            self._message(BUSY + " Vinduet lukker af sig selv bagefter.")
            return
        if self._ready() and not self.status.get("locked"):
            answer = messagebox.askyesnocancel(
                "Telefonen er ikke låst",
                "Telefonen er stadig åben.\n\nVil du låse den, før du lukker?",
                icon="warning",
            )
            if answer is None:
                return
            if answer:
                self._close_when_done = True
                self.lock()
                return
        self.root.destroy()

    # ----- Clicks -----

    def _lock_clicked(self):
        if not self._ready():
            self._message(BUSY if self.busy else NO_CONNECTION)
            return
        self.toggle_lock()

    def _show_menu(self):
        button = self.more_button
        x, y = button.winfo_rootx(), button.winfo_rooty() + button.winfo_height()
        try:
            self.advanced_menu.tk_popup(x, y)
        finally:
            self.advanced_menu.grab_release()

    def _toggle_marks(self, packages):
        if not self._ready():
            self._message(BUSY if self.busy else NO_CONNECTION)
            return
        rows = {row["package"]: row for row in self._rows()}
        packages = [p for p in packages if p in rows and rows[p]["marked"] is not None]
        if not packages:
            self._message("Den app kan ikke skjules, fordi telefonen skal bruge den.")
            return
        # Mark them all, unless they are all marked already.
        mark = not all(rows[p]["marked"] for p in packages)
        self.set_marked(packages, mark)

    def _extra_clicked(self, package):
        if package != actions.MESSENGER:
            return
        if not self._ready():
            self._message(BUSY if self.busy else NO_CONNECTION)
            return
        if actions.blocking_state(self.status) == "always_on":
            # The older, always-on blocking: offer to make it bank-friendly, or to turn it off.
            answer = messagebox.askyesnocancel(
                "Messenger-blokering",
                "Blokeringen kører på den gamle måde: den er altid tændt, så nogle bankapps vil "
                "ikke starte.\n\n"
                "Ja: gør den bankvenlig, så den kun er tændt, mens Messenger er åben.\n"
                "Nej: slå blokeringen fra.",
            )
            if answer is None:
                return
            self.toggle_blocking(turn_on=answer)
            return
        self.toggle_blocking()

    def _search_changed(self):
        self._show_search_hint()
        self._fill_list()
        self.app_list.canvas.yview_moveto(0)

    def _on_wheel(self, event):
        canvas = self.app_list.canvas
        try:
            under = self.root.winfo_containing(event.x_root, event.y_root)
        except (KeyError, tk.TclError):  # e.g. over an open menu
            return
        if under is not canvas:
            return
        if event.num == 4:
            steps = -6
        elif event.num == 5:
            steps = 6
        elif event.delta:
            steps = -6 if event.delta > 0 else 6
        else:
            return
        canvas.yview_scroll(steps, "units")

    # ----- Talking to the phone in the background -----

    def _fetch(self):
        """Runs in the background: finds the phone and reads its status and app list."""
        self.phone.connect()
        status = self.phone.call("status")
        apps = self.phone.call("list")["apps"] if status.get("deviceOwner") else []
        return status, apps

    def _run(self, work, done, busy_text, retry=False):
        """Runs work() in the background, then done(result) in the window. False if it could not start."""
        if self.busy or self.phone is None:
            return False
        if self._retry_job is not None:
            self.root.after_cancel(self._retry_job)
            self._retry_job = None
        self._set_busy(True, busy_text)

        def target():
            try:
                self.results.put((done, work(), None, retry))
            except PhoneError as e:
                self.results.put((done, None, actions.friendly(e), retry))
            except Exception as e:  # noqa: BLE001 - shown to the user instead of crashing
                self.results.put((done, None, "Uventet fejl: %s" % e, retry))

        threading.Thread(target=target, daemon=True).start()
        return True

    def _poll_results(self):
        try:
            while True:
                done, result, error, retry = self.results.get_nowait()
                self._set_busy(False)
                self.pending.clear()
                try:
                    if error is None:
                        done(result)
                    else:
                        self._show_error(error, retry)
                except Exception as e:  # noqa: BLE001 - keep the window working
                    self._message("Uventet fejl i programmet: %s" % e)
                if self._close_when_done and not self.busy:
                    self.root.destroy()
                    return
        except queue.Empty:
            pass
        self.root.after(100, self._poll_results)

    # ----- Showing things -----

    def _ready(self):
        """True when the phone app answers, controls the phone and is new enough for this window."""
        return (
            not self.busy
            and bool(self.status.get("deviceOwner"))
            and actions.is_current_phone_app(self.status)
        )

    def _show_state(self, result, text=None):
        self.status, self.apps = result
        status = self.status
        self._show_connection(
            "Forbundet · Android %s · app %s" % (status.get("android", "?"), status.get("appVersion", "?")),
            GOOD,
        )
        old_app = status.get("deviceOwner") and not actions.is_current_phone_app(status)
        if old_app:
            self._show_mode("none", "Telefon-appen skal opdateres")
        elif not status.get("deviceOwner"):
            self._show_mode("none", actions.mode_title(status), actions.mode_detail(status))
        else:
            self._show_mode(
                "locked" if status.get("locked") else "open",
                actions.mode_title(status), actions.mode_detail(status), actions.lock_action_text(status),
                actions.mode_word(status),
            )
        self._show_hint("" if old_app else actions.hint(status))
        self._fill_list()
        self._update_buttons()
        if old_app:
            text = OLD_PHONE_APP
        self._message(_join(self._take_action_error(), [text] if text else []))

    def _show_mode(self, kind, title, detail="", action="", word=""):
        """The lock card: kind is 'locked', 'open' or 'none' (no phone to control)."""
        self.mode_var.set(title)
        self.detail_var.set(detail)
        self.action_var.set(action)
        self.mode_label.configure(fg=TITLE_COLORS[kind])
        self.lock_button.show(kind, word)
        for label in (self.mode_label, self.detail_label, self.action_label):
            label.pack_forget()
        self.mode_label.pack(fill="x")
        for label, text in ((self.detail_label, detail), (self.action_label, action)):
            if text:
                label.pack(fill="x", pady=(self.look.px(4), 0))

    def _show_connection(self, text, color):
        self.connection_var.set(text)
        self.connection_label.configure(image=self.look.dot(color))

    def _show_error(self, error, retry):
        # Something went wrong: stay open so the user can see it, even if they asked to close.
        self._close_when_done = False
        if retry:
            # Probably not connected: show that, and try again by itself in a moment.
            self._message(_join(self._action_error, [error]))
            self.status, self.apps = {}, []
            self._show_connection("Ingen forbindelse til telefonen", RISKY)
            self._show_mode("none", "Ingen forbindelse",
                            "Sæt telefonen i med USB-kablet. Programmet prøver igen af sig selv.")
            self._show_hint("")
            self._fill_list()
            self._retry_job = self.root.after(RETRY_MS, self._auto_retry)
            self._update_buttons()
        else:
            # The action may have stopped halfway: read the phone's real state again,
            # and keep the error visible meanwhile.
            self._action_error = error
            self._message(error)
            self._run(self._fetch, self._show_state, None, retry=True)

    def _take_action_error(self):
        error, self._action_error = self._action_error, None
        return error

    def _auto_retry(self):
        self._retry_job = None
        if not self.busy:
            # Keep the current message on screen instead of flashing "Henter status".
            self.refresh(busy_text=None)

    def _show_hint(self, text):
        self.hint_var.set(text)
        if text:
            self.hint_card.pack(fill="x", padx=self.look.px(12), pady=(self.look.px(8), 0), before=self.list_frame)
        else:
            self.hint_card.pack_forget()

    def _show_search_hint(self):
        if self.search_var.get():
            self.search_hint.place_forget()
        else:
            self.search_hint.place(in_=self.search_entry, x=0, rely=0.5, anchor="w")

    def _rows(self):
        if not actions.is_current_phone_app(self.status):
            return []
        return actions.app_rows(self.apps, self.status, self.search_var.get())

    def _fill_list(self):
        rows = self._rows()
        for row in rows:
            if row["package"] in self.pending and row["marked"] is not None:
                row["marked"] = self.pending[row["package"]]
                row["risky"] = row["risky"] and not row["marked"]
        searching = bool(self.search_var.get().strip())
        if rows:
            empty = ""
        elif not self.status:
            empty = "Apps vises her, når telefonen er forbundet."
        elif not self.status.get("deviceOwner"):
            empty = "Der er ingen apps at vise, fordi appen ikke styrer telefonen."
        elif not actions.is_current_phone_app(self.status):
            empty = "Apps vises her, når telefon-appen er opdateret."
        elif searching:
            empty = "Ingen apps passer på søgningen."
        else:
            empty = "Telefonen sendte ingen apps."
        self.app_list.show(rows, empty, searching)

    def _set_busy(self, busy, text=None):
        self.busy = busy
        if text:
            self._message(text)
        self.root.configure(cursor="watch" if busy else "")
        self._update_buttons()

    def _update_buttons(self):
        self.lock_button.set_enabled(self._ready())
        self.refresh_button.set_enabled(not self.busy)
        menu_state = "disabled" if self.busy else "normal"
        for index in (0, 2):
            self.advanced_menu.entryconfigure(index, state=menu_state)

    def _message(self, text):
        self.message_var.set(text)


def _wrap(container, *labels):
    """Lets the labels' text wrap at the container's width."""
    def resize(event):
        if event.width > 1:
            for label in labels:
                label.configure(wraplength=event.width)

    container.bind("<Configure>", resize, add="+")


def _first_letter(name):
    return next((char.upper() for char in name if char.isalnum()), "?")


def _join(first, more):
    return "\n".join(line for line in [first] + list(more) if line)


def _enable_sharp_text_on_windows():
    if os.name != "nt":
        return
    try:
        import ctypes

        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except (AttributeError, OSError):
        pass


def _show_callback_error(exc, value, tb):
    # Under pyw there is no console, so errors inside the window would otherwise vanish.
    messagebox.showerror(TITLE, "Programmet fik en fejl:\n\n" + "".join(traceback.format_exception(exc, value, tb)))


def main():
    _enable_sharp_text_on_windows()
    root = tk.Tk()
    root.report_callback_exception = _show_callback_error
    App(root)
    root.mainloop()
