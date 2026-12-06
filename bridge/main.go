// ORNO XIRAN Local bridge. Configuration arrives on stdin, never argv.
package main

import (
	"bufio"
	"context"
	"crypto/rand"
	"encoding/hex"
	"encoding/json"
	"errors"
	"flag"
	"io"
	"net"
	"net/netip"
	"os"
	"os/signal"
	"strings"
	"sync"
	"syscall"
	"time"

	"github.com/bluenviron/gortsplib/v5"
	"github.com/bluenviron/gortsplib/v5/pkg/base"
	"github.com/bluenviron/gortsplib/v5/pkg/description"
	"github.com/bluenviron/gortsplib/v5/pkg/format"
	"github.com/bluenviron/mediacommon/v2/pkg/codecs/h264"
	"github.com/bluenviron/mediacommon/v2/pkg/codecs/mpeg4audio"
	"github.com/pion/rtp"
	"github.com/pion/rtp/codecs"

	"github.com/michalmie/ha-orno-xiran-local/bridge/internal/lan"
)

var version = "0.2.0b5"

type config struct {
	Host        string `json:"host"`
	DeviceID    string `json:"device_id"`
	LocalKey    string `json:"local_key"`
	P2PPassword string `json:"p2p_password"`
	UID         string `json:"uid"`
	Protocol    string `json:"protocol"`
	Token       string `json:"token"`
	Audio       bool   `json:"audio"`
	FFmpeg      string `json:"ffmpeg"`
	Events      bool   `json:"events"`
	Unlock      bool   `json:"unlock"`
}

func (c config) validate() error {
	ip, err := netip.ParseAddr(c.Host)
	if err != nil || !ip.Is4() || !(ip.IsPrivate() || ip.IsLinkLocalUnicast()) {
		return errors.New("invalid_host")
	}
	if len(c.LocalKey) != 16 || len(c.P2PPassword) == 0 || len(c.P2PPassword) > 256 ||
		len(c.DeviceID) < 8 || len(c.DeviceID) > 64 || len(c.UID) == 0 || len(c.UID) > 128 {
		return errors.New("invalid_credentials")
	}
	if _, err := lan.ParseVersion(c.Protocol); err != nil {
		return errors.New("invalid_protocol")
	}
	if len(c.Token) != 32 {
		return errors.New("invalid_token")
	}
	if _, err := hex.DecodeString(c.Token); err != nil {
		return errors.New("invalid_token")
	}
	return nil
}

type reporter struct{ mu sync.Mutex }

func (r *reporter) emit(value map[string]any) {
	r.mu.Lock()
	defer r.mu.Unlock()
	_ = json.NewEncoder(os.Stdout).Encode(value)
}

// mediaHandler owns one native LAN session and a loopback-only RTSP stream.
// The native protocol's model-specific width/height fields are not trusted:
// image size and frame rate come from a successfully parsed H.264 SPS.
type mediaHandler struct {
	mu                         sync.Mutex
	server                     *gortsplib.Server
	stream                     *gortsplib.ServerStream
	video                      *description.Media
	audio                      *description.Media
	videoFormat                *format.H264
	token                      string
	withAudio                  bool
	probe                      bool
	generation                 uint64
	ready                      chan struct{}
	readySent                  bool
	width, height              int
	fps                        float64
	sps, pps                   []byte
	videoSeq, audioSeq         uint16
	videoTS, audioTS           uint32
	ssrcVideo, ssrcAudio       uint32
	nextPicture                bool
	videoPackets, audioSamples uint64
	encoder                    *audioEncoder
	payloader                  codecs.H264Payloader
	demand                     *demand
	life                       context.Context
	mediaChanged               chan struct{}
}

func randomUint32() uint32 {
	var b [4]byte
	_, _ = rand.Read(b[:])
	return uint32(b[0])<<24 | uint32(b[1])<<16 | uint32(b[2])<<8 | uint32(b[3])
}

func (h *mediaHandler) reset() uint64 {
	h.mu.Lock()
	defer h.mu.Unlock()
	if h.stream != nil {
		h.stream.Close()
		h.stream = nil
	}
	h.generation++
	h.ready = make(chan struct{})
	h.readySent = false
	h.sps, h.pps = nil, nil
	h.width, h.height, h.fps = 0, 0, 15
	h.videoSeq, h.audioSeq, h.videoTS, h.audioTS = 0, 0, 0, 0
	h.ssrcVideo, h.ssrcAudio = randomUint32(), randomUint32()
	h.nextPicture = true
	h.encoder = nil
	h.notifyMedia()
	return h.generation
}

// Caller holds h.mu.
func (h *mediaHandler) notifyMedia() {
	if h.mediaChanged != nil {
		close(h.mediaChanged)
	}
	h.mediaChanged = make(chan struct{})
}

func (h *mediaHandler) snapshot() map[string]any {
	h.mu.Lock()
	defer h.mu.Unlock()
	return map[string]any{"type": "stats", "width": h.width, "height": h.height,
		"fps": h.fps, "video_packets": h.videoPackets, "audio_samples": h.audioSamples}
}

func (h *mediaHandler) createStream() bool {
	if h.readySent || len(h.sps) == 0 || len(h.pps) == 0 || h.width == 0 {
		return h.readySent
	}
	if !h.probe {
		h.videoFormat = &format.H264{PayloadTyp: 96, SPS: h.sps, PPS: h.pps, PacketizationMode: 1}
		h.video = &description.Media{Type: description.MediaTypeVideo, Formats: []format.Format{h.videoFormat}}
		medias := []*description.Media{h.video}
		if h.withAudio {
			h.audio = &description.Media{Type: description.MediaTypeAudio, Formats: []format.Format{
				&format.MPEG4Audio{PayloadTyp: 97, Config: &mpeg4audio.Config{
					Type: mpeg4audio.ObjectTypeAACLC, SampleRate: 16000, ChannelCount: 1,
				}, SizeLength: 13, IndexLength: 3, IndexDeltaLength: 3},
			}}
			medias = append(medias, h.audio)
		}
		h.stream = &gortsplib.ServerStream{Server: h.server, Desc: &description.Session{Medias: medias}}
		if h.stream.Initialize() != nil {
			h.stream = nil
			return false
		}
	}
	h.readySent = true
	close(h.ready)
	h.notifyMedia()
	return true
}

func endsPicture(payload []byte) bool {
	if len(payload) == 0 {
		return false
	}
	switch payload[0] & 31 {
	case 1, 5:
		return true
	case 28, 29:
		return len(payload) > 1 && payload[1]&0x40 != 0
	default:
		return false
	}
}

func (h *mediaHandler) onVideo(generation uint64, frame *lan.VideoFrame) {
	if frame == nil || len(frame.NAL) < 2 {
		return
	}
	h.mu.Lock()
	defer h.mu.Unlock()
	if generation != h.generation {
		return
	}
	nal := frame.NAL
	switch nal[0] & 31 {
	case 7:
		var sps h264.SPS
		if sps.Unmarshal(nal) != nil {
			return
		}
		h.sps = append([]byte(nil), nal...)
		h.width, h.height = sps.Width(), sps.Height()
		if fps := sps.FPS(); fps > 0 && fps <= 120 {
			h.fps = fps
		}
	case 8:
		h.pps = append([]byte(nil), nal...)
	}
	h.videoPackets++
	if !h.createStream() || h.probe {
		return
	}
	// FU-A fragments already are RTP payloads. Never packetize them again.
	payloads := [][]byte{nal}
	if len(nal) > 1400 && nal[0]&31 < 24 {
		payloads = h.payloader.Payload(1400, nal)
	}
	if h.nextPicture {
		h.videoTS += uint32(90000 / h.fps)
		h.nextPicture = false
	}
	for _, payload := range payloads {
		h.videoSeq++
		marker := endsPicture(payload)
		_ = h.stream.WritePacketRTP(h.video, &rtp.Packet{Header: rtp.Header{
			Version: 2, PayloadType: 96, SequenceNumber: h.videoSeq,
			Timestamp: h.videoTS, SSRC: h.ssrcVideo, Marker: marker,
		}, Payload: payload})
		if marker {
			h.nextPicture = true
		}
	}
}

func (h *mediaHandler) onAudio(generation uint64, frame *lan.AudioFrame) {
	if frame == nil || frame.SampleRate != 16000 || frame.Channels != 1 {
		return
	}
	h.mu.Lock()
	defer h.mu.Unlock()
	if generation != h.generation {
		return
	}
	h.audioSamples += uint64(len(frame.Samples) / 2)
	if h.encoder != nil {
		h.encoder.write(frame.Samples)
	}
}

func (h *mediaHandler) onAAC(generation uint64, raw []byte) {
	h.mu.Lock()
	defer h.mu.Unlock()
	if generation != h.generation || h.stream == nil || !h.withAudio {
		return
	}
	payload := aacRTPPayload(raw)
	h.audioSeq++
	_ = h.stream.WritePacketRTP(h.audio, &rtp.Packet{Header: rtp.Header{
		Version: 2, PayloadType: 97, SequenceNumber: h.audioSeq, Marker: true,
		Timestamp: h.audioTS, SSRC: h.ssrcAudio,
	}, Payload: payload})
	h.audioTS += 1024
}

func (h *mediaHandler) describe(path string) (*base.Response, *gortsplib.ServerStream, error) {
	h.mu.Lock()
	defer h.mu.Unlock()
	if strings.Trim(path, "/") != h.token {
		return &base.Response{StatusCode: base.StatusNotFound}, nil, nil
	}
	if h.stream == nil {
		return &base.Response{StatusCode: base.StatusServiceUnavailable}, nil, nil
	}
	return &base.Response{StatusCode: base.StatusOK}, h.stream, nil
}

func (h *mediaHandler) OnDescribe(ctx *gortsplib.ServerHandlerOnDescribeCtx) (*base.Response, *gortsplib.ServerStream, error) {
	return h.waitDescription(ctx.Conn, ctx.Path)
}
func (h *mediaHandler) OnSetup(ctx *gortsplib.ServerHandlerOnSetupCtx) (*base.Response, *gortsplib.ServerStream, error) {
	return h.waitDescription(ctx.Conn, ctx.Path)
}
func (h *mediaHandler) OnConnClose(ctx *gortsplib.ServerHandlerOnConnCloseCtx) {
	h.demand.remove(ctx.Conn)
}
func (h *mediaHandler) OnSessionOpen(ctx *gortsplib.ServerHandlerOnSessionOpenCtx) {
	h.demand.openSession(ctx.Session, ctx.Conn)
}
func (h *mediaHandler) OnSessionClose(ctx *gortsplib.ServerHandlerOnSessionCloseCtx) {
	h.demand.closeSession(ctx.Session)
}

func (h *mediaHandler) waitDescription(conn *gortsplib.ServerConn, path string) (*base.Response, *gortsplib.ServerStream, error) {
	if strings.Trim(path, "/") != h.token {
		return &base.Response{StatusCode: base.StatusNotFound}, nil, nil
	}
	h.demand.require(conn)
	timer := time.NewTimer(30 * time.Second)
	defer timer.Stop()
	for {
		h.mu.Lock()
		stream, changed := h.stream, h.mediaChanged
		h.mu.Unlock()
		if stream != nil {
			return &base.Response{StatusCode: base.StatusOK}, stream, nil
		}
		select {
		case <-changed:
		case <-timer.C:
			return &base.Response{StatusCode: base.StatusServiceUnavailable}, nil, nil
		case <-h.life.Done():
			return &base.Response{StatusCode: base.StatusServiceUnavailable}, nil, nil
		}
	}
}
func (h *mediaHandler) OnPlay(_ *gortsplib.ServerHandlerOnPlayCtx) (*base.Response, error) {
	return &base.Response{StatusCode: base.StatusOK}, nil
}

func runSession(ctx context.Context, cfg config, h *mediaHandler, out *reporter, probe bool) bool {
	generation := h.reset()
	protocol, _ := lan.ParseVersion(cfg.Protocol)
	ended := make(chan struct{}, 1)
	life, cancel := context.WithCancel(ctx)
	defer cancel()
	var audioDone <-chan struct{}
	if cfg.Audio && !probe {
		encoder, err := startAudioEncoder(life, cfg.FFmpeg, func(raw []byte) { h.onAAC(generation, raw) })
		if err != nil {
			out.emit(map[string]any{"type": "error", "reason": "audio_encoder_failed"})
			return false
		}
		defer encoder.close()
		h.mu.Lock()
		h.encoder = encoder
		h.mu.Unlock()
		audioDone = encoder.done
	}
	client := lan.NewClient(lan.ClientConfig{
		IP: cfg.Host, DeviceID: cfg.DeviceID, LocalKey: cfg.LocalKey, Password: cfg.P2PPassword,
		UID: cfg.UID, Version: protocol, Clarity: lan.ClarityHD, HandshakeTimeout: 12 * time.Second,
		OnVideo: func(f *lan.VideoFrame) { h.onVideo(generation, f) },
		OnAudio: func(f *lan.AudioFrame) { h.onAudio(generation, f) },
		OnClosed: func(error) {
			select {
			case ended <- struct{}{}:
			default:
			}
		},
	})
	defer client.Close()
	if client.Start(life) != nil {
		out.emit(map[string]any{"type": "error", "reason": "cannot_connect"})
		return false
	}
	select {
	case <-h.ready:
	case <-ended:
		out.emit(map[string]any{"type": "error", "reason": "no_video"})
		return false
	case <-time.After(15 * time.Second):
		out.emit(map[string]any{"type": "error", "reason": "no_video"})
		return false
	case <-ctx.Done():
		return false
	case <-audioDone:
		out.emit(map[string]any{"type": "error", "reason": "audio_encoder_failed"})
		return false
	}
	status := h.snapshot()
	status["type"] = "streaming"
	out.emit(status)
	if probe {
		return true
	}
	select {
	case <-ctx.Done():
	case <-ended:
	case <-audioDone:
	}
	out.emit(map[string]any{"type": "disconnected", "reason": "source_ended"})
	return false
}

func main() {
	probe := flag.Bool("probe", false, "validate credentials and H.264, then exit")
	printVersion := flag.Bool("version", false, "print bridge version")
	flag.Parse()
	if *printVersion {
		_ = json.NewEncoder(os.Stdout).Encode(map[string]string{"version": version})
		return
	}
	out := &reporter{}
	var cfg config
	input := bufio.NewReaderSize(os.Stdin, 65536)
	line, err := input.ReadSlice('\n')
	if (err != nil && err != io.EOF) || json.Unmarshal(line, &cfg) != nil || cfg.validate() != nil {
		out.emit(map[string]any{"type": "error", "reason": "invalid_configuration"})
		os.Exit(2)
	}
	ctx, cancel := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
	defer cancel()
	h := &mediaHandler{token: cfg.Token, withAudio: cfg.Audio, probe: *probe, life: ctx, demand: newDemand(), mediaChanged: make(chan struct{})}
	if *probe {
		ctx, stop := context.WithTimeout(ctx, 25*time.Second)
		defer stop()
		if !runSession(ctx, cfg, h, out, true) {
			os.Exit(2)
		}
		return
	}
	// Closing the parent's stdin ends the sidecar; it cannot outlive HA.
	go readCommands(ctx, cfg, input, out, cancel)
	var listener net.Listener
	h.server = &gortsplib.Server{Handler: h, RTSPAddress: "127.0.0.1:0", ReadTimeout: 35 * time.Second, WriteTimeout: 35 * time.Second,
		Listen: func(network, address string) (net.Listener, error) {
			ln, err := net.Listen(network, address)
			listener = ln
			return ln, err
		},
	}
	if h.server.Start() != nil {
		out.emit(map[string]any{"type": "error", "reason": "server_failed"})
		os.Exit(2)
	}
	defer h.server.Close()
	out.emit(map[string]any{"type": "ready", "port": listener.Addr().(*net.TCPAddr).Port, "version": version})
	if cfg.Events {
		go monitorEvents(ctx, cfg, out)
	}
	go func() {
		ticker := time.NewTicker(10 * time.Second)
		defer ticker.Stop()
		for {
			select {
			case <-ctx.Done():
				return
			case <-ticker.C:
				out.emit(h.snapshot())
			}
		}
	}()
	serveOnDemand(ctx, h.demand, 5*time.Second, func(life context.Context) { runSession(life, cfg, h, out, false) }, func() {
		h.reset()
		out.emit(map[string]any{"type": "standby"})
	})
}
