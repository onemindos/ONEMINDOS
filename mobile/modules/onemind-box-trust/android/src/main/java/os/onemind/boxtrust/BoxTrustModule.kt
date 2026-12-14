// SPDX-License-Identifier: Apache-2.0
package os.onemind.boxtrust

import android.util.Base64
import expo.modules.kotlin.exception.Exceptions
import expo.modules.kotlin.modules.Module
import expo.modules.kotlin.modules.ModuleDefinition

/** JS face of PinnedTrust (mobile/modules/onemind-box-trust/index.ts). */
class BoxTrustModule : Module() {
  private fun decodeDer(der: String) = Base64.decode(der, Base64.URL_SAFE or Base64.NO_WRAP or Base64.NO_PADDING)

  private val context
    get() = appContext.reactContext ?: throw Exceptions.ReactContextLost()

  override fun definition() = ModuleDefinition {
    Name("OneMindBoxTrust")

    // Normally done earlier by BoxTrustPackage at Application.onCreate; a no-op then.
    OnCreate { PinnedTrust.install(context) }

    Function("pin") { caDer: String -> PinnedTrust.pin(context, decodeDer(caDer)) }

    Function("clear") { PinnedTrust.clear(context) }

    Function("pinned") { PinnedTrust.pinnedSha256() }

    // Away from home through the owner's relay: the box's names go to the relay, still trusted on the box CA only.
    Function("setRelay") { host: String? -> PinnedTrust.setRelay(context, host) }

    Function("relay") { PinnedTrust.relayHost() }

    // Network: runs on the module's background queue, never the UI thread.
    AsyncFunction("probe") { url: String, timeoutMs: Int -> PinnedTrust.probe(url, timeoutMs.toLong()) }
    AsyncFunction("claimPhone") { url: String, caDer: String, code: String, protocol: Int, timeoutMs: Int ->
      PinnedTrust.claimPhone(url, decodeDer(caDer), code, protocol, timeoutMs.toLong())
    }
  }
}
