# Operação Genesis — Fase 02: Memory & Context

Estado do candidato: TESTED em Linux/ext4. A revisão independente estática não encontrou bloqueadores; os achados foram corrigidos e retestados localmente. Nenhuma migração foi aplicada ao banco principal. Checkpoint Git não criado: a autorização para execução local não foi interpretada como autorização explícita de commit.

## Entregas

- `engrenagem/engines/`: migração aditiva versionada, memória com revisões/proveniência, importação e exportação Markdown, indexação seletiva e mecanismos FTS5/textual.
- `engrenagem/knowledge_cli.py`, `engrenagem/__main__.py`: `migrar-conhecimento`, `memoria` e `contexto`; o Core e seu esquema v1 foram preservados.
- `tests/test_knowledge.py`, `tests/test_context.py`, `tests/test_knowledge_units.py`: extensão exercitada com SQLite e CLI reais em workspaces sintéticos; a sincronização do caso de corrida usa uma barreira para alinhar os leitores iniciais.
- `docs/adr/0004-memoria-contexto.md`, `docs/architecture/memory-context.md`: decisões, comandos, fronteiras e limites.
- `scripts/validar_wal.py`, `benchmarks/phase02.py`: ensaios reproduzíveis; saídas em `evidence/`.

## Testes

`python3 -B -W error::ResourceWarning -m unittest discover -s tests -v` e o mesmo comando com `/usr/bin/python3`: 45 aprovados em cada ambiente; 23 do Core, 17 cenários novos de integração, 5 testes unitários. Saída: `../evidence/genesis-fase02-testes.txt`. Inclui recusas de segredos reconhecíveis, isolamento por projeto, concorrência de revisão/migração/publicação, rollback parcial e restauração real da memória, do índice e dos eventos. No desenvolvimento, testes RED expuseram falhas de seleção de trecho, origem Markdown, política de raiz e segmentos UTF-8; os cenários foram corrigidos e reexecutados.

O ensaio autorizado de WAL executou cinco cenários em cada runtime e confirmou auxiliares mesmo em aberturas somente leitura, sem mudança do hash do arquivo principal nem leitura suja. O controle DELETE não criou auxiliares. Veja `../evidence/genesis-wal.txt` e `GENESIS-ETAPA-01.md`. Uso de WAL não foi ativado no Studio.

## Desempenho e limites

`python3 -B -W error::ResourceWarning benchmarks/phase02.py --arquivos 240 --repeticoes 3`: consulte `GENESIS-ETAPA-02-DESEMPENHO.md` para RAM, CPU, disco, tempos e metodologia. Busca vetorial, tokens reais de modelos, Obsidian instalado/vault e durabilidade após perda de energia não foram testados. Markdown foi exercitado localmente no formato de intercâmbio. A política de segredos é heurística, não DLP; não habilite agentes ou publicação com base nela. O arquivo protegido `AGENTS.md` não foi tocado.

## Revisão independente e revalidação

O parecer foi estritamente estático (sem alterar arquivos, executar testes ou abrir bancos). Identificou cinco melhorias: normalizar consultas e dados indexados; vincular cursores a projeto, pasta e geração, com tamanho aceito pela CLI; dimensionar o limite para reimportar o Markdown produzido no pior caso; ordenar sem estatísticas de outros projetos; e preservar palavras curtas nos cortes de trechos. Os casos foram reproduzidos e corrigidos; 52 testes passaram em cada runtime, sem alteração no hash do banco principal. A saída completa está em `../evidence/genesis-fase02-pos-revisao.txt`. O benchmark foi repetido no candidato corrigido. Não se atribui aprovação independente à implementação posterior às observações.
