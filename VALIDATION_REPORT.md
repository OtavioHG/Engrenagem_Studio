# Relatório de validação

Ambiente final: Linux x86-64, ext4, AMD Ryzen 3 2200G, quatro CPUs acessíveis, Python 3.14.10, SQLite 3.54.1, Node 26.13.1, Chromium 156.0.8078.80 e Bubblewrap 0.13.1. Execuções finais feitas em sequência, exceto o paralelismo intencional exercitado por testes e benchmarks. As fixtures foram descartáveis. O E2E usou um namespace com apenas loopback.

| Validação | Estado | Resultado observado |
|---|---|---|
| Python unitário e integração | PASS | 184 casos em 193,343 s, sem falhas ou skips. `python3 -B -W error::ResourceWarning -m unittest discover -s tests -v`. |
| CLI, SQLite, agentes e recuperação | PASS | Incluídos nos 184. Inicialização concorrente, rollback, recuperação após interrupção, cancelamento, replay e restauração. |
| Conhecimento, engenharia e TIE | PASS | Incluídos nos 184. FTS5 e fallback, árvore virtual, integração do ciclo, importação e laboratório fixo. |
| Segurança e conectores sintéticos | PASS | Incluídos nos 184. Validação de origem/host/chave, acesso a caminhos, cotas, contratos HTTP e gate Codex. O harness de pré-voo repetiu nove casos em cópia privada no mesmo runtime. |
| Codex pré-voo real offline | PASS | Binário pinado apresentou uma conexão Unix e a ponte validou o POST de fixture. A ponte devolveu HTTP 403 de propósito e a CLI saiu com 1. Zero chamadas externas. |
| Studio e Node | PASS | Os 12 casos do editor passaram com `node --test tests/studio_diagram.test.mjs`. A avaliação complementar HTTP e TIE também passou. |
| Chromium E2E | PASS | 12 áreas, desktop de 1440 px e central a 390 px, três capturas, zero erros JavaScript e zero origens externas observadas. Gravação v2 no SQLite, revisão invalidada e cancelamento confirmado. |
| Smoke CLI e backup restaurado | PASS | `python3 -B -m scripts.validar_genesis` validou inicialização, eventos e restauração íntegra. |
| SQLite DELETE e WAL | PASS | `python3 -B -m scripts.validar_wal` executou cinco cenários. Leitura WAL pode criar sidecars. Conteúdo principal preservado nas fixtures. |
| Banco local original | PASS | SHA-256 conferido antes/depois. Sem migração aplicada. |
| Scanner especializado | BLOCKED | Gitleaks e TruffleHog indisponíveis. Busca local direcionada e revisão dos achados executadas. |
| GitHub Actions e badge | BLOCKED | YAML analisado localmente. A execução hospedada depende da publicação autorizada. |
| Inferência externa/API paga e MCP ao vivo | BLOCKED | Execução externa fora da autorização. Contratos e pré-voo offline constam acima. |
| Desktop nativo, GPU e carga de produção | NOT APPLICABLE | Este candidato é um Studio web local em CPU. A suíte usa dados fictícios. |
| Outros sistemas, navegadores e auditoria ampla de acessibilidade | BLOCKED | Matriz ampliada fora da evidência disponível nesta operação. |

Tentativas diagnósticas iniciais falharam devido ao mapeamento de proprietários do sandbox e ao uso de um caminho oculto para fixtures indexadas. A suíte final respeitou a política de propriedade do host e usou caminho temporário compatível. Os controles de segurança foram mantidos.

## Benchmarks

Os três comandos, caminhos temporários e dependências estão no [guia de instalação](docs/INSTALL.md). Tempos abaixo são medianas de parede em milissegundos, exceto quando indicado. Medições locais incluem a sobrecarga indicada em cada fase.

### Fase 02 · PASS

240 arquivos sintéticos e três repetições por modo. Indexação e busca medidas pela CLI.

| Modo | Índice inicial | Sem mudanças | Atualização incremental | Busca |
|---|---:|---:|---:|---:|
| FTS5 | 575,204 | 179,502 | 190,347 | 175,563 |
| Textual | 510,324 | 203,126 | 188,420 | 230,372 |

### Fase 03 · PASS

Quatro tarefas de contagem de 400 palavras, três repetições por configuração.

| Configuração | Tempo total mediano | CPU CLI mediana | Pico RSS CLI mediano |
|---|---:|---:|---:|
| Quatro invocações, largura 1 | 852,284 ms | 859,159 ms | 32.748 KiB |
| Uma invocação, largura 4 | 404,854 ms | 425,304 ms | 34.336 KiB |

A comparação inclui o número de startups da CLI e o paralelismo. Ela não isola o ganho do escalonador.

### Fase 07 · PASS

Três repetições para cada carga. Medições do backend e da CLI.

| Arquivos / projetos / notas | Índice inicial | Sem mudanças | Busca na memória | Listar projetos | Iniciar servidor | CLI fria |
|---|---:|---:|---:|---:|---:|---:|
| 40 / 3 / 32 | 68,683 | 4,420 | 0,950 | 0,610 | 0,876 | 173,750 |
| 800 / 100 / 500 | 1.313,528 | 42,629 | 1,302 | 0,720 | 0,757 | 177,528 |

TIE `ordenacao-v1` concluiu cinco amostras de 4.096 itens com semente 42, zero erros e medianas de 401.284 ns para `list.sort` e 405.375 ns para `sorted`. Os binários e a receita foram pinados pelo laboratório. No E2E, a central ficou pronta em uma amostra de 1.939 ms. O RSS somado dos 13 processos do Chromium foi 1.329.236 KiB e pode contar memória compartilhada mais de uma vez.

## Revalidação da preparação para publicação

A revalidação ocorreu no mesmo Linux x86-64 com Python 3.14.10, SQLite 3.54.1, Node 26.13.1 e Chromium 156.0.8078.80. As mudanças desta operação foram de licença, documentação e apresentação.

| Ensaio | Estado | Resultado |
|---|---|---|
| Python | PASS | 184 casos em 205,612 s, sem falhas ou skips. |
| Node | PASS | 12 casos do editor, sem falhas ou skips. |
| Smoke da CLI | PASS | Inicialização e cópia SQLite restaurada em workspace descartável. |
| Fixture REA v1 pela CLI | PASS | Registro declarativo persistido com `executado: false` e `autorizado: false`. |
| Chromium, primeira tentativa | FAIL | A sessão DevTools encerrou durante a execução. |
| Chromium, nova tentativa em namespace loopback | PASS | 12 áreas, 3 capturas de fixture, zero erros JavaScript e zero origens externas. Persistência de versão e cancelamento confirmados. |
| Testes de histórico Git e revisão local de segredos | PASS | Todos os objetos da branch de referência e da árvore preparada foram examinados. O metadado pessoal herdado motivou a criação do snapshot independente. |
| Gitleaks e TruffleHog | BLOCKED | Binários indisponíveis. Auditoria por objetos e padrões locais executada. |
| CI hospedada e validação externa | BLOCKED | Branch de release ainda não publicada. Inferência e MCP ao vivo permaneceram fora dos testes. |

As medições de benchmark acima são da consolidação e foram preservadas como linha de base. O escopo de execução e a decisão sobre o histórico constam no [plano de publicação](GITHUB_RELEASE_PLAN.md).

## Snapshot independente

Em Linux com Python 3.14.10, SQLite 3.54.1 e Node 26.13.1, passaram os 184 testes Python em 272,748 s, os 12 casos JavaScript e o smoke da CLI com restauração de SQLite. O workflow teve os dois SHAs conferidos nas tags oficiais. O Python 3.14.10 constava no manifesto de Ubuntu 24.04 x64 na preparação do snapshot.

O primeiro GitHub Actions executou a suíte Python em runner Ubuntu 24.04 sem Bubblewrap. Quatro testes dependentes do laboratório falharam na criação do plano e seis declararam a ausência da ferramenta. A correção aplica aos dez testes o mesmo pré-requisito do laboratório local, `/usr/bin/bwrap`. O ambiente local com Bubblewrap continua a executar os casos completos.
