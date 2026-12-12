"""The window: the phone's state and one big lock/open button at the top, the app list below."""

import os
import queue
import threading
import time
import tkinter as tk
import traceback
from tkinter import font, messagebox, ttk

from . import actions
from .phone import Phone, PhoneError, find_adb, program_dir

TITLE = "DumbSmartPhone"
RETRY_MS = 5000
NO_ADB = (
    "Programmet kan ikke finde adb. Installer Android Studio, eller læg mappen "
    "platform-tools ved siden af programmet, og tryk Opdater. Se docs\\pc-program.md."
)
OLD_PHONE_APP = (
    "Telefon-appen er for gammel til dette program. Byg og installer den nye version "
    "(se docs\\opsaetning.md, afsnittet Opdatering af telefon-appen), og tryk Opdater."
)
BUSY = "Vent et øjeblik, programmet taler med telefonen."

MODE_COLORS = {
    "locked": "#1b7f3b",
    "open": "#b35c00",
    "other": "#555555",
}
RISKY_COLOR = "#b00020"
FIXED_COLOR = "#9a9a9a"

# Tree column ids, in the order they are shown after the checkbox column (#0).
COLUMNS = ("name", "note", "extra")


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

        self._build()
        self._update_buttons()
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        self.root.after(100, self._poll_results)
        self.refresh()

    # ----- Layout -----

    def _build(self):
        root = self.root
        root.title(TITLE)
        root.geometry("860x640")
        root.minsize(640, 480)

        base = font.nametofont("TkDefaultFont")
        size = abs(base.actual("size")) or 10
        family = base.actual("family")
        self.title_font = font.Font(root, family=family, size=round(size * 1.6), weight="bold")
        big_button_font = font.Font(root, family=family, size=round(size * 1.25), weight="bold")
        style = ttk.Style(root)
        style.configure("Big.TButton", font=big_button_font, padding=(18, 8))

        menu = tk.Menu(root)
        self.advanced_menu = tk.Menu(menu, tearoff=False)
        self.advanced_menu.add_command(
            label="Gem Messengers skærm (til nye blokeringsregler) …", command=self.capture_screen
        )
        self.advanced_menu.add_separator()
        self.advanced_menu.add_command(label="Nødudgang: fjern det hele fra telefonen …", command=self.release)
        menu.add_cascade(label="Avanceret", menu=self.advanced_menu)
        root.config(menu=menu)

        top = ttk.Frame(root, padding=(16, 12, 16, 6))
        top.pack(fill="x")

        self.connection_var = tk.StringVar(value="Forbinder til telefonen …")
        tk.Label(top, textvariable=self.connection_var, fg="#666666", anchor="w").pack(anchor="w")

        state_row = ttk.Frame(top)
        state_row.pack(fill="x", pady=(6, 0))
        self.lock_button = ttk.Button(state_row, text="Lås telefonen", style="Big.TButton", command=self.toggle_lock)
        self.lock_button.pack(side="right", padx=(12, 0))
        self.mode_var = tk.StringVar(value="")
        self.mode_label = tk.Label(state_row, textvariable=self.mode_var, font=self.title_font, anchor="w")
        self.mode_label.pack(anchor="w", fill="x")
        self.detail_var = tk.StringVar(value="")
        self.detail_label = tk.Label(state_row, textvariable=self.detail_var, anchor="w", justify="left",
                                     wraplength=620)
        self.detail_label.pack(anchor="w", fill="x")

        middle = ttk.Frame(root, padding=(16, 10, 16, 0))
        middle.pack(fill="both", expand=True)

        tk.Label(
            middle,
            text="Sæt flueben ved de apps, der skal skjules, når telefonen er låst.",
            anchor="w", justify="left",
        ).pack(anchor="w", fill="x")
        self.hint_var = tk.StringVar()
        self.hint_label = tk.Label(middle, textvariable=self.hint_var, fg=RISKY_COLOR, anchor="w", justify="left",
                                   wraplength=780)

        self.search_row = ttk.Frame(middle)
        self.search_row.pack(fill="x", pady=(8, 6))
        ttk.Label(self.search_row, text="Søg:").pack(side="left")
        self.search_var = tk.StringVar()
        self.search_var.trace_add("write", lambda *_: self._fill_list())
        ttk.Entry(self.search_row, textvariable=self.search_var, width=30).pack(side="left", padx=(6, 12))
        self.refresh_button = ttk.Button(self.search_row, text="Opdater", command=self.refresh)
        self.refresh_button.pack(side="right")

        # Tk 8.6 keeps list rows 20 pixels high even on a scaled (e.g. 150 %) screen,
        # which cuts off the text. Size the rows from the font, like Tk 9 does.
        line_height = base.metrics("linespace")
        style.configure("Treeview", rowheight=line_height + 8)
        box = max(13, round(line_height * 0.75))
        self.box_images = {
            True: _checkbox_image(root, box, True),
            False: _checkbox_image(root, box, False),
        }

        table = ttk.Frame(middle)
        table.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(table, columns=COLUMNS, show="tree headings", selectmode="extended")
        check_title = "Skjul når låst"
        self.tree.heading("#0", text=check_title, anchor="w")
        self.tree.column("#0", width=base.measure(check_title) + 40, minwidth=box + 30, stretch=False, anchor="w")
        for column, title, width in (
            ("name", "App", 240),
            ("note", "Bemærkning", 240),
            ("extra", "Ekstra (klik for at ændre)", 260),
        ):
            self.tree.heading(column, text=title, anchor="w")
            self.tree.column(column, width=width, anchor="w")
        self.tree.tag_configure("risky", foreground=RISKY_COLOR)
        self.tree.tag_configure("fixed", foreground=FIXED_COLOR)
        self.tree.bind("<Button-1>", self._on_click)
        self.tree.bind("<space>", self._on_space)
        scrollbar = ttk.Scrollbar(table, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scrollbar.set)
        self.tree.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        self.message_var = tk.StringVar()
        ttk.Label(root, textvariable=self.message_var, padding=(16, 8, 16, 12), wraplength=820, justify="left").pack(
            fill="x"
        )

    # ----- Actions -----

    def refresh(self, busy_text="Henter status fra telefonen …"):
        if self.phone is None:
            adb = find_adb(program_dir())
            if adb is None:
                self.connection_var.set("adb blev ikke fundet")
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

        self._run(work, done, None)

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
                "Programmet har ingen forbindelse til telefon-appen. Sæt kablet i, og tryk Opdater. "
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
            self.mode_var.set("Appen er fjernet fra telefonen")
            self.detail_var.set("")
            self.mode_label.configure(fg=MODE_COLORS["other"])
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

    # ----- Clicks in the list -----

    def _on_click(self, event):
        if self.tree.identify_region(event.x, event.y) not in ("tree", "cell"):
            return None
        package = self.tree.identify_row(event.y)
        if not package:
            return None
        column = self.tree.identify_column(event.x)
        # The clicks handled below skip the list's own click handling, which gives it focus.
        self.tree.focus_set()
        if column == "#0":
            self.tree.selection_set([package])
            self.tree.focus(package)
            self._toggle_marks([package])
            return "break"
        if column == "#%d" % (COLUMNS.index("extra") + 1) and self.tree.set(package, "extra"):
            self.tree.selection_set([package])
            self.tree.focus(package)
            self._extra_clicked(package)
            return "break"
        return None

    def _on_space(self, _event):
        packages = list(self.tree.selection())
        if packages:
            self._toggle_marks(packages)
        return "break"

    def _toggle_marks(self, packages):
        if not self._ready():
            self._message(BUSY if self.busy else "Der er ikke forbindelse til telefon-appen.")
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
            self._message(BUSY if self.busy else "Der er ikke forbindelse til telefon-appen.")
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
        self.connection_var.set(
            "Telefon forbundet · Android %s · app-version %s"
            % (status.get("android", "?"), status.get("appVersion", "?"))
        )
        old_app = status.get("deviceOwner") and not actions.is_current_phone_app(status)
        if old_app:
            self.mode_var.set("Telefon-appen skal opdateres")
            self.detail_var.set("")
            self.mode_label.configure(fg=MODE_COLORS["other"])
        else:
            self.mode_var.set(actions.mode_title(status))
            self.detail_var.set(actions.mode_detail(status))
            if not status.get("deviceOwner"):
                color = MODE_COLORS["other"]
            elif status.get("locked"):
                color = MODE_COLORS["locked"]
            else:
                color = MODE_COLORS["open"]
            self.mode_label.configure(fg=color)
        self.lock_button.configure(text=actions.lock_button_text(status))
        self._show_hint("" if old_app else actions.hint(status))
        self._fill_list()
        self._update_buttons()
        if old_app:
            text = OLD_PHONE_APP
        self._message(_join(self._take_action_error(), [text] if text else []))

    def _show_error(self, error, retry):
        # Something went wrong: stay open so the user can see it, even if they asked to close.
        self._close_when_done = False
        if retry:
            # Probably not connected: show that, and try again by itself in a moment.
            self._message(_join(self._action_error, [error]))
            self.status, self.apps = {}, []
            self.connection_var.set("Ingen forbindelse til telefonen")
            self.mode_var.set("")
            self.detail_var.set("Sæt telefonen i med USB-kablet. Programmet prøver igen af sig selv.")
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
            self.hint_label.pack(anchor="w", fill="x", pady=(4, 0), before=self.search_row)
        else:
            self.hint_label.pack_forget()

    def _rows(self):
        if not actions.is_current_phone_app(self.status):
            return []
        return actions.app_rows(self.apps, self.status, self.search_var.get())

    def _fill_list(self):
        selected = set(self.tree.selection())
        self.tree.delete(*self.tree.get_children())
        for row in self._rows():
            if row["marked"] is None:
                tag, image = "fixed", ""
            else:
                tag = "risky" if row["risky"] else ""
                image = self.box_images[row["marked"]]
            self.tree.insert(
                "", "end", iid=row["package"], image=image,
                values=(row["name"], row["note"], row["extra"]), tags=(tag,),
            )
        still_there = [package for package in selected if self.tree.exists(package)]
        if still_there:
            self.tree.selection_set(still_there)

    def _set_busy(self, busy, text=None):
        self.busy = busy
        if text:
            self._message(text)
        self.root.configure(cursor="watch" if busy else "")
        self._update_buttons()

    def _update_buttons(self):
        self.lock_button.state(["!disabled"] if self._ready() else ["disabled"])
        self.refresh_button.state(["disabled"] if self.busy else ["!disabled"])
        menu_state = "disabled" if self.busy else "normal"
        for index in (0, 2):
            self.advanced_menu.entryconfigure(index, state=menu_state)

    def _message(self, text):
        self.message_var.set(text)


def _checkbox_image(root, size, checked):
    """Draws a checkbox, so it looks the same with every Tk version and font."""
    image = tk.PhotoImage(master=root, width=size, height=size)
    border, fill = ("#1f5fa8", "#1f5fa8") if checked else ("#6b6b6b", "#ffffff")
    image.put(border, to=(0, 0, size, size))
    image.put(fill, to=(1, 1, size - 1, size - 1))
    if checked:
        # A white tick: down from the left, then up to the right.
        thick = max(2, size // 7)
        points = [(0.22, 0.52), (0.42, 0.72), (0.78, 0.28)]
        for (x1, y1), (x2, y2) in zip(points, points[1:]):
            steps = size * 2
            for i in range(steps + 1):
                x = round((x1 + (x2 - x1) * i / steps) * size)
                y = round((y1 + (y2 - y1) * i / steps) * size)
                image.put("#ffffff", to=(x - thick // 2, y - thick // 2, x - thick // 2 + thick, y - thick // 2 + thick))
    return image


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
