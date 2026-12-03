# Lane I: native Debian packages and gap engines

**Founder rule:** the more native the better. A Debian 13 package beats our own code, and our own code beats a container. Source: `TASKS-I.md`.

Packages are installed from trixie main with `--no-install-recommends`. The read-only base never carries large tools such as gpsd-clients, gdal-bin, ffmpeg or local AI models.

| Group | Tasks |
|---|---|
| Offline OneMap and TAK | I1 street map that understands the tile schema, I2 the box knows where it is (gpsd), I3 local glyphs and labels, I4 map builder kit, I5 TAK map packages |
| Command bar and graph | I6 relation edges and `GET /v1/graph`, I7 search inside PDFs, I8 actions as search results, I9 graph view, I10 live index freshness, I11 offline model kit, I12 semantic re-rank |
| Voice and gestures | I13 spoken alerts offline, I14 one Whisper worker, I15 push-to-talk, I16 touch gestures and kiosk keyboard, I17 screen dim and wake, I18 voice kit, I19 wake word and camera gestures (later) |
| Files on every device | I20 Windows sees the box, I21 thumbnails and photo details |
| Mesh | I22 Headscale and Tailscale pins, I23 safe Headscale config, I24 mesh test suite, I25 relay link, I26 "Check my connection" |
| Security | I27 keys and TPM in the Security screen, I28 AppArmor profiles, I29 licence and CVE gate for Debian additions |
