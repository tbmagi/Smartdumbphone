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

    def checked(self, package):
        return self.app.tree.item(package, "image") == (str(self.app.box_images[True]),)

    def click(self, package, column):
        """Clicks the middle of a cell in the list, like a user would."""
        self.root.update()
        x, y, width, height = self.app.tree.bbox(package, column)
        self.app.tree.event_generate("<Button-1>", x=x + width // 2, y=y + height // 2)
        self.wait_until_idle()

    def test_shows_status_list_and_hint(self):
        self.assertIn("Android 14", self.app.connection_var.get())
        self.assertEqual(self.app.mode_var.get(), "Telefonen er ÅBEN")
        self.assertEqual(self.app.lock_button.cget("text"), "Lås telefonen")
        self.assertEqual(set(self.app.tree.get_children()),
                         {"com.android.chrome", "org.mozilla.firefox", "com.android.vending", MESSENGER,
                          "com.android.settings"})
        self.assertTrue(self.checked("com.android.chrome"))
        self.assertFalse(self.checked("org.mozilla.firefox"))
        self.assertEqual(self.app.tree.item("com.android.settings", "image"), "")
        self.assertIn("Firefox", self.app.hint_var.get())
        self.assertTrue(self.app.hint_label.winfo_ismapped())

    def test_one_button_locks_and_opens(self):
        self.app.toggle_lock()
        self.wait_until_idle()
        self.assertIn(("lock", None), self.phone.calls)
        self.assertEqual(self.app.mode_var.get(), "Telefonen er LÅST")
        self.assertEqual(self.app.lock_button.cget("text"), "Åbn telefonen")
        self.app.toggle_lock()
        self.wait_until_idle()
        self.assertIn(("unlock", None), self.phone.calls)
        self.assertEqual(self.app.mode_var.get(), "Telefonen er ÅBEN")

    def test_click_checkbox_marks_app(self):
        self.click("org.mozilla.firefox", "#0")
        self.assertIn(("mark", "org.mozilla.firefox"), self.phone.calls)
        self.assertTrue(self.checked("org.mozilla.firefox"))
        self.assertEqual(self.app.hint_var.get(), "")
        self.assertFalse(self.app.hint_label.winfo_ismapped())
        # Only the status is read again after a mark, not the whole list.
        self.assertEqual(self.phone.calls[-1], ("status", None))

    def test_click_checkbox_unmarks_app(self):
        self.click("com.android.chrome", "#0")
        self.assertIn(("unmark", "com.android.chrome"), self.phone.calls)
        self.assertFalse(self.checked("com.android.chrome"))

    def test_marking_while_locked_hides_at_once(self):
        self.app.toggle_lock()
        self.wait_until_idle()
        self.click("org.mozilla.firefox", "#0")
        self.assertTrue(self.checked("org.mozilla.firefox"))
        self.assertIn("med det samme", self.app.message_var.get())

    def test_space_marks_selected_apps(self):
        self.app.tree.selection_set(["org.mozilla.firefox", MESSENGER])
        self.app.tree.focus_set()
        self.app._on_space(None)
        self.wait_until_idle()
        self.assertIn(("mark", "org.mozilla.firefox"), self.phone.calls)
        self.assertIn(("mark", MESSENGER), self.phone.calls)

    def test_protected_app_has_no_checkbox_to_click(self):
        self.click("com.android.settings", "#0")
        self.assertFalse(any(c[0] in ("mark", "unmark") for c in self.phone.calls))

    def test_clicking_name_does_not_toggle(self):
        self.click("org.mozilla.firefox", "name")
        self.assertNotIn(("mark", "org.mozilla.firefox"), self.phone.calls)

    def test_only_messenger_has_extra(self):
        extras = {p: self.app.tree.set(p, "extra") for p in self.app.tree.get_children()}
        self.assertEqual(extras[MESSENGER], "Bloker browser: Nej")
        self.assertEqual([p for p, text in extras.items() if text], [MESSENGER])

    def test_click_messenger_extra_turns_blocking_on_and_off(self):
        self.click(MESSENGER, "extra")
        self.assertIn(("setblocking", "on"), self.phone.calls)
        self.assertTrue(any(c[0] == "enable_blocker" for c in self.phone.calls))
        self.assertEqual(self.app.tree.set(MESSENGER, "extra"), "Bloker browser: Ja")
        self.assertIn("kun tændt, mens Messenger er åben", self.app.message_var.get())
        self.click(MESSENGER, "extra")
        self.assertIn(("setblocking", "off"), self.phone.calls)
        self.assertTrue(any(c[0] == "disable_blocker" for c in self.phone.calls))
        self.assertEqual(self.app.tree.set(MESSENGER, "extra"), "Bloker browser: Nej")

    def test_refused_permission_explains_and_keeps_blocking_on(self):
        self.phone.refuse_grant = True
        self.click(MESSENGER, "extra")
        self.assertIn("tilladelsesovervågning", self.app.message_var.get())
        self.assertEqual(self.app.tree.set(MESSENGER, "extra"), "Bloker browser: Ja (klik for at opdatere)")

    def test_always_on_blocking_offers_upgrade(self):
        from unittest import mock

        # The older way: blocking on all the time, no watcher permissions yet.
        self.phone.blocking = True
        self.phone.service_on = True
        self.app.refresh()
        self.wait_until_idle()
        self.assertEqual(self.app.tree.set(MESSENGER, "extra"), "Bloker browser: Ja (klik for at opdatere)")
        with mock.patch.object(self.gui.messagebox, "askyesnocancel", return_value=True):
            self.click(MESSENGER, "extra")
        self.assertTrue(self.phone.granted)
        self.assertEqual(self.app.tree.set(MESSENGER, "extra"), "Bloker browser: Ja")

    def test_always_on_blocking_can_be_turned_off(self):
        from unittest import mock

        self.phone.blocking = True
        self.phone.service_on = True
        self.app.refresh()
        self.wait_until_idle()
        with mock.patch.object(self.gui.messagebox, "askyesnocancel", return_value=False):
            self.click(MESSENGER, "extra")
        self.assertIn(("setblocking", "off"), self.phone.calls)
        self.assertEqual(self.app.tree.set(MESSENGER, "extra"), "Bloker browser: Nej")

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
        self.assertEqual(self.app.mode_var.get(), "Telefonen er ÅBEN")

    def test_old_phone_app_is_reported(self):
        self.phone.old_app = True
        self.app.refresh()
        self.wait_until_idle()
        self.assertEqual(self.app.mode_var.get(), "Telefon-appen skal opdateres")
        self.assertIn("for gammel", self.app.message_var.get())
        self.assertEqual(self.app.tree.get_children(), ())
        self.assertIn("disabled", self.app.lock_button.state())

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
