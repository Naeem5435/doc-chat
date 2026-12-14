"""The app's core: add documents, and run one chat turn as a stream of events."""
from __future__ import annotations

import time
from pathlib import Path
from typing import Iterator

from . import config, rag
from .chunking import chunk_sections
from .llm import LLMError, get_llm
from .parsers import SUPPORTED, read_document
from .search import Retriever
from .store import Store


class Engine:
    def __init__(self, store: Store, llm=None):
        self.store = store
        self.llm = llm or get_llm()
        self.retriever = Retriever(store, lambda texts: self.llm.embed(texts, model=self.embed_model))

    # settings --------------------------------------------------------------
    def settings(self) -> dict:
        chat, embed = self.llm.defaults
        s = {"chat_model": chat, "embed_model": embed, "system_prompt": config.DEFAULT_SYSTEM,
             "temperature": 0.3, "top_k": config.TOP_K, "show_thinking": True}
        s.update(self.store.get_settings())
        return s

    @property
    def embed_model(self) -> str:
        return self.settings()["embed_model"]

    # documents -------------------------------------------------------------
    def add_document(self, filename: str, data: bytes) -> dict:
        if len(data) > config.MAX_UPLOAD_MB * 1e6:
            raise ValueError(f"{filename} is larger than {config.MAX_UPLOAD_MB} MB")
        unit, sections = read_document(filename, data)
        chunks = chunk_sections(sections)
        if not chunks:
            raise ValueError(f"{filename}: no text found. Scanned PDFs need OCR first.")
        vectors = self.llm.embed([c["text"] for c in chunks], model=self.embed_model)
        kind = SUPPORTED[Path(filename).suffix.lower()]
        return self.store.add_document(filename, kind, unit, len(sections), chunks, vectors, len(data),
                                       self.embed_model)

    # chat ------------------------------------------------------------------
    def turn(self, conv_id: str, text: str, images: list[str] | None = None, model: str | None = None,
             use_docs: bool | None = None, doc_ids: list[str] | None = None, regenerate: bool = False,
             edit_id: int | None = None, stop=None) -> Iterator[dict]:
        """Run one exchange and yield events for the interface. Saves everything as it goes.

        stop is an optional threading.Event: when it is set, writing stops and the text so far is kept."""
        st = self.settings()
        conv = self.store.get_conversation(conv_id)
        if conv is None:
            yield {"type": "error", "text": "Conversation not found."}
            return
        model = model or conv["model"] or st["chat_model"]
        use_docs = conv["use_docs"] if use_docs is None else use_docs
        doc_ids = doc_ids if doc_ids is not None else conv["doc_ids"]
        self.store.update_conversation(conv_id, model=model, use_docs=use_docs, doc_ids=doc_ids)

        msgs = self.store.messages(conv_id)
        if regenerate:
            last_user = next((m for m in reversed(msgs) if m["role"] == "user"), None)
            if last_user is None:
                yield {"type": "error", "text": "Nothing to regenerate."}
                return
            self.store.delete_messages_after(conv_id, last_user["id"])
            user_msg = last_user
        elif edit_id is not None:
            self.store.update_message(edit_id, text)
            self.store.delete_messages_after(conv_id, edit_id)
            user_msg = self.store.get_message(edit_id)
        else:
            user_msg = self.store.add_message(conv_id, "user", text, images=images or None)
        yield {"type": "user", "message": user_msg}

        history = [m for m in self.store.messages(conv_id) if m["id"] < user_msg["id"]]
        question, images = user_msg["content"], user_msg.get("images")

        sources, query = None, None
        have_docs = bool(self.store.list_documents())
        if use_docs and have_docs:
            try:
                query = question
                if history:
                    yield {"type": "status", "text": "Understanding the follow-up"}
                    query = self.llm.chat(model, rag.condense_prompt(history, question), {"temperature": 0}).strip()
                    query = query.splitlines()[0][:300] if query else question
                yield {"type": "status", "text": "Searching your documents"}
                sources = self.retriever.search(query, k=int(st["top_k"]), doc_ids=doc_ids)
                yield {"type": "sources", "sources": sources, "query": query}
            except LLMError as e:
                yield {"type": "error", "text": str(e)}
                return

        caps = self.llm.capabilities(model)
        if images and "vision" not in caps:
            yield {"type": "status", "text": f"{model} can't see images, so they were left out"}
            images = None
        messages = rag.build_messages(st["system_prompt"], history, question, sources, images)

        answer, thinking, stats, finished, saved = [], [], None, False, None
        t0 = time.time()
        gen = self.llm.stream(model, messages, {"temperature": float(st["temperature"])},
                              think=bool(st["show_thinking"]))
        try:
            yield {"type": "status", "text": "Writing"}
            for ev in gen:
                if stop is not None and stop.is_set():
                    break
                if ev["type"] == "token":
                    answer.append(ev["text"])
                elif ev["type"] == "thinking":
                    thinking.append(ev["text"])
                elif ev["type"] == "done":
                    stats = ev["stats"]
                    finished = True
                if ev["type"] != "done":
                    yield ev
        except LLMError as e:
            yield {"type": "error", "text": str(e)}
        finally:
            # Runs on success, on error and on Stop, so whatever was written is always kept.
            gen.close()
            text_out = "".join(answer).strip()
            if text_out or thinking:
                stats = stats or {"seconds": round(time.time() - t0, 2)}
                stats["stopped"] = not finished
                if sources is not None:
                    stats["cited"] = rag.cited_numbers(text_out, len(sources))
                    stats["not_found"] = rag.said_not_found(text_out)
                    stats["query"] = query
                saved = self.store.add_message(conv_id, "assistant", text_out or "(stopped)",
                                               thinking="".join(thinking) or None, sources=sources, stats=stats,
                                               model=model)
        if saved:
            yield {"type": "done", "message": saved}
        if not finished:
            if conv["title"] == "New chat" and not history:   # stopped early: name the chat after the question
                title = rag.clean_title(" ".join(question.split()[:7]))
                self.store.update_conversation(conv_id, title=title)
                yield {"type": "title", "title": title}
            return

        if conv["title"] == "New chat" and not history:
            try:
                title = rag.clean_title(self.llm.chat(model, rag.title_prompt(question, "".join(answer)),
                                                      {"temperature": 0}))
                self.store.update_conversation(conv_id, title=title)
                yield {"type": "title", "title": title}
            except LLMError:
                pass

    def export_markdown(self, conv_id: str) -> str:
        conv = self.store.get_conversation(conv_id)
        lines = [f"# {conv['title']}", ""]
        for m in self.store.messages(conv_id):
            who = "You" if m["role"] == "user" else f"Assistant ({m.get('model') or ''})".replace(" ()", "")
            lines += [f"**{who}:**", "", m["content"], ""]
            if m.get("sources"):
                cited = (m.get("stats") or {}).get("cited") or []
                for i, s in enumerate(m["sources"], 1):
                    if i in cited:
                        lines.append(f"[{i}] {rag.label(s)}")
                lines.append("")
        return "\n".join(lines)
