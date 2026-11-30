package main

import (
    "context"
    "testing"
    "testing/synctest"
    "time"

    "github.com/bluenviron/gortsplib/v5"
    "github.com/bluenviron/gortsplib/v5/pkg/base"
)

func TestDemandStartsOnlyForViewersAndStopsAfterLastViewer(t *testing.T) {
    synctest.Test(t,func(t *testing.T){
        ctx,cancel:=context.WithCancel(context.Background())
        defer cancel()
        demand:=newDemand()
        starts,stops:=0,0
        done:=make(chan struct{})
        go func(){defer close(done);serveOnDemand(ctx,demand,5*time.Second,func(life context.Context){
            starts++;<-life.Done();stops++
        },func(){})}()
        synctest.Wait()
        time.Sleep(time.Minute)
        if starts!=0 {t.Fatal("idle bridge connected to device")}
        first,second:=new(gortsplib.ServerConn),new(gortsplib.ServerConn)
        demand.require(first);synctest.Wait()
        demand.require(second);synctest.Wait()
        if starts!=1 {t.Fatalf("consumers did not share one session: %d",starts)}
        demand.remove(first);time.Sleep(10*time.Second);synctest.Wait()
        if stops!=0 {t.Fatal("closed while another viewer remained")}
        demand.remove(second);time.Sleep(3*time.Second)
        demand.require(first);synctest.Wait();time.Sleep(5*time.Second)
        if starts!=1 || stops!=0 {t.Fatal("grace-period reconnect restarted the session")}
        demand.remove(first);time.Sleep(6*time.Second);synctest.Wait()
        if stops!=1 {t.Fatal("last viewer did not release device")}
        demand.require(second);synctest.Wait()
        if starts!=2 {t.Fatal("next preview could not reconnect")}
        cancel();<-done
        if stops!=2 {t.Fatal("shutdown leaked active session")}
    })
}

func TestWrongTokenCannotWakeDevice(t *testing.T) {
    handler:=&mediaHandler{token:fixtureConfig().Token,demand:newDemand(),life:context.Background()}
    response,_,_:=handler.waitDescription(new(gortsplib.ServerConn),"wrong-token")
    if response.StatusCode!=base.StatusNotFound || handler.demand.count()!=0 {t.Fatal("invalid token requested native session")}
}

func TestSessionTeardownReleasesDemand(t *testing.T) {
    demand:=newDemand()
    conn,session:=new(gortsplib.ServerConn),new(gortsplib.ServerSession)
    demand.require(conn);demand.openSession(session,conn);demand.closeSession(session)
    if demand.count()!=0 {t.Fatal("TEARDOWN retained a viewer")}
    demand.remove(conn) // Connection close after session close is harmless.
}
