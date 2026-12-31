# SPDX-License-Identifier: Apache-2.0
# OneMind OS build entry points (brief 30 §5, D-B1.2). Image builds run in containers built
# from os/rootfs/Containerfile; Mac setup and native tests: docs/learning/mac-dev-loop.md.
#
#   make rootfs  BOARD=x86_64-efi [LEG=debian|ubuntu]   -> out/rootfs-<leg>-<board>.tar
#   make repro-check BOARD=x86_64-efi                   -> builds the rootfs twice and compares (reproducible build)
#   make image   BOARD=x86_64-efi [VERSION=...]         -> out/image-<board>/ (disk .img, .raucb, SHA256SUMS)
#   make image   BOARD=x86_64-efi [SECUREBOOT=0]        -> the board's boot route: signed UKI per slot on x86_64-efi (dev db key), GRUB with SECUREBOOT=0
#   make image   BOARD=x86_64-efi VERSION=0.1.0 KEYRING=rauc-ca.pem SECUREBOOT=0 -> GRUB-route image trusting the real RAUC CA (Step 5; public cert only)
#   make release-image BOARD=x86_64-efi VERSION=... TRUST=<dir> SBKEYS=<dir> -> out/image-<board>/ with the release CA as keyring, UKIs signed with the db key (installer stick)
#   make fixtures BOARD=x86_64-efi [UPTO=T5] [HW=1]     -> out/fx-<board>/ (battery inputs; HW=1 for founder kits)
#   make fixtures BOARD=x86_64-efi SECUREBOOT=0          -> GRUB-route fixtures (the default follows the board's route)
#   make fixtures ... DATA_FS=luks2                      -> data partition left blank, encrypted on first boot
#   make dataenc BOARD=x86_64-efi                       -> out/dataenc-<board>/ (E1-E7, F46 and the reset tests R1-R2; DATAENC_ARGS='--only reset' runs just R1-R2, '--only grow' just F46)
#   make battery BOARD=x86_64-efi [UPTO=T5]             -> out/battery-<board>/ (serial log, results.json)
#   make gate-startup-test                            -> out/gate-startup-x86_64-efi/ (T12)
#   make firstboot BOARD=x86_64-efi [FUPTO=F4]          -> out/firstboot-<board>/ (F0-F4, CRITERIA-FIRSTBOOT.md)
#   make realtime BOARD=x86_64-efi-rt                  -> out/realtime-<board>/ (RT1-RT3, CRITERIA-REALTIME.md)
#   make secureboot-test                                -> out/secureboot-x86_64-efi/ (SB1-SB9, CRITERIA-SECUREBOOT.md)
#   make ukiflows-test                                  -> out/ukiflows-x86_64-efi/ (U1-U5, CRITERIA-UKIFLOWS.md: boot lock, rollback, recovery, reset on the UKI route)
#   make rescue-test                                    -> out/rescue-x86_64-efi/ (RS1-RS5, CRITERIA-RESCUE.md)
#   make bootlock  BOARD=x86_64-efi                     -> out/bootlock-<board>/ (B1-B6, CRITERIA-BOOTLOCK.md)
#   make rollback  BOARD=x86_64-efi                     -> out/rollback-<board>/ (RB0-RB4, CRITERIA-ROLLBACK.md)
#   make powercut  BOARD=x86_64-efi                     -> out/powercut-<board>/ (F26-F28, F33 and F39, CRITERIA-FIRSTBOOT.md sections 21, 22, 25 and 36)
#   make edge      BOARD=x86_64-efi                     -> out/edge-<board>/ (EG1-EG7, CRITERIA-EDGE.md; fixtures with EDGE=1)
#   make worker    BOARD=x86_64-efi                     -> out/worker-<board>/ (WK1-WK5, CRITERIA-WORKER.md; fixtures with EDGE=1)
#   make sysextguard BOARD=x86_64-efi                   -> out/sysextguard-<board>/ (T-W19-01 X0-X7, CRITERIA-SYSEXT.md)
#   make update-signed BOARD=x86_64-efi                 -> out/updatesigned-<board>/ (US0-US6, CRITERIA-UPDATE-SIGNED.md; remakes fixtures)
#   make convert BOARD=vm                               -> qcow2 / vhdx / vmdk / vdi / ova next to the image
#   make jetson-layer [VERSION=...]                     -> out/onemind-layer-jetson-orin-<version>.tar.gz
#   make hygiene | hygiene-selftest | lint | test | kit LT=LT-X86-01
#   make image ... BUILDX_CACHE=$HOME/.cache/onemind-buildx   -> reuse a layer cache for the tools, rootfs and installer builds
SHELL      := /bin/bash
BOARD      ?= x86_64-efi
LEG        ?= debian
UPTO       ?= T5
HW         ?= 0
DATA_FS    ?=
# Boot route (D-019, Lane S): the board's default from board.yaml `boot:`. efi on x86_64-efi (one signed UKI per slot,
# RAUC efi backend); GRUB where the line is absent (vm, cloud, cloud-proxmox, x86_64-efi-nvidia, x86_64-efi-rt, ...).
# SECUREBOOT=0 or SECUREBOOT=1 on the command line overrides it.
BOOT_DEFAULT = $(shell sed -n 's/^boot: *\([a-z]*\).*/\1/p' os/boards/$(BOARD)/board.yaml 2>/dev/null)
SECUREBOOT ?= $(if $(filter efi,$(BOOT_DEFAULT)),1,0)
EDGE       ?= 0
SIGNED     ?= 0
DEV_SIGNED ?= 0
FUPTO      ?= F4
FDESKTOP   ?= 0
FIRSTBOOT_OUT = firstboot$(if $(filter 1,$(FDESKTOP)),-desktop)-$(BOARD)
VERSION    ?= 0.1.0-dev
OUT        ?= out
ARCH_OF     = $(shell sed -n 's/^arch: *//p' os/boards/$(BOARD)/board.yaml)
PLATFORM    = linux/$(ARCH_OF)
# FIRMWARE=no builds the fully open image, without closed firmware or microcode (os/rootfs/firmware/README.md)
FIRMWARE   ?= yes
# The man pages are dated with the commit time (reproducible per commit); 0 outside git. Not named SOURCE_DATE_EPOCH on purpose:
# BuildKit treats that build-arg as "rewrite every file time in the image", which made the gateway recompile its Python at each start (F11).
EPOCH      ?= $(shell git log -1 --format=%ct 2>/dev/null || echo 0)
LEG_ARGS    = $(shell sed -n 's/^\([A-Z]*=.*\)/--build-arg \1/p' os/rootfs/$(LEG).args)
TOOLS      ?= onemind-tools:$(ARCH_OF)
KEYRING_MOUNT = $(if $(KEYRING),-v "$(abspath $(KEYRING))":/keyring.pem:ro -e KEYRING=/keyring.pem)
ROOTFS      = $(OUT)/rootfs-$(LEG)-$(BOARD).tar
# Reproducible build: the epoch is the pinned snapshot's own timestamp (os/rootfs/source-date-epoch.py), empty on a
# leg without a snapshot. Build args, tar timestamps and the assembler's mke2fs all take it.
SOURCE_DATE_EPOCH ?= $(shell python3 -I os/rootfs/source-date-epoch.py "$$(sed -n 's/^SNAPSHOT=//p' os/rootfs/$(LEG).args)")
SDE_ARG     = $(if $(SOURCE_DATE_EPOCH),--build-arg SOURCE_DATE_EPOCH=$(SOURCE_DATE_EPOCH))
SDE_TAR     = $(if $(SOURCE_DATE_EPOCH),$(comma)rewrite-timestamp=true)
comma       = ,
DOCKER_RUN  = docker run --rm --platform $(PLATFORM) -v "$(CURDIR)":/src:ro -v "$(CURDIR)/$(OUT)":/out
KVM         = $(shell [ -w /dev/kvm ] && echo --device /dev/kvm)
# Optional BuildKit layer cache (os/rootfs/buildx-cache.sh): a directory with one cache per target, so a build machine
# reuses layers across worktrees, runs and `docker builder prune`. Empty (the default) adds no cache flags. On a build
# machine: BUILDX_CACHE=$HOME/.cache/onemind-buildx (or export it in the shell profile). CI uses the GitHub cache instead.
BUILDX_CACHE ?=
CACHED      = BUILDX_CACHE="$(BUILDX_CACHE)" sh os/rootfs/buildx-cache.sh

# CI's build-once consumers must fail if a verified input disappears. Standalone targets can still build it.
require-input = test -f $(1) || { if [ "$(REQUIRE_PREBUILT)" = 1 ]; then echo "Missing required build input: $(1)" >&2; exit 1; fi; $(2); }

.PHONY: help tools rootfs repro-check image fixtures battery firstboot bootlock rollback sysextguard dataenc convert hygiene hygiene-selftest lint test kit clean secureboot-image secureboot-test ukiflows-test rescue-test

help:
	@sed -n 's/^#   make/make/p' Makefile

$(OUT):
	mkdir -p $(OUT)

tools: | $(OUT)
	docker image inspect $(TOOLS) >/dev/null 2>&1 || $(CACHED) tools-$(ARCH_OF) -- docker buildx build -f os/rootfs/Containerfile --target tools --platform $(PLATFORM) \
	  $(shell sed -n 's/^\([A-Z]*=.*\)/--build-arg \1/p' os/rootfs/debian.args) --load -t $(TOOLS) .

# BASEMAP_INPUTS=<absolute folder>: the pinned place files (cities1000.zip, admin1.txt), checked before the build and
# required inside it. Without it the build downloads them, and stops at the pin once GeoNames has replaced them (how to
# get the kept pair: os/rootfs/repro-check.sh). REQUIRE_BASEMAP_INPUTS=1 (CI): stop when no folder is given.
PLACES_ARG  = $(if $(BASEMAP_INPUTS),--build-context "basemap-inputs=$(BASEMAP_INPUTS)" --build-arg REQUIRE_BASEMAP_INPUTS=1)

rootfs: | $(OUT)
	@if [ -n "$(BASEMAP_INPUTS)" ]; then sh os/rootfs/fetch-basemap.sh --verify-places "$(BASEMAP_INPUTS)"; \
	  elif [ "$(REQUIRE_BASEMAP_INPUTS)" = 1 ]; then echo "REQUIRE_BASEMAP_INPUTS=1, but BASEMAP_INPUTS names no folder" >&2; exit 1; fi
	$(CACHED) rootfs-$(LEG)-$(BOARD) -- docker buildx build -f os/rootfs/Containerfile --target rootfs --platform $(PLATFORM) \
	  --build-arg BOARD=$(BOARD) --build-arg FIRMWARE=$(FIRMWARE) --build-arg MAN_DATE_EPOCH=$(EPOCH) $(LEG_ARGS) $(SDE_ARG) $(PLACES_ARG) --output type=tar,dest=$(ROOTFS)$(SDE_TAR) .
	@ls -la $(ROOTFS)

# Reproducible build (Step 2 PR 8): two from-scratch rootfs builds must give the same tar and the same rootfs.ext4.
#   make repro-check BOARD=x86_64-efi   -> out/repro-<board>/ (no KVM needed; two full builds, about 15 minutes)
repro-check: tools
	BOARD=$(BOARD) LEG=$(LEG) OUT=$(OUT) TOOLS=$(TOOLS) sh os/rootfs/repro-check.sh

# A development image, signed with a throwaway CA made here and deleted after use (SB-10).
image: tools
	@$(call require-input,$(ROOTFS),$(MAKE) rootfs BOARD=$(BOARD) LEG=$(LEG))
	$(DOCKER_RUN) -e VERSION=$(VERSION) -e BOARD=$(BOARD) -e SECUREBOOT=$(SECUREBOOT) -e ROOTFS=/out/$(notdir $(ROOTFS)) -e SOURCE_DATE_EPOCH=$(SOURCE_DATE_EPOCH) $(if $(KEYRING),$(KEYRING_MOUNT) )$(TOOLS) \
	  /src/os/assemble/dev-image.sh /out/image-$(BOARD)

# The installer stick's release payload (os/boards/installer-x86_64/UPDATES.md, #234): BOARD's disk image with the
# release CA as its keyring. TRUST=<dir> holds ONLY keyring.pem, the public CA certificate; no signing key is used and no
# bundle is made (the channel's bundles come from os/update/build-release.sh). Without release keys use `make image`.
# SECUREBOOT is passed on: on x86_64-efi it is 1 by default (the signed-UKI route), and release-image.sh then needs the
# db key: SBKEYS=<dir> (db.crt + db.key, or db.crt + db.uri for a pkcs11: token; os/assemble/sbrelease.py), mounted
# read-only as SBDIR, never next to TRUST. Without SBKEYS it refuses instead of quietly building the GRUB route; an
# interim GRUB-route release must say SECUREBOOT=0 explicitly. REHEARSAL=1: the dry-run rehearsal, throwaway db key only.
#   make release-image BOARD=x86_64-efi VERSION=0.1.20261112025704 TRUST=<dir> SBKEYS=<dir>   -> out/image-<board>/ (disk .img, db.crt, SHA256SUMS)
.PHONY: release-image
release-image: tools
	@test -n "$(TRUST)" || { echo "usage: make release-image BOARD=x86_64-efi VERSION=<release> TRUST=<dir with keyring.pem only> [SBKEYS=<db key dir>]"; exit 1; }
	@test -f $(ROOTFS) || $(MAKE) rootfs BOARD=$(BOARD) LEG=$(LEG)
	$(DOCKER_RUN) -v "$(abspath $(TRUST))":/trust:ro -e TRUSTDIR=/trust $(if $(SBKEYS),-v "$(abspath $(SBKEYS))":/sb:ro -e SBDIR=/sb )$(if $(REHEARSAL),-e REHEARSAL=$(REHEARSAL) )-e VERSION=$(VERSION) -e BOARD=$(BOARD) -e SECUREBOOT=$(SECUREBOOT) -e ROOTFS=/out/$(notdir $(ROOTFS)) -e SOURCE_DATE_EPOCH=$(SOURCE_DATE_EPOCH) $(TOOLS) \
	  /src/os/assemble/release-image.sh /out/image-$(BOARD)

# The fixtures follow SECUREBOOT, i.e. the board's boot route (Lane S part S-K, CRITERIA.md section 5): signed-UKI-route
# fixtures on x86_64-efi (throwaway db key), GRUB everywhere else and with SECUREBOOT=0. They record it in boot-route.
fixtures: tools
	@$(call require-input,$(ROOTFS),$(MAKE) rootfs BOARD=$(BOARD) LEG=$(LEG))
	$(DOCKER_RUN) -e HW=$(HW) -e DATA_FS=$(DATA_FS) -e EDGE=$(EDGE) -e SIGNED=$(SIGNED) -e US_OVERLAY=/out/us-$(BOARD)/overlay -e DEV_SIGNED=$(DEV_SIGNED) \
	  -e SECUREBOOT=$(SECUREBOOT) \
	  $(TOOLS) /src/test/qemu/mkfixtures.sh $(BOARD) /out/$(notdir $(ROOTFS)) /out/fx-$(BOARD) $(UPTO)

# DATAFAIL (test/qemu/CRITERIA-DATAFAIL.md section 5): after (default, the full order), skip or only; only image.yml's
# pull_request and merge_group runs split.
DATAFAIL ?= after
# RELEASE_LEG (test/qemu/CRITERIA.md section 13): one leg of the release run's battery; empty = the whole battery.
RELEASE_LEG ?=
battery:
	@$(call require-input,$(OUT)/fx-$(BOARD)/disk.img,$(MAKE) fixtures BOARD=$(BOARD) UPTO=$(UPTO))
	mkdir -p $(OUT)/battery-$(BOARD)
	$(DOCKER_RUN) $(KVM) $(TOOLS) python3 -I /src/test/qemu/run-tests.py --board $(BOARD) \
	  --fixtures /out/fx-$(BOARD) --log /out/battery-$(BOARD)/serial.log --upto $(UPTO) \
	  --datafail $(DATAFAIL) $(if $(RELEASE_LEG),--release-leg $(RELEASE_LEG) )--results /out/battery-$(BOARD)/results.json

.PHONY: gate-startup-test
gate-startup-test:
	@test "$(BOARD)" = x86_64-efi || { echo "gate-startup-test requires BOARD=x86_64-efi" >&2; exit 1; }
	@test -f $(OUT)/fx-$(BOARD)/disk.img || $(MAKE) fixtures BOARD=$(BOARD)
	mkdir -p $(OUT)/gate-startup-$(BOARD)
	$(DOCKER_RUN) $(KVM) $(TOOLS) python3 -I /src/test/qemu/gate-startup.py \
	  --fixtures /out/fx-$(BOARD) --work /out/gate-startup-$(BOARD)/work \
	  --log /out/gate-startup-$(BOARD)/serial.log --results /out/gate-startup-$(BOARD)/results.json

# Real-time runtime checks for the opt-in Debian site board. Uses a copy of the fixture disk.
.PHONY: realtime
realtime:
	@test "$(BOARD)/$(LEG)" = x86_64-efi-rt/debian || { echo "usage: make realtime BOARD=x86_64-efi-rt LEG=debian" >&2; exit 1; }
	@test -f $(OUT)/fx-$(BOARD)/disk.img || $(MAKE) fixtures BOARD=$(BOARD) LEG=$(LEG) UPTO=T5
	mkdir -p $(OUT)/realtime-$(BOARD)
	$(DOCKER_RUN) $(KVM) $(TOOLS) python3 -I /src/test/qemu/realtime.py \
	  --fixtures /out/fx-$(BOARD) --log /out/realtime-$(BOARD)/serial.log \
	  --results /out/realtime-$(BOARD)/results.json

# First boot into OneMind (test/qemu/firstboot.py). Copies the fixture disk, so run it before
# `make battery` (which boots the fixture disk itself) or after a fresh `make fixtures`.
# The runner creates work/ before Docker writes its disk. Unlink needs write access to work/.
firstboot:
	@$(call require-input,$(OUT)/fx-$(BOARD)/disk.img,$(MAKE) fixtures BOARD=$(BOARD))
	mkdir -p "$(OUT)/$(FIRSTBOOT_OUT)/work"
	@test ! -L "$(OUT)/$(FIRSTBOOT_OUT)/work" && test -O "$(OUT)/$(FIRSTBOOT_OUT)/work" && test -w "$(OUT)/$(FIRSTBOOT_OUT)/work" || \
	  { printf 'firstboot needs a runner-owned, writable work directory\n' >&2; exit 1; }
	$(DOCKER_RUN) $(KVM) $(TOOLS) python3 -I /src/test/qemu/firstboot.py --board $(BOARD) \
	  --fixtures /out/fx-$(BOARD) --work /out/$(FIRSTBOOT_OUT)/work --upto $(FUPTO) \
	  --log /out/$(FIRSTBOOT_OUT)/serial.log --results /out/$(FIRSTBOOT_OUT)/results.json \
	  $(if $(filter 1,$(FDESKTOP)),--desktop); \
	  rc=$$?; disk="$(OUT)/$(FIRSTBOOT_OUT)/work/disk.img"; \
	  rm -f -- "$$disk" || printf 'firstboot cleanup failed for %s (firstboot exit %s)\n' "$$disk" "$$rc" >&2; \
	  exit $$rc

# Host firewall port scan from a second VM (test/qemu/firewall.py, CRITERIA-FIREWALL.md FW1-FW4).
.PHONY: firewall
firewall:
	@$(call require-input,$(OUT)/fx-$(BOARD)/disk.img,$(MAKE) fixtures BOARD=$(BOARD))
	mkdir -p $(OUT)/firewall-$(BOARD)
	$(DOCKER_RUN) $(KVM) $(TOOLS) python3 -I /src/test/qemu/firewall.py --board $(BOARD) \
	  --fixtures /out/fx-$(BOARD) --work /out/firewall-$(BOARD)/work \
	  --log /out/firewall-$(BOARD)/serial.log --results /out/firewall-$(BOARD)/results.json; \
	  rc=$$?; rm -rf $(OUT)/firewall-$(BOARD)/work; exit $$rc


# Setup wizard on the booted image (test/qemu/wizard.py, CRITERIA-WIZARD.md WZ1-WZ5): two VMs without a seed, the
# unprivileged web part and its root helper, a LAN flood, then wizard to hub (LAN, with the code) and to worker.
.PHONY: wizard
wizard:
	@test -f $(OUT)/fx-$(BOARD)/disk.img || $(MAKE) fixtures BOARD=$(BOARD)
	mkdir -p $(OUT)/wizard-$(BOARD)
	$(DOCKER_RUN) $(KVM) $(TOOLS) python3 -I /src/test/qemu/wizard.py --board $(BOARD) \
	  --fixtures /out/fx-$(BOARD) --work /out/wizard-$(BOARD)/work \
	  --log /out/wizard-$(BOARD)/serial.log --results /out/wizard-$(BOARD)/results.json; \
	  rc=$$?; rm -rf $(OUT)/wizard-$(BOARD)/work; exit $$rc

# Boot menu lock (test/qemu/bootlock.py): the GRUB menu asks for a login before it lets anyone edit a kernel
# command line. Copies the fixture disk like `firstboot`. GRUB route only: on x86_64-efi make the fixtures with SECUREBOOT=0.
bootlock:
	@$(call require-input,$(OUT)/fx-$(BOARD)/disk.img,$(MAKE) fixtures BOARD=$(BOARD))
	mkdir -p $(OUT)/bootlock-$(BOARD)
	$(DOCKER_RUN) $(KVM) $(TOOLS) python3 -I /src/test/qemu/bootlock.py --board $(BOARD) \
	  --fixtures /out/fx-$(BOARD) --work /out/bootlock-$(BOARD)/work \
	  --log /out/bootlock-$(BOARD)/serial.log --results /out/bootlock-$(BOARD)/results.json; \
	  rc=$$?; rm -f $(OUT)/bootlock-$(BOARD)/work/disk.img; exit $$rc

# Go back to the previous OS version (test/qemu/rollback.py, CRITERIA-ROLLBACK.md, P-16): a good update, then an
# approved os-rollback through the host service boots the old slot and the gate commits it. Copies the fixture disk.
rollback:
	@$(call require-input,$(OUT)/fx-$(BOARD)/disk.img,$(MAKE) fixtures BOARD=$(BOARD))
	mkdir -p $(OUT)/rollback-$(BOARD)
	$(DOCKER_RUN) $(KVM) $(TOOLS) python3 -I /src/test/qemu/rollback.py --board $(BOARD) \
	  --fixtures /out/fx-$(BOARD) --work /out/rollback-$(BOARD)/work \
	  --log /out/rollback-$(BOARD)/serial.log --results /out/rollback-$(BOARD)/results.json; \
	  rc=$$?; rm -rf $(OUT)/rollback-$(BOARD)/work; exit $$rc

# Edge profile (test/qemu/edge.py, CRITERIA-EDGE.md, #751): first boot as an edge (role leaf), no hub services,
# the gate's leaf check, a good and a bad update. Needs fixtures made with EDGE=1 (the bad-leaf bundle), fresh:
# `make battery` boots the fixture disk itself and leaves it updated, so run `edge` first or remake the fixtures.
.PHONY: edge
edge:
	@test -f $(OUT)/fx-$(BOARD)/disk.img || $(MAKE) fixtures BOARD=$(BOARD) EDGE=1
	mkdir -p $(OUT)/edge-$(BOARD)
	$(DOCKER_RUN) $(KVM) $(TOOLS) python3 -I /src/test/qemu/edge.py --board $(BOARD) \
	  --fixtures /out/fx-$(BOARD) --work /out/edge-$(BOARD)/work \
	  --log /out/edge-$(BOARD)/serial.log --results /out/edge-$(BOARD)/results.json; \
	  rc=$$?; rm -f $(OUT)/edge-$(BOARD)/work/disk.img; exit $$rc

# A worker that runs the hub's k3s agent (test/qemu/worker.py, CRITERIA-WORKER.md, WO-56): its hub does not exist; a good
# and a bad update through the gate's agent check. Same fixtures and order as `edge`: EDGE=1, fresh, before `make battery`.
.PHONY: worker
worker:
	@test -f $(OUT)/fx-$(BOARD)/disk.img || $(MAKE) fixtures BOARD=$(BOARD) EDGE=1
	mkdir -p $(OUT)/worker-$(BOARD)
	$(DOCKER_RUN) $(KVM) $(TOOLS) python3 -I /src/test/qemu/worker.py --board $(BOARD) \
	  --fixtures /out/fx-$(BOARD) --work /out/worker-$(BOARD)/work \
	  --log /out/worker-$(BOARD)/serial.log --results /out/worker-$(BOARD)/results.json; \
	  rc=$$?; rm -f $(OUT)/worker-$(BOARD)/work/disk.img; exit $$rc

# Power cut in the first minute (test/qemu/powercut.py, CRITERIA-FIRSTBOOT.md sections 21, 22, 25 and 36, F26-F28, F33 and F39; VM 501 bug 1, #1649):
# QEMU is killed 25 s after first boot, then again after k3s's files were emptied (with and without an owner's
# app); k3s must come back healthy (by itself, or after the owner approves the reset) and the owner's data must
# survive. Copies the fixture disk like `firstboot`.
.PHONY: powercut
powercut:
	@$(call require-input,$(OUT)/fx-$(BOARD)/disk.img,$(MAKE) fixtures BOARD=$(BOARD))
	mkdir -p $(OUT)/powercut-$(BOARD)
	$(DOCKER_RUN) $(KVM) $(TOOLS) python3 -I /src/test/qemu/powercut.py --board $(BOARD) \
	  --fixtures /out/fx-$(BOARD) --work /out/powercut-$(BOARD)/work \
	  --log /out/powercut-$(BOARD)/serial.log --results /out/powercut-$(BOARD)/results.json $(POWERCUT_ARGS); \
	  rc=$$?; rm -f $(OUT)/powercut-$(BOARD)/work/disk.img; exit $$rc

# Signed host extensions only (test/qemu/sysextguard.py, T-W19-01 for #186 and founder decision Z-22): unsigned,
# wrongly signed and directory extensions must never merge after a reboot or an A/B slot switch. Copies the
# fixture disk like `firstboot`; throwaway keys are made inside the guest and never leave it.
sysextguard:
	@test -f $(OUT)/fx-$(BOARD)/disk.img || $(MAKE) fixtures BOARD=$(BOARD)
	mkdir -p $(OUT)/sysextguard-$(BOARD)
	$(DOCKER_RUN) $(KVM) $(TOOLS) python3 -I /src/test/qemu/sysextguard.py --board $(BOARD) \
	  --fixtures /out/fx-$(BOARD) --work /out/sysextguard-$(BOARD)/work \
	  --log /out/sysextguard-$(BOARD)/serial.log --results /out/sysextguard-$(BOARD)/results.json; \
	  rc=$$?; rm -f $(OUT)/sysextguard-$(BOARD)/work/disk.img; exit $$rc

# Opt-in lab image. The mount contains only the public dev TUF root and RAUC CA.
.PHONY: dev-channel-image
dev-channel-image: tools
	@test "$(BOARD)" = x86_64-efi -a "$(LEG)" = debian -a -n "$(DEV_TRUST)"
	@case "$(origin SECUREBOOT)" in "command line"|environment) test "$(SECUREBOOT)" = 0 || \
	  { echo "dev-channel images are GRUB-route only (dev updates ship no Secure Boot trust chain)" >&2; exit 1; } ;; esac
	@test -f $(ROOTFS) || $(MAKE) rootfs BOARD=$(BOARD) LEG=$(LEG)
	$(DOCKER_RUN) -v "$(abspath $(DEV_TRUST))":/devtrust:ro -e DEV_TRUST=/devtrust -e VERSION=$(VERSION) \
	  -e ROOTFS=/out/$(notdir $(ROOTFS)) $(TOOLS) /src/os/assemble/dev-channel-image.sh /out/image-dev-$(BOARD)

# A signed update through the real update path (test/qemu/updatesigned.py, CRITERIA-UPDATE-SIGNED.md US0-US6): a
# throwaway TUF root of the ceremony's shape is baked into fixtures made here with SIGNED=1, the channels are published
# on this host with os/update/tuf-repo.py (pinned python-tuf in $(TUF_VENV); the private keys are deleted right after),
# and the guest's updater fetches them over QEMU's user network. Always remakes the fixtures: run it on its own.
# The fixtures stay on the GRUB route until UKI releases are signed and published (Lane S part S-CD): usrepo.py writes
# the GRUB route's compatible into the release records.
TUF_VENV ?= $(OUT)/tuf-venv
.PHONY: update-signed
update-signed: tools
	test -x $(TUF_VENV)/bin/python || { python3 -m venv $(TUF_VENV) && \
	  $(TUF_VENV)/bin/pip install -q --require-hashes --only-binary :all: -r os/update/requirements-tuf.txt; }
	rm -rf $(OUT)/us-$(BOARD)
	$(TUF_VENV)/bin/python -I test/qemu/usrepo.py keys $(OUT)/us-$(BOARD)
	$(MAKE) fixtures BOARD=$(BOARD) SIGNED=1 SECUREBOOT=0
	$(TUF_VENV)/bin/python -I test/qemu/usrepo.py channels $(OUT)/us-$(BOARD) $(OUT)/fx-$(BOARD)/us $(BOARD)
	mkdir -p $(OUT)/updatesigned-$(BOARD)
	$(DOCKER_RUN) $(KVM) $(TOOLS) python3 -I /src/test/qemu/updatesigned.py --board $(BOARD) \
	  --fixtures /out/fx-$(BOARD) --channels /out/us-$(BOARD)/channels --work /out/updatesigned-$(BOARD)/work \
	  --log /out/updatesigned-$(BOARD)/serial.log --results /out/updatesigned-$(BOARD)/results.json; \
	  rc=$$?; rm -rf $(OUT)/updatesigned-$(BOARD)/work; exit $$rc

.PHONY: update-dev-signed
update-dev-signed: tools
	@test "$(BOARD)" = x86_64-efi
	test -x $(TUF_VENV)/bin/python || { python3 -m venv $(TUF_VENV) && \
	  $(TUF_VENV)/bin/pip install -q --require-hashes --only-binary :all: -r os/update/requirements-tuf.txt; }
	rm -rf $(OUT)/us-$(BOARD)
	$(TUF_VENV)/bin/python -I test/qemu/usrepo.py keys $(OUT)/us-$(BOARD) --dev
	$(MAKE) fixtures BOARD=$(BOARD) DEV_SIGNED=1 SECUREBOOT=0
	$(TUF_VENV)/bin/python -I test/qemu/usrepo.py channels $(OUT)/us-$(BOARD) $(OUT)/fx-$(BOARD)/us $(BOARD) --dev
	mkdir -p $(OUT)/updatedev-$(BOARD)
	$(DOCKER_RUN) $(KVM) $(TOOLS) python3 -I /src/test/qemu/updatesigned.py --dev --board $(BOARD) \
	  --fixtures /out/fx-$(BOARD) --channels /out/us-$(BOARD)/channels --work /out/updatedev-$(BOARD)/work \
	  --log /out/updatedev-$(BOARD)/serial.log --results /out/updatedev-$(BOARD)/results.json; \
	  rc=$$?; rm -rf $(OUT)/updatedev-$(BOARD)/work; exit $$rc

# Memory pressure (test/qemu/memorypressure.py, CRITERIA-MEMORY.md): a 6 GiB hog on an 8 GiB hub VM; the gateway
# /healthz must stay up. Copies the fixture disk like `firstboot`; needs KVM and 8 GiB free for the VM.
.PHONY: memory-test
memory-test:
	@test -f $(OUT)/fx-$(BOARD)/disk.img || $(MAKE) fixtures BOARD=$(BOARD)
	mkdir -p $(OUT)/memory-$(BOARD)
	$(DOCKER_RUN) $(KVM) -e ONEMIND_QEMU_MEM=8192 $(TOOLS) python3 -I /src/test/qemu/memorypressure.py --board $(BOARD) \
	  --fixtures /out/fx-$(BOARD) --work /out/memory-$(BOARD)/work \
	  --log /out/memory-$(BOARD)/serial.log --results /out/memory-$(BOARD)/results.json; \
	  rc=$$?; rm -f $(OUT)/memory-$(BOARD)/work/disk.img; exit $$rc


# Encrypted data (test/qemu/dataenc.py, CRITERIA-DATAENC.md). Needs fixtures made with DATA_FS=luks2. On signed-UKI-route
# fixtures it also runs ES1-ES3 (Secure Boot on with throwaway keys, a software TPM; section 6).
dataenc:
	@$(call require-input,$(OUT)/fx-$(BOARD)/disk.img,$(MAKE) fixtures BOARD=$(BOARD) UPTO=T5 DATA_FS=luks2)
	mkdir -p $(OUT)/dataenc-$(BOARD)
	$(DOCKER_RUN) $(KVM) $(TOOLS) python3 -I /src/test/qemu/dataenc.py --board $(BOARD) \
	  --fixtures /out/fx-$(BOARD) --work /out/dataenc-$(BOARD)/work \
	  --log /out/dataenc-$(BOARD)/serial.log --results /out/dataenc-$(BOARD)/results.json $(DATAENC_ARGS); \
	  rc=$$?; rm -f $(OUT)/dataenc-$(BOARD)/work/disk.img; exit $$rc

# Local KVM check of F0-F4 (build + fixtures + firstboot); see test/qemu/README.md "Local first boot".
.PHONY: local-firstboot
local-firstboot:
	test/qemu/local-firstboot.sh BOARD=$(BOARD) FUPTO=$(FUPTO)

# Secure Boot + signed UKI (S-13, os/secureboot/README.md): a test image on the efi route with signed UKIs, then SB1-SB9
# (SB8 and SB9: the same image with Secure Boot off, Lane S)
# under OVMF Secure Boot with throwaway keys. KVM host (CI image workflow) for the SB1 gate; TCG is BLOCKED-slow.
secureboot-image: tools
	@$(call require-input,$(OUT)/rootfs-$(LEG)-x86_64-efi.tar,$(MAKE) rootfs BOARD=x86_64-efi LEG=$(LEG))
	$(DOCKER_RUN) $(TOOLS) /src/test/qemu/secureboot-image.sh /out/rootfs-$(LEG)-x86_64-efi.tar /out/secureboot-image

# SECUREBOOT_ARGS="--only SB1,SB2" runs only those SB cases (image.yml's Secure Boot legs, test/qemu/battery_legs.py).
secureboot-test:
	@$(call require-input,$(OUT)/secureboot-image/disk.img,$(MAKE) secureboot-image BOARD=x86_64-efi)
	mkdir -p $(OUT)/secureboot-x86_64-efi
	$(DOCKER_RUN) $(KVM) $(TOOLS) python3 -I /src/test/qemu/secureboot.py --disk /out/secureboot-image/disk.img \
	  --keys /out/secureboot-image --work /out/secureboot-x86_64-efi/work --log /out/secureboot-x86_64-efi/serial.log \
	  --results /out/secureboot-x86_64-efi/results.json $(SECUREBOOT_ARGS); rc=$$?; rm -rf $(OUT)/secureboot-x86_64-efi/work; exit $$rc

# Lane S part S-IJ: the GRUB route's boot lock, owner rollback, recovery mode and factory reset asked again on the
# signed-UKI route (U1-U5), on the same Secure Boot test image and throwaway keys. KVM host (CI image workflow).
ukiflows-test:
	@$(call require-input,$(OUT)/secureboot-image/disk.img,$(MAKE) secureboot-image BOARD=x86_64-efi)
	mkdir -p $(OUT)/ukiflows-x86_64-efi
	$(DOCKER_RUN) $(KVM) $(TOOLS) python3 -I /src/test/qemu/ukiflows.py --images /out/secureboot-image \
	  --work /out/ukiflows-x86_64-efi/work --log /out/ukiflows-x86_64-efi/serial.log \
	  --results /out/ukiflows-x86_64-efi/results.json $(UKIFLOWS_ARGS); rc=$$?; rm -rf $(OUT)/ukiflows-x86_64-efi/work; exit $$rc

# The rescue system in the recovery partition (Lane S part S-R, test/qemu/CRITERIA-RESCUE.md RS1-RS5): the same
# Secure Boot test image (its disk step writes the signed rescue UKI), plus a software TPM.
rescue-test:
	@$(call require-input,$(OUT)/secureboot-image/disk.img,$(MAKE) secureboot-image BOARD=x86_64-efi)
	mkdir -p $(OUT)/rescue-x86_64-efi
	$(DOCKER_RUN) $(KVM) $(TOOLS) python3 -I /src/test/qemu/rescue.py --disk /out/secureboot-image/disk.img \
	  --keys /out/secureboot-image --work /out/rescue-x86_64-efi/work --log /out/rescue-x86_64-efi/serial.log \
	  --results /out/rescue-x86_64-efi/results.json; rc=$$?; rm -rf $(OUT)/rescue-x86_64-efi/work; exit $$rc

convert: tools
	$(DOCKER_RUN) $(TOOLS) /src/os/assemble/convert.sh /out/image-$(BOARD)

hygiene:
	scripts/hygiene.sh

hygiene-selftest:
	scripts/hygiene-selftest.sh

lint:
	scripts/lint.sh

test:
	python3 -I -m unittest discover -s test/unit -v

# Docs site (docs/learning/docs-site.md): Feature map tables, then an offline MkDocs build.
.PHONY: docs
docs:
	python3 -I scripts/featuremap.py
	uv run --no-project --with mkdocs --with mkdocs-material mkdocs build --strict

kit:
	@test -n "$(LT)" || { echo "usage: make kit LT=LT-X86-01"; exit 1; }
	@cat lab-kits/$(LT)/README.md

clean:
	rm -rf $(OUT)

# USB installer (os/boards/installer-x86_64/README.md): a live stick that writes the target board's
# image to an internal disk, verified by sha256, with the first-boot role set.
# SBKEYS=<dir> signs the stick with that directory's db.key and db.crt and uses the payload's public enrolment files.
#   make installer      BOARD=installer-x86_64   -> out/installer-x86_64/ (stick .img, SHA256SUMS)
#   make installer-test BOARD=installer-x86_64   -> out/test-installer-x86_64/ (I1-I5 and I7, CRITERIA-INSTALLER.md)
#   make installer-sb-test BOARD=installer-x86_64 -> out/test-installer-x86_64/sb-* (I6, I8: Secure Boot enrolment, signed stick)
#   make installer-sb-test BOARD=installer-x86_64 ISB_ONLY=I8 -> check the stick on firmware that already trusts it
TARGET_OF   = $(shell sed -n 's/^target_board: *\([^ #]*\).*/\1/p' os/boards/$(BOARD)/board.yaml)
.PHONY: installer installer-test installer-sb-test
installer: tools
	@test -n "$(TARGET_OF)" || { echo "usage: make installer BOARD=installer-x86_64"; exit 1; }
	@$(call require-input,$(OUT)/image-$(TARGET_OF)/SHA256SUMS,$(MAKE) image BOARD=$(TARGET_OF))
	$(CACHED) installer-$(LEG)-$(BOARD) -- docker buildx build -f os/boards/$(BOARD)/Containerfile --platform $(PLATFORM) $(LEG_ARGS) \
	  --output type=tar,dest=$(OUT)/rootfs-$(BOARD).tar .
	$(DOCKER_RUN) $(if $(SBKEYS),-v "$(abspath $(SBKEYS))":/sb:ro -e SB_KEY=/sb/db.key -e SB_CERT=/sb/db.crt -e SB_ENROL=/out/image-$(TARGET_OF)/secureboot )$(TOOLS) \
	  /src/os/boards/$(BOARD)/build.sh /out/rootfs-$(BOARD).tar /out/image-$(TARGET_OF) /out/$(BOARD)

installer-test:
	@$(call require-input,$(OUT)/$(BOARD)/SHA256SUMS,$(MAKE) installer BOARD=$(BOARD))
	mkdir -p $(OUT)/test-$(BOARD)
	$(DOCKER_RUN) $(KVM) $(TOOLS) python3 -I /src/test/qemu/installer.py --stick-dir /out/$(BOARD) \
	  --image-dir /out/image-$(TARGET_OF) --work /out/test-$(BOARD)/work \
	  --log /out/test-$(BOARD)/serial.log --results /out/test-$(BOARD)/results.json; \
	  rc=$$?; rm -f $(OUT)/test-$(BOARD)/work/target.img; exit $$rc

installer-sb-test:
	@$(call require-input,$(OUT)/$(BOARD)/SHA256SUMS,$(MAKE) installer BOARD=$(BOARD))
	mkdir -p $(OUT)/test-$(BOARD)
	$(DOCKER_RUN) $(KVM) $(TOOLS) python3 -I /src/test/qemu/installersb.py --stick-dir /out/$(BOARD) \
	  --image-dir /out/image-$(TARGET_OF) --work /out/test-$(BOARD)/sb-work \
	  --log /out/test-$(BOARD)/sb-serial.log --results /out/test-$(BOARD)/sb-results.json --only="$(ISB_ONLY)"; \
	  rc=$$?; rm -rf $(OUT)/test-$(BOARD)/sb-work; exit $$rc

# Jetson Orin (os/boards/jetson-orin/README.md): only the OneMind layer is built here (arm64, Docker in
# the Lima VM or CI). The flash package is built on the owner's x86 Linux host from NVIDIA's own files.
.PHONY: jetson-layer
jetson-layer: | $(OUT)
	os/boards/jetson-orin/make-layer.sh $(OUT) $(VERSION)

# Cloud images (docs/leap/core/CLOUD-IMAGES.md): one `cloud` rootfs (amd64), one image per cloud in
# the format that cloud imports. Uploads are os/cloud/*-import.sh scripts run with the owner's accounts.
#   make cloud-image CLOUD=aws|gcp|azure|hetzner|proxmox -> out/image-cloud-<cloud>/ (+ SHA256SUMS)
#   make cloud-test  CLOUD=aws                           -> out/cloudboot-<cloud>/ (C0-C6, CRITERIA-CLOUD.md)
CLOUD ?= aws
.PHONY: cloud-image cloud-test
cloud-image cloud-test: BOARD = cloud
cloud-image: tools
	@test -f $(OUT)/rootfs-$(LEG)-cloud.tar || $(MAKE) rootfs BOARD=cloud LEG=$(LEG)
	$(DOCKER_RUN) -e VERSION=$(VERSION) -e ROOTFS=/out/rootfs-$(LEG)-cloud.tar $(TOOLS) \
	  /src/os/cloud/cloud-image.sh $(CLOUD) /out/image-cloud-$(CLOUD)

cloud-test:
	@test -f $(OUT)/image-cloud-$(CLOUD)/SHA256SUMS || $(MAKE) cloud-image CLOUD=$(CLOUD)
	mkdir -p $(OUT)/cloudboot-$(CLOUD)
	$(DOCKER_RUN) $(KVM) $(TOOLS) python3 -I /src/test/qemu/cloudboot.py --cloud $(CLOUD) \
	  --image-dir /out/image-cloud-$(CLOUD) --work /out/cloudboot-$(CLOUD)/work \
	  --log /out/cloudboot-$(CLOUD)/serial.log --results /out/cloudboot-$(CLOUD)/results.json

# Raspberry Pi 5 (os/boards/rpi5, docs/leap/core/IMAGES.md §8). QEMU cannot boot the Pi firmware, so
# CI checks the image's structure; the boot itself is lab kit LT-PI5-01.
#   make rpi5-check                                     -> out/image-rpi5/structure.json
#   make imager-json [IMAGER_URL=https://...]           -> out/image-rpi5/os_list.json (rpi-imager --repo)
IMAGER_URL ?= https://github.com/onemindos/ONEMINDOS/releases/download/v$(VERSION)
.PHONY: rpi5-check imager-json
rpi5-check imager-json: BOARD = rpi5
rpi5-check:
	$(DOCKER_RUN) $(TOOLS) sh -c 'cd /out/image-rpi5 && i=$$(ls onemind-rpi5-*.img | head -n1) && \
	  python3 -I /src/os/boards/rpi5/check-image.py "$$i" --bundle "$${i%.img}.raucb" --keyring dev-ca.cert.pem --json structure.json'

imager-json:
	$(DOCKER_RUN) $(TOOLS) sh -c 'cd /out/image-rpi5 && i=$$(ls onemind-rpi5-*.img | head -n1) && \
	  python3 -I /src/os/boards/rpi5/imager_json.py --img "$$i" --xz "$$i.xz" --url-base "$(IMAGER_URL)" --out os_list.json && cat os_list.json'
