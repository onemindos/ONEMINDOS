<!-- SPDX-License-Identifier: Apache-2.0 -->
# Debian e Inteligencia Artificial (Debian and Artificial Intelligence)

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=y5Gww1_IhRw |
| Event and speaker | Mini-DebConf Curitiba 2018 (from the archive link in the header); speaker gives only a first name, Welton, a university lecturer |
| Length | 27 min |
| Area | ai |
| Transcript source | local speech-to-text (errors in names and terms are possible). The talk was spoken in Portuguese; the transcript is a rough English rendering. |
| Worth for OneMind | 1 — a beginner demo of old AI libraries in Debian; nothing about local LLMs or modern model packaging |

## The answer first
This is a hands-on beginner talk from 2018 about how to find small AI libraries inside Debian and how a newcomer can turn useful software into a Debian package. It says nothing about large language models, GPUs or model files. For OneMind it is background on the packaging route only.

## What the talk says
- [00:36] Debian works by packages, so the speaker shows AI tools that are already packaged and some that are not, as a way to start contributing.
- [03:04] Searching the package list for "neural network" finds libfann2 and libfann-dev: a small C library for basic neural networks (a program that learns by adjusting numbers until its answers are right). A Debian maintainer packaged it from a German project.
- [06:04] Install is one `apt install` for the library and its development files; no manual download or compile. The speaker calls this the big gift of Debian.
- [07:43] Live demo: train a tiny network on the XOR logic problem from a four-line data file, compile with gcc linking the fann library, and it learns in 66 rounds. The speaker's point: only the data changes between this and real tasks like letter recognition.
- [13:40] The speaker wants to call this library from PHP for the web. A "wrapper" is glue code that lets one language call a C library. They built the PHP wrapper by hand with configure, make, make install, then turned it on in Apache.
- [16:26] Face detection: a Debian package named face-detect already exists, built on OpenCV (an image-processing library); the speaker says it is in jessie-backports and stretch.
- [22:07] A PHP face-detect wrapper was likewise already packaged, by the Debian PHP team, so installing it is a plain apt command.
- [21:22] The speaker found no PHP-fann package in Debian, so they plan to package it themselves and ask a sponsor (an existing Debian developer who uploads for newcomers) to upload it.
- [24:38] In questions: Weka, a Java machine-learning toolkit under the GPL, is in Debian as a normal package with many classifiers.
- [25:43] The speaker notes the only difference between source code and a Debian package is that the package is already compiled (binary).

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Use the "search Debian first, then install with apt" habit when picking AI helpers | Adapt | Local AI models, own .deb packages | Fits our Debian native first rule; check Debian for a package before building one |
| Learn the sponsor route for packages we build | Watch | Own .deb packages | If we ever offer a package to Debian, a sponsor uploads it for non-members (our note) |
| Classic ML libraries (fann, Weka, OpenCV) as part of our AI story | Not for us | Local AI models | Our plan is llama.cpp style language models, not these |

## Debian packages, tools and commands named
- libfann2, libfann-dev (neural network library, "fann" spelled "Libfan" in the transcript)
- face-detect, OpenCV (libopencv)
- weka (Java machine learning)
- php-dev, apache2 and its PHP module (exact package name not stated in the talk; PHP 7 era)
- gcc, make, core utilities, apt
- apt-cache search (the transcript says "cache search")

## One line from the talk
"This is the grace of Debian." (speaker, about installing with one apt command)
