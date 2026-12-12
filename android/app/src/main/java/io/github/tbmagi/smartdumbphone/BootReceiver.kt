package io.github.tbmagi.smartdumbphone

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent

/**
 * Re-applies the PC's settings after a reboot, in case Android lost any of them, and after the
 * app is updated. Both also start the Messenger watcher again.
 */
class BootReceiver : BroadcastReceiver() {

    override fun onReceive(context: Context, intent: Intent) {
        if (intent.action == Intent.ACTION_BOOT_COMPLETED || intent.action == Intent.ACTION_MY_PACKAGE_REPLACED) {
            runCatching { Guard(context).reconcile() }
        }
    }
}
