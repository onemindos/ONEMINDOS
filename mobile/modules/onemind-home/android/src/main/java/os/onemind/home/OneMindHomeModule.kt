// SPDX-License-Identifier: Apache-2.0
package os.onemind.home

import androidx.core.content.pm.ShortcutInfoCompat
import androidx.core.content.pm.ShortcutManagerCompat
import androidx.core.graphics.drawable.IconCompat
import android.content.Intent
import expo.modules.kotlin.exception.Exceptions
import expo.modules.kotlin.modules.Module
import expo.modules.kotlin.modules.ModuleDefinition

class OneMindHomeModule : Module() {
  override fun definition() = ModuleDefinition {
    Name("OneMindHome")

    Function("setNeedsYou") { count: Int, at: Double ->
      val context = appContext.reactContext ?: throw Exceptions.ReactContextLost()
      HomeStore.prefs(context).edit().putInt(HomeStore.NEEDS, count.coerceAtLeast(0)).putLong(HomeStore.NEEDS_AT, at.toLong()).apply()
      HomeStore.refreshAll(context)
    }

    Function("setSpacePanel") { title: String, lines: List<String>, at: Double ->
      val context = appContext.reactContext ?: throw Exceptions.ReactContextLost()
      HomeStore.prefs(context).edit().putString(HomeStore.SPACE_TITLE, title.take(60))
        .putString(HomeStore.SPACE_LINES, lines.take(3).joinToString("\n") { it.take(60) }).putLong(HomeStore.SPACE_AT, at.toLong()).apply()
      HomeStore.refreshAll(context)
    }

    // The state line for the ongoing notification and the Quick Settings tiles: one of stopped, needs, calm, off.
    Function("setStatus") { state: String, title: String, text: String, count: Int, at: Double ->
      val context = appContext.reactContext ?: throw Exceptions.ReactContextLost()
      val known = setOf(StatusSurface.STATE_STOPPED, StatusSurface.STATE_NEEDS, StatusSurface.STATE_CALM)
      HomeStore.prefs(context).edit().putString(HomeStore.STATUS_STATE, if (state in known) state else StatusSurface.STATE_OFF)
        .putString(HomeStore.STATUS_TITLE, title.take(60)).putString(HomeStore.STATUS_TEXT, text.take(90))
        .putInt(HomeStore.STATUS_COUNT, count.coerceAtLeast(0)).putLong(HomeStore.STATUS_AT, at.toLong()).apply()
      StatusSurface.refresh(context)
    }

    Function("setStatusNotification") { enabled: Boolean ->
      val context = appContext.reactContext ?: throw Exceptions.ReactContextLost()
      HomeStore.prefs(context).edit().putBoolean(HomeStore.STATUS_NOTIFY, enabled).apply()
      StatusSurface.refresh(context)
    }

    Function("statusNotificationEnabled") {
      val context = appContext.reactContext ?: throw Exceptions.ReactContextLost()
      HomeStore.prefs(context).getBoolean(HomeStore.STATUS_NOTIFY, false)
    }

    // Forget everything the widgets, tiles and notification hold (the person disconnected from the box).
    // Their choice to show the notification stays.
    Function("clear") {
      val context = appContext.reactContext ?: throw Exceptions.ReactContextLost()
      val prefs = HomeStore.prefs(context)
      val notify = prefs.getBoolean(HomeStore.STATUS_NOTIFY, false)
      prefs.edit().clear().putBoolean(HomeStore.STATUS_NOTIFY, notify).apply()
      HomeStore.refreshAll(context)
      StatusSurface.refresh(context)
    }

    Function("canPin") {
      val context = appContext.reactContext ?: throw Exceptions.ReactContextLost()
      ShortcutManagerCompat.isRequestPinShortcutSupported(context)
    }

    // Ask the launcher to pin an icon that opens `url` (an onemind:// link). The launcher asks the person.
    Function("pinShortcut") { id: String, label: String, url: String ->
      val context = appContext.reactContext ?: throw Exceptions.ReactContextLost()
      val uri = HomeStore.safeUri(url) ?: return@Function false
      if (!ShortcutManagerCompat.isRequestPinShortcutSupported(context)) return@Function false
      val shortcut = ShortcutInfoCompat.Builder(context, id.take(60))
        .setShortLabel(label.take(24))
        .setLongLabel(label.take(60))
        .setIcon(IconCompat.createWithResource(context, context.applicationInfo.icon))
        .setIntent(Intent(Intent.ACTION_VIEW, uri).setPackage(context.packageName))
        .build()
      ShortcutManagerCompat.requestPinShortcut(context, shortcut, null)
    }
  }
}
