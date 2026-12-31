// SPDX-License-Identifier: Apache-2.0
package os.onemind.boxtrust

import java.net.Inet4Address
import java.net.Inet6Address
import java.net.InetAddress
import java.security.KeyStore
import java.security.cert.CertificateException
import java.security.cert.X509Certificate
import javax.net.ssl.TrustManagerFactory
import javax.net.ssl.X509TrustManager

/**
 * The box's own names (NETWORKING.md §4.4, §10): hub.onemind.internal and control.onemind.internal, and anything
 * else under onemind.internal. Away from home through the owner's relay the phone dials the relay's public address
 * but still speaks TLS to these names, and for them ONLY the box CA this phone paired with counts: not the system
 * CAs, not a user CA, not another box's. A relay (or anything on the path) that answers with any other certificate
 * is refused before a single request byte is sent (BoxNameGuard). Plain JVM code, so its unit tests run anywhere.
 */
object BoxNames {
  private const val ZONE = "onemind.internal"

  fun isBoxName(host: String): Boolean {
    val h = host.lowercase().trimEnd('.')
    return h == ZONE || h.endsWith(".$ZONE")
  }

  /** The box mesh: 100.64/10 and fd7a:115c:a1e0::/48 (core/onemind_core/ca.py MESH_NETS). */
  fun isMesh(a: InetAddress): Boolean {
    val b = a.address
    return when (a) {
      is Inet4Address -> (b[0].toInt() and 0xff) == 100 && (b[1].toInt() and 0xc0) == 64
      is Inet6Address -> b[0] == 0xfd.toByte() && b[1] == 0x7a.toByte() && b[2] == 0x11.toByte() && b[3] == 0x5c.toByte() &&
        b[4] == 0xa1.toByte() && b[5] == 0xe0.toByte()
      else -> false
    }
  }

  /** A relay is reached only at a public address: never home (RFC 1918, ULA), the mesh, loopback or link-local. */
  fun isPublic(a: InetAddress): Boolean {
    if (a.isAnyLocalAddress || a.isLoopbackAddress || a.isLinkLocalAddress || a.isSiteLocalAddress || a.isMulticastAddress) return false
    if (isMesh(a)) return false
    val b = a.address
    return when (a) {
      // 100.64/10 is carrier-grade NAT as a whole (isMesh covers it), 198.18.0.0/15 benchmarking, 0.0.0.0/8.
      is Inet4Address -> (b[0].toInt() and 0xff) != 0 && !((b[0].toInt() and 0xff) == 198 && (b[1].toInt() and 0xfe) == 18)
      is Inet6Address -> (b[0].toInt() and 0xfe) != 0xfc // fc00::/7, unique local
      else -> false
    }
  }

  private val IPV4 = Regex("""^\d{1,3}(\.\d{1,3}){3}$""")
  private val IPV6 = Regex("""^[0-9a-f]{0,4}(:[0-9a-f]{0,4}){2,7}$""")
  private val NAME = Regex("""^([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$""")
  private val NOT_PUBLIC_SUFFIX = listOf(".local", ".internal", ".lan", ".home", ".home.arpa", ".localhost", ".invalid", ".test")

  /** The relay's host as the box reported it (`away.relay`): a public DNS name or a public IP literal, else null. */
  fun checkRelayHost(raw: String): String? {
    val h = raw.trim().lowercase().trimEnd('.')
    if (IPV4.matches(h) || h.contains(':')) {
      // Only an address literal reaches getByName (which then makes no lookup); "host:port" or a URL is refused.
      if (!IPV4.matches(h) && !IPV6.matches(h)) return null
      val a = runCatching { InetAddress.getByName(h) }.getOrNull() ?: return null
      return if (isPublic(a)) a.hostAddress else null
    }
    if (!NAME.matches(h) || NOT_PUBLIC_SUFFIX.any { h.endsWith(it) }) return null
    return h
  }

  private fun onlyThis(ca: X509Certificate): X509TrustManager {
    val ks = KeyStore.getInstance(KeyStore.getDefaultType()).apply {
      load(null, null)
      setCertificateEntry("onemind-box", ca)
    }
    val f = TrustManagerFactory.getInstance(TrustManagerFactory.getDefaultAlgorithm())
    f.init(ks)
    return f.trustManagers.filterIsInstance<X509TrustManager>().first()
  }

  private fun names(leaf: X509Certificate): List<String> =
    (leaf.subjectAlternativeNames ?: emptyList()).filter { it.size >= 2 && it[0] == 2 }.map { (it[1] as String).lowercase() }

  /**
   * Null when [chain] verifies to [ca] alone and its leaf names [host]; otherwise why not, in plain words.
   * [ca] null (no box paired) refuses every box name.
   */
  fun refusal(host: String, chain: List<X509Certificate>, ca: X509Certificate?): String? {
    if (ca == null) return "no box certificate is pinned on this phone"
    if (chain.isEmpty()) return "the address presented no certificate"
    val leaf = chain[0]
    val authType = if (leaf.publicKey.algorithm == "RSA") "ECDHE_RSA" else "ECDHE_ECDSA"
    try {
      onlyThis(ca).checkServerTrusted(chain.toTypedArray(), authType)
    } catch (e: CertificateException) {
      return "the certificate for $host is not from the box this phone paired with"
    }
    if (host.lowercase().trimEnd('.') !in names(leaf)) return "the box certificate does not name $host"
    return null
  }
}
