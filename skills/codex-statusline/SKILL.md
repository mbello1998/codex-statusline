---
name: codex-statusline
description: Instala, ajusta ou diagnostica o rodapé personalizado do Codex CLI com barras de contexto e limites, tempo da sessão e estimativa do cache de prompt em minutos. Use quando o usuário pedir esses mostradores no terminal do Codex.
---

# Status line do Codex

Use [scripts/statusline.py](scripts/statusline.py) como provedor MCP stdio. O script usa a biblioteca padrão do Python e lê o snapshot da conversa exibida e o registro JSONL local dessa conversa. Preserve o provedor atual se o usuário estiver pedindo apenas uma explicação.

## Instalar ou atualizar

1. Identifique o host do app server do Codex e confira `codex mcp list`. Reaproveite `codex-uso` se ele já apontar para o script desta skill. Se o nome pertencer a outro provedor, preserve o registro e escolha um nome livre.
2. Registre o script com `codex mcp add codex-uso -- python -u <caminho-absoluto-do-script>`. Use o executável Python 3 disponível no host. Se o app server usar um diretório de dados personalizado, passe o mesmo `CODEX_HOME` ao processo MCP.
3. No Codex CLI, habilite **Custom status line** em `/experimental` se o recurso ainda estiver desativado. Reinicie a TUI e selecione **Uso do Codex** em `/statusline` → **Choose a status line provider**. Se a interface pedir interação manual, indique a opção exata.
4. Confirme que aparece o rodapé com `ctx` e que alternar de conversa troca os dados exibidos. Valide a entrada de cache com um registro que tenha leitura ou gravação. Reinicie o processo MCP após atualizar o script.

## Interpretar e diagnosticar

- `ctx` mostra o uso da janela de contexto. `5h` e `7d` mostram os limites que a conta expõe e o tempo até a reposição. **Sessão** mostra a idade da conversa local.
- `cache ~17m de 30m` é a janela de referência restante desde a última leitura ou gravação registrada. O `~` distingue a estimativa do TTL real, que o snapshot não fornece. `cache sem estimativa` é esperado quando a conversa ainda não tem atividade registrada ou o JSONL não está acessível.
- Para alterar a referência, ajuste `CACHE_REFERENCE_MINUTES` no script. Mantenha o indicador de estimativa e a separação entre cache, limites da conta e cobrança.
- Se o provedor não aparecer, confira o executável e o caminho no host do app server e os avisos do Codex. `tools/list` deve anunciar `statusline` com a entrada `statusline` em `_meta.openai/ui.entrypoints`. `resources/read` deve retornar a árvore de interface como JSON.
