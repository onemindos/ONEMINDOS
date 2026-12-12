// SPDX-License-Identifier: Apache-2.0
"use strict";

const { execFileSync } = require("node:child_process");
const fs = require("node:fs");

const ENTER = 65293;
const MANIFEST = "/var/lib/onemind-latitude-pxe/manifest.json";
const normalize = text => text.toLowerCase().replace(/\s+/g, " ").trim();

async function grab(page) {
  return page.locator("#Desk").evaluate(canvas => canvas.toDataURL().split(",")[1]);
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

async function screenUntil(page, label, match, limit) {
  const deadline = Date.now() + limit;
  while (Date.now() < deadline) {
    if (!await page.evaluate(() => desktop?.State === 3)) {
      const connect = page.locator("#connectbutton1h");
      if (await connect.isVisible()) await connect.click({ timeout: 5000 });
      await page.waitForTimeout(1500);
      continue;
    }
    const png = await grab(page);
    const rows = lines(png);
    const selected = match(rows);
    if (selected) return { png, selected };
    await page.waitForTimeout(800);
  }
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

async function install(page, device, menuOnly) {
  const { version, disk_model } = JSON.parse(fs.readFileSync(MANIFEST, "utf8"));
  if (!/^[a-zA-Z0-9.+_-]+$/.test(version) || typeof disk_model !== "string" ||
      !/^[a-zA-Z0-9 ._-]{6,64}$/.test(disk_model)) throw new Error("Invalid build manifest");

  const disk = "/dev/nvme0n1";
  const model = normalize(disk_model);
  await page.evaluate(id => gotoDevice(id, 11), device);
  const menu = await screenUntil(page, "the expected build and internal NVMe menu", rows => {
    const offered = rows.filter(row => /^\s*[\[({]?\d+[\])}]?\s+\/dev\//.test(row.text));
    if (offered.length !== 1 || !offered[0].text.startsWith("[1] " + disk + " ") ||
        !offered[0].text.includes(model)) return;
    if (!rows.some(row => row.text.includes("onemind " + normalize(version) + " (x86_64-efi)"))) return;
    return rows.find(row => row.text === "install onemind on disk number:");
  }, 35 * 60_000);
  await evidence(page, "disk-menu", menu);
  if (menuOnly) return;

  await keys(page, device, [49, ENTER]);
  await screenUntil(page, "the hub role prompt", rows => rows.find(
    row => row.text.startsWith("role: hub, worker, leaf") && row.text.endsWith("[hub]:")), 20000);
  await keys(page, device, [ENTER]);
  await screenUntil(page, "the default hub name prompt", rows => rows.find(
    row => row.text === "name shown in the dashboard [onemind]:"), 20000);
  await keys(page, device, [ENTER]);

  const confirm = rows => {
    if (!rows.some(row => row.text.startsWith("all data on " + disk + " ") && row.text.includes(model))) return;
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

  const finish = await screenUntil(page, "verified installation completion", rows => rows.find(
    row => row.text.includes("done target=" + disk + " role=hub")), 20 * 60_000);
  await evidence(page, "finish", finish);
}

module.exports = { install };
