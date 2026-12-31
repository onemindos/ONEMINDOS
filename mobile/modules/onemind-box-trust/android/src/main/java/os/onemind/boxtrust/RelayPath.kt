// SPDX-License-Identifier: Apache-2.0
package os.onemind.boxtrust

import java.io.IOException
import java.net.InetAddress
import java.net.UnknownHostException
import java.security.cert.X509Certificate
import javax.net.ssl.SSLPeerUnverifiedException
import okhttp3.Dns
import okhttp3.Interceptor
import okhttp3.Response

/**
 * Away from home through the owner's own relay: the box's names resolve to the relay's public addresses. On the
 * box's mesh the phone's own resolver already names the hub there (a mesh address), and that wins. Any other name
 * goes to the system. The relay is only a way in; BoxNameGuard decides trust.
 */
class RelayDns(private val relay: () -> String?, private val system: Dns = Dns.SYSTEM) : Dns {
  override fun lookup(hostname: String): List<InetAddress> {
    val r = relay()
    if (r == null || !BoxNames.isBoxName(hostname)) return system.lookup(hostname)
    val mesh = runCatching { system.lookup(hostname) }.getOrDefault(emptyList()).filter { BoxNames.isMesh(it) }
    if (mesh.isNotEmpty()) return mesh
    val addrs = system.lookup(r).filter { BoxNames.isPublic(it) }
    if (addrs.isEmpty()) throw UnknownHostException("your relay $r has no public address")
    return addrs
  }
}

/**
 * For the box's names only the pinned box CA counts (BoxNames.refusal). A network interceptor runs once the TLS
 * handshake is done and before the request is written, so a wrong certificate never sees the request, its token or
 * its body. Other hosts are untouched (the system CAs apply there as before).
 */
class BoxNameGuard(private val ca: () -> X509Certificate?) : Interceptor {
  override fun intercept(chain: Interceptor.Chain): Response {
    val req = chain.request()
    if (BoxNames.isBoxName(req.url.host)) {
      val hs = chain.connection()?.handshake() ?: throw IOException("the box's names are reached over TLS only")
      val certs = hs.peerCertificates.filterIsInstance<X509Certificate>()
      BoxNames.refusal(req.url.host, certs, ca())?.let { throw SSLPeerUnverifiedException(it) }
    }
    return chain.proceed(req)
  }
}
