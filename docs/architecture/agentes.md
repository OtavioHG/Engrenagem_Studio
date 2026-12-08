# Contrato local da Fase 03

O adaptador recebe `(tipo, texto, prazo_ms)` e devolve resultado estruturado ou código de falha. A primeira implementação é `local-texto`: subprocesso empacotado, determinístico, com operações de contagem e normalização. Não chama um modelo. `hermes`, `codex`, `claude-code`, `openai-api` e `modelo-local` podem ser registrados e diagnosticados; execução e autenticação estão desabilitadas. Detecção do executável não equivale a uma integração.

Os exemplos assumem `AREA` como diretório isolado, `PROJETO` como ID cadastrado nesse espaço e `TAREFA` como ID retornado pelo enfileiramento. A partir da raiz:

    python3 -B -m engrenagem --workspace "$AREA" init
    python3 -B -m engrenagem --workspace "$AREA" agentes migrar
    python3 -B -m engrenagem --workspace "$AREA" agentes registrar texto-local local-texto contagem
    printf '%s' 'texto de exemplo' | python3 -B -m engrenagem --workspace "$AREA" agentes enfileirar "$PROJETO" contagem
    python3 -B -m engrenagem --workspace "$AREA" agentes inspecionar "$PROJETO" "$TAREFA"
    python3 -B -m engrenagem --workspace "$AREA" agentes aprovar "$PROJETO" "$TAREFA"
    python3 -B -m engrenagem --workspace "$AREA" agentes executar "$PROJETO"
    python3 -B -m engrenagem --workspace "$AREA" agentes tarefas "$PROJETO"

O executor reivindica um lote de até quatro tarefas prontas. Uma dependência declarada em `--depende` precisa ser anterior e do mesmo projeto; o lote não inclui sucessores cujo requisito ainda está em execução. Chame `executar` de novo para próximos lotes ou retentativas. Não há daemon. `cancelar` invalida a publicação de resultado; se o worker já iniciou, ele pode rodar até sair pelo seu prazo. A concessão expirada pode ser retomada e é registrada sem prometer execução exatamente uma vez. Ações de ciclo da fila e decisões têm trilha SQLite. Uma revisão manual declarada pode ser registrada com `revisar` passando o parecer por stdin; isso não autentica a independência do revisor.

Em `listar`, continue com `--apos` usando o último ID. Em `tarefas` e `revisoes`, use o último `cursor` numérico. `inspecionar` exibe texto de entrada da tarefa apenas no projeto indicado; não compartilhe sua saída com terceiros. O início do subprocesso fixo é serializado com revogações pela transação SQLite; não é mantido lock durante o processamento. As concessões usam relógio de boot do Linux e não são reaproveitadas entre boots. O esquema preliminar (apenas exercitado em bancos descartáveis) não é convertido automaticamente.

`politica PROJETO NIVEL MODO` persiste preferências e as registra nas decisões futuras. Os quatro níveis e três modos não mudam permissões, não dispensam aprovação nem habilitam agentes remotos. A escolha é de um agente, por capacidade, disponibilidade, especialidade e resultados observados no projeto. Complexidade declarada é evidência de decisão, não previsão de capacidade de um modelo. `agentes contexto PROJETO CONSULTA` lê trechos e notas confirmadas da Fase 02 para prévia local; não injeta conteúdo automaticamente. O limite é em bytes do texto (não tokens de modelo).

`agentes migrar` é aditiva e transacional no mesmo banco, mas explicitamente invocada. Não roda por `init`. Prepare backup consistente antes de usar com dados existentes. Os eventos não incluem conteúdo ou saída. A interface não usa credenciais. O backend local não interpreta texto como código, shell, ferramentas ou prompt.
