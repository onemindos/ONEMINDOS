#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Map signed release targets to immutable S3 objects. Transport never signs metadata."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from urllib.parse import urlsplit
from urllib.request import urlopen


CONFIG = Path(__file__).with_name("channel.json")
VERSION = re.compile(r"0|[1-9][0-9]*")
SHA = re.compile(r"[a-f0-9]{64}")


def version(value):
    parts = value.split(".")
    if len(parts) != 3 or not all(VERSION.fullmatch(p) for p in parts):
        raise ValueError(f"invalid release version {value!r}")
    return tuple(map(int, parts))


def https_base(value):
    url = urlsplit(value)
    return (url.scheme == "https" and url.hostname and url.username is None and url.password is None
            and not url.query and not url.fragment and re.fullmatch(r"[a-zA-Z0-9._/-]*", url.path)
            and ".." not in url.path.split("/"))


def settings():
    store = json.loads(CONFIG.read_text()).get("bundle_store")
    if store is None:
        return None
    for name in ("public_base", "endpoint"):
        if not https_base(store[name]):
            raise ValueError(f"invalid public storage setting {name}")
    if not re.fullmatch(r"[a-z0-9][a-z0-9.-]{1,61}[a-z0-9]", store["bucket"]):
        raise ValueError("invalid storage bucket")
    if not re.fullmatch(r"[a-z0-9-]+", store["region"]):
        raise ValueError("invalid storage region")
    if type(store.get("recover_to_github", False)) is not bool:
        raise ValueError("recover_to_github must be a boolean")
    if store["bridge_version"]:
        version(store["bridge_version"])
    return store


def distribution(store, ver):
    if store is None:
        return "github"
    if store.get("recover_to_github"):
        return "recovery"
    if store["bridge_version"] and version(ver) > version(store["bridge_version"]):
        return "external"
    return "dual"


def image_url(store):
    return store["public_base"].rstrip("/") + "/objects/{sha256}/{name}"


def configure(store, image):
    if store and not store.get("recover_to_github"):
        text = image.read_text()
        if any(line.split("=", 1)[0].strip() == "targets_url" for line in text.splitlines()):
            raise ValueError("image already sets targets_url")
        image.write_text(text.rstrip() + "\ntargets_url=" + image_url(store) + "\n")


def stamp(store, record, system):
    if store is None:
        return
    text = subprocess.check_output(["debugfs", "-R", "cat /etc/onemind/update.conf", str(system)], text=True)
    fields = [line.split("=", 1) for line in text.splitlines() if "=" in line and not line.lstrip().startswith("#")]
    urls = [value.strip() for key, value in fields if key.strip() == "targets_url"]
    recovering = store.get("recover_to_github", False)
    if recovering:
        metadata_urls = [value.strip() for key, value in fields if key.strip() == "url"]
        if metadata_urls != [json.loads(CONFIG.read_text())["channels"]["security"]["url"]]:
            raise ValueError("recovery image lacks the GitHub metadata URL")
    if urls != ([] if recovering else [image_url(store)]):
        raise ValueError("the bundled root filesystem does not contain the configured target origin")
    release = json.loads(record.read_text())
    mode = distribution(store, release["version"])
    location = {"base": store["public_base"].rstrip("/"), "mode": mode}
    if mode == "external":
        floor = store["bridge_version"]
        location["bridge_version"] = floor
        if version(release["min_from_version"]) > version(floor):
            raise ValueError("the bridge itself cannot install this release")
        release["min_from_version"] = floor
    release["bundle_store"] = location
    record.write_text(json.dumps(release, indent=2) + "\n")


def object_key(name, target):
    if not re.fullmatch(r"[a-zA-Z0-9_.-]+", name) or name in (".", ".."):
        raise ValueError("invalid target basename")
    digest = target["hashes"]["sha256"]
    if not SHA.fullmatch(digest) or type(target["length"]) is not int or target["length"] <= 0:
        raise ValueError(f"invalid signed length or digest for {name}")
    return f"objects/{digest}/{name}"


def check_stream(stream, target, output=None):
    hashes = target["hashes"]
    if not hashes or target["length"] < 0:
        raise ValueError("missing hashes or invalid signed length")
    digests = {algorithm: hashlib.new(algorithm) for algorithm in hashes}
    remaining = target["length"]
    while remaining:
        data = stream.read(min(remaining, 1024 * 1024))
        if not data:
            raise ValueError("object shorter than signed length")
        for digest in digests.values():
            digest.update(data)
        remaining -= len(data)
        if output is not None:
            output.write(data)
    if stream.read(1) or any(digest.hexdigest() != hashes[algorithm] for algorithm, digest in digests.items()):
        raise ValueError("object differs from signed length or hashes")


def read_object(store, name, target, output=None):
    url = store["public_base"].rstrip("/") + "/" + object_key(name, target)
    with urlopen(url, timeout=60) as response:
        if urlsplit(response.geturl()).scheme != "https":
            raise ValueError("public object redirected away from HTTPS")
        check_stream(response, target, output)


def transfer(store, metadata, directory, ver, upload):
    targets = json.loads(metadata.read_text())["signed"]["targets"]
    current = [(Path(p).name, t) for p, t in targets.items() if t.get("custom", {}).get("version") == ver]
    bundles = [t["custom"].get("bundle_store") for name, t in current if name.endswith(".raucb")]
    if not bundles:
        raise ValueError(f"no signed bundle for {ver}")
    if all(location is None for location in bundles):
        if upload:
            raise ValueError("storage job received a GitHub-only release")
        return
    if not store or not all(loc and loc["base"] == store["public_base"].rstrip("/") for loc in bundles):
        raise ValueError("signed target origin differs from release storage configuration")
    if upload and (os.environ.get("ONEMIND_STORE_PUBLISH") != "true" or
                   os.environ.get("GITHUB_REF") != "refs/heads/main" or
                   not all(os.environ.get(key) for key in ("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY"))):
        raise ValueError("storage write requires a publishing main run and both storage credentials")
    if upload and any(loc["mode"] != distribution(store, ver) for loc in bundles):
        raise ValueError("signed distribution mode differs from release configuration")
    for name, target in current:
        key = object_key(name, target)
        if upload:
            file = directory / name
            if name.endswith(".raucb") and target["custom"]["bundle_store"]["mode"] == "external":
                receipt = directory / (name + ".sha256")
                if receipt.read_text() != f"{target['hashes']['sha256']}  {name}\n":
                    raise ValueError(f"{name}: receipt differs from signed SHA-256")
            with file.open("rb") as stream:
                check_stream(stream, target)
            aws = ["aws", "--endpoint-url", store["endpoint"], "--region", store["region"]]
            listing = subprocess.check_output(aws + ["s3api", "list-objects-v2", "--bucket", store["bucket"],
                                                     "--prefix", key, "--output", "json"])
            if not any(obj["Key"] == key for obj in json.loads(listing).get("Contents", [])):
                subprocess.run(aws + ["s3", "cp", str(file), f"s3://{store['bucket']}/{key}",
                                      "--only-show-errors", "--acl", "public-read"], check=True)
        read_object(store, name, target)
        print(f"verified {name}: {target['length']} bytes, sha256 {target['hashes']['sha256']}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("image").add_argument("file", type=Path)
    record = commands.add_parser("record")
    record.add_argument("file", type=Path)
    record.add_argument("system", type=Path)
    commands.add_parser("mode").add_argument("version")
    for op in ("upload", "verify"):
        p = commands.add_parser(op)
        p.add_argument("metadata", type=Path)
        p.add_argument("directory", type=Path)
        p.add_argument("version")
    args = parser.parse_args()
    store = settings()
    if args.command == "mode":
        print(distribution(store, args.version))
    elif args.command == "image":
        configure(store, args.file)
    elif args.command == "record":
        stamp(store, args.file, args.system)
    else:
        transfer(store, args.metadata, args.directory, args.version, args.command == "upload")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, OSError, subprocess.CalledProcessError) as exc:
        sys.exit(f"bundle store: {exc}")
