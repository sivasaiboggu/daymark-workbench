# Daymark Workbench

A small team of persistent assistants that runs on your computer. Give each teammate a role and a short memory, ask for a draft, and review local notes or handoffs before they reach another teammate. No accounts, pricing tiers, subscriptions, or required remote API keys.

**Single-user local preview, not a hosted service.** Inspired by [Rakazo](https://rakazo.com/about/), built independently. Private Linux workers can operate a disposable text editor; the assistant cannot control other applications or the operator’s desktop. This is not a claim of full Rakazo parity.

![Review a proposed teammate handoff or note before it is saved](docs/workspace.png)

## Find your way around the workbench

On **Desk**, select a name in the agent roster or use **Working with** to switch conversations. **Use Worksheet** selects the no-model template and focuses your draft; it does not send anything. **Next decisions** separates proposals across the workspace from tasks waiting for the current agent.

**Tasks** puts work needing approval before running or closed work. Filter its status or open **Task history** to inspect recorded worker transitions. A visible task’s status mark draws once when a server update advances the task. Motion is skipped with reduced motion, and unchanged refreshes don’t replay it. Approvals, cancellation and results use the same local queue as before. After a keyboard decision, focus stays with the task or moves to a heading or the task filter if the row disappears, never another decision button. Open task histories stay open if you filter them out and back in during the same session. The activity timeline and all eight views work at phone widths. Motion follows your device’s reduced-motion setting; the app loads no external graphics, fonts or scripts.

These interface changes apply to this source checkout. An older Windows release does not update itself.

## Two ways to start without an API key

**Chat:** Install and start [Ollama](https://ollama.com/download). In **Setup → Download the standard local model**, confirm the approximately [398 MB Qwen2.5 0.5B download](https://ollama.com/library/qwen2.5:0.5b). The workspace asks only your local Ollama service to fetch that fixed tag. It sends no prompts or credentials. Reopening Setup shows the current download; the percentage is for the current layer. Start from **Set up or check the local model** on the Desk. Run **Check local connection**, then send a short message with **Local model**. No weights or runtime are bundled, and a custom/native model configuration is never replaced. Worksheet remains usable without installing a model.

**Private editor:** On a trusted Linux host or [your own private VM](deploy/README.md), install `xvfb`, `xauth` and `python3-tk` for the Python interpreter running Daymark. In **Tasks**, choose **Private editor · checklist** or **Private editor · sort lines**, enter one item per line, review and approve. The Tasks header reports whether the runtime or a recent worker heartbeat was detected, not whether an editor job succeeded. See **Editor setup** for the Linux requirements and a manual status check. If the worker goes away while a private operation is selected, the text stays in your draft and the task cannot be submitted until a worker is detected or you select another operation. The worker opens a real Tk editor in a new password-cookie-protected, TCP-disabled Xvfb display; it enters the supplied text, invokes the specific button, and reads the document back from the widget. The completed task offers a text file. No model, API, desktop recording, arbitrary clicks, arbitrary commands, file imports or cloud account are required. The temporary display and home directory are discarded.

This is **not** a general-purpose guest OS or separate cloud VM per request. Xvfb isolates a display, not the host kernel. Use the existing single-owner VM for machine-level separation; do not install untrusted plug-ins or run it as a shared public service. Windows without a Linux worker retains the three text jobs; it does not silently pretend to open a native editor. On Windows you can connect to the app running on your own Linux VM via the documented SSH tunnel.

## What changed in the second preview

- A worker interruption no longer means an immediate restart or a stuck job. Approved jobs wait before retrying, keep their retry schedule after a restart, and stop at their deadline or after three starts. Cancelling a job also invalidates a late worker result. The Tasks view shows when a retry is scheduled and keeps active approvals visible even when newer jobs fill the history.
- **Setup → Check local connection** reports whether the local service is reachable, whether the selected Ollama model is installed, or whether the native model files are misconfigured. The check does not generate a reply or contact OpenAI. Native “ready” checks the files; an actual chat checks inference.
- The [private Linux VM profile](deploy/README.md) starts without cloud credentials and exposes Daymark only to the VM’s loopback address. It is designed for one trusted operator over SSH, not public access or a separate computer per bot.

## Start now with Python

Requires Python **3.10 or later**. No Python packages are required for the core app.

```sh
python3 server.py
```

On Windows, use `py -3 server.py`. Open **http://127.0.0.1:4867** on the same computer. Workspace state lives in `~/.daymark-workbench/workbench.sqlite3`; the task computer uses a sibling `workbench-jobs.sqlite3`. Use `--data DIRECTORY` or `--port PORT` to choose alternatives.

1. Choose a teammate or create one with a role. Save any memory you want that teammate to use.
2. **Local model** is the default. Install [Ollama](https://ollama.com/download), run `ollama pull qwen2.5:0.5b`, and keep Ollama running. An initial model download requires internet; ordinary local chat needs no account or billed model service. Local compute, storage and power are yours. This small baseline trades quality for lighter hardware; set `DAYMARK_LOCAL_MODEL` to a different locally installed tag for stronger responses.
3. To try the workspace **without downloading any model**, explicitly select **Worksheet**. It turns entered lines into a checklist using local rules. It does not call or imitate an LLM.
4. Save a proposal, see exactly what is being saved or handed off, then approve or decline it. Scheduled routines create review requests; they do not silently approve work or spend cloud credit.

## Optional: bring your OpenAI API key

Configure the trusted server environment, not the browser, with `OPENAI_API_KEY` and `OPENAI_MODEL` (an ID available to your API project), then restart. Select OpenAI in the chat menu and consent to the specific send. That sends the selected teammate's role, saved memory, the six most recent messages in that bot's thread (bounded excerpts), and the current prompt to OpenAI. Other teammates' threads are not sent. The app requests no response storage; this is not a promise of zero provider-side retention. Provider charges and terms apply. Local failures never automatically reroute to the cloud. The key is not returned to the UI, placed in SQLite, or committed.

## Optional: start a Docker Compose workspace

```sh
docker compose up -d --build
docker compose exec ollama ollama pull qwen2.5:0.5b
```

Open http://127.0.0.1:4867 on the host. The app port is published on loopback only; the Ollama API is not published. The named volumes hold your local database and model files. `docker compose down` stops the services without erasing volumes. Set model/provider environment values explicitly before starting if you want cloud use. Docker was not installed in the build environment, so this path is supplied but not runtime-tested.

For an existing Linux VM, use the [private, no-cloud-key profile and SSH guide](deploy/README.md) instead. No VM is included, and the Compose policy is tested separately from container runtime.

## Optional: local GGUF engine (no Ollama daemon)

The `native/` helper is an original CPU-only one-shot interface to [llama.cpp](https://github.com/ggml-org/llama.cpp). It accepts a question through standard input, never invokes a shell, and has no network tools. This adapter expects the Qwen2.5 Instruct chat template; it does not detect arbitrary model formats. A model and llama.cpp are **not** bundled. The preview was compiled with llama.cpp revision `60199339bcff9092dd7273d371b52308c85a92de` and tested with Qwen2.5-0.5B-Instruct Q4_K_M.

```sh
cmake -S native -B build -DLLAMA_CPP_SOURCE=/absolute/path/to/llama.cpp
cmake --build build --config Release --target daymark-gguf
```

Set `DAYMARK_GGUF_RUNNER` to the trusted absolute path of the built executable and `DAYMARK_GGUF_FILE` to your Qwen2.5-Instruct GGUF file, then start the server. With both set, the **Local model** choice uses the native engine instead of Ollama. A simple single-turn prompt was run with actual Qwen weights; no hosted model or API key was used. The native engine starts afresh per message; long contexts are bounded and very long turns will be refused.

## What is implemented

| Area | Current behavior |
| --- | --- |
| Teammates | Create named roles, maintain per-bot memory and separate persistent conversations. |
| Review queue | Save notes or hand off to a different teammate after one explicit approval. Rejected requests cannot run; concurrent double-approval cannot duplicate a note. |
| Routines | Create, pause, and resume fixed-interval reminders. A server tick checks roughly every three seconds. Stopping the server stops the scheduler; one catch-up request per overdue routine is created on restart, not one per missed interval. A catch-up keeps the original cadence; retrying the same pause or resume request does not change it. |
| Task computer | Submit pasted text for a brief, follow-up extraction, or a reading digest. Review before dispatch. The typed worker processes only these fixed local transforms, persists job state and records cancellation/expiry. An abandoned lease has a bounded delayed retry; restarts do not reset it. It is not a web browser or a shell. See [worker guide](typed_runner/README.md). |
| History | A local activity journal records creations and decisions, not provider credentials. It is not a tamper-resistant audit system. |
| Providers | Free local Ollama or optional native Qwen GGUF; server-side OpenAI BYOK; separate no-model worksheet command. |
| Safety boundary | All durable actions are local. The model returns plain text and cannot call tools, read system files, send email, charge a card, navigate websites, or run commands. |
| Scope | Single-owner browser app. Not a multi-tenant service; no synchronized native phone/desktop clients, OAuth connectors, team accounts, browser recording, general shell, voice meetings, or marketplace are claimed. |

## Data and operation

Keep this service on loopback on a trusted single-user computer; **do not expose it on a public interface or reverse proxy**. Host/origin checks and a custom JSON request header protect ordinary browser writes, not from other users or software already on the same machine. There is no authentication and no at-rest database encryption. Notes, memories, prompts and replies are saved locally. Back up the database with the server stopped. Nothing runs after the process exits. No analytics, remote fonts, tracking scripts or automatically downloaded models. A local Ollama download contacts its registry only when the operator explicitly starts it.

## Tests

```sh
python3 -m unittest discover -s tests -v
```

For the optional UI regression, make Playwright and its Chromium available to Node, then run `node tests/workbench_ui.cjs`. To use an existing Chromium binary set `DAYMARK_TEST_BROWSER`; set `DAYMARK_TEST_PYTHON` to override the Python executable. The test uses temporary local SQLite data, refuses external browser requests, and removes its data at exit. It checks task approval, running cancellation, focus across polling, the no-key path, local diagnostics, and 320/390-pixel layouts.

The backend suites exercise real localhost HTTP, persistence, bot-scoped context, single-use approvals, scheduled catch-up, provider payloads, local-model diagnostics, crash recovery, retry delays and failure handling. The authenticated cloud adapter is tested with fixtures; no paid API call was made. See [Ollama chat documentation](https://docs.ollama.com/api/chat) and [the OpenAI Responses API](https://platform.openai.com/docs/api-reference/responses/create). The model and inference libraries carry their own licenses.

## License

Apache-2.0. See [LICENSE](LICENSE) and [NOTICE](NOTICE). Daymark is not a Rakazo fork or an official Rakazo edition.

To run the editor separately from Daymark, see the [no-network private worker profile](deploy/README.md#optional-a-private-editor-worker-on-your-own-linux-vm). The new profile shares only the job queue, not model files or conversation history.
