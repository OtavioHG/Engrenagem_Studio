# Operação Genesis — relatório da primeira etapa

Workspace: checkout local da Operação Genesis.

Discovery: VALIDATED. Core 0.1.0: TESTED em Linux/ext4. A revisão independente encontrou dois bloqueadores no SQLite no primeiro candidato; as correções foram verificadas localmente. Fases 02–08 não iniciadas. Não é um release de produção.

## Entregas

- Especificação original preservada em `MASTER_PROMPT.md`; metadados de retomada em `PROJECT_STATE.md`, `NEXT_ACTIONS.md`, `ROADMAP.md`, `DECISIONS.md`, `KNOWN_ISSUES.md`, `TOOL_REGISTRY.md` e `VALIDATION.md`.
- Implementação em `engrenagem/__main__.py` e `engrenagem/core/`; configuração em `config/studio.toml`; testes `tests/test_cli.py` e ensaio reproduzível `scripts/validar_genesis.py`.
- Operação, arquitetura e decisões em `docs/`, `ARCHITECTURE.md`, `CHANGELOG.md` e `README.md`. Git local em `main`, sem estágio, commit, push ou remoto configurado pelo Genesis. Os logs brutos foram mantidos fora do índice.

## Evidências e falhas

Consulte `../evidence/genesis-discovery.md` para inventário, versões e comparação MCP. Consulte `../evidence/genesis-validation.txt` para comandos e saída real dos gates Linux. O ensaio usa processos separados e recupera projeto, módulo e eventos a partir de um backup SQLite em área descartável.

O ciclo RED/GREEN identificou as capacidades faltantes antes de implementá-las. O gate estrito também revelou conexões de teste não encerradas: `with sqlite3.connect(...)` controla a transação, mas não fecha a conexão; os testes agora usam `closing`. A ausência de aviso é conferida no gate final.

## Correções após a revisão independente

1. `init` e `diagnostico` só informam `pronto` quando as definições das três tabelas conferem com o esquema versionado. Reproduzimos antes da correção a aceitação do banco com tabela ausente e de tabela com chave incorreta.
2. `init` consulta bancos existentes em somente leitura. Não adota SQLite vazio nem inicializa sobre arquivos auxiliares órfãos. Para banco novo, fecha o SQLite temporário e publica atomicamente sem substituir um destino existente. O teste exercitou oito inicializações concorrentes.

Revalidação: 23 testes sem `ResourceWarning` e ensaio de backup/restauração passaram em Python 3.14.9/SQLite 3.53.1 e Python 3.14.10/SQLite 3.54.1. `data/studio.sqlite3` foi inicializado no workspace real, com três tabelas vazias e `integrity_check: ok`. O registro `../evidence/genesis-revisao-sqlite.txt` contém a execução real. A revisão independente original reprovou o candidato anterior; este relatório não atribui aprovação independente às correções.

`AGENTS.md` permanece BLOCKED: a confirmação da ferramenta expirou. `docs/OPERACAO.md` é um guia manual. Figma, Semgrep e Hugging Face são opcionais, com bloqueios descritos em Discovery. Não se declarou benchmark, sandbox, ACL, plugins executáveis ou aprovação individual de ferramentas MCP.

## Próxima etapa

Autorizar a gravação protegida quando disponível. Avançar para uma fatia de Memory & Context em dados sintéticos; antes de liberar executores, validar isolamento e política de autorização. Consulte `../NEXT_ACTIONS.md`.

## Complemento — WAL em bancos descartáveis

O ensaio autorizado em 5 de dezembro de 2026 confirmou a ressalva da revisão estática: `diagnostico` e `init` sobre um banco existente em WAL criaram `-wal` e `-shm`, sem mudar o SHA-256 do arquivo principal da fixture. O controle no modo DELETE não criou auxiliares. Oito leitores concorrentes passaram; quatro leitores simultâneos com um escritor aberto não viram a gravação não confirmada. As duas versões locais do SQLite reproduziram os resultados, e os 23 testes do Core passaram em cada ambiente. O SHA-256 do banco principal do Studio foi conferido antes e depois e não mudou; o ensaio não abriu o banco do Hermes. Comando: `python3 -B -W error::ResourceWarning scripts/validar_wal.py`. Saída: `../evidence/genesis-wal.txt`.

Escopo: Linux/ext4 em diretórios graváveis, sem teste de falha elétrica, filesystem remoto ou diretório não gravável. WAL não foi ativado no banco do Studio nem no padrão do produto. Apenas os bancos temporários foram alterados.
