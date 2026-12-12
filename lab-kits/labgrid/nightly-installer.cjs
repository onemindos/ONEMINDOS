// SPDX-License-Identifier: Apache-2.0
"use strict";

const { execFileSync } = require("node:child_process");
const fs = require("node:fs");

const ENTER = 65293;
const F12 = 65481;
const MANIFEST = "/var/lib/onemind-latitude-pxe/manifest.json";
const normalize = text => text.toLowerCase().replace(/\s+/g, " ").trim();
const bootMarker = /ONEMIND-NETBOOT: (?:NIC driver bound: (?:e1000e|igc)|interface selected: eth0|requesting DHCP lease|DHCP lease acquired on eth0|HTTP fetch (?:started|finished)|ISO SHA-256 verified|root mounted: ISO9660 on \/dev\/loop0|handing off to installer)|ONEMIND-INSTALLER: ready disks=\d+/;
// Tesseract read "nuneOnt" on the menu and "numeOn1" on the finish screen.
// These letter substitutions cannot match a different NVMe disk number.
const diskPath = String.raw`/dev/n[vuw][mn]e[0o]n[1lt](?![a-z0-9])`;
const diskRow = new RegExp(String.raw`^\[1\] ` + diskPath);
const eraseTarget = new RegExp("^all data on " + diskPath);
const finishLine = new RegExp("done target=" + diskPath + " role=hub");

async function grab(page) {
  return page.locator("#Desk").evaluate(canvas => {
    if (!canvas.width || !canvas.height) return null;
    return canvas.toDataURL().split(",")[1] || null;
  }, null, { timeout: 3000 });
}

function lines(png) {
  // Keep installer codes and disk serials in memory. The report contains only
  // the cropped, allowlisted prompt and completion lines.
  const table = execFileSync("/usr/bin/tesseract", ["stdin", "stdout", "--psm", "6", "tsv"], {
    input: Buffer.from(png, "base64"), timeout: 10000, stdio: ["pipe", "pipe", "ignore"],
  }).toString();
  const groups = new Map();
  for (const row of table.split("\n").slice(1)) {
    const fields = row.split("\t");
    if (fields[0] !== "5" || !fields[11]?.trim()) continue;
    const key = fields.slice(1, 5).join("/");
    const word = { text: fields[11], x: +fields[6], y: +fields[7], w: +fields[8], h: +fields[9] };
    const group = groups.get(key) || [];
    group.push(word);
    groups.set(key, group);
  }
  return [...groups.values()].map(words => ({ words, text: normalize(words.map(word => word.text).join(" ")) }));
}

async function screenUntil(page, label, match, limit, poll = 800) {
  const deadline = Date.now() + limit;
  let reportedGap = false;
  while (Date.now() < deadline) {
    try {
      if (await page.evaluate(() => desktop?.State === 3)) {
        const png = await grab(page);
        if (png) {
          const selected = match(lines(png));
          if (selected) return { png, selected };
        }
      } else {
        const connect = page.locator("#connectbutton1h");
        if (await connect.isVisible()) await connect.click({ timeout: 3000 });
      }
    } catch (error) {
      if (page.isClosed()) throw error;
      // Firmware and Linux switch display modes during boot. Re-read the
      // framebuffer after a lost frame, without sending any installer input.
      if (!reportedGap) {
        console.error("Waiting for a stable KVM frame at " + label);
        reportedGap = true;
      }
    }
    await page.waitForTimeout(poll);
  }
  console.error("Latitude installer timed out waiting for " + label);
  throw new Error("Timeout waiting for " + label);
}

async function evidence(page, name, frame) {
  const { png, selected } = frame;
  const words = selected.words;
  const x = Math.min(...words.map(word => word.x));
  const y = Math.min(...words.map(word => word.y));
  const width = Math.max(...words.map(word => word.x + word.w)) - x;
  const height = Math.max(...words.map(word => word.y + word.h)) - y;
  const crop = await page.evaluate(async ({ png, x, y, width, height }) => {
    const picture = new Image();
    picture.src = "data:image/png;base64," + png;
    await picture.decode();
    const canvas = document.createElement("canvas");
    canvas.width = width;
    canvas.height = height;
    canvas.getContext("2d").drawImage(picture, x, y, width, height, 0, 0, width, height);
    return canvas.toDataURL().split(",")[1];
  }, { png, x, y, width, height });
  console.log(JSON.stringify({ name, png: crop }));
}

async function keys(page, device, sequence) {
  for (const key of sequence) {
    await page.evaluate(({ device, key }) => {
      if (currentNode?._id !== device || desktop?.State !== 3) throw new Error("KVM lost");
      desktop.m.sendkey([[key, 1]]);
    }, { device, key });
    await page.waitForTimeout(110);
    await page.evaluate(key => desktop.m.sendkey([[key, 0]]), key);
    await page.waitForTimeout(110);
  }
}

async function connectViewer(page) {
  if (await page.evaluate(() => desktop?.State === 3)) return true;
  const connect = page.locator("#connectbutton1h");
  if (await connect.isVisible()) {
    try {
      await connect.click({ timeout: 3000 });
    } catch (error) {
      if (page.isClosed()) throw error;
    }
  }
  return page.waitForFunction(() => desktop?.State === 3, null, { timeout: 3000 })
    .then(() => true, () => false);
}

async function attachSerial(page, device) {
  let remainder = "";
  await page.exposeFunction("latitudeSerial", data => {
    const entries = (remainder + data).split("\n");
    remainder = entries.pop().slice(-512);
    for (const line of entries) {
      const match = line.match(bootMarker);
      if (match) console.log(JSON.stringify({ marker: match[0] }));
    }
  });
  await page.evaluate(id => {
    // Create the same SOL relay used by MeshCentral's Terminal tab, without
    // starting a second browser or taking focus away from KVM.
    const serial = CreateAmtRedirect({
      protocol: 1,
      ProcessData: data => void window.latitudeSerial(data),
      xxStateChange: () => {},
    }, authCookie);
    serial.Start(id, 16994, "*", "*", 0);
    window.latitudeNightlySerial = serial;
  }, device);
}

async function selectNetworkBoot(page, device) {
  await page.evaluate(id => gotoDevice(id, 11), device);
  let connected = false;
  for (let attempt = 0; attempt < 8 && !connected; attempt++) {
    connected = await connectViewer(page);
  }
  if (!connected) {
    console.error("The Latitude AMT KVM did not connect before reset");
    throw new Error("KVM unavailable");
  }
  console.error("Latitude AMT KVM connected before reset");
  await page.evaluate(id => {
    if (currentNode?._id !== id) throw new Error("Wrong device");
    meshserver.send({ action: "poweraction", nodeids: [id], actiontype: 316 });
  }, device);
  // On this Dell the AMT override alone can fall through to the internal
  // drive. Open the one-time Dell boot menu during the reset.
  for (let attempt = 0; attempt < 64; attempt++) {
    if (await page.evaluate(() => desktop?.State === 3)) {
      try {
        await keys(page, device, [F12]);
      } catch (error) {
        if (page.isClosed()) throw error;
      }
    } else {
      const connect = page.locator("#connectbutton1h");
      if (await connect.isVisible()) await connect.click({ timeout: 5000 });
      await page.waitForTimeout(250);
    }
  }
  const { selected } = await screenUntil(page, "the Dell IPv4 boot entry", rows => {
    const choices = rows.filter(row => /\bonboard nic\s*\(ipv4\)(?:\s|$)/.test(row.text));
    return choices.length === 1 ? choices[0] : null;
  }, 30000);
  const canvas = page.locator("#Desk");
  const { width, height } = await canvas.evaluate(element => ({
    width: element.width, height: element.height,
  }));
  const box = await canvas.boundingBox();
  if (!box || !width || !height) throw new Error("Lost the Dell boot menu");
  const word = selected.words.find(item => /onboard/i.test(item.text));
  if (!word) throw new Error("The Dell IPv4 entry changed");
  if (!await page.evaluate(id => currentNode?._id === id && desktop?.State === 3, device)) {
    throw new Error("The Dell KVM session changed before selecting IPv4");
  }
  await page.mouse.click(box.x + ((word.x + word.w / 2) / width) * box.width,
    box.y + ((word.y + word.h / 2) / height) * box.height);
  console.error("Selected the Dell one-time onboard IPv4 network boot");
}

async function install(page, device, menuOnly) {
  const { version, disk_model } = JSON.parse(fs.readFileSync(MANIFEST, "utf8"));
  if (!/^[a-zA-Z0-9.+_-]+$/.test(version) || typeof disk_model !== "string" ||
      !/^[a-zA-Z0-9 ._-]{6,64}$/.test(disk_model)) throw new Error("Invalid build manifest");

  const model = normalize(disk_model);
  await attachSerial(page, device);
  await selectNetworkBoot(page, device);
  const menu = await screenUntil(page, "the expected build and internal NVMe menu", rows => {
    const offered = rows.filter(row => /^\s*[\[({]?\d+[\])}]?\s+\/dev\//.test(row.text));
    if (offered.length !== 1 || !diskRow.test(offered[0].text) ||
        !offered[0].text.includes(model)) return;
    if (!rows.some(row => row.text.includes("onemind " + normalize(version) + " (x86_64-efi)"))) return;
    return rows.find(row => row.text === "install onemind on disk number:");
  }, 42 * 60_000, 4000);
  await evidence(page, "disk-menu", menu);
  console.error("Verified the expected installer version and Latitude NVMe at the disk menu");
  if (menuOnly) return;

  await keys(page, device, [49, ENTER]);
  await screenUntil(page, "the hub role prompt", rows => rows.find(
    row => row.text.startsWith("role: hub, worker, leaf") && row.text.endsWith("[hub]:")), 20000);
  await keys(page, device, [ENTER]);
  await screenUntil(page, "the default hub name prompt", rows => rows.find(
    row => row.text === "name shown in the dashboard [onemind]:"), 20000);
  await keys(page, device, [ENTER]);

  const confirm = rows => {
    if (!rows.some(row => eraseTarget.test(row.text) && row.text.includes(model))) return;
    return rows.find(row => row.text === "type erase to erase this disk and install onemind:");
  };
  const settings = await screenUntil(page, "Secure Boot or the confirmed erase target", rows =>
    confirm(rows) || rows.find(row => row.text.includes("enrol onemind") &&
      row.text.includes("secure boot keys")), 20000);
  if (!settings.selected.text.startsWith("type erase")) {
    await keys(page, device, [110, 111, ENTER]);
    await screenUntil(page, "the confirmed erase target", confirm, 20000);
  }
  await keys(page, device, [69, 82, 65, 83, 69]);
  await screenUntil(page, "the visible ERASE entry", rows => rows.find(
    row => row.text === "type erase to erase this disk and install onemind: erase"), 12000);
  await keys(page, device, [ENTER]);
  console.error("Submitted the approved Latitude internal NVMe install");

  const finish = await screenUntil(page, "verified installation completion", rows => rows.find(
    row => finishLine.test(row.text)), 20 * 60_000);
  await evidence(page, "finish", finish);
}

module.exports = { install };
