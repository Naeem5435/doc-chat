"""HTTP API and the web interface. Start with:  python run.py"""
from __future__ import annotations

import json
import queue
import re
import threading

from fastapi import FastAPI, HTTPException, UploadFile
from fastapi.responses import FileResponse, PlainTextResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import __version__, config
from .engine import Engine
from .llm import LLMError
from .store import Store


class ChatRequest(BaseModel):
    conversation_id: str
    text: str = ""
    images: list[str] | None = None
    model: str | None = None
    use_docs: bool | None = None
    doc_ids: list[str] | None = None
    regenerate: bool = False
    edit_id: int | None = None


class StopRequest(BaseModel):
    conversation_id: str


class ConvPatch(BaseModel):
    title: str | None = None
    model: str | None = None
    use_docs: bool | None = None
    doc_ids: list[str] | None = None
    pinned: bool | None = None


def create_app(store: Store | None = None, llm=None) -> FastAPI:
    store = store or Store(config.DB_PATH)
    engine = Engine(store, llm)
    app = FastAPI(title="DocChat", version=__version__)
    running: dict[str, threading.Event] = {}

    @app.get("/")
    def index():
        return FileResponse(config.STATIC_DIR / "index.html")

    app.mount("/static", StaticFiles(directory=config.STATIC_DIR), name="static")

    # status and models ------------------------------------------------------
    @app.get("/api/status")
    def status():
        s = engine.settings()
        try:
            models = engine.llm.models()
            names = [m["name"] for m in models]
            missing = [m for m in (s["chat_model"], s["embed_model"])
                       if m not in names and f"{m}:latest" not in names]
            return {"ok": not missing, "backend": engine.llm.name, "version": __version__, "missing": missing,
                    "error": None}
        except LLMError as e:
            return {"ok": False, "backend": engine.llm.name, "version": __version__, "missing": [], "error": str(e)}

    @app.get("/api/models")
    def models():
        try:
            ms = engine.llm.models()
        except LLMError as e:
            raise HTTPException(503, str(e))
        for m in ms:
            m["capabilities"] = engine.llm.capabilities(m["name"])
        return ms

    # settings ---------------------------------------------------------------
    @app.get("/api/settings")
    def get_settings():
        return engine.settings()

    @app.put("/api/settings")
    def put_settings(values: dict):
        allowed = {"chat_model", "embed_model", "system_prompt", "temperature", "top_k", "show_thinking"}
        bad = set(values) - allowed
        if bad:
            raise HTTPException(400, f"unknown settings: {', '.join(sorted(bad))}")
        if "embed_model" in values and values["embed_model"] != engine.settings()["embed_model"] \
                and store.list_documents():
            raise HTTPException(400, "Remove your documents before changing the embedding model, "
                                     "or their search vectors will not match.")
        store.set_settings(values)
        return engine.settings()

    # conversations ----------------------------------------------------------
    @app.get("/api/conversations")
    def list_convs(q: str = ""):
        return store.list_conversations(q)

    @app.post("/api/conversations")
    def new_conv():
        return store.create_conversation(model=engine.settings()["chat_model"])

    @app.get("/api/conversations/{cid}")
    def get_conv(cid: str):
        conv = store.get_conversation(cid)
        if not conv:
            raise HTTPException(404, "conversation not found")
        return {**conv, "messages": store.messages(cid)}

    @app.patch("/api/conversations/{cid}")
    def patch_conv(cid: str, patch: ConvPatch):
        if not store.get_conversation(cid):
            raise HTTPException(404, "conversation not found")
        return store.update_conversation(cid, **patch.model_dump(exclude_unset=True))

    @app.delete("/api/conversations/{cid}")
    def delete_conv(cid: str):
        store.delete_conversation(cid)
        return {"ok": True}

    @app.get("/api/conversations/{cid}/export", response_class=PlainTextResponse)
    def export_conv(cid: str):
        conv = store.get_conversation(cid)
        if not conv:
            raise HTTPException(404, "conversation not found")
        name = re.sub(r"[^\w\- ]", "", conv["title"]).strip() or "chat"
        return PlainTextResponse(engine.export_markdown(cid), media_type="text/markdown",
                                 headers={"Content-Disposition": f'attachment; filename="{name}.md"'})

    # documents --------------------------------------------------------------
    @app.get("/api/documents")
    def list_docs():
        return store.list_documents()

    @app.post("/api/documents")
    def upload_docs(files: list[UploadFile]):
        added, errors = [], []
        for f in files:
            try:
                added.append(engine.add_document(f.filename, f.file.read()))
            except (ValueError, LLMError) as e:
                errors.append(str(e))
            except Exception as e:  # a broken file should not stop the others
                errors.append(f"{f.filename}: could not read it ({type(e).__name__})")
        return {"added": added, "errors": errors}

    @app.delete("/api/documents/{did}")
    def delete_doc(did: str):
        store.delete_document(did)
        return {"ok": True}

    # chat -------------------------------------------------------------------
    @app.post("/api/chat")
    def chat(req: ChatRequest):
        if not req.regenerate and not req.text.strip() and not req.images:
            raise HTTPException(400, "empty message")

        # The answer is written in its own thread, so it is finished and saved even if the
        # browser tab closes. The page reads events from the queue while it is connected.
        stop, events_q = threading.Event(), queue.Queue()
        running[req.conversation_id] = stop

        def work():
            try:
                for ev in engine.turn(req.conversation_id, req.text, req.images, req.model, req.use_docs,
                                      req.doc_ids, req.regenerate, req.edit_id, stop=stop):
                    events_q.put(ev)
            except Exception as e:  # report instead of leaving the page waiting
                events_q.put({"type": "error", "text": f"Something went wrong: {type(e).__name__}: {e}"})
            finally:
                events_q.put(None)
                if running.get(req.conversation_id) is stop:
                    del running[req.conversation_id]

        threading.Thread(target=work, daemon=True).start()

        def events():
            while (ev := events_q.get()) is not None:
                yield f"data: {json.dumps(ev, ensure_ascii=False)}\n\n"

        return StreamingResponse(events(), media_type="text/event-stream",
                                 headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

    @app.post("/api/chat/stop")
    def stop_chat(req: StopRequest):
        stop = running.get(req.conversation_id)
        if stop:
            stop.set()
        return {"stopped": bool(stop)}

    return app
