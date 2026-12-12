package io.github.tbmagi.smartdumbphone

import android.Manifest
import android.content.ComponentName
import android.content.Context
import android.content.pm.PackageManager
import android.provider.Settings

/**
 * Turns our accessibility service on and off by editing the system's list of enabled services.
 *
 * Writing the list needs WRITE_SECURE_SETTINGS, which only adb can grant ("pm grant"); the PC
 * does that once. Without it the app can only read the list.
 */
object BlockerSetting {

    fun component(ctx: Context): ComponentName = ComponentName(ctx, BlockerService::class.java)

    fun canWrite(ctx: Context): Boolean =
        ctx.checkSelfPermission(Manifest.permission.WRITE_SECURE_SETTINGS) == PackageManager.PERMISSION_GRANTED

    /** True when the service is in the system's enabled-services list. */
    fun isOn(ctx: Context): Boolean = entries(ctx).any { ComponentName.unflattenFromString(it) == component(ctx) }

    /** Puts the service into the list or takes it out. False if that was not allowed. */
    fun set(ctx: Context, on: Boolean): Boolean {
        if (isOn(ctx) == on) return true
        if (!canWrite(ctx)) return false
        return runCatching {
            val ours = component(ctx)
            val others = entries(ctx).filter { ComponentName.unflattenFromString(it) != ours }
            val updated = if (on) others + ours.flattenToString() else others
            val resolver = ctx.contentResolver
            Settings.Secure.putString(resolver, Settings.Secure.ENABLED_ACCESSIBILITY_SERVICES, updated.joinToString(":"))
            Settings.Secure.putInt(resolver, Settings.Secure.ACCESSIBILITY_ENABLED, if (updated.isEmpty()) 0 else 1)
            true
        }.getOrDefault(false)
    }

    private fun entries(ctx: Context): List<String> {
        val value = runCatching {
            Settings.Secure.getString(ctx.contentResolver, Settings.Secure.ENABLED_ACCESSIBILITY_SERVICES)
        }.getOrNull()
        if (value.isNullOrBlank() || value == "null") return emptyList()
        return value.split(':').filter { it.isNotBlank() }
    }
}
