# DocChat

[![tests](https://github.com/Naeem5435/doc-chat/actions/workflows/tests.yml/badge.svg)](https://github.com/Naeem5435/doc-chat/actions/workflows/tests.yml)

A private chat assistant that runs on your own computer. It works like the big chat apps: answers stream in as they are written, chats are saved and searchable, and you can stop, edit or regenerate a reply. Add PDFs or Word files and it answers from them, citing the page each fact came from. Nothing is sent to the internet; the language model runs locally through [Ollama](https://ollama.com).

![An answer from the pump manual, with the cited passage open on the right](docs/screenshots/answer-with-sources.png)

Tested on a laptop with a Ryzen 5 7430U, 8 GB of RAM and no graphics card that Ollama can use. With `llama3.2:3b` it writes about 7 tokens (roughly 5 words) a second, and a document answer takes around 20 seconds. [Results](#results) are below.

## What it can do

- Streaming answers in Markdown, with code blocks (and a copy button), tables and lists
- Saved conversations grouped by date, with search, rename, pin, delete and export to Markdown
- Stop a reply halfway (the text so far is kept), regenerate the last reply, or edit an earlier message and continue from there
- Chats get a short title automatically
- Answers from your documents (PDF, Word, text, Markdown), with numbered citations. Click a citation to see the exact passage and page
- Follow-up questions work: "and how often?" is rewritten into a full search query using the conversation so far
- Choose which documents a chat may use, or switch documents off for a chat
- Says when the documents don't contain the answer instead of making one up
- Pick any installed model per chat. Models that can see images take pasted or dropped pictures. Models that reason before answering show their reasoning in a fold-out panel
- Settings for the assistant's instructions, creativity and how many passages it reads
- Light and dark mode, keyboard shortcuts, and a layout that works on a phone

## Getting started (Windows)

You need Python 3.10 or newer, about 4 GB of free disk space and at least 8 GB of RAM. A GPU is not needed, but answers come faster with one. The commands below are for PowerShell.

### 1. Install Ollama and the models

Download the free installer from https://ollama.com/download and install it. Ollama then runs in the background (a llama icon near the clock). Download the two models DocChat needs:

```powershell
ollama pull llama3.2:3b
```

```powershell
ollama pull nomic-embed-text
```

The first is the chat model (about 2 GB). The second turns text into vectors for document search (about 270 MB).

Two optional extras, if you have the space: `gemma3:4b` (about 3.3 GB) can look at images, and `qwen3:4b` (about 2.5 GB) reasons before it answers.

```powershell
ollama pull gemma3:4b
```

```powershell
ollama pull qwen3:4b
```

### 2. Get the code

Put it in a short path such as `C:\work\doc-chat`, because long Windows paths cause problems for some Python packages.

```powershell
git clone https://github.com/Naeem5435/doc-chat.git C:\work\doc-chat
```

```powershell
cd C:\work\doc-chat
```

No git? Click the green **Code** button on this page, choose **Download ZIP**, and extract it. The folder inside is called `doc-chat-main`; rename it to `doc-chat` and move it to `C:\work`.

### 3. Create a Python environment and install the packages

```powershell
python -m venv .venv
```

```powershell
.\.venv\Scripts\Activate.ps1
```

If PowerShell refuses to run the activate script, run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once and try again. When it works, `(.venv)` appears at the start of the prompt.

```powershell
pip install -r requirements.txt
```

### 4. Check the setup

```powershell
python check_setup.py
```

It lists the packages and the models Ollama has, then runs a short embedding test and a short chat test and prints how many tokens per second your computer manages. The last line should be `ALL GOOD`.

### 5. Run the tests

```powershell
python -m pytest -q tests
```

Expected: `28 passed`. The tests use a stand-in model, so they don't need Ollama.

### 6. Start the app

```powershell
python run.py
```

Your browser opens at http://127.0.0.1:8000. Keep the PowerShell window open while you use the app, and press Ctrl+C there to stop it.

To look around without Ollama, start it with `python run.py --demo`. That uses a stand-in model that quotes your documents instead of really answering.

### 7. Try it out

1. Ask a general question, for example "Explain how a Kalman filter works, with a small example", and watch it stream.
2. Drag the three PDFs from the `eval\docs` folder onto the page. They appear under Documents.
3. Ask "How often should the pump's mechanical seal be replaced?" The answer should cite page 3 of the pump manual. Click the small number to see the passage.
4. Follow up with "and the motor bearings?" without naming the pump.
5. Ask something the documents don't cover, like "How much does the Falcon pump cost?" It should say it couldn't find it.
6. Click the documents button at the top to switch documents off for that chat, and ask a general question.
7. Press Stop while an answer is being written, then Regenerate. Edit one of your own messages with the pencil icon.
8. If you pulled `gemma3:4b`, pick it in the model menu, paste or drop an image, and ask about it.
9. Try dark mode, chat search, rename and pin in the sidebar, and the export button at the top right.

Shortcuts: Enter sends, Shift+Enter adds a new line, Esc stops a reply, Ctrl+Shift+O starts a new chat.

### 8. Measure it

Stop the app with Ctrl+C first, then:

```powershell
python evaluate.py
```

It builds a separate test library from `eval/docs` (your own chats are not touched), asks 29 questions and scores the answers. On a laptop CPU this takes roughly 5 to 15 minutes. The scores are printed and saved to `results\eval.json`. To compare another model, add `--model qwen3:4b`.

### 9. Add your own documents

Drag PDFs or Word files into the app, or add a whole folder at once:

```powershell
python ingest.py D:\path\to\folder
```

Your chats and documents are stored in `data\docchat.db`. Delete that file to start fresh.

## If something goes wrong

| What you see | What to do |
|---|---|
| Yellow bar: "Ollama isn't running" | Start Ollama from the Start menu, then click "check again" |
| Yellow bar: "A model is missing" | Run the `ollama pull ...` command it shows, then reload the page |
| `check_setup.py` says MISSING for a package | Make sure `(.venv)` shows in the prompt, then run `pip install -r requirements.txt` again |
| "Address already in use" when starting | Another copy is running. Close it, or start with `python run.py --port 8001` |
| A PDF adds with "no text found" | It is a scanned image. DocChat needs PDFs with selectable text |
| Answers are very slow | Normal on older CPUs with no GPU. Close other heavy programs, or run `ollama pull llama3.2:1b` and choose that smaller model in Settings |
| The page looks broken after an update | Press Ctrl+F5 to reload without the cache |

## How document answers work

1. Each page is turned into text and cut into overlapping chunks of about 220 words. Chunks never cross a page, so every citation points at one page.
2. Each chunk gets an embedding vector from `nomic-embed-text`. Vectors and text are kept in one SQLite file.
3. A question is searched two ways: by meaning (cosine similarity of embeddings) and by exact words (BM25). The two rankings are merged with reciprocal rank fusion. Keyword search catches part numbers and names; embeddings catch paraphrases.
4. The five best passages go to the chat model with numbers. It is told to use only those, cite them like [1], and say "I couldn't find this in your documents." when they don't hold the answer.

## Measuring it

`evaluate.py` runs 29 questions with known answers against three test documents in `eval/docs`: a pump manual, a lab safety policy and lecture notes on Kalman filters, all written for this test. 23 questions have an answer on a known page and 6 cannot be answered from the documents. It reports:

- how often the right page is among the passages found, for keyword search, embedding search and the hybrid
- how often the answer contains the expected facts and cites the right page
- how often it refuses the unanswerable questions instead of guessing
- answer time and tokens per second

You can add your own documents and questions in the same format (`eval/questions.jsonl`).

## Results

`llama3.2:3b` for answers and `nomic-embed-text` for search, on the laptop above. The first run showed two problems, which the second run fixed:

| | First run | After fixes |
|---|---|---|
| Right page among the 5 passages found | 100% | 100% |
| Answer contains the expected facts | 100% | 96% |
| Answer cites the right page | 48% | 74% |
| Refuses the 6 questions the documents can't answer | 50% | 100% |
| Median time per answer | 25 s | 22 s |

What changed between the runs:

- In the first run the model often answered correctly but left out the [1]-style citation. The rule to cite was only in the system prompt, above about 1,200 tokens of passages. Repeating it right after the question raised correct citations from 48% to 74%.
- Two of the three "wrong" answers to unanswerable questions were refusals in different words ("I couldn't find this information in your documents"), which the check missed because it looked for one exact sentence. It now accepts the usual wordings. The third was a real miss (it explained particle filters from its own knowledge), and the stronger prompt fixed that too.

Most of the citations that are still wrong point at a source number that doesn't exist, such as [6] when only five passages were given. That is a limit of a 3-billion-parameter model; a larger model should do better. All three search methods found the right page every time, so these 29 questions are too easy to show the difference between keyword, embedding and hybrid search. A bigger document set would.

Other things checked by hand in the app: a follow-up ("and the motor bearings?") was rewritten into a full question and answered from the right page, and `gemma3:4b` read a bar chart correctly (it found the hottest day, though it got the difference wrong by one degree).

| Code answer, dark mode | Question about an image |
|---|---|
| ![](docs/screenshots/code-answer-dark.png) | ![](docs/screenshots/image-question.png) |

## Layout

```
run.py                start the app and open it in the browser
docchat/
  server.py           HTTP API (FastAPI) and streaming
  engine.py           one chat turn: rewrite follow-ups, search, stream, save, name the chat
  search.py           BM25, embedding search and rank fusion
  rag.py              prompts, citations, refusals
  store.py            SQLite storage for chats, documents and settings
  llm.py              Ollama client and the stand-in demo model
  parsers.py          PDF, Word, text and Markdown reading
  chunking.py         page-aware chunking
static/               the web interface (plain JavaScript, no build step)
check_setup.py        checks Python, packages and Ollama
ingest.py             add a whole folder of documents at once
evaluate.py           the measurement described above
eval/                 test documents, their HTML sources and the questions
tests/                28 tests that run without a real model
```

## License

MIT
