<!-- SPDX-License-Identifier: Apache-2.0 -->
# Custom Debian distributions and Debian derivatives

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=gimJ28ZpCaY |
| Event and speaker | DebConf5 (2005), named in the transcript header; speaker's name is garbled in the speech-to-text; the archive filename in the header gives Aigars Mahinovs (spoken form UNCERTAIN) |
| Length | 33 min |
| Area | build |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — Good background for our "derive from Debian by describing changes" stance, plus a brand and trademark question we will face. |

## The answer first
The talk argues that, instead of forking Debian into a separate distribution, you should keep a small written description of your changes on top of Debian. OneMind is exactly that kind of derivative, so this backs our house rule. It is old (2005) and light on technical detail.

## What the talk says
- [00:19] Definitions: a distribution is a kernel plus software, defaults, and a community. A derived distribution is a changed copy of another. A "custom Debian distribution" is a toolkit that lets you define only your changes, without truly forking.
- [01:51] Family tree: about 150 distributions come from Debian, about 50 from Red Hat, about 30 from Slackware.
- [02:55] Why Debian is a good base: strict packaging policy with serious bugs for violations, over 15,000 packages, a very small and simple base system, a flexible installer you can extend with modules and put on your own CD, and long release cycles (a stable base for years).
- [06:50] Debian is non-commercial, so there is no sales rivalry, derivatives can often use Debian support channels, and Debian developers can be hired as experts.
- [08:08] Knoppix showed the value of a live CD: try Linux without installing, use as a rescue tool, or carry your settings on a USB key.
- [10:24] Ubuntu was described as a derivative founded by one wealthy person, employing over 40 Debian developers, on a fixed six-month release cycle, and starting to give its work back to Debian.
- [12:40] Many derivatives serve a region, school, science, hobby, high security, or server-in-a-box purpose. Skolelinux is the example of one that fed work back into Debian, notably the installer.
- [15:51] Some derivatives exist to harden defaults (for example no network services switched on), for secure sites; others ship server setups with many services pre-configured [16:37].
- [17:43] A commercial derivative also serves to train your own staff to know every quirk of the system [18:32].
- [19:25] The custom-distribution framework: pick packages, change package settings, replace some files, recompile a few packages with patches, and add the rare package not in Debian.
- [21:35] Future view: less real forking, more small descriptions of change; easy to maintain, compatible with Debian (install a web server straight from Debian), and the more you push upstream, the less you carry. Q&A: derivatives should show their Debian origin, yet strict trademark rules make that harder [28:00]; the toolkit author said it was being rewritten and users appear in unexpected places [31:10].

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep our image as a short declared list of changes on Debian, and push fixes upstream when we can | Take | Image build, house rule "Debian native first" | The talk's main claim: less to maintain, full Debian compatibility. |
| Say clearly on the box and website that OneMind is built on Debian, and check Debian's trademark and logo rules before using its marks | Adapt | Installer, docs, branding | The Q&A raises derivative branding and trademark friction; checking Debian's current rules is (our note). |
| Look at Debian Pure Blends (the modern successor of this toolkit) for task-based package sets | Watch (our note) | Roles hub/worker/leaf as package sets | Roles could be meta-packages instead of custom scripts. |
| Live-CD style try-it-without-installing mode | Watch (our note) | Signed installer image | The talk calls a live CD a good rescue and try-out tool; linking it to our installer is our idea. |

## Debian packages, tools and commands named
- debian-installer (extensible installer, custom CDs)
- the custom Debian distribution toolkit (cdd, CDD toolkit; being rewritten)
- Knoppix (live CD), Ubuntu, Skolelinux
- Debian policy and "serious" bug severity

## One line from the talk
"The less you make, the less you have to work to maintain it."
