// SPDX-License-Identifier: Apache-2.0

package boxterm

import (
	"bytes"
	"encoding/binary"
	"errors"
	"io"
	"net"
	"sync"
	"testing"
	"time"
)

type fakeSession struct {
	mu      sync.Mutex
	in      bytes.Buffer
	sizes   [][2]uint16
	out     *io.PipeReader
	outW    *io.PipeWriter
	done    chan struct{}
	closed  bool
	closeMu sync.Once
}

func newFake() *fakeSession {
	r, w := io.Pipe()
	return &fakeSession{out: r, outW: w, done: make(chan struct{})}
}

func (f *fakeSession) Read(b []byte) (int, error) { return f.out.Read(b) }
func (f *fakeSession) Write(b []byte) (int, error) {
	f.mu.Lock()
	defer f.mu.Unlock()
	return f.in.Write(b)
}
func (f *fakeSession) Resize(c, r uint16) error {
	f.mu.Lock()
	defer f.mu.Unlock()
	f.sizes = append(f.sizes, [2]uint16{c, r})
	return nil
}
func (f *fakeSession) Done() <-chan struct{} { return f.done }
func (f *fakeSession) Close() error {
	f.closeMu.Do(func() {
		f.mu.Lock()
		f.closed = true
		f.mu.Unlock()
		_ = f.outW.Close()
	})
	return nil
}

func frameBytes(kind byte, p []byte) []byte {
	h := []byte{kind, 0, 0}
	binary.BigEndian.PutUint16(h[1:], uint16(len(p)))
	return append(h, p...)
}

func sizeFrame(c, r uint16) []byte {
	p := make([]byte, 4)
	binary.BigEndian.PutUint16(p, c)
	binary.BigEndian.PutUint16(p[2:], r)
	return frameBytes(FrameSize, p)
}

func serve(t *testing.T, f *fakeSession) (net.Conn, chan error, *[][2]uint16) {
	t.Helper()
	gw, box := net.Pipe()
	got := &[][2]uint16{}
	done := make(chan error, 1)
	go func() {
		done <- Serve(box, func(c, r uint16) (Session, error) {
			*got = append(*got, [2]uint16{c, r})
			return f, nil
		})
	}()
	return gw, done, got
}

func wait(t *testing.T, done chan error) error {
	t.Helper()
	select {
	case err := <-done:
		return err
	case <-time.After(5 * time.Second):
		t.Fatal("Serve did not return")
	}
	return nil
}

// The first size starts the shell, input reaches it, a later size resizes it, output comes back raw, and
// closing the gateway's side hangs the shell up.
func TestServeRoundTrip(t *testing.T) {
	f := newFake()
	gw, done, spawned := serve(t, f)
	if _, err := gw.Write(sizeFrame(120, 40)); err != nil {
		t.Fatal(err)
	}
	if _, err := gw.Write(frameBytes(FrameInput, []byte("ls\n"))); err != nil {
		t.Fatal(err)
	}
	if _, err := gw.Write(sizeFrame(0, 9999)); err != nil {
		t.Fatal(err)
	}
	go func() { _, _ = f.outW.Write([]byte("hello\r\n")) }()
	buf := make([]byte, 7)
	if _, err := io.ReadFull(gw, buf); err != nil || string(buf) != "hello\r\n" {
		t.Fatalf("output %q %v", buf, err)
	}
	_ = gw.Close()
	if err := wait(t, done); err != nil {
		t.Fatalf("Serve = %v", err)
	}
	if len(*spawned) != 1 || (*spawned)[0] != [2]uint16{120, 40} {
		t.Fatalf("spawned at %v", *spawned)
	}
	f.mu.Lock()
	defer f.mu.Unlock()
	if f.in.String() != "ls\n" || !f.closed {
		t.Fatalf("input %q closed %v", f.in.String(), f.closed)
	}
	if len(f.sizes) != 1 || f.sizes[0] != [2]uint16{20, 200} {
		t.Fatalf("resize clamped to %v", f.sizes)
	}
}

// No shell starts until a size frame comes first, and an oversized or unknown frame ends the session.
func TestServeRefusesBadFrames(t *testing.T) {
	for name, first := range map[string][]byte{
		"input first":  frameBytes(FrameInput, []byte("x")),
		"unknown type": frameBytes(7, []byte("x")),
		"short size":   frameBytes(FrameSize, []byte{1, 2}),
	} {
		t.Run(name, func(t *testing.T) {
			f := newFake()
			gw, done, spawned := serve(t, f)
			go func() { _, _ = gw.Write(first) }()
			if err := wait(t, done); !errors.Is(err, ErrProtocol) {
				t.Fatalf("Serve = %v, want ErrProtocol", err)
			}
			if len(*spawned) != 0 {
				t.Fatal("a shell started")
			}
		})
	}
	f := newFake()
	gw, done, _ := serve(t, f)
	go func() {
		_, _ = gw.Write(sizeFrame(80, 24))
		big := make([]byte, 3)
		big[0] = FrameInput
		binary.BigEndian.PutUint16(big[1:], MaxInput+1)
		_, _ = gw.Write(big)
	}()
	if err := wait(t, done); !errors.Is(err, ErrProtocol) {
		t.Fatalf("oversized input: Serve = %v", err)
	}
	if !f.closed {
		t.Fatal("the shell was not hung up after a bad frame")
	}
}

// A shell that exits closes the gateway's connection.
func TestServeEndsWhenShellExits(t *testing.T) {
	f := newFake()
	gw, done, _ := serve(t, f)
	if _, err := gw.Write(sizeFrame(80, 24)); err != nil {
		t.Fatal(err)
	}
	close(f.done)
	if err := wait(t, done); err != nil {
		t.Fatalf("Serve = %v", err)
	}
	_ = gw.SetReadDeadline(time.Now().Add(2 * time.Second))
	if _, err := gw.Read(make([]byte, 1)); err == nil {
		t.Fatal("the connection stayed open after the shell exited")
	}
}
