package io.github.tbmagi.smartdumbphone

import android.app.AppOpsManager
import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.app.usage.UsageEvents
import android.app.usage.UsageStatsManager
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.content.pm.ServiceInfo
import android.os.Build
import android.os.Handler
import android.os.IBinder
import android.os.Looper
import android.os.PowerManager
import android.os.Process

/**
 * Turns the Messenger blocking on only while Messenger is in front, so banking apps, which
 * refuse to run while any accessibility service is on, never see it.
 *
 * Once a second, and only while the screen is on, it asks Android which app is in front
 * ("usage access"). It gets app and screen class names only, never what is on the screen.
 * With the screen off it does nothing at all.
 *
 * It switches the service on when Messenger comes to the front. The service switches itself
 * off the moment any other window appears (see [BlockerService]); this watcher also switches
 * it off when another app comes to the front, in case that was missed.
 */
class WatcherService : Service() {

    private val handler = Handler(Looper.getMainLooper())
    private var screenOn = true

    // Usage events already handled: everything before lastProcessed, plus these at lastProcessed.
    private var lastProcessed = 0L
    private val seenAtLast = HashSet<String>()

    private val tick = object : Runnable {
        override fun run() {
            if (check() && screenOn) handler.postDelayed(this, INTERVAL_MS)
        }
    }

    private val screenReceiver = object : BroadcastReceiver() {
        override fun onReceive(context: Context, intent: Intent) {
            when (intent.action) {
                Intent.ACTION_SCREEN_OFF -> {
                    screenOn = false
                    handler.removeCallbacks(tick)
                    // Nobody uses Messenger with the screen off.
                    BlockerSetting.set(this@WatcherService, false)
                }
                Intent.ACTION_SCREEN_ON -> {
                    screenOn = true
                    handler.removeCallbacks(tick)
                    handler.post(tick)
                }
            }
        }
    }

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onCreate() {
        super.onCreate()
        // Must happen within seconds of startForegroundService(), or Android stops the app.
        goForeground()
        running = true
        val filter = IntentFilter().apply {
            addAction(Intent.ACTION_SCREEN_ON)
            addAction(Intent.ACTION_SCREEN_OFF)
        }
        // System broadcasts only, so no exported/not-exported flag is needed.
        registerReceiver(screenReceiver, filter)
        screenOn = getSystemService(PowerManager::class.java)?.isInteractive ?: true
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        goForeground()
        handler.removeCallbacks(tick)
        if (screenOn) handler.post(tick)
        return START_STICKY
    }

    override fun onDestroy() {
        running = false
        handler.removeCallbacksAndMessages(null)
        runCatching { unregisterReceiver(screenReceiver) }
        BlockerSetting.set(this, false)
        super.onDestroy()
    }

    /** One check. False when the watcher is no longer wanted and is stopping. */
    private fun check(): Boolean {
        val guard = Guard(this)
        if (!guard.watcherWanted()) {
            // Blocking was turned off, or a permission was taken away. reconcile() stops this
            // service, and hides Messenger if blocking is still wanted without the watcher.
            runCatching { guard.reconcile() }
            stopSelf()
            return false
        }
        readEvents()
        val rules = guard.blockRules()
        val want = screenOn && Foreground.blockerWanted(BlockRules.guardedPackages(rules), rules)
        Foreground.noteWanted(want, BlockerService.instance != null)
        BlockerSetting.set(this, want)
        return true
    }

    /** Follows which activity is in front, from Android's usage events since the last check. */
    private fun readEvents() {
        val usage = getSystemService(UsageStatsManager::class.java) ?: return
        val now = System.currentTimeMillis()
        val begin = if (lastProcessed == 0L) now - FIRST_LOOKBACK_MS else lastProcessed
        val events = runCatching { usage.queryEvents(begin, now) }.getOrNull() ?: return
        val event = UsageEvents.Event()
        while (events.hasNextEvent()) {
            events.getNextEvent(event)
            val type = event.eventType
            if (type != UsageEvents.Event.ACTIVITY_RESUMED && type != UsageEvents.Event.ACTIVITY_PAUSED) continue
            val time = event.timeStamp
            val key = "$type/${event.packageName}/${event.className}"
            if (time < lastProcessed || (time == lastProcessed && key in seenAtLast)) continue
            if (time > lastProcessed) {
                lastProcessed = time
                seenAtLast.clear()
            }
            seenAtLast += key
            if (type == UsageEvents.Event.ACTIVITY_RESUMED) {
                Foreground.resumed(event.packageName, event.className, time)
            } else {
                Foreground.paused(event.packageName, event.className, time)
            }
        }
        if (lastProcessed == 0L) lastProcessed = now
    }

    private fun goForeground() {
        runCatching {
            val manager = getSystemService(NotificationManager::class.java)
            manager.createNotificationChannel(
                NotificationChannel(CHANNEL, getString(R.string.watcher_channel), NotificationManager.IMPORTANCE_MIN)
            )
            val open = PendingIntent.getActivity(
                this, 0, Intent(this, StatusActivity::class.java), PendingIntent.FLAG_IMMUTABLE
            )
            val notification = Notification.Builder(this, CHANNEL)
                .setSmallIcon(R.drawable.ic_watcher)
                .setContentTitle(getString(R.string.watcher_title))
                .setContentText(getString(R.string.watcher_text))
                .setContentIntent(open)
                .setOngoing(true)
                .build()
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.UPSIDE_DOWN_CAKE) {
                startForeground(NOTIFICATION_ID, notification, ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE)
            } else {
                startForeground(NOTIFICATION_ID, notification)
            }
        }
    }

    companion object {
        private const val CHANNEL = "watcher"
        private const val NOTIFICATION_ID = 1
        private const val INTERVAL_MS = 1000L

        // When starting, look this far back to find the app that is in front right now.
        private const val FIRST_LOOKBACK_MS = 6 * 60 * 60 * 1000L

        /** True while the watcher runs (for the PC status). */
        @Volatile
        var running = false
            private set

        fun hasUsageAccess(ctx: Context): Boolean {
            val appOps = ctx.getSystemService(AppOpsManager::class.java) ?: return false
            val mode = runCatching {
                appOps.unsafeCheckOpNoThrow(AppOpsManager.OPSTR_GET_USAGE_STATS, Process.myUid(), ctx.packageName)
            }.getOrDefault(AppOpsManager.MODE_ERRORED)
            return mode == AppOpsManager.MODE_ALLOWED
        }

        /** The two permissions the PC grants once: switch the service, and see the app in front. */
        fun permissionsOk(ctx: Context): Boolean = BlockerSetting.canWrite(ctx) && hasUsageAccess(ctx)

        fun start(ctx: Context) {
            if (running) return
            runCatching { ctx.startForegroundService(Intent(ctx, WatcherService::class.java)) }
        }

        fun stop(ctx: Context) {
            runCatching { ctx.stopService(Intent(ctx, WatcherService::class.java)) }
        }
    }
}

/**
 * What the watcher knows about the app in front, shared with [BlockerService] (same process).
 * Times are wall-clock milliseconds, like Android's usage events.
 */
object Foreground {
    @Volatile
    var pkg: String? = null
        private set

    @Volatile
    var cls: String? = null
        private set

    @Volatile private var since = 0L
    @Volatile private var suppressedAt = 0L
    @Volatile private var wantedSince = 0L
    @Volatile private var connectedAt = 0L
    @Volatile private var failedAt = 0L

    fun resumed(packageName: String, className: String?, time: Long) {
        pkg = packageName
        cls = className
        since = time
    }

    fun paused(packageName: String, className: String?, time: Long) {
        if (packageName == pkg && className == cls) {
            pkg = null
            cls = null
            since = time
        }
    }

    /**
     * The service switched itself off because another window appeared (for example the
     * notification panel). It stays off until an app or screen comes to the front again.
     */
    fun suppress() {
        suppressedAt = System.currentTimeMillis()
    }

    /** Whether the blocking service should be on now. */
    fun blockerWanted(guarded: Set<String>, rules: List<BlockRule>): Boolean {
        val p = pkg ?: return false
        if (p !in guarded) return false
        // A blocked screen in front always needs the service, even right after it switched off.
        return since > suppressedAt || BlockRules.matchActivity(rules, p, cls) != null
    }

    /** Called by the watcher every check, to notice when the service fails to come on. */
    fun noteWanted(want: Boolean, connected: Boolean) {
        val now = System.currentTimeMillis()
        if (!want) {
            wantedSince = 0L
            return
        }
        if (wantedSince == 0L) wantedSince = now
        if (!connected && connectedAt < wantedSince && now - wantedSince > CONNECT_TIMEOUT_MS) failedAt = now
    }

    fun connected() {
        connectedAt = System.currentTimeMillis()
    }

    /** True when the service did not come on the last time it was needed, and has not since. */
    val failed: Boolean
        get() = failedAt > connectedAt

    private const val CONNECT_TIMEOUT_MS = 4000L
}
