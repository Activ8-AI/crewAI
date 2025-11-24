#!/usr/bin/env bash
set -euo pipefail

if [[ $# -lt 1 ]]; then
  echo "Usage: ./run_and_log.sh stacks/<stack>.yaml [persona] [role] [payload]" >&2
  exit 1
fi

STACK_FILE="$1"
PERSONA="${2:-kim}"
ROLE="${3:-advisor}"
PAYLOAD="${4:-{}}"

STACKS_DIR="$(dirname "${STACK_FILE}")"
TIMESTAMP="$(date -u +%Y-%m-%d/%H%M%S)"
RUN_DIR="PreservationVault/runs/${TIMESTAMP}"
mkdir -p "${RUN_DIR}/outputs"

PYTHON_BIN="${PYTHON_BIN:-python3}"

"${PYTHON_BIN}" codex_relay.py \
  --persona "${PERSONA}" \
  --role "${ROLE}" \
  --payload "${PAYLOAD}" \
  --stacks-dir "${STACKS_DIR}" \
  --stack-file "${STACK_FILE}" \
  --run-dir "${RUN_DIR}" \
  --config-dir "config" \
  > "${RUN_DIR}/relay.json"

"${PYTHON_BIN}" codex_logger.py --run-dir "${RUN_DIR}" --record-env

cp codex_evaluation.json "${RUN_DIR}/evaluation.json"

git -C PreservationVault add .
git -C PreservationVault commit -m "Run ${TIMESTAMP}" || true
