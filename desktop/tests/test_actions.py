import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from smartdumbphone import actions  # noqa: E402
from smartdumbphone.phone import PhoneError  # noqa: E402


class FakePhone:
    """Records commands; packages in 'refuse' make mark/unmark fail like the real app."""

    def __init__(self, refuse=()):
        self.calls = []
        self.refuse = set(refuse)

    def call(self, method, arg=None):
        self.calls.append((method, arg))
        if arg in self.refuse:
            raise PhoneError("Afvist: %s" % arg)
        if method in ("mark", "unmark"):
            return {"ok": True, "package": arg, "marked": method == "mark", "hidden": False}
        return {"ok": True}


class LockTest(unittest.TestCase):
    def test_open_phone_is_locked(self):
        phone = FakePhone()
        self.assertTrue(actions.toggle_lock(phone, {"locked": False}))
        self.assertEqual(phone.calls, [("lock", None)])

    def test_locked_phone_is_opened(self):
        phone = FakePhone()
        self.assertFalse(actions.toggle_lock(phone, {"locked": True}))
        self.assertEqual(phone.calls, [("unlock", None)])

    def test_lock_failure_is_raised(self):
        class Broken(FakePhone):
            def call(self, method, arg=None):
                raise PhoneError("nej")

        with self.assertRaises(PhoneError):
            actions.toggle_lock(Broken(), {})


class SetMarkedTest(unittest.TestCase):
    def test_mark_and_unmark(self):
        phone = FakePhone()
        self.assertTrue(actions.set_marked(phone, "a", True)["marked"])
        self.assertFalse(actions.set_marked(phone, "a", False)["marked"])
        self.assertEqual(phone.calls, [("mark", "a"), ("unmark", "a")])

    def test_refusal_is_raised(self):
        with self.assertRaises(PhoneError):
            actions.set_marked(FakePhone(refuse={"a"}), "a", True)


STATUS = {
    "protocol": 3,
    "deviceOwner": True,
    "locked": True,
    "protected": True,
    "marked": [{"package": "com.android.chrome", "label": "Chrome", "hidden": True}],
    "unmarkedBrowsers": [{"package": "org.mozilla.firefox", "label": "Firefox"}],
    "unmarkedAdbApps": [{"package": "moe.shizuku.privileged.api", "label": "Shizuku"}],
}

APPS = [
    {"package": "com.android.chrome", "label": "Chrome", "installed": True, "hidden": True, "marked": True,
     "launchable": True, "browser": True, "protected": False},
    {"package": "org.mozilla.firefox", "label": "Firefox", "installed": True, "hidden": False,
     "launchable": True, "browser": True, "protected": False},
    {"package": "com.android.vending", "label": "Google Play Butik", "installed": False, "hidden": False,
     "launchable": True, "browser": False, "protected": False},
    {"package": "moe.shizuku.privileged.api", "label": "Shizuku", "installed": True, "hidden": False,
     "launchable": True, "browser": False, "protected": False},
    {"package": "com.facebook.orca", "label": "Messenger", "installed": True, "hidden": False,
     "launchable": True, "browser": False, "protected": False},
    {"package": "com.android.providers.settings", "label": "Settings Storage", "installed": True,
     "hidden": False, "launchable": False, "browser": False, "protected": True},
    {"package": "com.android.settings", "label": "Indstillinger", "installed": True, "hidden": False,
     "launchable": True, "browser": False, "protected": True},
]


class BlockingTest(unittest.TestCase):
    def test_states(self):
        self.assertEqual(actions.blocking_state({}), "off")
        base = {"blockingEnabled": True, "ruleCount": 2}
        self.assertEqual(actions.blocking_state({"blockingEnabled": True, "ruleCount": 0}), "norules")
        # With the watcher's permissions: on only while Messenger is open.
        watcher = dict(base, watcherReady=True)
        self.assertEqual(actions.blocking_state(dict(watcher, watcherRunning=True)), "on")
        self.assertEqual(actions.blocking_state(watcher), "starting")
        # Without them: the older always-on way, or switched off on the phone.
        self.assertEqual(actions.blocking_state(dict(base, blockerConnected=True)), "always_on")
        self.assertEqual(actions.blocking_state(dict(base, blockerInSetting=True)), "starting")
        self.assertEqual(actions.blocking_state(dict(base)), "disabled_on_phone")

    def test_extra_texts(self):
        on = {"blockingEnabled": True, "ruleCount": 2, "watcherReady": True, "watcherRunning": True}
        self.assertEqual(actions.messenger_extra(on), {"text": "Bloker browser: Ja", "tone": "on", "note": ""})
        failed = actions.messenger_extra(dict(on, blockerFailed=True))
        self.assertEqual((failed["tone"], failed["note"]), ("warn", "Virkede ikke sidst"))
        self.assertEqual(actions.messenger_extra({}), {"text": "Bloker browser: Nej", "tone": "off", "note": ""})
        self.assertIn("Batteri", actions.hint(dict(on, blockerFailed=True)))
        self.assertEqual(actions.hint(on), "")
        always = {"blockingEnabled": True, "ruleCount": 2, "blockerConnected": True}
        self.assertIn("opdatere", actions.messenger_extra(always)["note"])
        self.assertIn("bankvenlig", actions.blocking_text(always))

    def test_problem_texts(self):
        self.assertIn("tilladelsesovervågning", actions.enable_problems_text(["permission"]))
        self.assertIn("se, hvilken app", actions.enable_problems_text(["usage"]))
        self.assertEqual(actions.enable_problems_text([]), "")

    def test_toggle_direction(self):
        self.assertTrue(actions.blocking_turn_on("off"))
        self.assertTrue(actions.blocking_turn_on("disabled_on_phone"))
        self.assertFalse(actions.blocking_turn_on("on"))
        self.assertFalse(actions.blocking_turn_on("starting"))

    def test_starting_text_makes_no_hidden_claim(self):
        text = actions.blocking_text({"blockingEnabled": True, "ruleCount": 2, "blockerInSetting": True})
        self.assertNotIn("skjult", text)

    def test_enable_disable_order(self):
        class P:
            def __init__(self):
                self.events = []
            def call(self, m, a=None):
                self.events.append(("call", m, a))
                return {"ok": True}
            def enable_blocker(self, c):
                self.events.append(("enable", c))
                return ["usage"]
            def disable_blocker(self, c):
                self.events.append(("disable", c))
        st = {"blockerComponent": "pkg/pkg.BlockerService"}
        # Enabling: the service goes into the setting BEFORE blocking is marked wanted,
        # so Messenger is never force-stopped on the way in.
        p = P()
        self.assertEqual(actions.enable_blocking(p, st), ["usage"])
        self.assertEqual(p.events, [("enable", "pkg/pkg.BlockerService"), ("call", "setblocking", "on")])
        p = P(); actions.disable_blocking(p, st)
        self.assertEqual(p.events, [("call", "setblocking", "off"), ("disable", "pkg/pkg.BlockerService")])

    def test_capture_text(self):
        screen = {"package": "com.facebook.orca", "activity": "A",
                  "nodes": [{"depth": 0, "class": "FrameLayout", "id": "x:id/y", "desc": "", "bounds": "0,0,1,1"}]}
        text = actions.capture_text(screen)
        self.assertIn("com.facebook.orca", text)
        self.assertIn("x:id/y", text)


class TextTest(unittest.TestCase):
    def test_hint_names_unmarked_browsers_and_adb_apps(self):
        text = actions.hint(STATUS)
        self.assertIn("Firefox", text)
        self.assertIn("Shizuku", text)
        self.assertIn("Slå kontakten til ved dem", text)
        self.assertEqual(actions.hint({"unmarkedBrowsers": [], "unmarkedAdbApps": []}), "")
        self.assertEqual(actions.hint({}), "")

    def test_mode_texts(self):
        self.assertEqual(actions.mode_title(STATUS), "Telefonen er låst")
        self.assertEqual(actions.mode_word(STATUS), "LÅST")
        self.assertEqual(actions.lock_action_text(STATUS), "Tryk på låsen for at åbne telefonen.")
        self.assertTrue(actions.mode_detail(STATUS).startswith("1 app er skjult"))
        two = dict(STATUS, marked=STATUS["marked"] * 2)
        self.assertTrue(actions.mode_detail(two).startswith("2 apps er skjult"))
        self.assertTrue(actions.mode_detail(dict(STATUS, marked=[])).startswith("Ingen apps er skjult"))
        opened = dict(STATUS, locked=False)
        self.assertEqual(actions.mode_title(opened), "Telefonen er åben")
        self.assertEqual(actions.mode_word(opened), "ÅBEN")
        self.assertEqual(actions.lock_action_text(opened), "Tryk på låsen for at låse telefonen.")
        self.assertIn("kan ses", actions.mode_detail(opened))
        self.assertTrue(actions.mode_title({"deviceOwner": False}).startswith("Appen styrer ikke"))

    def test_old_phone_app_is_detected(self):
        self.assertTrue(actions.is_current_phone_app(STATUS))
        self.assertFalse(actions.is_current_phone_app({"deviceOwner": True, "hidden": []}))
        self.assertFalse(actions.is_current_phone_app({"deviceOwner": True, "marked": []}))  # 0.2.0

    def test_friendly_error_uses_button_name(self):
        error = PhoneError("x er fjernet. Er telefonen låst? Åbn den først.")
        self.assertTrue(actions.friendly(error).endswith("Tryk på låsen for at åbne telefonen først."))


class AppRowsTest(unittest.TestCase):
    def rows(self, status=STATUS, **kwargs):
        return {row["package"]: row for row in actions.app_rows(APPS, status, **kwargs)}

    def test_lists_apps_with_icons_sorted_by_name(self):
        names = [row["name"] for row in actions.app_rows(APPS, STATUS)]
        self.assertEqual(names, ["Chrome", "Firefox", "Google Play Butik", "Indstillinger", "Messenger", "Shizuku"])

    def test_checkboxes(self):
        rows = self.rows()
        self.assertTrue(rows["com.android.chrome"]["marked"])
        self.assertFalse(rows["org.mozilla.firefox"]["marked"])
        # Apps the phone needs have no checkbox at all.
        self.assertIsNone(rows["com.android.settings"]["marked"])
        self.assertIn("Kan ikke skjules", rows["com.android.settings"]["note"])

    def test_unmarked_browsers_and_adb_apps_are_risky(self):
        rows = self.rows()
        self.assertTrue(rows["org.mozilla.firefox"]["risky"])
        self.assertTrue(rows["moe.shizuku.privileged.api"]["risky"])
        self.assertEqual(rows["moe.shizuku.privileged.api"]["note"], "Kan styre telefonen · kan bruges uden om låsen")
        self.assertEqual(rows["org.mozilla.firefox"]["note"], "Browser · kan bruges uden om låsen")
        self.assertFalse(rows["com.android.chrome"]["risky"])
        self.assertFalse(rows["com.facebook.orca"]["risky"])

    def test_notes(self):
        rows = self.rows()
        # Locked and marked: being hidden is expected, so no note about it.
        self.assertEqual(rows["com.android.chrome"]["note"], "Browser")
        self.assertIn("Fjernet fra telefonen", rows["com.android.vending"]["note"])
        unlocked = self.rows(dict(STATUS, locked=False))
        self.assertIn("Skjult", unlocked["com.android.chrome"]["note"])

    def test_marked_but_not_hidden_while_locked(self):
        apps = [dict(APPS[0], hidden=False)]
        row = actions.app_rows(apps, STATUS)[0]
        self.assertIn("Ikke skjult endnu", row["note"])

    def test_hidden_by_messenger_guard(self):
        status = dict(STATUS, guardedApps=[{"package": "com.facebook.orca", "label": "Messenger"}])
        messenger = next(app for app in APPS if app["package"] == "com.facebook.orca")
        row = actions.app_rows([dict(messenger, hidden=True)], status)[0]
        self.assertIn("Messenger-blokeringen", row["note"])

    def test_only_messenger_has_extra(self):
        rows = self.rows()
        self.assertEqual(rows["com.facebook.orca"]["extra"]["text"], "Bloker browser: Nej")
        self.assertEqual([p for p, r in rows.items() if r["extra"]], ["com.facebook.orca"])
        on = self.rows(dict(STATUS, blockingEnabled=True, ruleCount=2, watcherReady=True, watcherRunning=True))
        self.assertEqual(on["com.facebook.orca"]["extra"]["text"], "Bloker browser: Ja")

    def test_groups(self):
        marked, others = actions.group_rows(actions.app_rows(APPS, STATUS))
        self.assertEqual([row["name"] for row in marked], ["Chrome"])
        # Risky apps first, apps that cannot be hidden last, otherwise by name.
        self.assertEqual([row["name"] for row in others],
                         ["Firefox", "Shizuku", "Google Play Butik", "Messenger", "Indstillinger"])

    def test_search_matches_name_or_package(self):
        self.assertEqual(list(self.rows(search="fire")), ["org.mozilla.firefox"])
        self.assertEqual(list(self.rows(search="VENDING")), ["com.android.vending"])


if __name__ == "__main__":
    unittest.main()
