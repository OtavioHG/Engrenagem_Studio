# Codex — autenticação e conectividade na Fase 03.3

## Resultado e decisão

A CLI instalada (`codex-cli 0.172.0`) respondeu `Logged in using ChatGPT` e código 0 em `codex login status`, sem rede nem variáveis de chave de API. Uma segunda verificação com Bubblewrap sem rede, HOME vazio e apenas o arquivo de autenticação montado diretamente para leitura pela própria CLI também retornou esse status. Não se leu, copiou, exportou ou exibiu o conteúdo do arquivo; a autenticação do Hermes não foi usada. Isso comprova que a CLI reconhece a sessão, não que a sessão esteja válida no servidor com o modelo e a cota necessários. O host completou handshake TLS 1.3 com verificação do nome `chatgpt.com`; não houve pedido HTTP a esse destino, envio de credenciais ou inferência nesse teste. Evidência sanitizada: `evidence/genesis-fase03.3-codex-login.txt`.

O código oficial da tag `rust-v0.172.0` distingue o backend Codex para login ChatGPT do endpoint público de API. `exec --ephemeral --json --output-schema` é o caminho oficial não interativo; não encaminhar o login ChatGPT para a Responses API nem interceptar ou extrair seus tokens. Recomenda-se esse caminho oficial para **um ensaio supervisionado**, não uso indefinido ou CI com sessão pessoal. A documentação recomenda chave de API para automações programáticas como CI/CD.[1][2][3][4]

A pré-validação de `exec` nativo com o perfil reconhecido e rede inteiramente bloqueada não chegou a rodar: o controle do terminal expirou sem aprovação. O status autenticado local não substitui esse teste. `IPAddressDeny=any` no serviço de usuário não bloqueou um controle negativo de loopback, portanto não serve como prova de egress seletivo nesta máquina. Não reexecutar a ação que expirou sem nova decisão, nem trocar por um comando equivalente. Nenhuma inferência foi executada. Caminho antigo com API desabilitado no script; nenhum provedor foi trocado.

## O que falhou na ponte

1. A sonda registrou conexão AF_UNIX aceita, seguida de EOF sem POST. O relé falhou ao criar uma thread adicional sob o confinamento original; não se atribui o erro à autenticação ou à rede pública. O relé foi mantido em um único fluxo de encaminhamento com `select`, sem aumentar a cota de tarefas.
2. O POST então chegou ao servidor local. A CLI acrescentou contexto próprio, inclusive uma mensagem com papel `user` anterior ao pedido sintético; o filtro original exigia uma única mensagem desse papel. O teste agora vincula estritamente a **última** mensagem do usuário ao texto sintético e ao modelo previsto. A ponte não encaminha nenhuma mensagem e recusa deliberadamente a requisição com HTTP 403. A CLI real devolveu `turn.failed` e código 1, como esperado para esse preflight; o supervisor confirmou `pedido_validado` e zero chamadas externas. Veja `evidence/genesis-fase03.3-codex-ponte-anterior.txt`, `evidence/genesis-fase03.3-codex-ponte-offline.txt` e `evidence/genesis-fase03.3-codex-ponte-corrigida.txt`.
3. A ponte sem rede serve como diagnóstico de handoff. Ela **não é necessária ao Codex nativo**. Um controle de egress independente ainda pode ser necessário para o laboratório, mas não deve reescrever pedidos autenticados, terminar o TLS do provedor, copiar tokens ou substituir regras do provedor.

## Comparação

| Critério | Codex CLI nativa com login ChatGPT | Responses API com chave dedicada |
|---|---|---|
| Segurança | A CLI oficial usa a sessão sem entregar o segredo ao Studio. Perfil reconhecido em sandbox somente leitura; atualização automática de credenciais pode falhar ali. `read-only` limita escritas, não garante ausência de ferramentas ou egress. | A chave é um segredo adicional. Permite enviar apenas o corpo aceito, sem ferramentas e com `max_output_tokens`; prefira escopo dedicado e destino fixo. Não reutilizar OAuth do Codex.[2][4][5] |
| Custos | Usa franquia do plano quando disponível; dependendo da conta pode consumir créditos ou gerar cobrança por uso. Não se verificaram saldo, modelo habilitado ou cobrança adicional da conta. | Cobrança separada por tokens no projeto OpenAI. O modelo `gpt-5.3-codex` do protótipo pago está em descontinuação, com desligamento anunciado para 1º de abril de 2027; não é a escolha para uma nova integração.[2][5][6][7] |
| Desempenho | Inicializa a CLI e o agente, pode incluir instruções adicionais e abrir mais de uma requisição em um turno. | Uma chamada direta para esta tarefa reduz componentes locais; não houve medição comparativa de latência ou uso real. |
| Compatibilidade | JSONL e esquema verificados na ajuda 0.172.0. Catálogo embarcado inclui `gpt-6-luna`; direito de uso remoto não verificado. | Contrato HTTP independente da versão da CLI; requer modelo disponível para a conta e suporte ao esquema.[1][5] |
| Manutenção | Menor para ensaio único; o supervisor precisa validar eventos, cancelamento, versionamento e recibos. | Controle direto de corpo/tokens; exige credencial dedicada, política de faturamento e cliente HTTP. Uma ponte customizada além da API aumenta a manutenção. |

## Reprodução offline

Use um binário local revisado, sem montar perfil autenticado. A sonda valida o SHA-256 do binário, restringe a entrada a uma fixture e usa uma ponte Unix em sandbox sem rede. O resultado indica se a CLI atingiu a ponte local.

```sh
python3 -B -m scripts.validar_codex_033 --preflight --binario "$CODEX_BIN"
```

A proposta histórica de ensaio externo exigia autorização específica, orçamento verificado e restrição de egress. A operação de uso pago permanece desabilitada no código.

Destino pretendido: backend oficial Codex em `chatgpt.com` via TLS. Dados: pedido e esquema acima, contexto implícito do cliente, modelo, metadados e autenticação oficial, sem código ou documentos privados. Não se aceita login/refresh ou outro host não autorizado como parte implícita do teste. Resultado esperado: `{"mensagem":"OK","resultado":42}`. Limites locais: 32 tarefas e 512 MiB no escopo, TERM aos 35 s e KILL após 4 s se necessário. Para cancelar manualmente, parar a unidade transitória exata `genesis-codex-${lab##*.}.scope`. Não há garantia de cancelamento no servidor nem retry pelo Studio. Exemplo ilustrativo: 1.024 tokens de entrada sem cache e 128 de saída equivalem a 0,00416 crédito na tarifa padrão publicada para GPT-6 Luna, se a conta estiver em cobrança por créditos; não é teto, cota confirmada nem autorização de cobrança.[6]

## Sources

[1] https://learn.chatgpt.com/docs/non-interactive-mode — Execução não interativa oficial.
[2] https://learn.chatgpt.com/docs/auth — Modos de autenticação e cobrança.
[3] https://raw.githubusercontent.com/openai/codex/rust-v0.172.0/codex-rs/exec/src/cli.rs — Flags na tag instalada.
[4] https://raw.githubusercontent.com/openai/codex/rust-v0.172.0/codex-rs/model-provider-info/src/lib.rs — Seleção de backend por modo de autenticação na tag instalada.
[5] https://developers.openai.com/api/docs/models/gpt-5.3-codex — Contrato e descontinuação do modelo do protótipo.
[6] https://learn.chatgpt.com/docs/pricing — Franquia, créditos e tarifação padrão.
[7] https://developers.openai.com/api/docs/deprecations?site_locale=en — Cronograma de desligamento da API.
