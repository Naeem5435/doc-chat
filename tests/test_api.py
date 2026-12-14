from tests.conftest import sse

DOC = ("The Falcon pump runs at 1450 rpm and draws 2.2 kW. Its seals must be replaced every 4000 hours. " * 3 +
       "Warranty: the Falcon pump has a two year warranty from the date of delivery.")


def new_conv(client):
    return client.post("/api/conversations").json()["id"]


def test_status_and_models(client):
    st = client.get("/api/status").json()
    assert st["ok"] and st["backend"] == "demo"
    caps = {m["name"]: m["capabilities"] for m in client.get("/api/models").json()}
    assert "vision" in caps["demo-vision"]


def test_plain_chat_streams_and_saves(client):
    cid = new_conv(client)
    evs = sse(client.post("/api/chat", json={"conversation_id": cid, "text": "Hello there"}))
    kinds = [e["type"] for e in evs]
    assert kinds[0] == "user" and "token" in kinds and "done" in kinds and kinds[-1] == "title"
    assert "thinking" in kinds          # demo-chat is a thinking model
    conv = client.get(f"/api/conversations/{cid}").json()
    assert [m["role"] for m in conv["messages"]] == ["user", "assistant"]
    assert conv["title"] != "New chat"
    assert conv["messages"][1]["stats"]["stopped"] is False


def test_documents_search_and_citations(client):
    r = client.post("/api/documents", files=[("files", ("falcon.txt", DOC.encode(), "text/plain")),
                                             ("files", ("bad.png", b"x", "image/png"))]).json()
    assert len(r["added"]) == 1 and r["added"][0]["chunks"] >= 1 and "unsupported" in r["errors"][0]
    cid = new_conv(client)
    evs = sse(client.post("/api/chat", json={"conversation_id": cid, "text": "How long is the warranty?"}))
    src = next(e for e in evs if e["type"] == "sources")["sources"]
    assert src and src[0]["doc"] == "falcon.txt"
    done = next(e for e in evs if e["type"] == "done")["message"]
    assert done["sources"] and 1 in done["stats"]["cited"]


def test_follow_up_is_rewritten(client):
    client.post("/api/documents", files=[("files", ("falcon.txt", DOC.encode(), "text/plain"))])
    cid = new_conv(client)
    sse(client.post("/api/chat", json={"conversation_id": cid, "text": "Tell me about the Falcon pump"}))
    evs = sse(client.post("/api/chat", json={"conversation_id": cid, "text": "and its seals?"}))
    statuses = [e["text"] for e in evs if e["type"] == "status"]
    assert "Understanding the follow-up" in statuses


def test_docs_can_be_switched_off_and_deleted(client):
    doc = client.post("/api/documents", files=[("files", ("f.txt", DOC.encode(), "text/plain"))]).json()["added"][0]
    cid = new_conv(client)
    evs = sse(client.post("/api/chat", json={"conversation_id": cid, "text": "warranty?", "use_docs": False}))
    assert not any(e["type"] == "sources" for e in evs)
    client.delete(f"/api/documents/{doc['id']}")
    assert client.get("/api/documents").json() == []


def test_regenerate_and_edit(client):
    cid = new_conv(client)
    sse(client.post("/api/chat", json={"conversation_id": cid, "text": "first question"}))
    sse(client.post("/api/chat", json={"conversation_id": cid, "text": "", "regenerate": True}))
    msgs = client.get(f"/api/conversations/{cid}").json()["messages"]
    assert [m["role"] for m in msgs] == ["user", "assistant"]
    sse(client.post("/api/chat", json={"conversation_id": cid, "text": "edited question", "edit_id": msgs[0]["id"]}))
    msgs = client.get(f"/api/conversations/{cid}").json()["messages"]
    assert msgs[0]["content"] == "edited question" and len(msgs) == 2


def test_images_go_to_vision_models_only(client):
    cid = new_conv(client)
    evs = sse(client.post("/api/chat", json={"conversation_id": cid, "text": "what is this?",
                                             "images": ["aGVsbG8="], "model": "demo-chat"}))
    assert any("can't see images" in e.get("text", "") for e in evs if e["type"] == "status")
    evs = sse(client.post("/api/chat", json={"conversation_id": cid, "text": "and now?",
                                             "images": ["aGVsbG8="], "model": "demo-vision"}))
    assert "image" in next(e for e in evs if e["type"] == "done")["message"]["content"]


def test_conversations_crud_search_export(client):
    cid = new_conv(client)
    sse(client.post("/api/chat", json={"conversation_id": cid, "text": "zebra question"}))
    client.patch(f"/api/conversations/{cid}", json={"title": "Zoo", "pinned": True})
    assert client.get("/api/conversations", params={"q": "zebra"}).json()[0]["id"] == cid
    md = client.get(f"/api/conversations/{cid}/export")
    assert md.status_code == 200 and md.text.startswith("# Zoo")
    client.delete(f"/api/conversations/{cid}")
    assert client.get(f"/api/conversations/{cid}").status_code == 404


def test_settings(client):
    s = client.put("/api/settings", json={"temperature": 0.9, "top_k": 3}).json()
    assert s["temperature"] == 0.9 and s["top_k"] == 3
    assert client.put("/api/settings", json={"nope": 1}).status_code == 400
    client.post("/api/documents", files=[("files", ("f.txt", DOC.encode(), "text/plain"))])
    assert client.put("/api/settings", json={"embed_model": "other"}).status_code == 400


def test_empty_message_rejected(client):
    cid = new_conv(client)
    assert client.post("/api/chat", json={"conversation_id": cid, "text": "  "}).status_code == 400


def test_stop_keeps_partial_answer(tmp_path):
    import threading
    from docchat.engine import Engine
    from docchat.llm import DemoLLM
    from docchat.store import Store
    store = Store(tmp_path / "s.db")
    engine = Engine(store, DemoLLM())
    cid = store.create_conversation()["id"]
    stop, events = threading.Event(), []
    for ev in engine.turn(cid, "hello there", use_docs=False, stop=stop):
        events.append(ev)
        if ev["type"] == "token" and sum(e["type"] == "token" for e in events) == 3:
            stop.set()
    done = [e for e in events if e["type"] == "done"]
    assert len(done) == 1 and done[0]["message"]["stats"]["stopped"] is True
    saved = store.messages(cid)[-1]
    assert saved["role"] == "assistant" and 0 < len(saved["content"]) < 60
    assert store.get_conversation(cid)["title"] == "hello there"


def test_stop_endpoint_without_running_chat(client):
    assert client.post("/api/chat/stop", json={"conversation_id": "nope"}).json() == {"stopped": False}
