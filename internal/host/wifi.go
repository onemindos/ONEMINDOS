// SPDX-License-Identifier: Apache-2.0

package host

import (
	"context"
	"encoding/json"
	"errors"
	"io"
	"net/http"

	"github.com/onemindos/onemindos/internal/netset"
)

type WiFiManager interface {
	WiFi(context.Context, bool) netset.WiFiView
	JoinWiFi(context.Context, netset.WiFiRequest) (netset.WiFiChange, error)
	KeepWiFi(context.Context, string) (netset.WiFiChange, error)
}

func (s *Server) wifiRoutes(mux *http.ServeMux) {
	const path = "/v1/network/wifi"
	mux.HandleFunc("GET "+path, func(w http.ResponseWriter, r *http.Request) {
		view := netset.WiFiView{Networks: []netset.WiFiNetwork{}, Message: "Wi-Fi is unavailable on this box."}
		if s.S.WiFi != nil {
			view = s.S.WiFi.WiFi(r.Context(), r.URL.Query().Get("scan") == "true")
		}
		writeJSON(w, http.StatusOK, view)
	})
	mux.HandleFunc("POST "+path+"/join", func(w http.ResponseWriter, r *http.Request) {
		var body netset.WiFiRequest
		if wifiBody(w, r, &body) {
			s.wifiResult(w, func() (netset.WiFiChange, error) {
				return s.S.WiFi.JoinWiFi(context.WithoutCancel(r.Context()), body)
			})
		}
	})
	mux.HandleFunc("POST "+path+"/keep", func(w http.ResponseWriter, r *http.Request) {
		var body struct {
			ActionID string `json:"action_id"`
		}
		if wifiBody(w, r, &body) {
			s.wifiResult(w, func() (netset.WiFiChange, error) {
				return s.S.WiFi.KeepWiFi(context.WithoutCancel(r.Context()), body.ActionID)
			})
		}
	})
}

func wifiBody(w http.ResponseWriter, r *http.Request, dst any) bool {
	dec := json.NewDecoder(http.MaxBytesReader(w, r.Body, 2048))
	dec.DisallowUnknownFields()
	if dec.Decode(dst) != nil || dec.Decode(new(any)) != io.EOF {
		apiError(w, http.StatusBadRequest, "bad_request", "malformed", "The Wi-Fi request body is invalid.")
		return false
	}
	return true
}

func (s *Server) wifiResult(w http.ResponseWriter, run func() (netset.WiFiChange, error)) {
	if s.S.WiFi == nil {
		apiError(w, http.StatusConflict, "refused", "wifi_unavailable", "Wi-Fi is unavailable on this box.")
		return
	}
	change, err := run()
	var refusal *netset.Refusal
	switch {
	case err == nil:
		writeJSON(w, http.StatusOK, change)
	case errors.As(err, &refusal):
		apiError(w, http.StatusConflict, "refused", refusal.Reason, refusal.Message)
	default:
		// D-Bus errors can include request values. Only send a fixed message.
		apiError(w, http.StatusInternalServerError, "internal", "wifi_failed", "Wi-Fi failed. Check Connections before retrying.")
	}
}
