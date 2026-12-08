# Operação Genesis — Fase 03.2: Durable Execution Recovery

Estado: TESTED em Linux/ext4 para o worker local. Dois pareceres encontraram bloqueadores em candidatos anteriores; a revalidação estática independente aprovou as três correções do último candidato no escopo revisado. Banco principal não migrado. Fase 04 não iniciada.

## Implementação

- `engrenagem/engines/recovery_journal.py`: um arquivo local versionado por saída confirmada, escrito antes de tentar o SQLite. Conteúdo canônico e limitado; `0600` dentro de `0700`, sincronização de arquivo e diretórios, `rename` atômico, concorrência com `flock`, referência por digest sem caminho externo.
- `engrenagem/engines/agents.py`, `agent_schema.py`, `core/storage.py` e `agent_cli.py`: recibo aditivo e replay sem lançar worker; commit atômico de saída, auditoria e decisão da tarefa; limpeza posterior idempotente; regras de cancelamento, autorização e validade da saída. Tratamento de `SQLITE_READONLY_ROLLBACK` no caminho de conclusão/replay para permitir recuperação nativa e validação de esquema.
- `tests/test_agent_recovery.py`: 22 novos ensaios. O teste de contenção persistente em `tests/test_agent_hardening.py` mantém as quatro tentativas e lançamento único; a expectativa final foi atualizada pois a nova função recupera a confirmação após o lock. O teste anterior de retenção sem prova continua inalterado.

## Evidências

`python3 -B -W error::ResourceWarning -m unittest discover -s tests -v` e `/usr/bin/python3 -B -W error::ResourceWarning -m unittest discover -s tests -v`: **113 aprovados em cada ambiente** (91 anteriores + 22 novos, com nomes conferidos). Python 3.14.9/SQLite 3.53.1 e Python 3.14.10/SQLite 3.54.1. Logs e hashes do candidato: `../evidence/genesis-fase03.2-revalidacao.txt`. As rodadas anteriores permanecem em `../evidence/genesis-fase03.2-testes.txt` e `../evidence/genesis-fase03.2-pos-revisao.txt`.

| Falha | Injeção e observação |
|---|---|
| SQLite bloqueado além de todas as retentativas | `BEGIN IMMEDIATE` real; fechamento observado, nenhuma execução repetida, resultado e saída recuperados após destravar. Regressão da 03.1 cobre também lock de leitura que falha no commit. |
| Interrupção do supervisor e retomada | `SIGKILL` real após sincronização do spool; processo CLI distinto recupera resultado de normalização. Mudança de boot simulada separadamente, com e sem diário durável. |
| Falha de gravação e ENOSPC | `ENOSPC` injetado antes de publicar e no `fsync` do arquivo. Registro parcial retido, nenhuma falsa confirmação e nenhuma partida automática de execução ambígua no boot seguinte. |
| Falha durante replay | Trigger SQLite aborta transação: sem recibo, evento ou resultado parcial. `SIGKILL` real com cache spill, rollback journal ainda presente; reconhecimento de `SQLITE_READONLY_ROLLBACK`, replay verificado, dados de spill restaurados e `integrity_check=ok`. |
| Falha após commit + duplicatas | Erro injetado na remoção; recibo confirmado reaplicado como no-op, uma saída e um resultado. |
| Cancelamento/revogação | Operações reais via CLI com saída pendente, inclusive revogar e reabilitar antes da reconciliação; resultado não publicado. A suíte anterior cobre cancelamento durante o worker. |
| Corrupção | Alteração de código no registro sem atualizar o digest; arquivo preservado, execução não concluída, novas concessões bloqueadas. |
| Concorrência | Quatro subprocessos reais sincronizados em barreira e dois reconciliadores concorrentes. Quatro saídas/recibos, quatro resultados, nenhuma repetição. |

SHA-256 de `data/studio.sqlite3` antes/depois: `9396052b31d02c939dbd08d5d30d613eb9371149973c604fb0cd5839f0eb3902`. Foram usados workspaces descartáveis. Não houve reboot físico, queda de energia, enchimento do disco ou migração de produção.

## Primeiro parecer independente

O parecer confirmou a janela entre autorização e escrita no pipe, a fronteira incompleta de ownership do SQLite, o bloqueio por rollback quente, a falta de sincronização da publicação inicial do banco, timestamp tardio, resposta de outro tipo deixando a saída sem confirmação reaplicável e falta de recuperação explícita para concessão arquivada sem diário. O candidato corrigido serializa cada escrita não bloqueante com autorização e revogação, verifica a cadeia de diretórios e arquivos SQLite, sincroniza `data` e workspace, captura a saída no transporte com prazo absoluto e valida o resultado por operação. `agentes reconciliar` trata também concessões expiradas sem diário, sem liberar worker não confirmado no mesmo boot. O ensaio com SIGKILL e rollback quente já foi incorporado durante a primeira revisão. O novo candidato também mantém modo restrito no arquivo de saída com umask restritiva. Não confundir esse reteste local com aprovação independente do candidato corrigido.

## Segundo parecer independente

Três achados reproduzidos em fixtures em estado anterior à correção. Fechar o inode no preflight soltava o lock POSIX de outra conexão local — confirmado por terceiro processo que conseguia `BEGIN IMMEDIATE`. A leitura limitada do cabeçalho agora ocorre em subprocesso isolado, e o concorrente recebe `SQLITE_BUSY`; o ensaio com rollback quente real também passou. `Settings.load` agora recusa `config/` ou `studio.toml` graváveis por terceiros antes de selecionar banco e spool. A abertura do spool retoma com `0700` um diretório do operador criado com permissões mais restritas e abandonado antes do ajuste (estado intermediário simulado), mas recusa modos que deem acesso adicional. Os três ensaios passaram nos dois runtimes. Sugestão não impeditiva: falha na triagem de concessões depois dos commits de replay ainda pode suprimir os contadores da CLI; esses commits não são desfeitos, e auditoria/recibos podem ser consultados após recuperar o banco.

## Entregáveis e gate

- Garantias e procedimento: `../docs/RECUPERACAO-OPERACIONAL.md`; diagrama offline: `../docs/recuperacao-estados.html`.
- Segurança: `GENESIS-ETAPA-03.2-SEGURANCA.md`.
- Hermes, Codex e Claude Code: prévias verificadas sem execução de provedor. Comandos, dados, permissões e custos potenciais em `../docs/PLANO-CONNECTORES-03.2.md`. Inferência, isolamento e cobrança são NOT RUN. Não usar as prévias como aprovação.
- Não se garante execução exatamente uma vez. Sem prova durável, não se recupera resultado por suposição. Não houve bloqueador no escopo da revalidação focal; a Fase 04 não foi iniciada nesta entrega.

## Revalidação independente

O parecer focal conferiu os quatro SHA-256 do material revisado e não encontrou bloqueadores nas três correções: a leitura isolada do cabeçalho preserva locks POSIX do supervisor; a configuração é verificada antes de selecionar banco/spool; e a retomada do spool com permissão restritiva funciona sob a fronteira de confiança documentada. Parecer estático, sem testes ou abertura de banco pelo revisor; a suíte dinâmica do mesmo candidato foi executada separadamente. Riscos residuais: a inicialização de um workspace novo ainda pode exigir intervenção se `data/` ficar em modo `000` após interrupção entre `mkdir` e `chmod` sob umask `0777`; a CLI ainda pode omitir contadores de commits anteriores se a triagem posterior falhar. Esses cenários não invalidam o replay em um workspace já inicializado, nem constituem aprovação de produção.
