// SPDX-License-Identifier: Apache-2.0
package os.onemind.home

import android.app.PendingIntent
import android.appwidget.AppWidgetManager
import android.appwidget.AppWidgetProvider
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.widget.RemoteViews

/**
 * What the app last saved for the widgets. Widgets never call the box themselves: they show what the
 * app wrote (a count, a Space name, a few words) and when, and say so when it is old or missing. The
 * app clears all of it when the person disconnects from the box.
 */
object HomeStore {
  private const val FILE = "onemind_home_widgets"
  const val NEEDS = "needs_you"
  const val NEEDS_AT = "needs_you_at"
  const val SPACE_TITLE = "space_title"
  const val SPACE_LINES = "space_lines"
  const val SPACE_AT = "space_at"
  const val STATUS_STATE = "status_state"
  const val STATUS_TITLE = "status_title"
  const val STATUS_TEXT = "status_text"
  const val STATUS_COUNT = "status_count"
  const val STATUS_AT = "status_at"
  /** The person's choice to show the ongoing notification. Kept when the box is forgotten. */
  const val STATUS_NOTIFY = "status_notify"
  const val STALE_AFTER_MS = 6 * 60 * 60 * 1000L

  fun prefs(context: Context) = context.getSharedPreferences(FILE, Context.MODE_PRIVATE)

  /** Only links into this app: `onemind://...`. Anything else is refused. */
  fun safeUri(url: String): Uri? = Uri.parse(url).takeIf { it.scheme == "onemind" && !it.host.isNullOrEmpty() }

  fun open(context: Context, url: String, code: Int): PendingIntent {
    val intent = Intent(Intent.ACTION_VIEW, safeUri(url) ?: Uri.parse("onemind://home")).setPackage(context.packageName)
    return PendingIntent.getActivity(context, code, intent, PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
  }

  fun refreshAll(context: Context) {
    val manager = AppWidgetManager.getInstance(context)
    for (provider in listOf(NeedsYouWidget::class.java, LegacyWidget::class.java, SpaceWidget::class.java)) {
      val ids = manager.getAppWidgetIds(ComponentName(context, provider))
      if (ids.isNotEmpty()) context.sendBroadcast(
        Intent(context, provider).setAction(AppWidgetManager.ACTION_APPWIDGET_UPDATE).putExtra(AppWidgetManager.EXTRA_APPWIDGET_IDS, ids),
      )
    }
  }

  fun ago(now: Long, then: Long): String {
    val minutes = ((now - then) / 60000).coerceAtLeast(0)
    return when {
      minutes < 1 -> "just now"
      minutes < 60 -> "$minutes min ago"
      else -> "${minutes / 60} h ago"
    }
  }
}

abstract class HomeWidget : AppWidgetProvider() {
  abstract fun views(context: Context): RemoteViews

  override fun onUpdate(context: Context, manager: AppWidgetManager, ids: IntArray) {
    for (id in ids) manager.updateAppWidget(id, views(context))
  }

  protected fun base(context: Context, title: String, big: String, note: String, url: String, code: Int): RemoteViews {
    val views = RemoteViews(context.packageName, R.layout.onemind_widget)
    views.setTextViewText(R.id.onemind_widget_title, title)
    views.setTextViewText(R.id.onemind_widget_big, big)
    views.setTextViewText(R.id.onemind_widget_note, note)
    views.setOnClickPendingIntent(R.id.onemind_widget_root, HomeStore.open(context, url, code))
    return views
  }
}

/** The number of requests waiting for the person; tapping opens Needs you. No request text is ever shown. */
class NeedsYouWidget : HomeWidget() {
  override fun views(context: Context): RemoteViews {
    val prefs = HomeStore.prefs(context)
    val at = prefs.getLong(HomeStore.NEEDS_AT, 0L)
    val now = System.currentTimeMillis()
    val url = "onemind://approvals"
    if (at == 0L) return base(context, "Needs you", "Open OneMind", "Nothing saved yet", url, 1)
    val count = prefs.getInt(HomeStore.NEEDS, 0)
    val stale = now - at > HomeStore.STALE_AFTER_MS
    val big = if (count == 0) "Nothing" else count.toString()
    val note = (if (stale) "Old: " else "") + "updated " + HomeStore.ago(now, at)
    return base(context, "Needs you", big, note, url, 1)
  }
}

/** Opens Legacy. It records, sends and starts nothing by itself. */
class LegacyWidget : HomeWidget() {
  override fun views(context: Context): RemoteViews =
    base(context, "Legacy", "Ask Legacy", "Tap to open Legacy", "onemind://builtins/legacy", 2)
}

/** The Space the person chose in the app: its name and key panel, as of when the app last saved them. */
class SpaceWidget : HomeWidget() {
  override fun views(context: Context): RemoteViews {
    val prefs = HomeStore.prefs(context)
    val at = prefs.getLong(HomeStore.SPACE_AT, 0L)
    val title = prefs.getString(HomeStore.SPACE_TITLE, null)
    if (at == 0L || title == null) return base(context, "Space", "Choose a Space", "In OneMind, open a Space and pick it for this widget", "onemind://spaces", 3)
    val lines = prefs.getString(HomeStore.SPACE_LINES, "") ?: ""
    val now = System.currentTimeMillis()
    return base(context, title, lines.ifEmpty { "Open" }, "updated " + HomeStore.ago(now, at), "onemind://spaces", 3)
  }
}
