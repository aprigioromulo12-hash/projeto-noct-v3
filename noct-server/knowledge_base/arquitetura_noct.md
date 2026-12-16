# Projeto-sistema Noct — Especificação Interna

## Topologia de Rede Local
- Motor LLM (`llama-server`): `127.0.0.1:8080` com `--jinja --ctx-size 4096` e modelo `Qwen/Qwen2.5-1.5B-Instruct-GGUF:Q4_K_M`.
- Orquestrador FastAPI: `0.0.0.0:8000` expondo `POST /api/agent` na rede local Wi-Fi.
- Cliente Android: `com.faixa.luna0048` (minSdk 26, targetSdk 35, arm64-v8a, JVM 17) com `usesCleartextTraffic="true"` para tráfego HTTP LAN e motor offline `dev.ffmpegkit-maintained:llama-android:0.1.1`.

## Política Anti-Alucinação
- Toda URL proveniente de `web_search` passa por requisição `HTTP HEAD` (aceitando status `200-399`) antes de entrar no contexto do LLM.
- Caso um link validado previamente passe a retornar `404`, `web_fetch` consulta o cache local em disco como fallback.
- O `local_rag` opera exclusivamente sobre o diretório privado `./knowledge_base`, sem contaminação da web aberta.
