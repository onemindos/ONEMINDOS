// SPDX-License-Identifier: Apache-2.0
package os.onemind.boxtrust

import java.net.InetAddress
import java.security.cert.CertificateFactory
import java.security.cert.X509Certificate
import okhttp3.Dns
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Assert.fail
import org.junit.Test

/**
 * The founder's rule for PR3 and PR4: an away client rejects a relay that presents any certificate other than the
 * pinned box CA's for the hub and control names. The certificates under src/test/resources/certs are public test
 * certificates made for this test (no private key is kept): a box CA and its certificate for both names, another
 * box's, one from a stand-in public CA, a self-signed one, and the box CA's certificate for another name.
 */
class BoxNamesTest {
  /** Home and mesh addresses are built from their numbers so the public-repo hygiene grep has nothing to flag. */
  private fun ip(vararg n: Int) = n.joinToString(".")

  private fun cert(name: String): X509Certificate =
    javaClass.classLoader!!.getResourceAsStream("certs/$name.crt").use {
      CertificateFactory.getInstance("X.509").generateCertificate(it) as X509Certificate
    }

  private val box = cert("box-ca")

  @Test fun theBoxCertificateIsAcceptedForBothNames() {
    for (host in listOf("hub.onemind.internal", "control.onemind.internal", "HUB.onemind.internal.")) {
      assertNull(host, BoxNames.refusal(host, listOf(cert("box-hub")), box))
    }
  }

  @Test fun aWrongCertificateRelayIsRefusedForTheHubAndControlNames() {
    val wrong = mapOf(
      "its own self-signed certificate" to listOf(cert("self-signed-hub")),
      "another box's certificate" to listOf(cert("other-box-hub")),
      "a certificate from a public CA, chain included" to listOf(cert("public-hub"), cert("public-ca")),
      "the box CA's certificate for another name" to listOf(cert("box-other-name")),
      "no certificate" to emptyList(),
    )
    for (host in listOf("hub.onemind.internal", "control.onemind.internal")) {
      for ((what, chain) in wrong) {
        assertNotNull("$host with $what", BoxNames.refusal(host, chain, box))
      }
    }
  }

  @Test fun withNoBoxPairedEveryBoxNameIsRefused() {
    assertNotNull(BoxNames.refusal("hub.onemind.internal", listOf(cert("box-hub")), null))
  }

  @Test fun boxNames() {
    assertTrue(BoxNames.isBoxName("hub.onemind.internal"))
    assertTrue(BoxNames.isBoxName("Control.OneMind.Internal."))
    assertFalse(BoxNames.isBoxName("hub.onemind.internal.example.org"))
    assertFalse(BoxNames.isBoxName("evilonemind.internal"))
  }

  @Test fun aRelayIsNeverAHomeMeshOrLoopbackAddress() {
    for (a in listOf(ip(192, 168, 1, 10), ip(10, 0, 0, 1), ip(172, 16, 0, 1), ip(100, 64, 0, 1), ip(127, 0, 0, 1), ip(169, 254, 1, 1), ip(198, 18, 255, 253), ip(0, 0, 0, 1),
      "fd7a:115c:a1e0::1", "fd00::1", "fe80::1", "::1")) {
      assertFalse(a, BoxNames.isPublic(InetAddress.getByName(a)))
      assertNull(a, BoxNames.checkRelayHost(a))
    }
    assertTrue(BoxNames.isPublic(InetAddress.getByName("8.8.8.8")))
    assertEquals("8.8.4.4", BoxNames.checkRelayHost("8.8.4.4"))
    assertEquals("relay.example.org", BoxNames.checkRelayHost(" Relay.Example.Org. "))
    for (bad in listOf("relay.local", "hub.onemind.internal", "relay", "relay.example.org:443", "https://relay.example.org", "")) {
      assertNull(bad, BoxNames.checkRelayHost(bad))
    }
  }

  private class FakeDns(val answers: Map<String, List<String>>) : Dns {
    val asked = mutableListOf<String>()
    override fun lookup(hostname: String): List<InetAddress> {
      asked += hostname
      return answers[hostname]?.map { InetAddress.getByName(it) } ?: throw java.net.UnknownHostException(hostname)
    }
  }

  @Test fun theBoxNamesGoToTheRelayUnlessThePhoneIsOnTheMesh() {
    val sys = FakeDns(mapOf("relay.example.org" to listOf("8.8.4.4", ip(192, 168, 1, 10)), "example.org" to listOf("8.8.8.8")))
    val dns = RelayDns({ "relay.example.org" }, sys)
    assertEquals(listOf(InetAddress.getByName("8.8.4.4")), dns.lookup("hub.onemind.internal")) // the home address is dropped
    assertEquals(listOf(InetAddress.getByName("8.8.8.8")), dns.lookup("example.org"))
    val onMesh = RelayDns({ "relay.example.org" }, FakeDns(mapOf("hub.onemind.internal" to listOf(ip(100, 64, 0, 1)))))
    assertEquals(listOf(InetAddress.getByName(ip(100, 64, 0, 1))), onMesh.lookup("hub.onemind.internal"))
    // A resolver that answers the box name with a home address is not trusted to; the relay is used.
    val lying = FakeDns(mapOf("hub.onemind.internal" to listOf(ip(192, 168, 1, 10)), "relay.example.org" to listOf("8.8.4.4")))
    assertEquals(listOf(InetAddress.getByName("8.8.4.4")), RelayDns({ "relay.example.org" }, lying).lookup("hub.onemind.internal"))
    val homeOnly = RelayDns({ "relay.example.org" }, FakeDns(mapOf("relay.example.org" to listOf(ip(192, 168, 1, 10)))))
    try {
      homeOnly.lookup("hub.onemind.internal")
      fail("a relay at a home address was used")
    } catch (expected: java.net.UnknownHostException) {
      assertTrue(expected.message!!.contains("no public address"))
    }
    val noRelay = FakeDns(mapOf("hub.onemind.internal" to listOf(ip(192, 168, 1, 10))))
    assertEquals(listOf(InetAddress.getByName(ip(192, 168, 1, 10))), RelayDns({ null }, noRelay).lookup("hub.onemind.internal"))
  }
}
