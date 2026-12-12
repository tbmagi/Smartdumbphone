package io.github.tbmagi.smartdumbphone

import android.accessibilityservice.AccessibilityService
import android.graphics.Rect
import android.os.Build
import android.os.Handler
import android.os.Looper
import android.view.accessibility.AccessibilityEvent
import android.view.accessibility.AccessibilityNodeInfo
import android.view.inputmethod.InputMethodManager
import org.json.JSONArray
import org.json.JSONObject
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit

/**
 * Closes screens that a [BlockRule] forbids, for example Messenger's built-in browser. It only
 * ever presses Back or Home; it reads no text.
 *
 * Normally [WatcherService] switches this service on only while Messenger is in front, and the
 * service switches itself off the moment any other window appears (the home screen, the
 * notification panel, another app), so banking apps do not see an accessibility service.
 *
 * Without the watcher's permissions (the older way) the service stays on all the time, and when
 * the user turns it off, Guard.reconcile hides Messenger until it is turned on again from the PC.
 * That reconcile runs here in onServiceConnected (on) and onUnbind (off), at boot and on status.
 */
class BlockerService : AccessibilityService() {

    private val handler = Handler(Looper.getMainLooper())
    private var rules: List<BlockRule> = emptyList()

    // Watcher mode: switch off as soon as a window from any other app appears.
    private var switchesItself = false

    // Apps whose windows do not switch the service off: the guarded apps, keyboards and this app.
    private var keepOn: Set<String> = emptySet()

    // The dismiss loop presses Back repeatedly while a blocked screen stays in front, then Home.
    private var dismissing = false
    private var backCount = 0
    private var homeAction = false

    override fun onServiceConnected() {
        instance = this
        // We do not need the node cache; without this, the first tree query would make the
        // system forward events from every app to us. (setCacheEnabled is API 33+; the phone
        // is Android 14, and on anything older we simply keep the default cache.)
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            runCatching { setCacheEnabled(false) }
        }
        Foreground.connected()
        reloadRules()
        if (switchesItself) {
            checkScreenInFront()
        } else {
            // The older, always-on way: the service is on again, so let Messenger be visible.
            runCatching { Guard(this).reconcile() }
        }
    }

    override fun onUnbind(intent: android.content.Intent?): Boolean {
        instance = null
        handler.removeCallbacksAndMessages(null)
        // Only matters the older way (in watcher mode the service is off most of the time).
        // Decides from the real setting, so a temporary unbind (e.g. 'uiautomator dump') does not
        // hide anything: reconcile only hides when our entry is gone from the setting.
        runCatching { Guard(this).let { if (!it.watcherWanted()) it.reconcile() } }
        return false
    }

    /**
     * Just switched on by the watcher: no window event tells us what is on screen already, so
     * use what the watcher saw. If a blocked screen is in front (the reason we were switched on),
     * close it now; view-id rules are checked once the window can be read.
     */
    private fun checkScreenInFront() {
        val pkg = Foreground.pkg ?: return
        val cls = Foreground.cls
        if (pkg !in keepOn) return
        if (cls != null) lastActivity = "$pkg / $cls"
        val activeApp = runCatching { rootInActiveWindow?.packageName?.toString() }.getOrNull()
        if (BlockRules.matchActivity(rules, pkg, cls) != null && (activeApp == null || activeApp == pkg)) {
            startDismiss()
        } else if (BlockRules.viewIdRules(rules, pkg).isNotEmpty()) {
            contentCheckPackage = pkg
            handler.postDelayed(contentCheck, CONTENT_DEBOUNCE_MS)
        }
    }

    override fun onDestroy() {
        instance = null
        handler.removeCallbacksAndMessages(null)
        super.onDestroy()
    }

    override fun onInterrupt() {}

    /** Re-reads the rules and tells the system which apps and events we care about. */
    fun reloadRules() {
        val guard = Guard(this)
        rules = guard.blockRules()
        switchesItself = guard.watcherWanted()
        val packages = BlockRules.guardedPackages(rules)
        val keyboards = runCatching {
            getSystemService(InputMethodManager::class.java).enabledInputMethodList.map { it.packageName }
        }.getOrDefault(emptyList())
        keepOn = packages + keyboards + packageName
        val viewIdRules = rules.any { it.enabled && it.type == BlockRule.Type.VIEW_ID }
        runCatching {
            val info = serviceInfo ?: return@runCatching
            // In watcher mode we must see other apps' windows, to switch off when one appears.
            // The older way only the guarded apps' events are needed.
            info.packageNames = if (switchesItself || packages.isEmpty()) null else packages.toTypedArray()
            // Content changes are only needed for view-id rules; without them, skip that traffic.
            info.eventTypes = if (viewIdRules) {
                AccessibilityEvent.TYPE_WINDOW_STATE_CHANGED or AccessibilityEvent.TYPE_WINDOW_CONTENT_CHANGED
            } else {
                AccessibilityEvent.TYPE_WINDOW_STATE_CHANGED
            }
            serviceInfo = info
        }
    }

    override fun onAccessibilityEvent(event: AccessibilityEvent?) {
        if (event == null) return
        val pkg = event.packageName?.toString() ?: return
        if (switchesItself && event.eventType == AccessibilityEvent.TYPE_WINDOW_STATE_CHANGED &&
            pkg !in keepOn && !(dismissing && pkg == SYSTEM_UI)
        ) {
            // Another app's window (home screen, notification panel, a banking app ...): switch
            // off now, before that app can see us. The watcher switches us on again when
            // Messenger comes back to the front.
            stopDismiss()
            Foreground.suppress()
            BlockerSetting.set(this, false)
            return
        }
        if (pkg == packageName) return
        when (event.eventType) {
            AccessibilityEvent.TYPE_WINDOW_STATE_CHANGED -> {
                val className = event.className?.toString()
                if (looksLikeActivity(className)) lastActivity = "$pkg / $className"
                val blocked = BlockRules.matchActivity(rules, pkg, className) != null || viewIdBlocked(pkg)
                if (blocked) {
                    startDismiss()
                } else if (isOrdinaryScreen(className)) {
                    // Moved to an ordinary screen (not a popup/dialog over the blocked one): stop.
                    stopDismiss()
                }
            }
            AccessibilityEvent.TYPE_WINDOW_CONTENT_CHANGED -> {
                // Catches a Reels viewer that swaps into the same window without a new activity
                // (view-id rules only). Debounced, because content changes fire in bursts.
                if (BlockRules.viewIdRules(rules, pkg).isNotEmpty()) {
                    contentCheckPackage = pkg
                    handler.removeCallbacks(contentCheck)
                    handler.postDelayed(contentCheck, CONTENT_DEBOUNCE_MS)
                }
            }
        }
    }

    private var contentCheckPackage: String? = null

    private val contentCheck = Runnable {
        contentCheckPackage?.let { if (viewIdBlocked(it)) startDismiss() }
    }

    private fun viewIdBlocked(pkg: String): Boolean {
        val idRules = BlockRules.viewIdRules(rules, pkg)
        if (idRules.isEmpty()) return false
        val root = runCatching { rootInActiveWindow }.getOrNull() ?: return false
        return idRules.any { rule ->
            runCatching { root.findAccessibilityNodeInfosByViewId(rule.value)?.isNotEmpty() == true }
                .getOrDefault(false)
        }
    }

    private fun startDismiss() {
        if (!dismissing) {
            dismissing = true
            backCount = 0
            homeAction = false
        }
        handler.removeCallbacks(dismissStep)
        handler.postDelayed(dismissStep, FIRST_DELAY_MS)
    }

    private fun stopDismiss() {
        dismissing = false
        handler.removeCallbacks(dismissStep)
    }

    private val dismissStep = object : Runnable {
        override fun run() {
            if (!dismissing) return
            if (backCount >= MAX_BACK) {
                // Back did not get us out (e.g. a tab/fragment surface); go to the home screen once.
                if (!homeAction) {
                    homeAction = true
                    runCatching { performGlobalAction(GLOBAL_ACTION_HOME) }
                }
                stopDismiss()
                return
            }
            runCatching { performGlobalAction(GLOBAL_ACTION_BACK) }
            backCount++
            // Keep going until a non-matching screen flips `dismissing` off, capped by MAX_BACK.
            handler.postDelayed(this, RECHECK_MS)
        }
    }

    private fun looksLikeActivity(className: String?): Boolean =
        className != null && className.contains('.')

    /**
     * A real screen the user navigated to, not a popup, dialog or menu drawn over the blocked
     * screen. Those must not cancel the dismiss loop, or the browser behind them stays open.
     */
    private fun isOrdinaryScreen(className: String?): Boolean {
        if (!looksLikeActivity(className)) return false
        val transient = TRANSIENT_MARKERS.any { className!!.contains(it) }
        return !transient
    }

    /**
     * A snapshot of the current screen for the PC, so new rules can be made when an app changes.
     * Class names, view ids, content descriptions and positions only, never the text content.
     */
    fun captureScreen(timeoutMs: Long): JSONObject {
        val result = JSONObject()
        val latch = CountDownLatch(1)
        handler.post {
            runCatching {
                val root = rootInActiveWindow
                result.put("package", root?.packageName?.toString() ?: "")
                result.put("activity", lastActivity ?: "")
                val nodes = JSONArray()
                if (root != null) collect(root, 0, nodes, intArrayOf(0))
                result.put("nodes", nodes)
            }.onFailure { result.put("error", it.javaClass.simpleName) }
            latch.countDown()
        }
        if (!latch.await(timeoutMs, TimeUnit.MILLISECONDS)) {
            return JSONObject().put("ok", false).put("error", "Kunne ikke læse skærmen i tide.")
        }
        return JSONObject().put("ok", true).put("screen", result)
    }

    private fun collect(node: AccessibilityNodeInfo, depth: Int, out: JSONArray, count: IntArray) {
        if (count[0] >= MAX_NODES || depth > MAX_DEPTH) return
        count[0]++
        val bounds = Rect().also { node.getBoundsInScreen(it) }
        val entry = JSONObject()
            .put("depth", depth)
            .put("class", node.className?.toString() ?: "")
            .put("id", node.viewIdResourceName ?: "")
            .put("desc", node.contentDescription?.toString() ?: "")
            .put("bounds", "${bounds.left},${bounds.top},${bounds.right},${bounds.bottom}")
        // Only keep nodes that could be used in a rule, to keep the dump short.
        if (entry.optString("id").isNotEmpty() || entry.optString("desc").isNotEmpty() || depth <= 2) {
            out.put(entry)
        }
        for (i in 0 until node.childCount) {
            val child = runCatching { node.getChild(i) }.getOrNull() ?: continue
            collect(child, depth + 1, out, count)
        }
    }

    companion object {
        /** Set while the service is connected; used by the PC status and the capture command. */
        @Volatile
        var instance: BlockerService? = null
            private set

        /** The last activity class name the service saw, for the capture command. */
        @Volatile
        private var lastActivity: String? = null

        private const val FIRST_DELAY_MS = 250L
        private const val RECHECK_MS = 600L
        private const val CONTENT_DEBOUNCE_MS = 300L
        private const val MAX_BACK = 4
        private const val MAX_NODES = 400
        private const val MAX_DEPTH = 40
        private const val SYSTEM_UI = "com.android.systemui"

        /** Class-name fragments that mean "popup/dialog/menu", not a screen the user moved to. */
        private val TRANSIENT_MARKERS = listOf(
            "android.widget.", "android.view.", "PopupWindow", "Dialog", "Menu", "BottomSheet",
            "Toast", "Snackbar",
        )
    }
}
