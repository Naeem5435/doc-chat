import pytest

from docchat.chunking import chunk_sections, chunk_text
from docchat.parsers import clean, read_document
from docchat.rag import build_messages, cited_numbers, clean_title, history_messages, said_not_found, NOT_FOUND
from docchat.search import BM25, rrf, tokenize


def test_chunks_overlap_and_cover_all_words():
    words = [f"w{i}" for i in range(500)]
    chunks = chunk_text(" ".join(words), size=200, overlap=50)
    assert [len(c.split()) for c in chunks] == [200, 200, 200]
    assert chunks[0].split()[-50:] == chunks[1].split()[:50]
    assert set(" ".join(chunks).split()) == set(words)
    with pytest.raises(ValueError):
        chunk_text("a b", size=5, overlap=5)


def test_sections_keep_page_numbers():
    ch = chunk_sections([{"page": 4, "text": "x " * 300}, {"page": 9, "text": "y"}], size=200, overlap=40)
    assert [c["page"] for c in ch] == [4, 4, 9]


def test_clean_and_text_files():
    assert clean("commu-\nnication   systems\n") == "communication systems"
    unit, secs = read_document("notes.md", ("word " * 900).encode())
    assert unit == "part" and [s["page"] for s in secs] == [1, 2, 3]
    with pytest.raises(ValueError):
        read_document("photo.png", b"x")


def test_docx_is_read(tmp_path):
    from docx import Document
    d = Document()
    d.add_paragraph("The pump runs at 1450 rpm.")
    d.save(tmp_path / "spec.docx")
    unit, secs = read_document("spec.docx", (tmp_path / "spec.docx").read_bytes())
    assert unit == "part" and "1450 rpm" in secs[0]["text"]


def test_bm25_prefers_rare_matching_terms():
    bm = BM25(["the cat sat on the mat", "kalman filter tuning guide", "cats and dogs"])
    s = bm.scores("kalman filter")
    assert s.argmax() == 1 and s[0] == 0
    assert "3.5" in tokenize("version 3.5 of the spec")


def test_rrf_rewards_agreement():
    fused = rrf([[1, 2, 3], [3, 1]])
    assert max(fused, key=fused.get) == 1 and fused[3] > fused[2]


def test_prompt_with_sources_and_history():
    hist = [{"role": "user", "content": "hi"}, {"role": "assistant", "content": "hello"}]
    src = [{"doc": "a.pdf", "unit": "page", "page": 3, "text": "because"}]
    msgs = build_messages("SYS", hist, "why?", src)
    assert msgs[0]["role"] == "system" and NOT_FOUND in msgs[0]["content"]
    assert [m["role"] for m in msgs] == ["system", "user", "assistant", "user"]
    assert "[1] (a.pdf, page 3)\nbecause" in msgs[-1]["content"]
    plain = build_messages("SYS", [], "hello", None)
    assert plain[-1]["content"] == "hello" and NOT_FOUND not in plain[0]["content"]


def test_history_budget_keeps_latest():
    hist = [{"role": "user", "content": "x" * 4000}, {"role": "assistant", "content": "y" * 4000},
            {"role": "user", "content": "z"}]
    assert [m["content"][0] for m in history_messages(hist, budget=5000)] == ["y", "z"]


def test_citations_titles_refusals():
    assert cited_numbers("A [2]. B [1][2]. C [9]", 3) == [1, 2]
    assert clean_title('Title: "Pump speed limits."\nextra') == "Pump speed limits"
    assert said_not_found("Sorry. " + NOT_FOUND)


def test_refusal_wordings_from_real_runs():
    # wordings llama3.2:3b actually used when the documents had no answer
    assert said_not_found("I couldn't find this information in your documents. The documents cover the manual.")
    assert said_not_found("I couldn’t find any information about a dress code in the provided documents.")
    assert said_not_found("The documents do not mention the manufacturer.")
    assert not said_not_found("The seal should be replaced every 4000 operating hours [1].")
    assert not said_not_found("Wednesday was the hottest day, at 31 °C.")


def test_citation_reminder_comes_after_the_question():
    src = [{"doc": "a.pdf", "page": 1, "text": "Alpha."}]
    content = build_messages("SYS", [], "What is alpha?", src)[-1]["content"]
    assert content.index("Question: What is alpha?") < content.index("square brackets")
