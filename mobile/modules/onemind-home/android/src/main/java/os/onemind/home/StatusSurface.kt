// SPDX-License-Identifier: Apache-2.0
package os.onemind.home

import android.Manifest
import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.content.ComponentName
import android.content.Context
import android.content.pm.PackageManager
import android.os.Build
import android.service.quicksettings.TileService
import androidx.core.app.NotificationCompat
import androidx.core.app.NotificationManagerCompat
import androidx.core.content.ContextCompat

/**
 * The always-there surfaces for the box's state: an optional ongoing notification and two Quick Settings tiles
 * (Stop, Needs you). They only show what the app last saved with `setStatus` and open a link into this app;
 * none of them can stop, resume, approve or deny anything. The Stop link opens the two-second hold sheet.
 * The notification is off until the person turns it on, and the lock screen shows only the word OneMind.
 */
object StatusSurface {
  const val CHANNEL = "onemind_status"
  private const val NOTIFICATION_ID = 7101
  const val STATE_STOPPED = "stopped"
  const val STATE_NEEDS = "needs"
  const val STATE_CALM = "calm"
  const val STATE_OFF = "off"

  fun state(context: Context): String = HomeStore.prefs(context).getString(HomeStore.STATUS_STATE, STATE_OFF) ?: STATE_OFF

  /** The small icon: the notification drawable the app already ships, else the app icon. */
  fun icon(context: Context): Int {
    val id = context.resources.getIdentifier("onemind_notification", "drawable", context.packageName)
    return if (id != 0) id else context.applicationInfo.icon
  }

  fun refresh(context: Context) {
    for (tile in listOf(StopTileService::class.java, NeedsYouTileService::class.java)) {
      try { TileService.requestListeningState(context, ComponentName(context, tile)) } catch (_: Exception) { /* tile not added */ }
    }
    val prefs = HomeStore.prefs(context)
    val state = state(context)
    val manager = NotificationManagerCompat.from(context)
    if (!prefs.getBoolean(HomeStore.STATUS_NOTIFY, false) || state == STATE_OFF) {
      manager.cancel(NOTIFICATION_ID)
      return
    }
    val allowed = Build.VERSION.SDK_INT < 33 ||
      ContextCompat.checkSelfPermission(context, Manifest.permission.POST_NOTIFICATIONS) == PackageManager.PERMISSION_GRANTED
    if (!allowed) return
    ensureChannel(context)
    val title = prefs.getString(HomeStore.STATUS_TITLE, "OneMind") ?: "OneMind"
    val text = prefs.getString(HomeStore.STATUS_TEXT, "") ?: ""
    val open = if (state == STATE_NEEDS) "onemind://approvals" else "onemind://home"
    val publicVersion = NotificationCompat.Builder(context, CHANNEL)
      .setSmallIcon(icon(context))
      .setContentTitle(context.getString(R.string.onemind_status_public))
      .build()
    val notification = NotificationCompat.Builder(context, CHANNEL)
      .setSmallIcon(icon(context))
      .setContentTitle(title)
      .setContentText(text)
      .setOngoing(true)
      .setOnlyAlertOnce(true)
      .setShowWhen(false)
      .setCategory(NotificationCompat.CATEGORY_STATUS)
      .setPriority(NotificationCompat.PRIORITY_LOW)
      .setVisibility(NotificationCompat.VISIBILITY_PRIVATE)
      .setPublicVersion(publicVersion)
      .setContentIntent(HomeStore.open(context, open, 7102))
      // Opens the hold sheet. Holding for two seconds there is the only way a Stop starts.
      .addAction(0, context.getString(R.string.onemind_status_stop_action), HomeStore.open(context, "onemind://stop", 7103))
      .build()
    notification.flags = notification.flags or Notification.FLAG_NO_CLEAR
    try { manager.notify(NOTIFICATION_ID, notification) } catch (_: SecurityException) { /* permission revoked meanwhile */ }
  }

  fun cancel(context: Context) = NotificationManagerCompat.from(context).cancel(NOTIFICATION_ID)

  private fun ensureChannel(context: Context) {
    if (Build.VERSION.SDK_INT < 26) return
    val channel = NotificationChannel(CHANNEL, context.getString(R.string.onemind_status_channel), NotificationManager.IMPORTANCE_LOW)
    channel.description = context.getString(R.string.onemind_status_channel_desc)
    channel.setShowBadge(false)
    channel.lockscreenVisibility = Notification.VISIBILITY_PRIVATE
    context.getSystemService(NotificationManager::class.java).createNotificationChannel(channel)
  }
}
