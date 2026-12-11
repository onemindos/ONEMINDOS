<!-- SPDX-License-Identifier: Apache-2.0 -->
# SUSI.AI and Personal Assistants in Debian

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=9qdoO07fMas |
| Event and speaker | Presenter not named in the talk (the remote developer addresses them as "Mario"). It is a DebConf18 session (per the archive link in the header). The main developer, Michael Christen, is named and joins briefly by video link (his sound did not work). |
| Length | 41 min |
| Area | ai |
| Transcript source | local speech-to-text (errors in names and terms are possible; the project name is rendered "SUSE AI" in the text, it is SUSI.AI) |
| Worth for OneMind | 1 — a 2018 project pitch for a free voice assistant; little Debian engineering, and its design is older than local-model assistants |

## The answer first
SUSI.AI is an open voice and chat assistant from the FOSSASIA community, built mostly on simple hand-written rules for now (the speaker admits this). The talk is a pitch and a demo, not a Debian packaging talk. For OneMind it gives one idea worth remembering: keep the assistant able to run offline at home.

## What the talk says
- [01:05] Goal: a free alternative to Google, Alexa and Siri, so people are not locked into one vendor, and one that can run at home or inside a company, offline [04:09].
- [04:35] Skills are written wiki-style in a web page with Git underneath. The simplest skill is just a question and an answer; higher tutorial levels add random answers, patterns, conditions, embedded JavaScript and API calls [15:37].
- [06:42] Design: one server that returns JSON, and many thin clients (web, Android, iOS, a smart-mirror project, browser plugins, an Electron Linux app, chat bots for Slack, Telegram and others) [07:20].
- [09:03] Competition is closed hardware. The project wants to run on a Raspberry Pi with a microphone and speaker; they found cheap USB microphones give poor voice quality [20:25].
- [21:13] A hard design point: "stop" must interrupt one action and let another resume later.
- [26:00] Honest answer to "where is the AI": mostly rules for now. Rules help start the product before there is enough user data to train anything. They plan to collect user feedback on chats.
- [33:08] Privacy question from the audience. Answer: the code is open; skill owners can see conversations to improve skills; the project is still deciding how to handle data and the law. The planned device runs its own server so it works unplugged, using local speech recognition and speech synthesis (PocketSphinx and Flite are the likely names, UNCERTAIN) [36:40].
- [19:40] The team says it is not at production stage; they run a test deployment straight from GitHub (development and master branches) and it sometimes breaks after a merge [20:01]. Skills can also be private, for example when they hold keys [06:07].
- [39:44] Idea for the data question: an opt-in tick to share anonymous usage data, "as you know from Linux distributions"; the audience asked that people not be identified and not be sent ads.
- [37:48] Stated approach: build only the missing server, and reuse existing speech tools. Mycroft was named as a rival the team was not convinced by.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep the assistant working with no internet, with local speech and local model | Take | Local AI models, capability gateway | Talk: people do not want devices that always phone home [05:00]. (our note) Same principle OneMind already holds |
| Plain-rule "skills" as a first, safe layer before any AI model | Adapt | Capability gateway (human approval) | (our note) Rules are predictable and easy to review, which fits "AI never acts without approval". The talk only says rules get far and solve the lack of training data |
| Skill authoring in a wiki with Git history | Watch | Market kits | Talk: skills are edited like a wiki with Git underneath. (our note) Shows how a non-expert could write add-ons, but it is not a trust model |
| SUSI.AI itself as a dependency | Not for us | none | Debian packaging is not discussed in the talk; it is early stage. (our note) No signed-kit story |

## Debian packages, tools and commands named
- SUSI.AI server (language not stated in the talk) and clients on GitHub under the FOSSASIA organisation
- Electron (Linux app), Chromium and Firefox plugins
- Raspberry Pi as the device base
- Speech-to-text and text-to-speech local engines, names doubtful (UNCERTAIN)
- Rivals named: Mycroft, OpenHAB, Jasper

## One line from the talk
Not used: the quotable parts are vague in this machine transcript.
