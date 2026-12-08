# Prévia — ensaios externos (não autorizados)

`python3 -B -m engrenagem agentes plano-provedor hermes`, o mesmo com `codex` e com `claude-code`: prévias locais, somente descoberta no PATH, sem autenticação, login, inferência ou alteração do banco. Os três binários foram encontrados; isso não valida o provedor. O motor não despacha tarefas a esses adaptadores.

| Adaptador | Comando candidato após autorização | Destino e potencial custo |
|---|---|---|
| Hermes | `hermes chat --oneshot --query-file <arquivo-sintetico> --max-turns 1` | Endpoint e modelo devem ser fixados no perfil descartável e confirmados antes do envio. Uma rodada não limita tokens ou faturamento. |
| Codex | `codex exec --ephemeral --sandbox read-only --json -` | OpenAI/Codex por padrão pretendido; confirmar endpoint, identidade de billing e modelo fixo. Pode consumir quota ou créditos/tokens; `read-only` não restringe o que pode ser lido nem garante teto. Executar a partir de Git vazio descartável. |
| Claude Code | `claude --print --no-session-persistence --tools '' --output-format json --max-turns 1 --max-budget-usd <teto-aprovado>` | Anthropic no perfil pretendido; confirmar endpoint, modelo e conta. O teto do cliente é estimativo e pode divergir da cobrança. |

Entrada única: `Responda somente com OK.`; Hermes lê o conteúdo de um único arquivo sintético, Codex e Claude o recebem pela entrada padrão. Aprovar também o contexto implícito real: prompt de sistema, modelo, metadados do cliente e dados de autenticação enviados apenas no canal TLS de autenticação autorizado, nunca no prompt. Nenhuma montagem do projeto, spool, SQLite, repositórios existentes ou perfil pessoal; nada de MCP, plugins, shell, ferramentas ou hooks habilitados no ensaio. Os comandos acima não, por si sós, estabelecem essa fronteira. Não usar bypass de aprovação; verificar confinamento de filesystem e egress antes do teste real. Usar configuração autenticada descartável autorizada separadamente, sem copiar segredos para logs.

Antes de solicitar execução: apresentar argv final expandido, perfil e modelo fixos, hosts de egress allowlisted (incluindo auth/telemetria se imprescindível), mounts e permissões exatos, limite de tempo, tarifas consultadas para a conta, estimativa com input implícito, teto externo aplicável e regra de interrupção. Limitar a uma tentativa e parar após resposta/erro; fechar CLI não confirma encerramento remoto nem impede cobrança. Sem destino, tarifa e teto confirmados, custo permanece desconhecido; sem autorização, nenhum comando de inferência pode ser executado.

Referências oficiais: [Hermes](https://hermes-agent.nousresearch.com/docs/reference/cli-commands), [OpenAI Codex](https://developers.openai.com/codex/cli/reference), [Anthropic Claude Code](https://code.claude.com/docs/en/cli-reference).
