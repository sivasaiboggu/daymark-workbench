# Daymark on a private VM

Use a **single-user Linux VM you control**. Daymark has no sign-in and the
database is not encrypted by the app. Any other user or trusted host administrator
who can access the VM could access the workspace. This setup is **not** a public
service, public demo, or shared account.

Use a supported Docker Engine **28 or later**, the Docker Compose plugin, and SSH,
with standard Docker bridge networking (no direct routing to containers).
[Older Docker versions could expose a localhost-published port to the local network](https://docs.docker.com/engine/network/port-publishing/).
At your cloud firewall, allow SSH only from your trusted source or private network;
do not add inbound rules for ports 4867 or 11434. Don't set up a web reverse proxy,
public tunnel, or public domain for this workspace.

## 1. Start the workspace

Run these commands from the checkout on the VM:

```sh
docker compose -f deploy/compose.private.yaml config --quiet
docker compose -f deploy/compose.private.yaml up --build --detach --wait app
docker compose -f deploy/compose.private.yaml ps
```

This stack is separate from the development Compose project. The app runs as an
unprivileged user with a read-only root filesystem; its named volume stores both
SQLite databases. The only host port is `127.0.0.1:4867`. The stack never reads
OpenAI keys or model IDs from your shell or .env file. There is no cloud model
fallback.

The app starts without a model service. Pick **Worksheet** for a no-model
checklist; it does not call an LLM. This still requires downloading the Python
container image at first build.

## 2. Open it from your own computer

In a terminal on your computer, substitute your VM's actual SSH account and
address. Use your SSH key and verify the host identity as usual:

```sh
ssh -N -T -o ExitOnForwardFailure=yes -L 127.0.0.1:4867:127.0.0.1:4867 ubuntu@VM_ADDRESS
```

Keep the SSH session open and visit **http://127.0.0.1:4867** on your computer
(not the VM's public IP). Daymark checks the local host and port, so keep the
local tunnel endpoint at port 4867. If it is already in use, close the existing
local service or use it instead of exposing the VM. Closing SSH closes your
access, not the workspace or its background routines.

## 3. Optional: add the no-key local model

```sh
docker compose -f deploy/compose.private.yaml --profile local-model up --build --detach --wait
docker compose -f deploy/compose.private.yaml exec ollama ollama pull qwen2.5:0.5b
```

Then choose **Local model** in Daymark. The service has no published port;
[Ollama cloud features](https://docs.ollama.com/faq#how-do-i-disable-ollamas-cloud-features)
are disabled. The first image and model downloads require outbound internet.
The model is deliberately small for a CPU instance with modest resources, not a
promise of a particular response speed. No hosted inference account or API key
is required. The VM's billing, storage, and egress quotas are determined by your
cloud provider and are separate from Daymark.

## Check, backup, and restart

On the VM, `docker compose -f deploy/compose.private.yaml ps` should show the app
as **healthy** and port `127.0.0.1:4867`. Check
`curl --fail --silent --show-error --output /dev/null http://127.0.0.1:4867/`;
then open the SSH tunnel, send a Worksheet message, and confirm **OpenAI** is
unavailable. If you enabled Ollama, test a separate Local model message. Logs
are available with `docker compose -f deploy/compose.private.yaml logs --tail=50 app`.
An unhealthy status is a diagnostic signal, not an automatic restart by itself.

Before updating, stop the app and copy its data to a private directory on the VM:

```sh
docker compose -f deploy/compose.private.yaml stop app
backup_dir="$(mktemp -d "$HOME/daymark-backup.XXXXXXXX")"
app_container="$(docker compose -f deploy/compose.private.yaml ps --all --quiet app)"
test -n "$backup_dir" && test -n "$app_container" &&
  docker cp "$app_container:/data/." "$backup_dir/"
docker compose -f deploy/compose.private.yaml up --detach --wait app
```

Confirm the backup includes both `workbench.sqlite3` and
`workbench-jobs.sqlite3` before relying on it. Keep an encrypted off-VM copy if
the data matters; a reclaimed or deleted free VM can lose its volume and
local backup. The containers restart when Docker restarts unless explicitly
stopped. A normal `down` (include `--profile local-model` if enabled) keeps
your volumes; do not add `--volumes` unless you intend to delete your data.

### Optional: a private editor worker on your own Linux VM

For a **new** single-owner installation, run both Compose files together:

```sh
docker compose -f deploy/compose.private.yaml -f deploy/compose.editor.yaml up -d --build
```

The separate editor container has **no network**, published ports, host display or operator home. It runs unprivileged with a read-only root, a bounded temporary display, a CPU/memory/process budget, and only the jobs volume; the main conversation database and model files are not mounted. It announces its presence to the queue every two seconds. Without a recent heartbeat (15 seconds), Daymark stops accepting new editor jobs unless a local editor runtime is available. Existing approved jobs wait for a suitable worker or expire. When connected via the existing SSH tunnel, the browser shows the two editor tasks; closing the browser does not stop the worker.

The worker can see job input and output in its own queue volume. Containers share the Linux kernel: use a dedicated VM for the outer machine boundary. No cloud account is created. Building images once requires internet; the editor container itself cannot use the network. Supported actions are writing a checklist and sorting lines in its own editor, not arbitrary host commands or arbitrary applications. This overlay intentionally locates the job database in a dedicated named volume. **Do not apply it blindly to an existing installation:** it does not migrate the previous job queue. Finish pending work, stop/back up the installation, and plan a queue migration before enabling it.
