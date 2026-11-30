// Encode device PCM locally with HA's existing FFmpeg, without temporary files.
package main

import (
	"bufio"
	"context"
	"errors"
	"io"
	"os/exec"
)

type audioEncoder struct {
	cancel context.CancelFunc
	input  io.WriteCloser
	queue  chan []byte
	done   chan struct{}
}

func startAudioEncoder(ctx context.Context, binary string, encoded func([]byte)) (*audioEncoder, error) {
	if binary == "" {
		binary = "ffmpeg"
	}
	life, cancel := context.WithCancel(ctx)
	cmd := exec.CommandContext(life, binary,
		"-hide_banner", "-loglevel", "error", "-f", "s16le", "-ar", "16000", "-ac", "1",
		"-probesize", "32", "-analyzeduration", "0", "-i", "pipe:0",
		"-c:a", "aac", "-profile:a", "aac_low", "-b:a", "32k", "-f", "adts", "-flush_packets", "1", "pipe:1")
	input, err := cmd.StdinPipe()
	if err != nil {
		cancel()
		return nil, err
	}
	output, err := cmd.StdoutPipe()
	if err != nil {
		cancel()
		_ = input.Close()
		return nil, err
	}
	if err = cmd.Start(); err != nil {
		cancel()
		_ = input.Close()
		_ = output.Close()
		return nil, err
	}
	encoder := &audioEncoder{cancel: cancel, input: input, queue: make(chan []byte, 64), done: make(chan struct{})}
	writerDone := make(chan struct{})
	go func() {
		defer close(writerDone)
		defer input.Close()
		for {
			select {
			case <-life.Done():
				return
			case samples := <-encoder.queue:
				if _, err := input.Write(samples); err != nil {
					cancel()
					return
				}
			}
		}
	}()
	go func() {
		defer close(encoder.done)
		reader := bufio.NewReader(output)
		for {
			raw, err := readAAC(reader)
			if err != nil {
				break
			}
			encoded(raw)
		}
		cancel()
		_ = input.Close()
		_ = cmd.Wait()
		<-writerDone
	}()
	return encoder, nil
}

func (e *audioEncoder) write(samples []byte) {
	if len(samples) == 0 {
		return
	}
	select {
	case <-e.done:
		return
	default:
	}
	select {
	case e.queue <- append([]byte(nil), samples...):
	default:
		e.cancel() // Reconnect instead of drifting after PCM queue overflow.
	}
}

func (e *audioEncoder) close() {
	e.cancel()
	_ = e.input.Close()
	<-e.done
}

func readAAC(reader io.Reader) ([]byte, error) {
	var header [7]byte
	if _, err := io.ReadFull(reader, header[:]); err != nil {
		return nil, err
	}
	// AAC-LC, 16 kHz, mono; these fields must match the SDP AudioSpecificConfig.
	channels := int(header[2]&1)<<2 | int(header[3]>>6)
	if header[0] != 0xff || header[1]&0xf6 != 0xf0 || header[2]>>6 != 1 || (header[2]>>2)&15 != 8 || channels != 1 || header[6]&3 != 0 {
		return nil, errors.New("unsupported_aac")
	}
	size := int(header[3]&3)<<11 | int(header[4])<<3 | int(header[5]>>5)
	headerSize := 7
	if header[1]&1 == 0 {
		headerSize = 9
	}
	if size <= headerSize || size > 8191 {
		return nil, errors.New("invalid_aac")
	}
	remaining := make([]byte, size-7)
	if _, err := io.ReadFull(reader, remaining); err != nil {
		return nil, err
	}
	return remaining[headerSize-7:], nil
}

func aacRTPPayload(raw []byte) []byte {
	payload := make([]byte, 4+len(raw))
	payload[1] = 16                                               // AU-headers-length, in bits.
	payload[2], payload[3] = byte(len(raw)>>5), byte(len(raw)<<3) // 13-bit AU size + 3-bit AU index.
	copy(payload[4:], raw)
	return payload
}
