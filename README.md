# full-train worker

## Start the agent

```sh
git clone --branch worker/full-train-delivery --single-branch https://github.com/msoroco/world-model-spec-worker.git scenario-worker-full-train
cd scenario-worker-full-train
scripts/run-worker.sh
```

To resume an existing checkout: stop its agent and background publisher, preserve local changes, pull this branch, then run `scripts/run-worker.sh`.

The agent reads AGENT_PROMPT.md and CURRENT_TASK.md. Completed preparation stays completed. Focus on unfinished assignments; three tested fallbacks are required only for new and unfinished cases. Do not refresh old proofs just because runtime code changed. The publisher commits and pushes periodically; it does not pull updates.
