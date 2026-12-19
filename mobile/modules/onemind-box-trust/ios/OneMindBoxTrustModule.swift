// SPDX-License-Identifier: Apache-2.0
// UNVERIFIED: written without Xcode; build and run on a real iPhone with a private-CA box before relying on it.
import CryptoKit
import ExpoModulesCore
import Foundation
import Security

/// iPhone side of the box-trust module (same JS interface as Android's PinnedTrust, mobile/modules/onemind-box-trust/index.ts).
///
/// What it does: `probe` fetches /v1/tls/ca.crt WITHOUT trusting the address first (only that GET is sent), then checks
/// that the TLS chain the address showed verifies to the CA it served (anchored to that CA only, host name checked).
/// `claimPhone` and `passwordLogin` send their requests over a connection that trusts only the verified box CA.
/// `pin` / `clear` / `pinned` keep the one CA in this app's private storage (public data, like on Android).
///
/// NOT done here: iOS has no app-wide hook like Android's default SSLContext, so React Native's fetch does not use
/// the pinned CA. `pinsAppTraffic` is false and src/pair/trust.ts reports mode 'system' for it; see mobile/README.md.
struct Failure: Error, LocalizedError {
  let message: String
  init(_ message: String) { self.message = message }
  var errorDescription: String? { message }
}

public class OneMindBoxTrustModule: Module {
  private static let key = "onemind.boxtrust.ca_der"
  private static let maxBytes = 64 * 1024

  private func b64url(_ d: Data) -> String {
    d.base64EncodedString().replacingOccurrences(of: "+", with: "-")
      .replacingOccurrences(of: "/", with: "_").replacingOccurrences(of: "=", with: "")
  }

  private func fromB64url(_ s: String) throws -> Data {
    var t = s.replacingOccurrences(of: "-", with: "+").replacingOccurrences(of: "_", with: "/")
    while t.count % 4 != 0 { t += "=" }
    guard let d = Data(base64Encoded: t) else { throw Failure("the certificate is not base64url") }
    return d
  }

  private func sha256Hex(_ d: Data) -> String { SHA256.hash(data: d).map { String(format: "%02x", $0) }.joined() }

  public func definition() -> ModuleDefinition {
    Name("OneMindBoxTrust")

    Constants(["pinsAppTraffic": false])

    Function("pin") { (caDer: String) in
      let der = try self.fromB64url(caDer)
      guard SecCertificateCreateWithData(nil, der as CFData) != nil else { throw Failure("not a certificate") }
      UserDefaults.standard.set(caDer, forKey: Self.key)
    }

    Function("clear") { UserDefaults.standard.removeObject(forKey: Self.key) }

    Function("pinned") { () -> String? in
      guard let s = UserDefaults.standard.string(forKey: Self.key), let d = try? self.fromB64url(s) else { return nil }
      return self.sha256Hex(d)
    }

    AsyncFunction("probe") { (url: String, timeoutMs: Int, promise: Promise) in
      guard url.hasPrefix("https://"), let u = URL(string: url + "/v1/tls/ca.crt") else {
        promise.reject("ERR_FAILED", "only https addresses are probed")
        return
      }
      let rec = TrustSession(mode: .record)
      var req = URLRequest(url: u, timeoutInterval: Double(timeoutMs) / 1000)
      req.setValue("application/x-x509-ca-cert", forHTTPHeaderField: "Accept")
      rec.run(req) { data, response, error in
        guard let data = data, error == nil else { promise.reject("ERR_FAILED", error?.localizedDescription ?? "no answer"); return }
        let status = response?.statusCode ?? 0
        guard status == 200 else { promise.reject("ERR_FAILED", "HTTP \(status)"); return }
        guard data.count <= Self.maxBytes else { promise.reject("ERR_FAILED", "answer too large for a certificate"); return }
        guard let ca = SecCertificateCreateWithData(nil, data as CFData), let chain = rec.chain, let host = u.host else {
          promise.reject("ERR_FAILED", "no certificate or no TLS chain seen")
          return
        }
        promise.resolve([
          "servedCa": self.sha256Hex(data),
          "chainOk": TrustSession.verify(chain: chain, host: host, anchor: ca),
          "caDer": self.b64url(data),
        ])
      }
    }

    AsyncFunction("claimPhone") { (url: String, caDer: String, code: String, proto: Int, timeoutMs: Int, promise: Promise) in
      guard url.hasPrefix("https://"), let u = URL(string: url + "/v1/fabric/phone-pairings/claim"),
            let der = try? self.fromB64url(caDer), let ca = SecCertificateCreateWithData(nil, der as CFData),
            let body = try? JSONSerialization.data(withJSONObject: ["join_code": code])
      else {
        promise.reject("ERR_FAILED", "only an https address and a valid CA can claim a phone ticket")
        return
      }
      var req = URLRequest(url: u, timeoutInterval: Double(timeoutMs) / 1000)
      req.httpMethod = "POST"
      req.httpBody = body
      req.setValue("application/json", forHTTPHeaderField: "Content-Type")
      req.setValue("1", forHTTPHeaderField: "OneMind-API-Version")
      req.setValue(String(proto), forHTTPHeaderField: "X-OneMind-Protocol")
      TrustSession(mode: .only(ca)).run(req) { _, response, error in
        if let error = error { promise.reject("ERR_FAILED", error.localizedDescription) } else { promise.resolve(response?.statusCode ?? 0) }
      }
    }

    AsyncFunction("passwordLogin") { (url: String, caDer: String, body: String, proto: Int, timeoutMs: Int, promise: Promise) in
      guard url.hasPrefix("https://"), let u = URL(string: url + "/v1/auth/login"),
            let der = try? self.fromB64url(caDer), let ca = SecCertificateCreateWithData(nil, der as CFData)
      else {
        promise.reject("ERR_FAILED", "sign-in requires an https address and a valid box CA")
        return
      }
      var req = URLRequest(url: u, timeoutInterval: Double(timeoutMs) / 1000)
      req.httpMethod = "POST"
      req.httpBody = Data(body.utf8)
      req.setValue("application/json", forHTTPHeaderField: "Content-Type")
      req.setValue("application/json", forHTTPHeaderField: "Accept")
      req.setValue("1", forHTTPHeaderField: "OneMind-API-Version")
      req.setValue(String(proto), forHTTPHeaderField: "X-OneMind-Protocol")
      TrustSession(mode: .only(ca)).run(req) { data, response, error in
        guard error == nil, let response = response else {
          promise.reject("ERR_FAILED", error?.localizedDescription ?? "no answer")
          return
        }
        let headers = response.allHeaderFields.reduce(into: [String: String]()) { headers, field in
          if let name = field.key as? String, let value = field.value as? String { headers[name] = value }
        }
        promise.resolve(["status": response.statusCode, "headers": headers, "body": String(decoding: data ?? Data(), as: UTF8.self)])
      }
    }
  }
}

/// One URLSession per call. `.record` keeps the presented chain and lets the GET through (nothing secret is sent);
/// `.only(ca)` accepts a chain only if it verifies to that one CA. Redirects are never followed.
final class TrustSession: NSObject, URLSessionDelegate, URLSessionTaskDelegate {
  enum Mode { case record, only(SecCertificate) }
  let mode: Mode
  var chain: [SecCertificate]?

  init(mode: Mode) { self.mode = mode }

  static func verify(chain: [SecCertificate], host: String, anchor: SecCertificate) -> Bool {
    var trust: SecTrust?
    guard SecTrustCreateWithCertificates(chain as CFArray, SecPolicyCreateSSL(true, host as CFString), &trust) == errSecSuccess,
          let t = trust else { return false }
    SecTrustSetAnchorCertificates(t, [anchor] as CFArray)
    SecTrustSetAnchorCertificatesOnly(t, true)
    return SecTrustEvaluateWithError(t, nil)
  }

  func run(_ req: URLRequest, _ done: @escaping (Data?, HTTPURLResponse?, Error?) -> Void) {
    let session = URLSession(configuration: .ephemeral, delegate: self, delegateQueue: nil)
    session.dataTask(with: req) { data, resp, err in
      done(data, resp as? HTTPURLResponse, err)
      session.finishTasksAndInvalidate()
    }.resume()
  }

  func urlSession(_ session: URLSession, didReceive challenge: URLAuthenticationChallenge,
                  completionHandler: @escaping (URLSession.AuthChallengeDisposition, URLCredential?) -> Void) {
    guard challenge.protectionSpace.authenticationMethod == NSURLAuthenticationMethodServerTrust,
          let trust = challenge.protectionSpace.serverTrust,
          let certs = SecTrustCopyCertificateChain(trust) as? [SecCertificate]
    else { completionHandler(.cancelAuthenticationChallenge, nil); return }
    switch mode {
    case .record:
      chain = certs
      completionHandler(.useCredential, URLCredential(trust: trust))
    case .only(let ca):
      if TrustSession.verify(chain: certs, host: challenge.protectionSpace.host, anchor: ca) {
        completionHandler(.useCredential, URLCredential(trust: trust))
      } else {
        completionHandler(.cancelAuthenticationChallenge, nil)
      }
    }
  }

  func urlSession(_ session: URLSession, task: URLSessionTask, willPerformHTTPRedirection response: HTTPURLResponse,
                  newRequest request: URLRequest, completionHandler: @escaping (URLRequest?) -> Void) {
    completionHandler(nil)
  }
}
