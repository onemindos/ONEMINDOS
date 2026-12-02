<!-- SPDX-License-Identifier: Apache-2.0 -->
# F4 Calls on Debian 13

Applies D-001, D-007 and D-035. Use the browser's WebRTC implementation and Debian 13's separate coturn service. Upstream coturn uses BSD-3-Clause and Debian ships the program and attribution. OneMind supplies signaling and issues short-lived TURN credentials. No coturn source or third-party client SDK is bundled into either OneMind app. [Debian coturn package](https://packages.debian.org/trixie/coturn) · [coturn licence](https://github.com/coturn/coturn/blob/4.6.1/LICENSE) · [W3C WebRTC](https://www.w3.org/TR/webrtc/)

The two participants sign in to their box. They choose whether to use the camera and microphone. Browser ICE is relay-only and uses the configured box address over UDP with a TCP fallback. There is no public STUN, account, telemetry or upload. The gateway keeps session descriptions in memory and shares them only with the participating sessions. Calls expire after two minutes unanswered, 45 seconds without participation after an answer, or 30 minutes of active use. The relay can be replaced with a TURN service that accepts coturn-compatible short-lived credentials. [Debian coturn man page](https://manpages.debian.org/trixie/coturn/turnserver.1.en.html)

## First deployment

Use Debian 13's coturn unit and the box's trusted HTTPS gateway. Set `ONEMIND_CALLS_TURN_HOST` to the relay's LAN DNS name, and `ONEMIND_CALLS_TURN_SECRET_FILE` to a file readable only by the gateway service and the operator. Generate one value with `openssl rand -hex 32`, storing it in that file and in the service configuration as `static-auth-secret`. Keep both files private and outside the Git checkout. The gateway's Calls status reports that configuration is present. The first call confirms relay reachability.

Use an IPv4 LAN listener and relay address belonging to the box. Replace both placeholders with that same address. Scope UDP and TCP 3478 and UDP 49160–49200 to the trusted LAN or mesh at the host firewall. Use the box's existing owner-approved network-change workflow. Keep the packaged service's ordinary startup and logging controls. Configuration to include in the private coturn service file follows. [coturn options and peer rules](https://manpages.debian.org/trixie/coturn/turnserver.1.en.html)

```ini
listening-ip=<LAN_RELAY_ADDRESS>
relay-ip=<LAN_RELAY_ADDRESS>
realm=onemind-calls
use-auth-secret
static-auth-secret=<SHARED_SECRET>
min-port=49160
max-port=49200
no-multicast-peers
no-tcp-relay
no-stun
no-tls
no-dtls
no-cli
denied-peer-ip=0.0.0.0-255.255.255.255
allowed-peer-ip=<LAN_RELAY_ADDRESS>
user-quota=4
total-quota=24
```

The relay admits its own media allocation address as the TURN peer and denies other destinations. This keeps the first version on one box. WebRTC media is protected by DTLS-SRTP, while the local TURN listener uses UDP or TCP without a TLS transport wrapper. Gateway signaling requires the box's trusted HTTPS connection. [WebRTC security architecture](https://www.rfc-editor.org/rfc/rfc8827)

The Debian image still needs appliance provisioning and firewall verification. The phone app opens Calls in a browser that signs in separately to the same hub. Native in-app media needs an Expo 58 and React Native 0.88 build and device test, including verification of the bundled WebRTC binary and licence notices. The MIT React Native module requires a custom development client and does not run in Expo Go. [Expo WebRTC example](https://github.com/expo/examples/tree/master/with-webrtc) · [React Native WebRTC licence](https://github.com/react-native-webrtc/react-native-webrtc/blob/master/LICENSE)
