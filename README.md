# Status line do Codex

Um rodapé para o Codex CLI que reúne contexto, limites de uso, cache de prompt e informações da conversa.

![Recorte do rodapé do Codex com barras de contexto e uso e o cache estimado em minutos](assets/mostradores.png)

| Mostrador | O que você lê |
| --- | --- |
| `ctx` | Quanto da janela de contexto está em uso, em porcentagem e tokens. |
| `5h` e `7d` | Percentual consumido em cada janela disponível e quanto falta para a reposição. |
| `cache` | Minutos estimados restantes na janela de referência do cache. |
| Identificação | Modelo em uso, pasta, branch Git quando disponível e idade da sessão. |

As barras de uso ficam verdes até 69%, amarelas entre 70% e 89% e vermelhas a partir de 90%. A largura disponível no terminal determina quanto do rodapé cabe na tela.

## Indicador de cache

`cache ~17m de 30m` significa que passaram cerca de 13 minutos desde a última leitura ou gravação de cache registrada nessa conversa, dentro de uma janela de referência de 30 minutos. O número fica verde enquanto restam mais de 20% da janela, amarelo na parte final e vermelho quando a estimativa chega a zero.

O script procura a atividade mais recente nos registros locais da conversa. Sem um evento acessível no trecho consultado, o rodapé mostra `cache sem estimativa`. O Codex fornece métricas de tokens, e o prazo real de expiração fica a cargo do serviço. Assim, o `~` marca uma estimativa local. O valor de referência pode ser alterado em `CACHE_REFERENCE_MINUTES` no script. [Protocolo do Codex](https://github.com/openai/codex/blob/main/codex-rs/app-server-protocol/schema/json/v2/ThreadTokenUsageUpdatedNotification.json) · [Cache de prompt da OpenAI](https://developers.openai.com/api/docs/guides/prompt-caching)

## Requisitos

- Codex CLI com suporte ao provedor personalizado em `/statusline`.
- Python 3.9 ou mais recente no host do app server. O script usa a biblioteca padrão.
- Git para clonar o repositório e exibir a branch. A branch é opcional no rodapé.

## Instalação

### Com a skill

Clone o repositório e copie a pasta `skills/codex-statusline` inteira para `~/.agents/skills/` para usar em todos os projetos, ou para `.agents/skills/` na raiz de um projeto. Em uma nova sessão do Codex, chame `$codex-statusline` e peça para instalar o rodapé.

### Manual

1. Clone o repositório.

   ```sh
   git clone https://github.com/mbello1998/codex-statusline.git
   ```

2. Registre o provedor usando o caminho absoluto para `skills/codex-statusline/scripts/statusline.py`.

   ```sh
   codex mcp add codex-uso -- python -u "/caminho/absoluto/codex-statusline/skills/codex-statusline/scripts/statusline.py"
   ```

   No macOS ou Linux, use `python3` se esse for o nome do seu executável. No Windows, use `python` ou o caminho absoluto do Python. Se o nome `codex-uso` já estiver ocupado, escolha outro no comando.

3. Em `/experimental`, habilite **Custom status line** se necessário e reinicie o Codex CLI.
4. Abra `/statusline`, escolha **Choose a status line provider** e selecione **Uso do Codex**.

O provedor recebe do Codex o estado da conversa que você está vendo e consulta apenas o registro local correspondente para estimar o cache. Se o app server usa um `CODEX_HOME` personalizado, configure o mesmo diretório no ambiente do provedor.

## Desinstalar

Volte ao rodapé padrão em `/statusline` e execute `codex mcp remove codex-uso` com o nome que registrou. Para remover também a skill, retire a pasta `codex-statusline` do diretório de skills em que a instalou.

## Referência

A apresentação segue a estrutura do README de [Jhonatan-de-Souza/claude-code-statusline](https://github.com/Jhonatan-de-Souza/claude-code-statusline).
