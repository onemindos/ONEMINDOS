---
pr: pending
branch: wo/98-a-download-reaches-your-files
---
A document downloaded at the box's screen reaches your Files within seconds (WO-98, the hub's half; #693). A box without a virus scanner no longer holds a document: it arrives, its verdict stays "unscanned", and the audit log and the Inbox say "Not checked for viruses." Programs, packed files and names Files refuses are held as before, and so is every file a scanner fails on or finds something in. The hub looks at the screen's folder about once a second. A file belongs to the person whose session was open at the screen when it was finished, also when they signed out a second later. With no session open then, or more than one, nobody gets it: it stays in the folder and the audit log says so once. New: GET /v1/files/downloads/{id} and "onemind files downloads show" say where a download is now, for a day after it left quarantine. The message with its buttons and the card for a held file follow in a second pull request.
