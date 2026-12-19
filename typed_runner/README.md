# The Daymark task computer

This is a real, single-operator job queue, not a browser progress animation. A Python worker reads an approved text job from SQLite, computes a new result and commits that result. It runs on the computer hosting the workspace. If you run the workspace on a private Linux VM, that VM performs the jobs even when your laptop is disconnected. It is not a remote desktop and does not provision a computer for each bot.

## Three portable jobs and two private Linux editor jobs

- **Brief** selects up to four representative sentences from supplied text. It preserves their source order and does not write a generative summary.
- **Follow-ups** extracts lines with explicit action language. It doesn't infer a deadline, assign a person or send a message.
- **Reading digest** turns up to twelve existing passages into a numbered digest.

Two additional optional jobs operate the private Tk checklist or sorting editor on a fresh Linux Xvfb display. See the root README for requirements and isolation limits. Only the fixed packaged editor process is launched.

Prompts are data. None of these jobs can run arbitrary code, make network calls, browse the web, inspect a path or open an attachment. A filename or URL in the input is just text. The model, if configured for chat, has no direct task-approval hook. An operator must inspect the actual input and select **Approve** before execution. Results stay inside this workspace.

## Durability and limits

A job starts `pending`. Approve makes it `queued`; the worker leases it, computes, and stores a `done` result. A cancel or timeout wins even if the worker later finishes. An abandoned attempt can retry 5 seconds after the first lease expires or 20 seconds after the second; the eligibility time survives a restart and cannot be brought forward by approving again. Other jobs can run while it waits. If the retry would meet or miss the deadline, or a third lease is abandoned, the job fails. A code or validation failure is not retried. Only the current attempt can commit. This is **at-least-once computation**, not a promise that a crashed job never ran twice. Built-in transforms are side-effect free, and only one result can win. Each transition records a metadata-only event. Job input and output do remain in the local DB: don't submit secrets.

An idempotency key deduplicates a single submission for its retention period. Reusing a key with different input is refused. An exact replay returns the existing private-editor job even when the worker has gone offline. New private-editor jobs still require the local editor runtime or a recent worker heartbeat. Jobs accept 12,000 characters, expire in 30 seconds to 24 hours, and default to one hour. Up to 12 active jobs per teammate and 96 per workspace are admitted. Final records age out after seven days on the next queue operation. A 2,000-record ceiling limits overall storage. These are limits for a trusted, single-operator workspace, not multi-tenant isolation.

## Running it on an existing free Linux computer

The local/default path needs no cloud account. To use your own cloud computer, install the same app on a supported Linux VM and run the workbench there using its normal launch command. Leave the application and Ollama bound to loopback. From your own device you can forward the loopback port over SSH:

```sh
ssh -N -L 127.0.0.1:4867:127.0.0.1:4867 user@your-vm
```

Then visit `http://127.0.0.1:4867` on your device. Use your own SSH user and VM hostname. Restrict SSH to the intended operator; do not open the web, database, or model ports publicly. Do not publish this single-owner workspace behind an unauthenticated reverse proxy. Keep SQLite on local persistent storage, not a shared network filesystem. Back up the private data directory while the server and workers are stopped. There is no cloud dependency, payment setup, or automatic failover.

For an eligible Oracle account, a small owner-hosted VM can fit the [Always Free allowances](https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier_topic-Always_Free_Resources.htm). The allowances belong to the tenancy, not each bot or visitor. Check the free shape, actual regional capacity, storage, IP/network allowances and remaining quota in your account before creating anything. There is no hosted free computer included here, hardware capacity guarantee, or claim that a real cloud instance was tested.

The dashboard scheduler can process jobs in the application. To run a second, supervised compute process instead, use the queue's actual database path **on the same machine** as the app:

```sh
python3 -m typed_runner --db ~/.daymark-workbench/workbench-jobs.sqlite3 --interval 3
# Process at most one already-approved item and print only its ID and status:
python3 -m typed_runner --db ~/.daymark-workbench/workbench-jobs.sqlite3 --once
```

If the workbench uses `--data DIR` or `DAYMARK_DATA`, pass `DIR/workbench-jobs.sqlite3` instead. The worker has no HTTP listener, remote command endpoint or model key. Run it as the same dedicated, unprivileged owner of the queue file. Creating a second empty database will not connect it to the workbench.

## Verify locally

```sh
python3 -m unittest discover -s tests -p 'test_typed_runner.py' -v
```

Tests exercise approval, concurrent deduplication, independent workers, stale leases, deadlines, restart recovery, durable backoff, migration of an existing queue, cancellation, ownership, size limits, retention, and the actual CLI subprocess. They use temporary databases and never access a cloud account or paid service.
