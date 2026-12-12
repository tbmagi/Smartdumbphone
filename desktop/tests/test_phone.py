import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from smartdumbphone.phone import URI, Phone, PhoneError, find_adb, parse_devices, parse_result  # noqa: E402


def done(stdout="", stderr="", code=0):
    return subprocess.CompletedProcess(args=[], returncode=code, stdout=stdout, stderr=stderr)


class FakeAdb:
    """Plays back canned adb output and records the commands it was given."""

    def __init__(self, *outputs):
        self.outputs = list(outputs)
        self.commands = []

    def __call__(self, command, **kwargs):
        self.commands.append(command)
        output = self.outputs.pop(0)
        if isinstance(output, Exception):
            raise output
        return output


DEVICES_ONE = done("List of devices attached\nABC123\tdevice\n\n")


class ParseDevicesTest(unittest.TestCase):
    def test_ignores_daemon_messages(self):
        output = (
            "* daemon not running; starting now at tcp:5037\n"
            "* daemon started successfully\n"
            "List of devices attached\n"
            "ABC123\tdevice\n"
            "XYZ\tunauthorized\n"
        )
        self.assertEqual(parse_devices(output), [("ABC123", "device"), ("XYZ", "unauthorized")])

    def test_empty(self):
        self.assertEqual(parse_devices("List of devices attached\n\n"), [])


class ParseResultTest(unittest.TestCase):
    def test_plain_answer(self):
        out = 'Result: Bundle[{json={"ok":true,"locked":false}}]\n'
        self.assertEqual(parse_result(out), {"ok": True, "locked": False})

    def test_danish_letters_and_brackets_inside_json(self):
        out = 'Result: Bundle[{json={"ok":false,"error":"Låst – æøå","hidden":[{"a":1}]}}]\r\n'
        self.assertEqual(parse_result(out)["error"], "Låst – æøå")
        self.assertEqual(parse_result(out)["hidden"], [{"a": 1}])

    def test_missing_provider(self):
        with self.assertRaises(PhoneError) as e:
            parse_result("", "Error while accessing provider:io.github.tbmagi.smartdumbphone.control\njava.lang...")
        self.assertIn("Appen på telefonen svarer ikke", str(e.exception))

    def test_unauthorized(self):
        with self.assertRaises(PhoneError) as e:
            parse_result("", "error: device unauthorized.")
        self.assertIn("godkendt", str(e.exception))

    def test_unplugged(self):
        with self.assertRaises(PhoneError) as e:
            parse_result("", "adb: device 'ABC123' not found")
        self.assertIn("Ingen telefon fundet", str(e.exception))

    def test_garbage(self):
        with self.assertRaises(PhoneError):
            parse_result("Result: Bundle[{json=not json}]")


class PhoneTest(unittest.TestCase):
    def test_call_builds_command_and_returns_answer(self):
        adb = FakeAdb(DEVICES_ONE, done('Result: Bundle[{json={"ok":true,"package":"com.android.chrome"}}]\n'))
        phone = Phone("adb", run=adb)
        answer = phone.call("hide", "com.android.chrome")
        self.assertEqual(answer["package"], "com.android.chrome")
        self.assertEqual(
            adb.commands[1],
            ["adb", "-s", "ABC123", "shell", "content", "call", "--uri", URI,
             "--method", "hide", "--arg", "com.android.chrome"],
        )

    def test_refusal_becomes_error_with_phone_text(self):
        adb = FakeAdb(DEVICES_ONE, done('Result: Bundle[{json={"ok":false,"error":"Kan ikke skjules."}}]\n'))
        phone = Phone("adb", run=adb)
        with self.assertRaises(PhoneError) as e:
            phone.call("hide", "android")
        self.assertEqual(str(e.exception), "Kan ikke skjules.")

    def test_rejects_unsafe_argument(self):
        adb = FakeAdb(DEVICES_ONE)
        phone = Phone("adb", run=adb)
        with self.assertRaises(PhoneError):
            phone.call("hide", "com.x; reboot")
        self.assertEqual(len(adb.commands), 1)  # only 'adb devices', never the command

    def test_reconnects_after_failure(self):
        adb = FakeAdb(
            DEVICES_ONE,
            done("", "adb: device 'ABC123' not found"),
            DEVICES_ONE,
            done('Result: Bundle[{json={"ok":true}}]\n'),
        )
        phone = Phone("adb", run=adb)
        with self.assertRaises(PhoneError):
            phone.call("status")
        self.assertIsNone(phone.serial)
        self.assertTrue(phone.call("status")["ok"])

    def test_connect_messages(self):
        cases = [
            (done("List of devices attached\n\n"), "Ingen telefon fundet"),
            (done("List of devices attached\nA\tunauthorized\n"), "godkendt"),
            (done("List of devices attached\nA\toffline\n"), "forbinder ikke"),
            (done("List of devices attached\nA\tdevice\nB\tdevice\n"), "flere telefoner"),
        ]
        for output, expected in cases:
            with self.subTest(expected=expected):
                with self.assertRaises(PhoneError) as e:
                    Phone("adb", run=FakeAdb(output)).connect()
                self.assertIn(expected, str(e.exception))

    def test_adb_server_failure_is_explained(self):
        adb = FakeAdb(done("", "* daemon not running; starting now at tcp:5037\n"
                              "could not install *smartsocket* listener: cannot bind to 127.0.0.1:5037\n"
                              "adb: failed to check server version: cannot connect to daemon", code=1))
        with self.assertRaises(PhoneError) as e:
            Phone("adb", run=adb).connect()
        self.assertIn("adb kunne ikke starte", str(e.exception))
        self.assertIn("cannot connect to daemon", str(e.exception))

    def test_ignores_emulator(self):
        adb = FakeAdb(done("List of devices attached\nemulator-5554\tdevice\nABC123\tdevice\n"))
        self.assertEqual(Phone("adb", run=adb).connect(), "ABC123")

    def test_only_emulator(self):
        with self.assertRaises(PhoneError) as e:
            Phone("adb", run=FakeAdb(done("List of devices attached\nemulator-5554\tdevice\n"))).connect()
        self.assertIn("emulator", str(e.exception))

    def test_authorizing(self):
        with self.assertRaises(PhoneError) as e:
            Phone("adb", run=FakeAdb(done("List of devices attached\nABC\tauthorizing\n"))).connect()
        self.assertIn("ved at forbinde", str(e.exception))

    def test_uninstall_retries_while_android_is_busy(self):
        adb = FakeAdb(
            DEVICES_ONE,
            done("Failure [DELETE_FAILED_DEVICE_POLICY_MANAGER]\n"),
            done("Success\n"),
        )
        phone = Phone("adb", run=adb)
        phone.connect()
        self.assertIsNone(phone.uninstall_app(sleep=lambda s: None))
        self.assertEqual(adb.commands[-1], ["adb", "-s", "ABC123", "uninstall", "io.github.tbmagi.smartdumbphone"])

    def test_uninstall_reports_other_failure(self):
        adb = FakeAdb(DEVICES_ONE, done("Failure [DELETE_FAILED_INTERNAL_ERROR]\n"))
        phone = Phone("adb", run=adb)
        phone.connect()
        self.assertIn("INTERNAL_ERROR", phone.uninstall_app(sleep=lambda s: None))

    def test_timeout(self):
        adb = FakeAdb(DEVICES_ONE, subprocess.TimeoutExpired("adb", 120))
        with self.assertRaises(PhoneError) as e:
            Phone("adb", run=adb).call("list")
        self.assertIn("i tide", str(e.exception))

    def test_adb_missing(self):
        adb = FakeAdb(FileNotFoundError())
        with self.assertRaises(PhoneError):
            Phone("C:/nope/adb.exe", run=adb).connect()


class RulesAndBlockerTest(unittest.TestCase):
    def test_set_rules_sends_urlsafe_base64(self):
        import base64, json as _json
        adb = FakeAdb(DEVICES_ONE, done('Result: Bundle[{json={"ok":true,"rules":[]}}]\n'))
        phone = Phone("adb", run=adb)
        phone.set_rules([{"package": "com.facebook.orca", "type": "ACTIVITY_PREFIX", "value": "com.facebook.browser."}])
        sent = adb.commands[1]
        self.assertIn("setrules", sent)
        b64 = sent[sent.index("--arg") + 1]
        decoded = _json.loads(base64.urlsafe_b64decode(b64))
        self.assertEqual(decoded[0]["package"], "com.facebook.orca")

    def test_enable_blocker_grants_watcher_permissions(self):
        comp = "io.github.tbmagi.smartdumbphone/io.github.tbmagi.smartdumbphone.BlockerService"
        # appops x2, pm grant WRITE_SECURE_SETTINGS, appops GET_USAGE_STATS, pm grant POST_NOTIFICATIONS
        adb = FakeAdb(DEVICES_ONE, done(""), done(""), done(""), done(""), done(""))
        phone = Phone("adb", run=adb)
        self.assertEqual(phone.enable_blocker(comp), [])
        joined = [" ".join(c) for c in adb.commands]
        self.assertTrue(any("ACCESS_RESTRICTED_SETTINGS allow" in c for c in joined))
        self.assertTrue(any("pm grant io.github.tbmagi.smartdumbphone android.permission.WRITE_SECURE_SETTINGS" in c
                            for c in joined))
        self.assertTrue(any("GET_USAGE_STATS allow" in c for c in joined))
        # With the permissions, the phone switches the service itself: the PC leaves the setting alone.
        self.assertFalse(any("enabled_accessibility_services" in c for c in joined))

    def test_enable_blocker_falls_back_to_always_on(self):
        comp = "io.github.tbmagi.smartdumbphone/io.github.tbmagi.smartdumbphone.BlockerService"
        refused = done("", "Exception occurred while executing 'grant':\njava.lang.SecurityException: nope", 255)
        # appops x2, refused grant, usage ok, notifications refused, then get/put/put the setting
        adb = FakeAdb(DEVICES_ONE, done(""), done(""), refused, done(""), refused,
                      done("null\n"), done(""), done(""))
        phone = Phone("adb", run=adb)
        self.assertEqual(phone.enable_blocker(comp), ["permission"])
        put = [c for c in adb.commands if "put" in c and "enabled_accessibility_services" in c]
        self.assertTrue(put and put[0][-1] == comp)

    def test_disable_blocker_removes_only_ours(self):
        comp = "io.github.tbmagi.smartdumbphone/io.github.tbmagi.smartdumbphone.BlockerService"
        other = "com.other/com.other.Svc"
        adb = FakeAdb(DEVICES_ONE, done(other + ":" + comp + "\n"), done(""), done(""))
        phone = Phone("adb", run=adb)
        phone.disable_blocker(comp)
        put = [c for c in adb.commands if "put" in c and "enabled_accessibility_services" in c]
        self.assertTrue(put and put[0][-1] == other)

    def test_disable_blocker_deletes_when_empty(self):
        comp = "io.github.tbmagi.smartdumbphone/io.github.tbmagi.smartdumbphone.BlockerService"
        adb = FakeAdb(DEVICES_ONE, done(comp + "\n"), done(""), done(""))
        phone = Phone("adb", run=adb)
        phone.disable_blocker(comp)
        self.assertTrue(any("delete" in c and "enabled_accessibility_services" in c for c in adb.commands))


class FindAdbTest(unittest.TestCase):
    def test_prefers_platform_tools_next_to_program(self):
        with tempfile.TemporaryDirectory() as folder:
            exe = "adb.exe" if os.name == "nt" else "adb"
            tools = Path(folder) / "platform-tools"
            tools.mkdir()
            (tools / exe).write_text("")
            self.assertEqual(find_adb(folder), str(tools / exe))


if __name__ == "__main__":
    unittest.main()
