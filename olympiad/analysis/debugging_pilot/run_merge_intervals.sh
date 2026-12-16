#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"

: "${DRIFT_OPENAI_API_KEY:?Configure DRIFT_OPENAI_API_KEY in the task environment.}"
export OPENAI_API_KEY="$DRIFT_OPENAI_API_KEY"
export PILOT_MODEL=gpt-5.4-mini-2026-03-17
export PILOT_MAX_OUTPUT_TOKENS=1000

python3 pilot.py collect --tasks merge_intervals --prefix-mode authored \
  --continuation-rounds 3 --max-calls 36 \
  --worker-command 'python3 openai_worker.py' --output results_live_merge
