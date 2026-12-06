// SPDX-License-Identifier: Apache-2.0

// Package boxterm is the box end of the dashboard Terminal (worklist #35): one login shell on a
// pseudo-terminal per connection of onemind-terminal.socket.
//
// Who may connect is decided before anything here runs: the socket is mode 0600 and owned by the
// gateway's user (systemd makes it), and the gateway hands a connection only to an owner who signed in
// in a browser, passed a fresh step-up and redeemed a one-use ticket (core/onemind_core/terminal.py).
// This side decides nothing; it starts `login -f <user>`, the same autologin path agetty uses, so the
// session gets PAM, a logind session, utmp and wtmp (`last` lists it) like the console login and SSH.
//
// The wire, gateway to box: frames of [type 1 byte][length 2 bytes, big endian][payload].
//
//	type 0  input: bytes for the shell (at most 4096 per frame)
//	type 1  size:  4 bytes, columns then rows (uint16 each); the first frame must be a size
//
// Box to gateway: the raw terminal output, unframed. Either side closing ends the session: a closed
// connection hangs the shell up, and a shell that exits closes the connection.
package boxterm

import (
	"encoding/binary"
	"errors"
	"fmt"
	"io"
	"sync"
)

const (
	FrameInput = 0
	FrameSize  = 1
	MaxInput   = 4096
)

// Session is one running shell on a pty.
type Session interface {
	io.ReadWriteCloser
	Resize(cols, rows uint16) error
	Done() <-chan struct{}
}

// Spawner starts the shell at a first size.
type Spawner func(cols, rows uint16) (Session, error)

// ErrProtocol is a frame this side cannot accept; the session ends.
var ErrProtocol = errors.New("boxterm: bad frame")

type frame struct {
	kind byte
	data []byte
}

func readFrame(r io.Reader) (frame, error) {
	var head [3]byte
	if _, err := io.ReadFull(r, head[:]); err != nil {
		return frame{}, err
	}
	n := int(binary.BigEndian.Uint16(head[1:]))
	switch {
	case head[0] == FrameInput && n <= MaxInput:
	case head[0] == FrameSize && n == 4:
	default:
		return frame{}, fmt.Errorf("%w: type %d length %d", ErrProtocol, head[0], n)
	}
	b := make([]byte, n)
	if _, err := io.ReadFull(r, b); err != nil {
		return frame{}, err
	}
	return frame{head[0], b}, nil
}

// Size reads a size payload, clamped: a zero or absurd size would leave the shell unusable.
func Size(b []byte) (cols, rows uint16) {
	cols, rows = binary.BigEndian.Uint16(b[:2]), binary.BigEndian.Uint16(b[2:])
	clamp := func(v, lo, hi uint16) uint16 { return max(lo, min(v, hi)) }
	return clamp(cols, 20, 500), clamp(rows, 5, 200)
}

// Serve runs one session over conn and returns when it ends. The connection is closed on return.
func Serve(conn io.ReadWriteCloser, spawn Spawner) error {
	defer conn.Close()
	first, err := readFrame(conn)
	if err != nil {
		return err
	}
	if first.kind != FrameSize {
		return fmt.Errorf("%w: the first frame must be a size", ErrProtocol)
	}
	s, err := spawn(Size(first.data))
	if err != nil {
		return err
	}
	var once sync.Once
	end := func() { once.Do(func() { _ = s.Close(); _ = conn.Close() }) }
	defer end()
	inErr := make(chan error, 1)
	outDone := make(chan struct{})
	go func() { // shell output to the gateway
		_, _ = io.Copy(conn, s)
		close(outDone)
	}()
	go func() { // gateway frames to the shell
		for {
			f, err := readFrame(conn)
			if err != nil {
				inErr <- err
				return
			}
			if f.kind == FrameSize {
				_ = s.Resize(Size(f.data))
				continue
			}
			if _, err := s.Write(f.data); err != nil {
				inErr <- err
				return
			}
		}
	}()
	select {
	case <-s.Done():
		return nil
	case <-outDone:
		return nil
	case err := <-inErr:
		if errors.Is(err, io.EOF) || errors.Is(err, io.ErrUnexpectedEOF) {
			return nil
		}
		return err
	}
}
