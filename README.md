# full-train worker

## Start or resume

```sh
git clone --branch worker/full-train-delivery --single-branch https://github.com/msoroco/world-model-spec-worker.git scenario-worker-full-train
cd scenario-worker-full-train
scripts/run-worker.sh
```

For an existing checkout, stop the agent and timer, preserve local changes, pull this update, and run the same script. The background publisher does not pull code. Read AGENT_PROMPT.md and CURRENT_TASK.md. Install runtime/requirements-cpu.txt in .venv-cpu and run runtime.py preflight.

Current tasks: three tested fallbacks per capture case, eligible replacement cells, the explicit short parking exception, and complete generated GPU instructions. After passing an assignment strict gate, run `.venv-cpu/bin/python worker_check.py --build-queue --assignment ID` and publish the package. Current runnable readiness comes from generated queue.checked_assignments and queue.cases, not raw package status counts.
