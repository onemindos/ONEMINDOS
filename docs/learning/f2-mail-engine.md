<!-- SPDX-License-Identifier: Apache-2.0 -->
# F2 Mail engine

**Decision · 2026-12-01 · D-001 and D-035**

OneMind Mail is a client for the owner's existing accounts. Use verified TLS with
IMAP for reading and SMTP submission for sending. Use the Python standard
library already present in the gateway. Its PSF-licensed protocol modules add no
package to phone or desktop. [Python licence](https://docs.python.org/3.12/license.html) ·
[IMAP client](https://docs.python.org/3.12/library/imaplib.html) ·
[SMTP client](https://docs.python.org/3.12/library/smtplib.html)

The box keeps local copies of synchronized Inbox messages. Reading and search
work with the mail host disconnected. The gateway Vault holds account credentials
and the owner approves account setup and each outbound message. Lane B's system
notifications continue to use their existing delivery path and msmtp.

For the later self-hosted Market option, choose **Docker Mailserver**. It packages
Postfix for SMTP and Dovecot for IMAP and supports Maildir. Its packaging is MIT,
Postfix is EPL-2.0 or IPL-1.0, and Dovecot is principally LGPL-2.1 with MIT parts
and file-level exceptions. Distribute it as a separate unmodified image behind
IMAP and SMTP. Keep Maildir and operator-owned keys on persistent storage.
[Docker Mailserver licence](https://github.com/docker-mailserver/docker-mailserver/blob/master/LICENSE) ·
[Server architecture](https://docker-mailserver.github.io/docker-mailserver/latest/introduction/) ·
[Postfix licence](https://www.postfix.org/announcements/postfix-3.3.0.html) ·
[Dovecot licence](https://github.com/dovecot/core/blob/main/COPYING)

Debian can also supply Postfix and Dovecot directly. Use the separate Market
service so the base image stays small and the owner can swap servers through the
same protocols. Before offering public delivery, pin and scan the image, check
the packaged component licences, test restore and abuse controls, and verify
the operator's DNS, TLS, SPF, DKIM, DMARC and inbound and outbound mail
connectivity. Local mail between accounts can run without internet. Public
delivery depends on the recipient's mail servers and the network.
[Debian Postfix](https://packages.debian.org/trixie/postfix) ·
[Debian Dovecot IMAP](https://packages.debian.org/trixie/dovecot-imapd)
