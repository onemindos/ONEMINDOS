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

    // Forget everything the widgets hold (the person disconnected from the box).
    Function("clear") {
      val context = appContext.reactContext ?: throw Exceptions.ReactContextLost()
      HomeStore.prefs(context).edit().clear().apply()
      HomeStore.refreshAll(context)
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
