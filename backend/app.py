"""Local browser API. Do not expose this prototype to public internet."""
import os
import secrets
from pathlib import Path
from fastapi import FastAPI, HTTPException, Header, Request
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from orchestrator import Orchestrator
from proactive import run_scenario
from event_proactive import EventDemo
from telemetry import TelemetryGateway
import threading
from contextlib import asynccontextmanager

def create_app(directory=None):
    @asynccontextmanager
    async def life(app):
        app.state.engine=Orchestrator(directory or os.getenv("AURALIS_DATA","data"))
        app.state.event_demos={}
        collector=os.getenv("AURALIS_OTEL_COLLECTOR")=="1"
        app.state.telemetry_gateway=TelemetryGateway(collector=collector, port=8766 if collector else 0)
        app.state.event_demo_lock=threading.Lock()
        try:
            yield
        finally:
            for demo in app.state.event_demos.values():
                demo.close()
            app.state.telemetry_gateway.close()
    app=FastAPI(title="Auralis Enterprise",lifespan=life)
    class Start(BaseModel):
        scenario:str="normal"
    class Message(BaseModel):
        session:str=Field(min_length=16,max_length=128)
        request_id:str=Field(min_length=1,max_length=128)
        message:str=Field(min_length=1,max_length=1000)
    class ConnectMessage(BaseModel):
        session:str=Field(min_length=1,max_length=200)
        request_id:str=Field(min_length=1,max_length=128)
        message:str=Field(min_length=1,max_length=1000)
    def local(request):
        if request.client.host not in ("127.0.0.1","::1","testclient"):
            raise HTTPException(403,"Local demo only")
        origin=request.headers.get("origin")
        if origin and origin not in ("http://127.0.0.1:8000","http://localhost:8000","http://testserver"):
            raise HTTPException(403,"Origin not allowed")
    def action(fn):
        try: return fn()
        except ValueError as e: raise HTTPException(400,str(e))
    @app.get("/api/status")
    def status(request:Request):
        local(request)
        return {"mode":"local executable prototype","cdp":request.app.state.engine.cdp.key,"aws":"not validated"}
    @app.post("/api/start")
    def start(body:Start, request:Request):
        local(request)
        return action(lambda:{"session":request.app.state.engine.start(body.scenario)})
    @app.post("/api/chat")
    def chat(body:Message,request:Request):
        local(request)
        return action(lambda:request.app.state.engine.chat(body.session,body.request_id,body.message))
    @app.post("/api/genesis")
    def genesis(request:Request):
        local(request)
        return action(request.app.state.engine.qualify)
    @app.post("/api/proactive/{scenario}")
    def proactive(scenario: str, request: Request):
        local(request)
        try:
            return action(lambda: run_scenario(scenario, use_unomi=os.getenv("AURALIS_PROACTIVE_UNOMI") == "1"))
        except (RuntimeError, OSError):
            raise HTTPException(503, "Customer history could not be retrieved; no successful result reported")
    @app.post("/api/product-demo/{scenario}/start")
    def product_start(scenario: str, request: Request):
        local(request)
        with request.app.state.event_demo_lock:
            demos=request.app.state.event_demos
            if len(demos)>=12:
                raise HTTPException(429,"Demo session limit reached; restart the local app")
            demo=action(lambda: EventDemo(scenario, os.getenv("AURALIS_PROACTIVE_UNOMI")=="1", gateway=request.app.state.telemetry_gateway))
            session=secrets.token_urlsafe(24)
            demos[session]=demo
            demo.start()
        return {"session":session}
    @app.get("/api/product-demo/{session}/status")
    def product_status(session: str, request: Request):
        local(request)
        demo=request.app.state.event_demos.get(session)
        if demo is None:
            raise HTTPException(404,"Unknown demo session")
        return demo.snapshot()
    @app.post("/api/connect")
    def connect(body:ConnectMessage,request:Request,authorization:str=Header(default="")):
        import hashlib
        token=os.getenv("AURALIS_CONNECT_TOKEN","")
        if not token or not secrets.compare_digest(authorization,"Bearer "+token):
            raise HTTPException(403,"Connector disabled or unauthorized")
        e=request.app.state.engine
        sid=hashlib.sha256(("connect:"+body.session).encode()).hexdigest()
        return action(lambda:e.chat(e.start(channel="amazon-connect",session_id=sid),body.request_id,body.message))
    app.mount("/",StaticFiles(directory=Path(__file__).resolve().parents[1]/"docs",html=True),name="website")
    return app
app=create_app()
