# Remote GPU runs

`tools/gpu_remote.py` runs the GPU tests, or one command, of the current build on a server with an NVIDIA GPU, over SSH.
It has not yet been run on the server from this repository.

It builds a fresh wheel, exports the locked dependencies (all extras), and sends both with `tests/`, `tools/` and
`pyproject.toml` (never `src/`). Files that git ignores are not sent; untracked files that it does not ignore are. On the
server it syncs a persistent virtual environment, installs the wheel, checks that CUDA sees a device, runs
`pytest -m gpu` (without coverage) or the command, follows the log and copies the results back.

## What you need

- Here: `uv`, `git`, `ssh` and `scp` on `PATH`.
- An SSH alias `gpu` in `~/.ssh/config` with key login. The tool never asks for a password.
- On the server: a Linux shell with `bash`, `tar` and `flock`, `uv`, and the NVIDIA driver (CUDA 13 needs 580 or newer).

The card may be shared with other work. Check that it is free before you start (`ssh gpu nvidia-smi`); the tool's lock
only keeps its own runs apart.

## Start

```bash
uv run python tools/gpu_remote.py                                   # pytest -m gpu; also: make gpu-remote
uv run python tools/gpu_remote.py -- -m "gpu and not slow" -x       # arguments after -- go to pytest
# a command instead of pytest
uv run python tools/gpu_remote.py --command 'python -c "import crypto_quant; print(crypto_quant.__version__)"'
```

A command runs with `bash -c` in the run folder; write its outputs under `results/`.

## Main options

| Option | Effect |
| --- | --- |
| `--host NAME` | SSH host or alias (default `gpu`) |
| `--python X.Y` | Python of the remote environment (default 3.13) |
| `--remote-dir DIR` | Base folder on the server, relative to the home folder (default `crypto-quant-gpu`) |
| `--root DIR` | Checkout to build and send, such as a worktree |
| `--include PATH` | One more path to send; repeatable |
| `--wheel FILE` | Send this wheel instead of building one |
| `--timeout SECONDS` | How long to follow the run (default 4 h); the run itself is not stopped |
| `--keep N` | Runs kept on the server (default 10); a run still going is never removed |
| `--pause-service NAME` | Stop this systemd unit, if active, during the run and start it again. Needs a `sudoers` rule, which the tool prints. The command or tests then stop at `--timeout` |
| `-v` | Log every local command |

## Results and attaching again

Each run has a name (date, time, commit). `run.log`, `exit_code` and `results/` (with `junit.xml` for pytest) come back to
`build/gpu-runs/<run>/`. On the server the run stays in `crypto-quant-gpu/runs/<run>/`.

The run goes on if the connection drops, at the local timeout or after Ctrl-C. Follow it again with the same `--host`,
`--remote-dir` and `--root`:

```bash
uv run python tools/gpu_remote.py --attach RUN
```

## Exit codes

The code of pytest (0 passed, 1 failed, 5 nothing collected) or of the command. The tool's own codes:

| Code | Meaning |
| --- | --- |
| 21 | Local build or export failed |
| 22 | Transfer or SSH failed |
| 23 | Remote setup failed (environment, install, no CUDA device); see `run.log` |
| 24 | Run lost: the process is gone without an exit code, or the server is out of reach |
| 25 | Timeout: the local wait, or the remote limit of a `--pause-service` run |
| 26 | The service could not be paused and nothing ran (a 26 without that message in `run.log` is the command's own) |
| 130 | Interrupted here; the remote run goes on |
| 143 | Terminated by SIGTERM |
