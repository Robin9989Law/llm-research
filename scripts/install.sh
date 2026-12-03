#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
GEMINI_HOME="${GEMINI_HOME:-${HOME}/.gemini}"
PLUGIN_DST="${GEMINI_HOME}/config/plugins/llm-research"
RULES_DST_DIR="${GEMINI_HOME}/config/rules"
RULE_SRC="${REPO_ROOT}/global-rules/epistemic-discipline.md"
RULE_DST="${RULES_DST_DIR}/epistemic-discipline.md"

mkdir -p "${PLUGIN_DST}" "${RULES_DST_DIR}"

if [ "${REPO_ROOT}" != "${PLUGIN_DST}" ]; then
  rsync -a --delete --delete-excluded \
    --exclude='.git' \
    --exclude='.gitignore' \
    --exclude='__pycache__' \
    --exclude='*.pyc' \
    --exclude='.pytest_cache' \
    --exclude='.DS_Store' \
    "${REPO_ROOT}/" "${PLUGIN_DST}/"
  echo "Installed plugin to ${PLUGIN_DST}"
else
  echo "Plugin already running from ${PLUGIN_DST}"
fi

if [ -f "${RULE_DST}" ]; then
  if cmp -s "${RULE_SRC}" "${RULE_DST}"; then
    echo "Global rule already up to date: ${RULE_DST}"
  else
    BACKUP="${RULE_DST}.bak.$(date +%Y%m%d%H%M%S)"
    cp "${RULE_DST}" "${BACKUP}"
    cp "${RULE_SRC}" "${RULE_DST}"
    echo "Backed up existing rule to ${BACKUP} and updated ${RULE_DST}"
  fi
else
  cp "${RULE_SRC}" "${RULE_DST}"
  echo "Installed global rule to ${RULE_DST}"
fi

if command -v agy >/dev/null 2>&1; then
  agy plugin validate "${PLUGIN_DST}" --strict
else
  echo "Note: 'agy' CLI not found in PATH; skipped agy plugin validate."
fi
