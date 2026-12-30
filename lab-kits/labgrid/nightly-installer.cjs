// SPDX-License-Identifier: Apache-2.0
"use strict";

const fs = require("node:fs");
const { assertBootScreen, readFrame, screenEvidence, watchBoot } = require("./boot-screen.cjs");

const ENTER = 65293;
const MANIFEST = "/var/lib/onemind-latitude-pxe/manifest.json";
const normalize = text => text.toLowerCase().replace(/\s+/g, " ").trim();
const bootMarker = /ONEMIND-NETBOOT: (?:NIC driver bound: (?:e1000e|igc)|interface selected: eth0|requesting DHCP lease|DHCP lease acquired on eth0|HTTP fetch (?:started|finished)|ISO SHA-256 verified|root mounted: ISO9660 on \/dev\/loop0|handing off to installer)|ONEMIND-INSTALLER: ready disks=\d+/;
// Tesseract read "nuneOnt" on the menu and "numeOn1" on the finish screen.
// These letter substitutions cannot match a different NVMe disk number.
const diskPath = String.raw`/dev/n[vuw][mn]e[0o]n[1lt](?![a-z0-9])`;
const diskRow = new RegExp(String.raw`^\[1\] ` + diskPath);
const eraseTarget = new RegExp("^all data on " + diskPath);
const finishLine = new RegExp("done target=" + diskPath + " role=hub");

async function screenUntil(page, label, match, limit, { poll = 800, optional = false } = {}) {
  const deadline = Date.now() + limit;
  while (Date.now() < deadline) {
    const frame = await readFrame(page);
    await assertBootScreen(page, frame);
    if (frame) {
      const selected = match(frame.rows);
      if (selected) return { png: frame.png, selected };
    }
    await page.waitForTimeout(poll);
  }
  if (optional) return null;
  console.error("Latitude installer timed out waiting for " + label);
  throw new Error("Timeout waiting for " + label);
}

async function keys(page, device, sequence) {
  const frame = await readFrame(page);
  if (!frame) throw new Error("Lost installer frame before entering a key");
  await assertBootScreen(page, frame);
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

async function attachSerial(page, device) {
  let remainder = "";
  let sawBootMarker = false;
  await page.exposeFunction("latitudeSerial", data => {
    const entries = (remainder + data).split("\n");
    remainder = entries.pop().slice(-512);
    for (const line of entries) {
      const match = line.match(bootMarker);
      if (match) {
        sawBootMarker = true;
        console.log(JSON.stringify({ marker: match[0] }));
      }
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
  return () => sawBootMarker;
}

async function startNetworkBoot(page, device) {
  await watchBoot(page, 12000);
  await page.evaluate(id => {
    if (currentNode?._id !== id) throw new Error("Wrong device");
    meshserver.send({ action: "poweraction", nodeids: [id], actiontype: 310 });
  }, device);
  console.error("Reset the Latitude for its NIC-first boot order");
}

async function confirmPxeStopped(page, menu) {
  let received = "";
  let timer;
  let onData;
  const confirmation = new Promise((resolve, reject) => {
    timer = setTimeout(() => reject(new Error("PXE cleanup was not confirmed")), 40000);
    onData = chunk => {
      received += chunk.toString("utf8");
      if (!received.includes("\n")) return;
      if (received.trim() === "PXE_STOPPED") resolve();
      else reject(new Error("Unexpected controller response"));
    };
    process.stdin.on("data", onData);
  });
  try {
    await Promise.all([confirmation, screenEvidence(page, "disk-menu", menu.png, menu.selected)]);
  } finally {
    clearTimeout(timer);
    process.stdin.off("data", onData);
  }
  console.error("PXE is stopped; the next reboot will use the internal drive");
}

async function install(page, device, menuOnly) {
  const { version, disk_model } = JSON.parse(fs.readFileSync(MANIFEST, "utf8"));
  if (!/^[a-zA-Z0-9.+_-]+$/.test(version) || typeof disk_model !== "string" ||
      !/^[a-zA-Z0-9 ._-]{6,64}$/.test(disk_model)) throw new Error("Invalid build manifest");

  const model = normalize(disk_model);
  const sawBootMarker = await attachSerial(page, device);
  await page.evaluate(id => gotoDevice(id, 11), device);
  const matchMenu = rows => {
    const offered = rows.filter(row => /^\s*[\[({]?\d+[\])}]?\s+\/dev\//.test(row.text));
    if (offered.length !== 1 || !diskRow.test(offered[0].text) ||
        !offered[0].text.includes(model)) return;
    if (!rows.some(row => row.text.includes("onemind " + normalize(version) + " (x86_64-efi)"))) return;
    return rows.find(row => row.text === "install onemind on disk number:");
  };
  const label = "the expected build and internal NVMe menu";
  let menu = await screenUntil(page, label, matchMenu, 12000, { optional: true });
  if (!menu) {
    await startNetworkBoot(page, device);
    const started = await screenUntil(page, "Latitude network boot to start", rows => {
      const ready = matchMenu(rows);
      if (ready) return { menu: ready };
      if (sawBootMarker() || rows.some(row => row.text.includes("onemind-netboot:"))) return {};
      return null;
    }, 180000);
    menu = started.selected.menu
      ? { png: started.png, selected: started.selected.menu }
      : await screenUntil(page, label, matchMenu, 42 * 60_000, { poll: 4000 });
  }
  await confirmPxeStopped(page, menu);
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
  await screenEvidence(page, "finish", finish.png, finish.selected);
  await watchBoot(page, 120000);
}

module.exports = { install };
