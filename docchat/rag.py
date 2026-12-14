"""Prompts: rewriting follow-up questions, answering from sources with citations, and naming chats."""
from __future__ import annotations

import re

from .config import HISTORY_CHARS

NOT_FOUND = "I couldn't find this in your documents."

DOC_RULES = f"""When the user's message includes numbered sources:
- Base the answer on those sources. Do not add facts that are not in them.
- After each sentence that uses a source, cite it like [1] or [2][3].
- If the sources do not contain the answer, say exactly: {NOT_FOUND} Then, if it helps, say what the documents do cover."""


def history_messages(history: list[dict], budget: int = HISTORY_CHARS) -> list[dict]:
    """The most recent turns that fit in the budget, oldest first. Sources are not resent, only the text."""
    out, used = [], 0
    for m in reversed(history):
        if m["role"] not in ("user", "assistant"):
            continue
        used += len(m["content"])
        if used > budget and out:
            break
        msg = {"role": m["role"], "content": m["content"]}
        if m.get("images") and m["role"] == "user":
            msg["images"] = m["images"]
        out.append(msg)
    return list(reversed(out))


def condense_prompt(history: list[dict], question: str) -> list[dict]:
    convo = "\n".join(f"{m['role'].upper()}: {m['content'][:600]}" for m in history[-6:])
    return [{"role": "user", "content":
             "Rewrite the follow-up question as one standalone search query that makes sense without the "
             "conversation. Keep names, numbers and technical terms. Reply with the query only.\n\n"
             f"Conversation:\n{convo}\n\nFollow-up question: {question}"}]


def title_prompt(question: str, answer: str) -> list[dict]:
    return [{"role": "user", "content":
             "Give this conversation a short title of 2 to 6 words. No quotes, no full stop. Reply with the title only."
             f"\n\nConversation:\nUSER: {question[:500]}\nASSISTANT: {answer[:500]}"}]


def clean_title(text: str) -> str:
    t = text.strip().splitlines()[0] if text.strip() else "New chat"
    t = re.sub(r"^(title:\s*)", "", t, flags=re.I).strip(" \"'*#.")
    return (t[:60] or "New chat")


def label(src: dict) -> str:
    return f"{src['doc']}, {src.get('unit', 'page')} {src['page']}"


def sources_block(sources: list[dict]) -> str:
    return "\n\n".join(f"[{i}] ({label(s)})\n{s['text']}" for i, s in enumerate(sources, 1))


def build_messages(system: str, history: list[dict], question: str, sources: list[dict] | None,
                   images: list[str] | None = None) -> list[dict]:
    sys_text = system + ("\n\n" + DOC_RULES if sources is not None else "")
    msgs = [{"role": "system", "content": sys_text}] + history_messages(history)
    if sources:
        content = f"Sources:\n{sources_block(sources)}\n\nQuestion: {question}"
    elif sources is not None:
        content = f"(No passages in the user's documents matched this question.)\n\nQuestion: {question}"
    else:
        content = question
    user = {"role": "user", "content": content}
    if images:
        user["images"] = images
    return msgs + [user]


def cited_numbers(answer: str, n_sources: int) -> list[int]:
    return sorted({int(x) for x in re.findall(r"\[(\d+)\]", answer) if 1 <= int(x) <= n_sources})


def said_not_found(answer: str) -> bool:
    return NOT_FOUND.lower().rstrip(".") in answer.lower()
