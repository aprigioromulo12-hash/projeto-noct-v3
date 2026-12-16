#!/usr/bin/env bash
set -euo pipefail

# Projeto Noct - Motor LLM Local (llama.cpp llama-server)
# Habilita tool calling via --jinja e expõe endpoint OpenAI-compatible:
# http://127.0.0.1:8080/v1/chat/completions

LLAMA_BIN="${LLAMA_SERVER_BIN:-llama-server}"
MODEL_SPEC="${NOCT_MODEL_HF:-Qwen/Qwen2.5-1.5B-Instruct-GGUF:Q4_K_M}"
HOST="${LLAMA_HOST:-127.0.0.1}"
PORT="${LLAMA_PORT:-8080}"
CTX_SIZE="${LLAMA_CTX_SIZE:-4096}"
GPU_LAYERS="${LLAMA_NGL:-99}"

echo "[noct] Iniciando llama-server em ${HOST}:${PORT} com modelo ${MODEL_SPEC}..."

exec "${LLAMA_BIN}" \
  -hf "${MODEL_SPEC}" \
  --jinja \
  --ctx-size "${CTX_SIZE}" \
  --host "${HOST}" \
  --port "${PORT}" \
  --n-gpu-layers "${GPU_LAYERS}" \
  --flash-attn \
  --parallel 2
