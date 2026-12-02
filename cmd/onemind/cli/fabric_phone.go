// SPDX-License-Identifier: Apache-2.0

package cli

import (
	"fmt"
	"io"
	"net/http"
)

func showPhonePairing(a *App) error {
	result, err := a.gwDo(http.MethodPost, "/v1/fabric/phone-pairings/display", nil)
	if err != nil {
		return err
	}
	return a.withJSONOrText(result, func(w io.Writer, result any) error {
		_, err := fmt.Fprintf(w, "Scan the QR on the box's screen by %s, then sign into your own account.\n",
			str(obj(result)["display_until"]))
		return err
	})
}
