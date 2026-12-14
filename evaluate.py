"""Measure how well DocChat finds and answers, on a question set with known answers.

It builds a separate, temporary library from eval/docs (your own chats and documents are not touched),
then for every question in eval/questions.jsonl:

  retrieval   is the page with the answer among the passages given to the model?
              (checked for keyword-only search, embedding-only search and the hybrid the app uses)
  answer      does the answer contain the expected keywords?
  citation    does the answer cite the right page?
  refusal     for questions the documents can't answer, does it say so instead of guessing?

    python evaluate.py
    python evaluate.py --model qwen2.5:3b      # try another chat model
"""
import argparse
import json
import shutil
import statistics
import sys
import time
from pathlib import Path

from docchat import config
from docchat.engine import Engine
from docchat.llm import get_llm
from docchat.store import Store

sys.stdout.reconfigure(encoding="utf-8")
ap = argparse.ArgumentParser()
ap.add_argument("--docs", default="eval/docs")
ap.add_argument("--questions", default="eval/questions.jsonl")
ap.add_argument("--model", default=None, help="chat model (default: the app's default)")
ap.add_argument("--retrieval-only", action="store_true", help="skip answering, only score search")
args = ap.parse_args()

work = Path("results/eval_tmp")
shutil.rmtree(work, ignore_errors=True)
store = Store(work / "eval.db")
engine = Engine(store, get_llm())
model = args.model or engine.settings()["chat_model"]
k = int(engine.settings()["top_k"])

t0 = time.time()
docs = sorted(p for p in Path(args.docs).iterdir() if p.suffix.lower() in (".pdf", ".docx", ".txt", ".md"))
for p in docs:
    engine.add_document(p.name, p.read_bytes())
print(f"Indexed {len(docs)} documents in {time.time() - t0:.1f}s with {engine.embed_model}")

qs = [json.loads(line) for line in Path(args.questions).read_text(encoding="utf-8").splitlines() if line.strip()]
answerable = [q for q in qs if not q.get("not_in_docs")]

# 1. retrieval only: compare the three search modes
retrieval = {}
for mode in ("keyword", "dense", "hybrid"):
    hits = []
    for q in answerable:
        found = engine.retriever.search(q["q"], k=k, mode=mode)
        hits.append(any(s["doc"] == q["doc"] and s["page"] == q["page"] for s in found))
    retrieval[mode] = sum(hits) / len(hits)
print(f"\nRetrieval: right page among the top {k} passages, {len(answerable)} questions")
for mode, rate in retrieval.items():
    print(f"  {mode:8s} {100 * rate:5.1f}%")

rows = []
if not args.retrieval_only:
    print(f"\nAnswering {len(qs)} questions with {model} ...")
    for n, q in enumerate(qs, 1):
        cid = store.create_conversation(model=model)["id"]
        done, sources = None, []
        for ev in engine.turn(cid, q["q"], model=model, use_docs=True):
            if ev["type"] == "sources":
                sources = ev["sources"]
            elif ev["type"] == "done":
                done = ev["message"]
            elif ev["type"] == "error":
                sys.exit(f"Stopped: {ev['text']}")
        ans, stats = done["content"], done["stats"] or {}
        row = {"q": q["q"], "answer": ans, "seconds": stats.get("seconds"), "tokens_per_s": stats.get("tokens_per_s"),
               "retrieved": [f"{s['doc']} p{s['page']}" for s in sources]}
        if q.get("not_in_docs"):
            row.update(kind="unanswerable", refused=stats.get("not_found", False))
            verdict = "refused, correct" if row["refused"] else "ANSWERED ANYWAY"
        else:
            hit = any(s["doc"] == q["doc"] and s["page"] == q["page"] for s in sources)
            kw = all(w.lower() in ans.lower() for w in q.get("keywords", []))
            cited = any(sources[i - 1]["doc"] == q["doc"] and sources[i - 1]["page"] == q["page"]
                        for i in stats.get("cited", []) if i <= len(sources))
            row.update(kind="answerable", retrieval_hit=hit, keyword_hit=kw, cited_right_page=cited,
                       refused=stats.get("not_found", False))
            verdict = (f"search {'ok' if hit else 'MISS'}, answer {'ok' if kw else 'MISS'}, "
                       f"citation {'ok' if cited else 'MISS'}")
        print(f"  [{n:2d}/{len(qs)}] {verdict:42s} {row['seconds']}s  {q['q'][:60]}")
        rows.append(row)

pct = lambda xs: round(100 * sum(xs) / len(xs), 1) if xs else None
ans_rows = [r for r in rows if r["kind"] == "answerable"]
una_rows = [r for r in rows if r["kind"] == "unanswerable"]
summary = {
    "chat_model": model, "embed_model": engine.embed_model, "top_k": k, "documents": len(docs),
    "questions_answerable": len(answerable), "questions_unanswerable": len(qs) - len(answerable),
    "retrieval_hit_pct": {m: round(100 * r, 1) for m, r in retrieval.items()},
}
if rows:
    secs = [r["seconds"] for r in rows if r["seconds"]]
    tps = [r["tokens_per_s"] for r in rows if r["tokens_per_s"]]
    summary.update({
        "answer_has_keywords_pct": pct([r["keyword_hit"] for r in ans_rows]),
        "cites_right_page_pct": pct([r["cited_right_page"] for r in ans_rows]),
        "wrongly_refused_pct": pct([r["refused"] for r in ans_rows]),
        "refuses_unanswerable_pct": pct([r["refused"] for r in una_rows]),
        "median_seconds": statistics.median(secs) if secs else None,
        "median_tokens_per_s": statistics.median(tps) if tps else None,
    })
summary["total_minutes"] = round((time.time() - t0) / 60, 1)

out = Path("results/eval.json")
out.write_text(json.dumps({"summary": summary, "rows": rows}, indent=2, ensure_ascii=False), encoding="utf-8")
shutil.rmtree(work, ignore_errors=True)
print("\nSUMMARY")
for key, v in summary.items():
    print(f"  {key:26s} {v}")
print(f"\nSaved {out}.")
