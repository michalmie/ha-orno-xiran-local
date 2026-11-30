package main

import (
    "context"
    "sync"
    "time"

    "github.com/bluenviron/gortsplib/v5"
)

// Only authenticated local RTSP consumers request a native monitor session.
type demand struct {
    mu sync.Mutex
    connections map[*gortsplib.ServerConn]struct{}
    sessions map[*gortsplib.ServerSession]*gortsplib.ServerConn
    changed chan struct{}
}

func newDemand() *demand {
    return &demand{connections:make(map[*gortsplib.ServerConn]struct{}),sessions:make(map[*gortsplib.ServerSession]*gortsplib.ServerConn),changed:make(chan struct{},1)}
}
func (d *demand) notify() { select { case d.changed<-struct{}{}: default: } }
func (d *demand) require(conn *gortsplib.ServerConn) {
    d.mu.Lock();d.connections[conn]=struct{}{};d.mu.Unlock();d.notify()
}
func (d *demand) remove(conn *gortsplib.ServerConn) {
    d.mu.Lock();delete(d.connections,conn);d.mu.Unlock();d.notify()
}
func (d *demand) count() int { d.mu.Lock();defer d.mu.Unlock();return len(d.connections) }
func (d *demand) openSession(session *gortsplib.ServerSession,conn *gortsplib.ServerConn) {
    d.mu.Lock();d.sessions[session]=conn;d.mu.Unlock()
}
func (d *demand) closeSession(session *gortsplib.ServerSession) {
    d.mu.Lock();conn,ok:=d.sessions[session];delete(d.sessions,session);d.mu.Unlock()
    if ok { d.remove(conn) }
}

// A single session serves every consumer. A short grace period joins snapshots
// and live playback without keeping the indoor monitor in app mode indefinitely.
func serveOnDemand(ctx context.Context,d *demand,grace time.Duration,run func(context.Context),standby func()) {
    standby()
    for ctx.Err()==nil {
        for d.count()==0 {
            select { case <-ctx.Done():return;case <-d.changed: }
        }
        life,cancel:=context.WithCancel(ctx)
        done:=make(chan struct{})
        go func(){defer close(done);run(life)}()
        var timer *time.Timer
        var timerC <-chan time.Time
        active:=true
        for active {
            if d.count()==0 && timer==nil { timer=time.NewTimer(grace);timerC=timer.C }
            if d.count()>0 && timer!=nil { timer.Stop();timer=nil;timerC=nil }
            select {
            case <-ctx.Done():cancel();<-done;active=false
            case <-done:active=false
            case <-d.changed:
            case <-timerC:
                if d.count()==0 { cancel();<-done;active=false } else { timer=nil;timerC=nil }
            }
        }
        cancel()
        if timer!=nil { timer.Stop() }
        standby()
        if d.count()>0 {
            select { case <-ctx.Done():return;case <-d.changed:case <-time.After(2*time.Second): }
        }
    }
}
