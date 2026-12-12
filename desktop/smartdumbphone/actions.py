"""What the window does, kept apart from it so it can be tested without a phone."""

MESSENGER = "com.facebook.orca"


def toggle_lock(phone, status):
    """Locks an open phone, or opens a locked one. Returns True if the phone is now locked."""
    if status.get("locked"):
        phone.call("unlock")
        return False
    phone.call("lock")
    return True


def set_marked(phone, package, marked):
    """Marks or unmarks one app. Returns the phone's answer ({package, marked, hidden})."""
    return phone.call("mark" if marked else "unmark", package)


def friendly(error):
    """The phone's error text, with command-line wording turned into the window's words."""
    text = str(error)
    for old in ("Kør unlock først.", "Åbn for installation først.", "Åbn den først."):
        text = text.replace(old, "Tryk på låsen for at åbne telefonen først.")
    return text


# The phone app's status format this program needs (the phone sends it as "protocol").
PROTOCOL = 3


def is_current_phone_app(status):
    """False when the phone runs an older app version than this program needs."""
    return status.get("protocol", 0) >= PROTOCOL


def mode_title(status):
    """The state text next to the lock."""
    if not status.get("deviceOwner"):
        return "Appen styrer ikke telefonen"
    return "Telefonen er låst" if status.get("locked") else "Telefonen er åben"


def mode_word(status):
    """The short word inside the round lock button."""
    return "LÅST" if status.get("locked") else "ÅBEN"


def mode_detail(status):
    """A line under the state text that says what the state means."""
    if not status.get("deviceOwner"):
        return "Den er ikke device owner. Skal den sættes op, så følg docs\\opsaetning.md, trin 5-8."
    if status.get("locked"):
        hidden = sum(1 for app in status.get("marked") or [] if app.get("hidden"))
        if hidden == 0:
            return "Ingen apps er skjult, men der kan ikke installeres eller opdateres apps."
        apps = "1 app er" if hidden == 1 else "%d apps er" % hidden
        return "%s skjult, og der kan ikke installeres eller opdateres apps." % apps
    return "Alle apps kan ses, og du kan installere og opdatere apps. Husk at låse igen."


def lock_action_text(status):
    """What clicking the round lock button does."""
    if status.get("locked"):
        return "Tryk på låsen for at åbne telefonen."
    return "Tryk på låsen for at låse telefonen."


def hint(status):
    """Short Danish warnings above the list (unmarked apps that get around the lock, a Messenger
    blocking that did not come on), or ''."""
    lines = []
    apps = (status.get("unmarkedBrowsers") or []) + (status.get("unmarkedAdbApps") or [])
    if apps:
        them = "den" if len(apps) == 1 else "dem"
        lines.append("%s kan bruges til at komme uden om låsen. Slå kontakten til ved %s i listen."
                     % (_names(apps), them))
    if blocking_state(status) == "on" and status.get("blockerFailed"):
        lines.append(BLOCKER_FAILED)
    return "\n".join(lines)


def app_rows(apps, status, search=""):
    """The rows for the app list, sorted by name.

    Each row is a dict with: package, name, marked (True/False, or None when the app cannot
    be hidden), note, risky (an unmarked browser or adb app) and extra (Messenger's blocking
    switch, see messenger_extra; None for other apps). Only apps with an icon, browsers and
    marked apps are listed.
    """
    locked = bool(status.get("locked"))
    adb_packages = {app["package"] for app in (status.get("unmarkedAdbApps") or [])}
    guarded = {app["package"] for app in (status.get("guardedApps") or [])}
    search = search.strip().lower()
    rows = []
    for app in apps:
        package = app.get("package", "")
        name = app.get("label") or package
        marked = bool(app.get("marked"))
        if not (app.get("launchable") or app.get("browser") or marked):
            continue
        if search and search not in name.lower() and search not in package.lower():
            continue
        protected = bool(app.get("protected"))
        hidden = bool(app.get("hidden"))
        risky = not marked and not protected and (bool(app.get("browser")) or package in adb_packages)
        notes = []
        if not app.get("installed", True):
            notes.append("fjernet fra telefonen")
        elif protected:
            notes.append("kan ikke skjules")
        elif hidden and not (locked and marked):
            if package in guarded:
                notes.append("skjult, fordi Messenger-blokeringen er slået fra på telefonen")
            else:
                notes.append("skjult")
        elif locked and marked and not hidden:
            notes.append("ikke skjult endnu")
        if app.get("browser"):
            notes.append("browser")
        if package in adb_packages:
            notes.append("kan styre telefonen")
        if risky:
            notes.append("kan bruges uden om låsen")
        note = " · ".join(notes)
        rows.append({
            "package": package,
            "name": name,
            "marked": None if protected else marked,
            "note": note[:1].upper() + note[1:],
            "risky": risky,
            "extra": messenger_extra(status) if package == MESSENGER else None,
        })
    rows.sort(key=lambda row: (row["name"].lower(), row["package"]))
    return rows


def group_rows(rows):
    """Splits the rows into the two groups of the list: (hidden when locked, always visible).

    The always-visible group starts with the risky apps and ends with the apps that cannot be
    hidden; otherwise the rows keep their order.
    """
    marked = [row for row in rows if row["marked"]]
    others = [row for row in rows if not row["marked"]]
    others.sort(key=lambda row: 0 if row["risky"] else (2 if row["marked"] is None else 1))
    return marked, others


# ----- Messenger: closing its built-in browser -----

BLOCKER_FAILED = (
    "Messenger-blokeringen kunne ikke tændes, sidst Messenger var åben. Sæt DumbSmartPhone til "
    "'Ubegrænset' under Batteri i appens indstillinger på telefonen, og klik på 'Bloker browser' "
    "ved Messenger to gange (fra og til)."
)


def enable_blocking(phone, status):
    """Turns on Messenger browser blocking. Returns what failed (see Phone.enable_blocker).

    The permissions are granted FIRST, then blocking is marked wanted, so the phone never needs
    to hide (force-stop) Messenger on the way in.
    """
    problems = phone.enable_blocker(status.get("blockerComponent", ""))
    phone.call("setblocking", "on")
    return problems


def disable_blocking(phone, status):
    """Turns Messenger browser blocking off: the service is disabled, Messenger is shown."""
    phone.call("setblocking", "off")
    phone.disable_blocker(status.get("blockerComponent", ""))


def blocking_state(status):
    """The blocking state.

    'off'               blocking not wanted.
    'norules'           wanted, but no rules are active.
    'on'                wanted; the phone switches it on only while Messenger is open.
    'starting'          wanted, but the phone has not started it yet.
    'always_on'         wanted, and on all the time (the older way: banking apps may refuse to run).
    'disabled_on_phone' wanted, but switched off on the phone or a permission is missing
                        (Messenger is hidden until it is fixed from the PC).
    """
    if not status.get("blockingEnabled"):
        return "off"
    if not status.get("ruleCount"):
        return "norules"
    if status.get("watcherReady"):
        return "on" if status.get("watcherRunning") else "starting"
    if status.get("blockerConnected"):
        return "always_on"
    if status.get("blockerInSetting"):
        return "starting"
    return "disabled_on_phone"


def blocking_turn_on(state):
    """Whether clicking the Messenger toggle should enable (rather than disable) blocking.

    'always_on' is not decided here: the window asks whether to upgrade it or turn it off.
    """
    return state in ("off", "disabled_on_phone")


def messenger_extra(status):
    """Messenger's 'Bloker browser' button in the list; clicking it toggles the blocking.

    A dict with text (the button), tone ('on', 'off' or 'warn': something needs a look) and
    note (a few words under the button, or '').
    """
    state = blocking_state(status)
    if state == "off":
        return {"text": "Bloker browser: Nej", "tone": "off", "note": ""}
    note = {
        "starting": "Starter …",
        "always_on": "Gammel måde. Klik for at opdatere.",
        "norules": "Ingen regler",
        "disabled_on_phone": "Slået fra på telefonen",
    }.get(state, "")
    if state == "on" and status.get("blockerFailed"):
        note = "Virkede ikke sidst"
    return {"text": "Bloker browser: Ja", "tone": "warn" if note else "on", "note": note}


def blocking_text(status):
    """A Danish sentence about Messenger browser blocking, for the message line."""
    state = blocking_state(status)
    if state == "on":
        if status.get("blockerFailed"):
            return BLOCKER_FAILED
        return ("Browseren i Messenger blokeres. Blokeringen er kun tændt, mens Messenger er åben, "
                "så bankapps ikke ser den. Prøv at åbne et link i Messenger: det skal lukke med det samme.")
    if state == "starting":
        return "Messenger-blokeringen starter op på telefonen. Klik på Opdater-pilen øverst om lidt."
    if state == "always_on":
        return ("Browseren i Messenger blokeres på den gamle måde, hvor blokeringen altid er tændt, "
                "så nogle bankapps ikke vil starte. Klik på 'Bloker browser' ved Messenger for at "
                "gøre den bankvenlig.")
    if state == "norules":
        return "Messenger-blokeringen er slået til, men der er ingen aktive regler, så intet blokeres."
    if state == "disabled_on_phone":
        return ("Messenger-blokeringen er slået fra på telefonen, så Messenger er skjult. "
                "Klik på 'Bloker browser' for at slå den til igen.")
    return "Browseren i Messenger blokeres ikke. Klik på 'Bloker browser' for at slå det til."


def enable_problems_text(problems):
    """What to do when the phone refused a permission while turning the blocking on, or ''."""
    if "permission" in problems:
        return (
            "Telefonen ville ikke give DumbSmartPhone lov til selv at tænde og slukke blokeringen. "
            "Indtil det er ordnet, er blokeringen altid tændt, så nogle bankapps vil ikke starte.\n"
            "Sådan ordner du det: Åbn Indstillinger > Systemindstillinger > Udviklerindstillinger "
            "på telefonen, og slå 'Deaktiver tilladelsesovervågning' til (på engelsk: 'Disable "
            "permission monitoring'), hvis den findes. Klik derefter på 'Bloker browser' ved "
            "Messenger igen. Virker det stadig ikke, så send mig et billede af beskeden."
        )
    if "usage" in problems:
        return (
            "Telefonen ville ikke give DumbSmartPhone adgang til at se, hvilken app der er åben. "
            "Indtil det er ordnet, er blokeringen altid tændt, så nogle bankapps vil ikke starte. "
            "Klik på 'Bloker browser' ved Messenger igen. Virker det stadig ikke, så skriv til mig."
        )
    return ""


def capture_text(screen):
    """Turns a captured screen into readable lines, for a rule to be built from."""
    lines = [
        "Skærm gemt fra telefonen.",
        "App: %s" % screen.get("package", "?"),
        "Sidste aktivitet: %s" % screen.get("activity", "?"),
        "",
        "Elementer (klasse | id | beskrivelse | position):",
    ]
    for node in screen.get("nodes", []):
        indent = "  " * min(node.get("depth", 0), 8)
        lines.append(
            "%s%s | %s | %s | %s"
            % (indent, node.get("class", ""), node.get("id", ""), node.get("desc", ""), node.get("bounds", ""))
        )
    return "\n".join(lines)


def _names(apps):
    return ", ".join(app.get("label") or app.get("package", "?") for app in apps)
