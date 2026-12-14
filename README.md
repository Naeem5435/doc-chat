# DocChat

[![tests](https://github.com/Naeem5435/doc-chat/actions/workflows/tests.yml/badge.svg)](https://github.com/Naeem5435/doc-chat/actions/workflows/tests.yml)

DocChat is a chat assistant that runs entirely on your own computer. You talk to it like any other chat app, and you can give it your PDFs or Word files and ask questions about them. Every answer from a document shows which page it came from. The language model runs locally through [Ollama](https://ollama.com), so your files and chats never leave your machine.

![An answer from the pump manual, with the cited passage open on the right](docs/screenshots/answer-with-sources.png)

## What it can do

- Answers appear word by word as they are written, with proper formatting for code, tables and lists
- Your chats are saved in the sidebar. You can search, rename, pin, delete or export them
- You can stop an answer halfway, ask for a new one, or edit an earlier question and carry on from there
- Each chat gets a short title on its own
- Add PDF, Word, text or Markdown files and ask about them. Click the small number after a sentence to see the exact passage and page it came from
- Follow-up questions work. After asking about the pump's seal, you can just ask "and the bearings?"
- If the answer isn't in your files, it tells you so instead of making something up
- You can choose which files a chat uses, or turn files off for a normal chat
- Pick any model you have installed. Some models can read images you paste in, and some show their reasoning before they answer
- A settings page for the assistant's instructions, how creative it is, and how many passages it reads
- Light and dark mode, keyboard shortcuts, and a layout that works on a phone

## Getting started (Windows)

You need Python 3.10 or newer, about 4 GB of free disk space and 8 GB of RAM. A graphics card helps but isn't needed. Run the commands below in PowerShell, one box at a time.

### 1. Install Ollama and the models

Download Ollama from https://ollama.com/download and install it. It runs in the background afterwards (look for the llama icon near the clock). Then download the two models DocChat uses:

```powershell
ollama pull llama3.2:3b
```

```powershell
ollama pull nomic-embed-text
```

The first one writes the answers (about 2 GB). The second one is used to search your files (about 270 MB).

If you have space, you can also add `gemma3:4b` (about 3.3 GB), which can read images, and `qwen3:4b` (about 2.5 GB), which thinks before it answers:

```powershell
ollama pull gemma3:4b
```

```powershell
ollama pull qwen3:4b
```

### 2. Get the code

Keep the folder path short, like `C:\work\doc-chat`. Very long paths cause problems on Windows.

```powershell
git clone https://github.com/Naeem5435/doc-chat.git C:\work\doc-chat
```

```powershell
cd C:\work\doc-chat
```

If you don't have git, click the green **Code** button on this page and choose **Download ZIP**. Unzip it, rename the `doc-chat-main` folder to `doc-chat`, and move it to `C:\work`.

### 3. Set up Python

```powershell
python -m venv .venv
```

```powershell
.\.venv\Scripts\Activate.ps1
```

You should now see `(.venv)` at the start of the line. If PowerShell blocks the script, run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once and try again.

```powershell
pip install -r requirements.txt
```

### 4. Check that everything is ready

```powershell
python check_setup.py
```

It checks the packages and the models, then asks the model a tiny question and shows how fast your computer runs it. The last line should say `ALL GOOD`.

### 5. Run the tests (optional)

```powershell
python -m pytest -q tests
```

You should see `28 passed`. The tests don't need Ollama.

### 6. Start the app

```powershell
python run.py
```

Your browser opens at http://127.0.0.1:8000. Leave the PowerShell window open while you use it. Press Ctrl+C in that window to stop the app.

You can also start it with `python run.py --demo` to look around without Ollama. In demo mode it only quotes your files back to you.

### 7. Try it out

1. Ask anything, for example "Explain how a Kalman filter works, with a small example".
2. Drag the three PDFs from the `eval\docs` folder onto the page.
3. Ask "How often should the pump's mechanical seal be replaced?" The answer cites page 3 of the pump manual. Click the small number to see the passage.
4. Then ask "and the motor bearings?" without mentioning the pump.
5. Ask "How much does the Falcon pump cost?" The manual doesn't say, and DocChat should tell you that.
6. Click the documents button at the top to turn files off, and ask a general question.
7. Press Stop while an answer is being written, then try Regenerate. Edit one of your questions with the pencil icon.
8. If you downloaded `gemma3:4b`, choose it from the model menu at the top, paste an image and ask about it.
9. Try dark mode, searching and pinning chats in the sidebar, and the export button at the top right.

Shortcuts: Enter sends, Shift+Enter starts a new line, Esc stops an answer, Ctrl+Shift+O opens a new chat.

### 8. Test how well it answers (optional)

Stop the app first, then run:

```powershell
python evaluate.py
```

It asks 29 questions about the test files and scores the answers. It uses its own copy of the files, so your chats aren't touched. On a laptop this takes about 20 minutes. To try a different model, add `--model qwen3:4b`.

### 9. Add your own files

Drag them into the app, or add a whole folder at once:

```powershell
python ingest.py D:\path\to\folder
```

Everything is saved in `data\docchat.db`. Delete that file if you want to start fresh.

## If something goes wrong

| What you see | What to do |
|---|---|
| Yellow bar: "Ollama isn't running" | Start Ollama from the Start menu, then click "check again" |
| Yellow bar: "A model is missing" | Run the `ollama pull ...` command it shows, then reload the page |
| `check_setup.py` says MISSING | Check that `(.venv)` is showing, then run `pip install -r requirements.txt` again |
| "Address already in use" | DocChat is already running. Close it, or use `python run.py --port 8001` |
| A PDF says "no text found" | It's a scanned image. DocChat needs PDFs where you can select the text |
| Answers are slow | Normal on a laptop without a graphics card. Close other big programs, or use the smaller `llama3.2:1b` model |
| Ollama stops while using images | Image models need a lot of memory. Close other programs and use one model at a time |
| The page looks broken after an update | Press Ctrl+F5 |

## How it finds answers in your files

1. Each page is split into short overlapping pieces of about 220 words. A piece never spans two pages, so every citation points to one page.
2. Each piece is turned into a vector with `nomic-embed-text` and saved in a small SQLite database.
3. When you ask something, DocChat searches two ways: by meaning (comparing vectors) and by exact words (BM25). It merges both lists. Word search is good at part numbers and names, and meaning search catches questions worded differently from the text.
4. The five best pieces go to the chat model, numbered. The model is told to answer only from them, cite them like [1], and say "I couldn't find this in your documents." when they don't contain the answer.

## Results

Tested with `llama3.2:3b` and `nomic-embed-text` on a laptop with a Ryzen 5 7430U, 8 GB of RAM and no graphics card. The test set is 29 questions about three documents in `eval/docs`: a pump manual, a lab safety policy and notes on Kalman filters. 23 questions have an answer on a known page, and 6 can't be answered from the documents.

| | |
|---|---|
| Search finds the right page | 100% |
| Answer contains the right facts | 96% |
| Answer cites the right page | 74% |
| Says "not in your documents" for the 6 unanswerable questions | 6 of 6 |
| Typical time per answer | 22 seconds |
| Speed | about 7 tokens a second |

| Code answer in dark mode | Asking about an image |
|---|---|
| ![](docs/screenshots/code-answer-dark.png) | ![](docs/screenshots/image-question.png) |

## Project layout

```
run.py                starts the app
docchat/
  server.py           web server and streaming (FastAPI)
  engine.py           one chat turn: understand follow-ups, search, answer, save, name the chat
  search.py           word search, meaning search and merging the two
  rag.py              prompts, citations and "not found" answers
  store.py            saves chats, files and settings (SQLite)
  llm.py              talks to Ollama, plus the demo model
  parsers.py          reads PDF, Word, text and Markdown files
  chunking.py         splits pages into pieces
static/               the web page (plain JavaScript)
check_setup.py        checks that everything is installed
ingest.py             adds a whole folder of files
evaluate.py           the 29-question test
eval/                 test documents and questions
tests/                28 automatic tests
```

## License

MIT
