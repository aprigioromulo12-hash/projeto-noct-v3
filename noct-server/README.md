# Projeto Noct — Servidor de Inferência e Orquestrador (Python)

## 1. Motor LLM (`llama-server`)
Inicie o `llama-server` com suporte a tool calling (`--jinja`) e contexto de 4096 tokens:

```bash
chmod +x scripts/start_llama_server.sh
./scripts/start_llama_server.sh
```

Comando direto equivalente:
```bash
llama-server \
  -hf Qwen/Qwen2.5-1.5B-Instruct-GGUF:Q4_K_M \
  --jinja \
  --ctx-size 4096 \
  --host 127.0.0.1 \
  --port 8080
```

## 2. Orquestrador FastAPI
```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

## 3. Testes Automatizados
```bash
pytest -q
```
