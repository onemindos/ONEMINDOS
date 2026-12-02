// SPDX-License-Identifier: Apache-2.0
package os.onemind.home

import android.annotation.SuppressLint
import android.app.PendingIntent
import android.content.Intent
import android.graphics.drawable.Icon
import android.os.Build
import android.service.quicksettings.Tile
import android.service.quicksettings.TileService

/**
 * A Quick Settings tile that shows what the app last saved and, when tapped, opens a link into this app.
 * A tile never acts on the box: Stop opens the two-second hold sheet, Needs you opens the review list.
 */
abstract class OneMindTile(private val url: String) : TileService() {
  abstract fun paint(tile: Tile, state: String, count: Int)

  override fun onStartListening() {
    val tile = qsTile ?: return
    val prefs = HomeStore.prefs(this)
    tile.icon = Icon.createWithResource(this, R.drawable.onemind_tile)
    paint(tile, StatusSurface.state(this), prefs.getInt(HomeStore.STATUS_COUNT, 0))
    tile.updateTile()
  }

  @SuppressLint("StartActivityAndCollapseDeprecated")
  override fun onClick() {
    val uri = HomeStore.safeUri(url) ?: return
    val intent = Intent(Intent.ACTION_VIEW, uri).setPackage(packageName).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
    // The hold sheet and the review list both need the phone unlocked first.
    unlockAndRun {
      if (Build.VERSION.SDK_INT >= 34) {
        startActivityAndCollapse(PendingIntent.getActivity(this, 0, intent, PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT))
      } else {
        startActivityAndCollapse(intent)
      }
    }
  }

  protected fun subtitle(tile: Tile, text: String) {
    if (Build.VERSION.SDK_INT >= 29) tile.subtitle = text
  }
}

class StopTileService : OneMindTile("onemind://stop") {
  override fun paint(tile: Tile, state: String, count: Int) {
    tile.label = getString(R.string.onemind_tile_stop)
    when (state) {
      StatusSurface.STATE_STOPPED -> { tile.state = Tile.STATE_ACTIVE; subtitle(tile, "Stopped") }
      StatusSurface.STATE_OFF -> { tile.state = Tile.STATE_INACTIVE; subtitle(tile, "Open OneMind") }
      else -> { tile.state = Tile.STATE_INACTIVE; subtitle(tile, "Hold to confirm") }
    }
  }
}

class NeedsYouTileService : OneMindTile("onemind://approvals") {
  override fun paint(tile: Tile, state: String, count: Int) {
    tile.label = getString(R.string.onemind_tile_needs_you)
    when (state) {
      StatusSurface.STATE_NEEDS -> { tile.state = Tile.STATE_ACTIVE; subtitle(tile, if (count == 1) "1 waiting" else "$count waiting") }
      StatusSurface.STATE_OFF -> { tile.state = Tile.STATE_INACTIVE; subtitle(tile, "Open OneMind") }
      else -> { tile.state = Tile.STATE_INACTIVE; subtitle(tile, "Nothing waiting") }
    }
  }
}
