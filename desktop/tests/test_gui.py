"""Opens the real window with a fake phone. Skipped where there is no screen or tkinter."""

import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

try:
    import tkinter as tk

    _root = tk.Tk()
    _root.destroy()
    HAVE_SCREEN = True
except Exception:  # noqa: BLE001 - no tkinter or no display
    HAVE_SCREEN = False


MESSENGER = "com.facebook.orca"
APPS = (
    ("com.android.chrome", "Chrome", True),
    ("org.mozilla.firefox", "Firefox", True),
    ("com.android.vending", "Google Play Butik", False),
    (MESSENGER, "Messenger", False),
)


class FakePhone:
    """Behaves like the phone app: marked apps are hidden while the phone is locked."""

    def __init__(self):
        self.locked = False
        self.marked = {"com.android.chrome", "com.android.vending"}
        self.calls = []
        self.blocking = False
        self.service_on = False
        self.released = False
        self.old_app = False
        # The watcher's permissions (granted by the PC); refuse_grant makes the grant fail.
        self.granted = False
        self.refuse_grant = False

    def connect(self):
        return "ABC123"

    def uninstall_app(self):
        self.calls.append(("uninstall", None))
        return None

    def enable_blocker(self, component):
        self.calls.append(("enable_blocker", component))
        if self.refuse_grant:
            self.service_on = True  # falls back to the older always-on way
            return ["permission"]
        self.granted = True
        return []

    def disable_blocker(self, component):
        self.calls.append(("disable_blocker", component))
        self.service_on = False

    def hidden(self, package):
        return self.locked and package in self.marked

    def call(self, method, arg=None):
        self.calls.append((method, arg))
        if method == "status":
            if self.released:
                return {"ok": True, "protocol": 3, "deviceOwner": False, "android": "14", "appVersion": "0.3.0"}
            status = {
                "ok": True, "protocol": 3, "deviceOwner": True, "locked": self.locked, "protected": True,
                "android": "14", "appVersion": "0.3.0",
                "marked": [{"package": p, "label": p, "hidden": self.hidden(p)} for p in sorted(self.marked)],
                "unmarkedBrowsers": [] if "org.mozilla.firefox" in self.marked
                else [{"package": "org.mozilla.firefox", "label": "Firefox"}],
                "unmarkedAdbApps": [],
                "blockingEnabled": self.blocking,
                "blockerConnected": self.service_on,
                "blockerInSetting": self.service_on,
                "watcherReady": self.granted,
                "watcherRunning": self.granted and self.blocking,
                "blockerFailed": False,
                "blockerComponent": "io.github.tbmagi.smartdumbphone/io.github.tbmagi.smartdumbphone.BlockerService",
                "ruleCount": 2,
                "guardedApps": [{"package": MESSENGER, "label": "Messenger"}],
            }
            if self.old_app:
                del status["protocol"]
            return status
        if method == "list":
            return {"ok": True, "apps": [
                {"package": p, "label": label, "installed": True, "hidden": self.hidden(p),
                 "marked": p in self.marked, "launchable": True, "browser": browser, "protected": False}
                for p, label, browser in APPS
            ] + [{"package": "com.android.settings", "label": "Indstillinger", "installed": True,
                  "hidden": False, "marked": False, "launchable": True, "browser": False, "protected": True}]}
        if method == "lock":
            self.locked = True
        elif method == "unlock":
            self.locked = False
        elif method == "mark":
            self.marked.add(arg)
            return {"ok": True, "package": arg, "marked": True, "hidden": self.hidden(arg)}
        elif method == "unmark":
            self.marked.discard(arg)
            return {"ok": True, "package": arg, "marked": False, "hidden": False}
        elif method == "release":
            self.released = True
        elif method == "setblocking":
            self.blocking = (arg == "on")
        elif method == "capture":
            return {"ok": True, "screen": {"package": MESSENGER, "activity": "x", "nodes": []}}
        return {"ok": True}


@unittest.skipUnless(HAVE_SCREEN, "needs tkinter and a screen")
class GuiTest(unittest.TestCase):
    def setUp(self):
        from smartdumbphone import gui

        self.gui = gui
        self.root = tk.Tk()
        self.phone = FakePhone()
        self.app = gui.App(self.root, phone=self.phone)
        self.wait_until_idle()

    def tearDown(self):
        # Cancel pending timers so they do not fire after the window is gone, then destroy it
        # (some tests replace root.destroy to see whether the program tried to close).
        for job in self.root.tk.splitlist(self.root.tk.call("after", "info")):
            self.root.after_cancel(job)
        tk.Tk.destroy(self.root)

    def wait_until_idle(self, seconds=5):
        end = time.time() + seconds
        while time.time() < end:
            self.root.update()
            if not self.app.busy:
                return
            time.sleep(0.02)
        self.fail("the window stayed busy")

    def marked(self, package):
        return self.app.app_list.row(package)["marked"]

    def click(self, package, part):
        """Clicks the middle of part of an app's row ('toggle', 'extra' or 'name'), like a user would."""
        app_list = self.app.app_list
        self.root.update()
        app_list.see(package)
        self.root.update()
        x0, y0, x1, y1 = app_list.bbox(package, part)
        app_list.canvas.event_generate("<Button-1>", x=int((x0 + x1) / 2), y=int((y0 + y1) / 2))
        self.wait_until_idle()

    def click_lock(self):
        self.root.update()
        size = int(self.app.lock_button.cget("width"))
        self.app.lock_button.event_generate("<Button-1>", x=size // 2, y=size // 2)
        self.wait_until_idle()

    def test_shows_status_list_and_hint(self):
        self.assertIn("Android 14", self.app.connection_var.get())
        self.assertEqual(self.app.mode_var.get(), "Telefonen er åben")
        self.assertEqual((self.app.lock_button.kind, self.app.lock_button.word), ("open", "ÅBEN"))
        self.assertTrue(self.app.lock_button.enabled)
        self.assertIn("låse telefonen", self.app.action_var.get())
        self.assertTrue(self.marked("com.android.chrome"))
        self.assertFalse(self.marked("org.mozilla.firefox"))
        self.assertIsNone(self.marked("com.android.settings"))
        self.assertIn("Firefox", self.app.hint_var.get())
        self.assertTrue(self.app.hint_card.winfo_ismapped())

    def test_groups_marked_apps_first(self):
        # Hidden when locked first; then the always-visible apps, risky ones first and the
        # apps that cannot be hidden last.
        self.assertEqual(self.app.app_list.packages(),
                         ["com.android.chrome", "com.android.vending", "org.mozilla.firefox", MESSENGER,
                          "com.android.settings"])

    def test_protected_app_has_no_switch(self):
        self.root.update()
        self.assertIsNone(self.app.app_list.bbox("com.android.settings", "toggle"))
        self.assertIsNotNone(self.app.app_list.bbox("org.mozilla.firefox", "toggle"))
        self.app._toggle_marks(["com.android.settings"])
        self.assertIn("kan ikke skjules", self.app.message_var.get())
        self.assertFalse(any(c[0] in ("mark", "unmark") for c in self.phone.calls))

    def test_lock_button_locks_and_opens(self):
        self.click_lock()
        self.assertIn(("lock", None), self.phone.calls)
        self.assertEqual(self.app.mode_var.get(), "Telefonen er låst")
        self.assertEqual((self.app.lock_button.kind, self.app.lock_button.word), ("locked", "LÅST"))
        self.assertIn("2 apps er skjult", self.app.detail_var.get())
        self.click_lock()
        self.assertIn(("unlock", None), self.phone.calls)
        self.assertEqual(self.app.mode_var.get(), "Telefonen er åben")

    def test_lock_button_does_nothing_while_busy(self):
        self.app.busy = True
        self.app._lock_clicked()
        self.app.busy = False
        self.assertNotIn(("lock", None), self.phone.calls)
        self.assertIn("Vent", self.app.message_var.get())

    def test_click_switch_marks_app(self):
        self.click("org.mozilla.firefox", "toggle")
        self.assertIn(("mark", "org.mozilla.firefox"), self.phone.calls)
        self.assertTrue(self.marked("org.mozilla.firefox"))
        self.assertEqual(self.app.hint_var.get(), "")
        self.assertFalse(self.app.hint_card.winfo_ismapped())
        self.assertEqual(self.app.app_list.packages()[:3],
                         ["com.android.chrome", "org.mozilla.firefox", "com.android.vending"])
        # Only the status is read again after a mark, not the whole list.
        self.assertEqual(self.phone.calls[-1], ("status", None))

    def test_click_switch_unmarks_app(self):
        self.click("com.android.chrome", "toggle")
        self.assertIn(("unmark", "com.android.chrome"), self.phone.calls)
        self.assertFalse(self.marked("com.android.chrome"))

    def test_switch_moves_before_the_phone_answers(self):
        self.app._toggle_marks(["org.mozilla.firefox"])
        self.assertTrue(self.app.busy)
        self.assertTrue(self.marked("org.mozilla.firefox"))
        self.wait_until_idle()
        self.assertEqual(self.app.pending, {})
        self.assertTrue(self.marked("org.mozilla.firefox"))

    def test_refused_mark_shows_the_real_state(self):
        from smartdumbphone.phone import PhoneError

        original = self.phone.call

        def refuse(method, arg=None):
            if method == "mark":
                raise PhoneError("Afvist.")
            return original(method, arg)

        self.phone.call = refuse
        self.click("org.mozilla.firefox", "toggle")
        self.assertFalse(self.marked("org.mozilla.firefox"))
        self.assertIn("Afvist.", self.app.message_var.get())

    def test_marking_while_locked_hides_at_once(self):
        self.app.toggle_lock()
        self.wait_until_idle()
        self.click("org.mozilla.firefox", "toggle")
        self.assertTrue(self.marked("org.mozilla.firefox"))
        self.assertIn("med det samme", self.app.message_var.get())

    def test_space_marks_the_keyboard_row(self):
        app_list = self.app.app_list
        app_list._move(1)
        app_list._move(1)
        app_list._move(1)
        self.assertEqual(app_list.focus, "org.mozilla.firefox")
        app_list._space(None)
        self.wait_until_idle()
        self.assertIn(("mark", "org.mozilla.firefox"), self.phone.calls)

    def test_clicking_name_does_not_toggle(self):
        self.click("org.mozilla.firefox", "name")
        self.assertNotIn(("mark", "org.mozilla.firefox"), self.phone.calls)

    def test_search(self):
        self.app.search_var.set("fire")
        self.assertEqual(self.app.app_list.packages(), ["org.mozilla.firefox"])
        self.assertFalse(self.app.search_hint.winfo_ismapped())
        self.app.search_var.set("zzz")
        self.assertEqual(self.app.app_list.packages(), [])
        self.assertIn("søgningen", self.app.app_list.empty_text)
        self.app.search_var.set("")
        self.root.update()
        self.assertEqual(len(self.app.app_list.packages()), 5)
        self.assertTrue(self.app.search_hint.winfo_ismapped())

    def test_only_messenger_has_extra(self):
        rows = {p: self.app.app_list.row(p) for p in self.app.app_list.packages()}
        self.assertEqual(rows[MESSENGER]["extra"]["text"], "Bloker browser: Nej")
        self.assertEqual([p for p, row in rows.items() if row["extra"]], [MESSENGER])

    def test_click_messenger_extra_turns_blocking_on_and_off(self):
        self.click(MESSENGER, "extra")
        self.assertIn(("setblocking", "on"), self.phone.calls)
        self.assertTrue(any(c[0] == "enable_blocker" for c in self.phone.calls))
        self.assertEqual(self.app.app_list.row(MESSENGER)["extra"],
                         {"text": "Bloker browser: Ja", "tone": "on", "note": ""})
        self.assertIn("kun tændt, mens Messenger er åben", self.app.message_var.get())
        self.click(MESSENGER, "extra")
        self.assertIn(("setblocking", "off"), self.phone.calls)
        self.assertTrue(any(c[0] == "disable_blocker" for c in self.phone.calls))
        self.assertEqual(self.app.app_list.row(MESSENGER)["extra"]["text"], "Bloker browser: Nej")

    def test_refused_permission_explains_and_keeps_blocking_on(self):
        self.phone.refuse_grant = True
        self.click(MESSENGER, "extra")
        self.assertIn("tilladelsesovervågning", self.app.message_var.get())
        extra = self.app.app_list.row(MESSENGER)["extra"]
        self.assertEqual((extra["text"], extra["tone"]), ("Bloker browser: Ja", "warn"))
        self.assertIn("opdatere", extra["note"])

    def test_always_on_blocking_offers_upgrade(self):
        from unittest import mock

        # The older way: blocking on all the time, no watcher permissions yet.
        self.phone.blocking = True
        self.phone.service_on = True
        self.app.refresh()
        self.wait_until_idle()
        self.assertIn("opdatere", self.app.app_list.row(MESSENGER)["extra"]["note"])
        with mock.patch.object(self.gui.messagebox, "askyesnocancel", return_value=True):
            self.click(MESSENGER, "extra")
        self.assertTrue(self.phone.granted)
        self.assertEqual(self.app.app_list.row(MESSENGER)["extra"]["tone"], "on")

    def test_always_on_blocking_can_be_turned_off(self):
        from unittest import mock

        self.phone.blocking = True
        self.phone.service_on = True
        self.app.refresh()
        self.wait_until_idle()
        with mock.patch.object(self.gui.messagebox, "askyesnocancel", return_value=False):
            self.click(MESSENGER, "extra")
        self.assertIn(("setblocking", "off"), self.phone.calls)
        self.assertEqual(self.app.app_list.row(MESSENGER)["extra"]["text"], "Bloker browser: Nej")

    def test_always_on_dialog_cancel_does_nothing(self):
        from unittest import mock

        self.phone.blocking = True
        self.phone.service_on = True
        self.app.refresh()
        self.wait_until_idle()
        with mock.patch.object(self.gui.messagebox, "askyesnocancel", return_value=None):
            self.click(MESSENGER, "extra")
        self.assertFalse(any(c[0] in ("setblocking", "enable_blocker") for c in self.phone.calls))

    def test_failed_action_refreshes_state_and_keeps_error(self):
        original = self.phone.call

        def failing_lock(method, arg=None):
            if method == "lock":
                from smartdumbphone.phone import PhoneError
                raise PhoneError("Telefonen svarede ikke i tide.")
            return original(method, arg)

        self.phone.call = failing_lock
        self.app.toggle_lock()
        self.wait_until_idle()
        self.wait_until_idle()
        self.assertEqual(self.app.message_var.get(), "Telefonen svarede ikke i tide.")
        self.assertEqual(self.app.mode_var.get(), "Telefonen er åben")

    def test_no_connection_is_shown_and_retried(self):
        from smartdumbphone.phone import PhoneError

        def connect():
            raise PhoneError("Ingen telefon fundet.")

        self.phone.connect = connect
        self.app.refresh()
        self.wait_until_idle()
        self.assertEqual(self.app.mode_var.get(), "Ingen forbindelse")
        self.assertEqual(self.app.lock_button.kind, "none")
        self.assertFalse(self.app.lock_button.enabled)
        self.assertEqual(self.app.app_list.packages(), [])
        self.assertIn("forbundet", self.app.app_list.empty_text)
        self.assertIsNotNone(self.app._retry_job)
        self.app._lock_clicked()
        self.assertEqual(self.app.message_var.get(), self.gui.NO_CONNECTION)

    def test_mouse_wheel_scrolls_the_list(self):
        self.root.geometry("430x480")
        self.root.update()
        canvas = self.app.app_list.canvas

        class Wheel:
            x_root = canvas.winfo_rootx() + 20
            y_root = canvas.winfo_rooty() + 10
            num = "??"
            delta = -120

        self.assertEqual(canvas.yview()[0], 0.0)
        self.app._on_wheel(Wheel)
        self.assertGreater(canvas.yview()[0], 0.0)

    def test_old_phone_app_is_reported(self):
        self.phone.old_app = True
        self.app.refresh()
        self.wait_until_idle()
        self.assertEqual(self.app.mode_var.get(), "Telefon-appen skal opdateres")
        self.assertIn("for gammel", self.app.message_var.get())
        self.assertEqual(self.app.app_list.packages(), [])
        self.assertFalse(self.app.lock_button.enabled)

    def test_close_while_open_offers_to_lock(self):
        from unittest import mock

        destroyed = []
        self.root.destroy = lambda: destroyed.append(True)
        with mock.patch.object(self.gui.messagebox, "askyesnocancel", return_value=True):
            self.app._on_close()
        self.wait_until_idle()
        self.assertIn(("lock", None), self.phone.calls)
        self.assertEqual(destroyed, [True])

    def test_close_cancel_stays_open(self):
        from unittest import mock

        destroyed = []
        self.root.destroy = lambda: destroyed.append(True)
        with mock.patch.object(self.gui.messagebox, "askyesnocancel", return_value=None):
            self.app._on_close()
        self.assertEqual(destroyed, [])
        self.assertNotIn(("lock", None), self.phone.calls)

    def test_close_when_locked_closes_without_asking(self):
        from unittest import mock

        self.app.toggle_lock()
        self.wait_until_idle()
        destroyed = []
        self.root.destroy = lambda: destroyed.append(True)
        with mock.patch.object(self.gui.messagebox, "askyesnocancel") as ask:
            self.app._on_close()
        ask.assert_not_called()
        self.assertEqual(destroyed, [True])

    def test_release_unhides_and_uninstalls(self):
        from unittest import mock

        with mock.patch.object(self.gui.messagebox, "askyesno", return_value=True):
            self.app.release()
        self.wait_until_idle()
        self.assertIn(("release", "JA"), self.phone.calls)
        self.assertIn(("uninstall", None), self.phone.calls)
        self.assertEqual(self.app.mode_var.get(), "Appen er fjernet fra telefonen")
        self.assertEqual(self.app.lock_button.kind, "none")
        self.assertIn("afinstalleret", self.app.message_var.get())

    def test_release_refused_when_not_connected(self):
        from unittest import mock

        self.app.status = {}
        with mock.patch.object(self.gui.messagebox, "askyesno") as ask:
            self.app.release()
        ask.assert_not_called()
        self.assertIn("ingen forbindelse", self.app.message_var.get())

    def test_action_error_survives_failed_refetch(self):
        from smartdumbphone.phone import PhoneError

        original = self.phone.call
        state = {"unplugged": False}

        def call(method, arg=None):
            if method == "lock":
                state["unplugged"] = True
                raise PhoneError("Telefonen svarede ikke i tide.")
            return original(method, arg)

        def connect():
            if state["unplugged"]:
                raise PhoneError("Ingen telefon fundet.")
            return "ABC123"

        self.phone.call = call
        self.phone.connect = connect
        self.app.toggle_lock()
        self.wait_until_idle()
        message = self.app.message_var.get()
        self.assertIn("Telefonen svarede ikke i tide.", message)
        self.assertIn("Ingen telefon fundet.", message)

    def test_capture_needs_running_service(self):
        self.app.capture_screen()
        self.assertNotIn(("capture", None), self.phone.calls)
        self.assertIn("slået til", self.app.message_var.get())


if __name__ == "__main__":
    unittest.main()
