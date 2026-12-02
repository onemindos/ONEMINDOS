// SPDX-License-Identifier: Apache-2.0

package cli

// onemind map planet add | peer fetch | tak export: map distribution tiers 3 to 5. Each only FILES a request
// (map.pack.planet, map.pack.fetch_peer, map.pack.tak_export) that waits for an owner; nothing is copied,
// downloaded or written until it is approved. No hosting provider is named: the planet source and the joined
// boxes are set on the box.

import (
	"regexp"
	"strings"

	"github.com/spf13/cobra"
)

var mapDigest = regexp.MustCompile(`^[0-9a-f]{64}$`)

// sizeAndHash checks the size and SHA-256 flags a request must carry, so a typo fails here (the gateway checks again).
func sizeAndHash(cmd *cobra.Command, size int64, digest string) error {
	if size <= 0 {
		return usageErr(cmd, "--bytes must be the size in bytes")
	}
	if !mapDigest.MatchString(digest) {
		return usageErr(cmd, "--sha256 must be 64 lowercase hex characters")
	}
	return nil
}

func mapTierCommands(a *App) []*cobra.Command {
	var reason, digest string
	var size int64

	planet := &cobra.Command{Use: "planet", Short: "The full planet as one pack, for big boxes (waits for an owner)"}
	planetAdd := &cobra.Command{
		Use:   "add --bytes N --sha256 HASH",
		Short: "Request installing the full planet (POST /v1/actions, map.pack.planet)",
		Long: "Off until an owner turns it on for this box. Give the size and SHA-256 from the signed catalogue so a " +
			"big copy is never a surprise; the gateway checks the free disk (a 10% reserve stays free) and verifies the hash.",
		Args: cobra.NoArgs,
		RunE: func(cmd *cobra.Command, _ []string) error {
			if err := sizeAndHash(cmd, size, digest); err != nil {
				return err
			}
			return a.fileAction("map.pack.planet", map[string]any{"expected_bytes": size, "expected_sha256": digest},
				reason, "Map planet pack")
		},
	}
	planet.AddCommand(planetAdd)

	peer := &cobra.Command{Use: "peer", Short: "Copy map packs from a joined box (waits for an owner)"}
	peerFetch := &cobra.Command{
		Use:   "fetch PEER_URL PACK_ID --bytes N --sha256 HASH",
		Short: "Request copying a pack from a joined box (POST /v1/actions, map.pack.fetch_peer)",
		Long: "PEER_URL must be one of the joined boxes set on this box. Size and hash come from that box's pack list " +
			"(onemind map packs list); the copy is checked against both on receipt and kept only if they match.",
		Args: cobra.ExactArgs(2),
		RunE: func(cmd *cobra.Command, args []string) error {
			if !strings.HasPrefix(args[0], "https://") {
				return usageErr(cmd, "PEER_URL must be an https:// address")
			}
			if !mapAreaName.MatchString(args[1]) {
				return usageErr(cmd, "PACK_ID is lowercase letters, digits and dashes")
			}
			if err := sizeAndHash(cmd, size, digest); err != nil {
				return err
			}
			return a.fileAction("map.pack.fetch_peer", map[string]any{
				"peer": args[0], "pack_id": args[1], "expected_bytes": size, "expected_sha256": digest,
			}, reason, "Map pack from a joined box")
		},
	}
	peer.AddCommand(peerFetch)

	tak := &cobra.Command{Use: "tak", Short: "TAK map packages for ATAK and iTAK (waits for an owner)"}
	takExport := &cobra.Command{
		Use:   "export PACK_ID",
		Short: "Request a TAK data package (MBTiles) from an installed pack (POST /v1/actions, map.pack.tak_export)",
		Long: "Builds the package from the pack's own tiles. When it is ready, GET /v1/map/packs/PACK_ID/tak " +
			"downloads it; import the zip in ATAK or iTAK.",
		Args: cobra.ExactArgs(1),
		RunE: func(cmd *cobra.Command, args []string) error {
			if !mapAreaName.MatchString(args[0]) {
				return usageErr(cmd, "PACK_ID is lowercase letters, digits and dashes")
			}
			return a.fileAction("map.pack.tak_export", map[string]any{"pack_id": args[0]}, reason, "Map TAK package")
		},
	}
	tak.AddCommand(takExport)

	for _, c := range []*cobra.Command{planetAdd, peerFetch, takExport} {
		c.Flags().StringVar(&reason, "reason", "", "why, shown to the owner")
	}
	for _, c := range []*cobra.Command{planetAdd, peerFetch} {
		c.Flags().Int64Var(&size, "bytes", 0, "the pack size in bytes")
		c.Flags().StringVar(&digest, "sha256", "", "the pack SHA-256, 64 hex characters")
	}
	return []*cobra.Command{planet, peer, tak}
}
