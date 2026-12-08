# Genesis — Fase 07 · Unified System Integration

Estado: **TESTED no escopo local Linux/Chromium**, encerrado em 8 de dezembro de 2026. A demonstração original completou 7/7 etapas após a aprovação explícita do operador, confirmada no SQLite descartável. A revisão independente consolidada não encontrou bloqueadores. Externo: **BLOCKED** para inferência; fila **DISABLED** para Codex, Claude Code e Hermes. Fase 08 não iniciada. Sem alteração ou migração do banco principal, publicação, instalação ou uso de credenciais.

## Matriz da integração e auditoria

| Núcleo | Contrato e estado real | Limite observado |
|---|---|---|
| Genesis Core | CLI/HTTP → configuração e sessões SQLite. Projetos com UUID; estado e evento compartilham a transação; cursor de auditoria. | Evento não é fila nem entrega distribuída. Loopback para um operador, não ACL multiusuário. |
| Agent Intelligence | Engenharia encaminha apenas contagens/metadados do plano; criação não aprova. Worker textual concluiu após checkpoint explícito. | A política da fila não é o modo visual. Não há inferência, execução arbitrária ou envio de contexto. |
| Context Intelligence | Indexação da raiz cadastrada, geração, cotas e pesquisa; Engenharia vincula geração, caminho e linha. | Reindexar não invalida automaticamente uma contextualização histórica vinculada ao plano. |
| Memory & Knowledge | Notas confirmadas são recuperadas por projeto e referenciadas por ID/versão, sem copiar corpo para o registro de contexto. | Sem sincronização externa ou ingestão de instruções como autoridade. |
| Software Engineering | Requisito/classificação → plano/DAG/revisão por digest → contextualização → patch por digest → árvore virtual → evolução. | CLI faz autoria e aprovações. Nenhuma escrita na raiz cadastrada, commit ou merge. |
| Design & Creative | 12 vistas HTTP e editor SVG nativo. JSON de diagrama compartilhado com Engenharia. Nova versão do diagrama invalida o aceite anterior. | Design abre a arquitetura; não oferece prototipagem em Stitch/Miro. Rascunho do editor não é durável em recarga. |
| Quality & Security | Observação por método fixo, relatório declarado e atestação humana declarada. Validação vinculada à árvore; replay por recibo sem reteste. | Sintaxe não é comportamento; relatório externo/declarado não dá crédito automático. |
| Tool Intelligence | Catálogo e avaliações escopados, recomendação sem imputar notas, consulta via Qualidade. Laboratório de ordenação aprovado e executado isoladamente. | Registro informativo, sem instalação ou atualização automática; carga do Studio medida separadamente da receita fixa. |

Ver [diagrama atualizado](../ARCHITECTURE.md) e [guia de operação, migração, compatibilidade e distribuição](../docs/FASE-07-OPERACAO.md).

Demonstrado: a consulta de Qualidade não retornava `atestacao` apesar de a revisão manual existir no SQLite. O teste de integração falhou antes do reparo; a lista agora inclui `atestacao` mantendo os contratos dos registros anteriores. O histórico distingue os quatro tipos, não apresenta revisão como teste automático e não certifica a árvore corrente. O teste cruza os motores, confirma isolamento entre dois projetos, e reimporta apenas o envelope de diagrama (não é importação completa de workspace). O motor mantém bloqueios de versão, digest e aprovação. A corrida controlada de dois migradores de Engenharia publicou um evento só.

Dependências: análise AST dos imports relativos dos 36 módulos Python encontrou 139 arestas de nível superior e nenhum ciclo nesse nível. Com imports internos são 146 arestas e um componente circular lógico entre `engineering_cycle`, `engineering_build` e `engineering_quality`; a ligação de `state()` para `aggregate()` é tardia. Os testes importam e executam esse caminho; é risco de manutenção, não falha de inicialização demonstrada. Preferência visual e modo do motor são persistências deliberadamente distintas. Sessão, catálogo/fontes e algumas composições atravessam mais de uma leitura; atualizações concorrentes podem produzir estados de instantes diferentes. Isso não constitui caso de perda de dados reproduzido. Cadastro/arquivo de projeto, aprovação de jobs e configuração de novos motores são da CLI, não botões prometidos na interface. Listas sem virtualização geral e operações de concorrência em grande escala não foram validadas. Nenhuma reconstrução de arquitetura.

## Projeto demonstrativo e evidência

Saldo de estoque: requisito funcional `R1` (subtrair saída da entrada, ambas inteiras), classificação D, mapa de três nós e tarefa `T1`. O TIE registrou evidência declarada de adequação, não desempenho, e retornou `inconclusivo`; a receita usou a biblioteca padrão. A memória confirmou a decisão e o índice recuperou `README.md` na geração 1. O agente determinístico `inventario-local` concluiu, após aprovação, uma contagem de metadados, em uma tentativa e com zero tokens de modelo. O patch criou `app.py` e `test_app.py` em snapshot exportado fora da raiz cadastrada. Os testes reais `test_entrada_e_saida` (7 − 3 = 4) e `test_saida_sem_estoque` (0 − 2 = −2) passaram no Python 3.14.9. A fixture integrada anterior também percorreu 7/7 etapas com revisão simulada deliberadamente e cobriu exportação, importação declarativa de diagrama e leitura pelo Studio; sua revisão não foi usada como aceite humano.

Reprodução: `PYTHONPATH=tests python3 -B -W error::ResourceWarning -m unittest test_unified -v` (dois casos de integração distintos dos dois testes do saldo). Para uma nova demonstração, siga o [passo a passo](../docs/FASE-07-OPERACAO.md). Na retomada foi usado o workspace privado original, sem refazer a demonstração. Bancos e snapshot exportado permanecem fora do repositório; o [aceite consolidado](../evidence/README.md) preserva o diff completo, a saída original dos testes e os registros do aceite sem depender da disponibilidade do workspace.

## Interface e usabilidade

| Área | Caminho exercitado / limite |
|---|---|
| Central de projetos | Trilha e seleção real; criação pela CLI. |
| Planejamento | Requisito e guia presentes; alternância Amador → Profissional com Aprendiz independente, persistida após recarga. |
| Arquitetura | SVG, três nós, arrasto, undo/redo, histórico, salvar e recarregar; versão 2 e revisão pendente confirmadas no SQLite. |
| Desenvolvimento | Área visitada; fonte é snapshot virtual, não explorador de arquivos do SO. |
| Agentes | Cancelamento real confirmado no SQLite; em leitura não se oferece edição. |
| Memória e Contexto | Vistas visitadas; pesquisa da paleta retorna registro real; o teste de integração recupera memória e índice. |
| TIE | Catálogo consultado (fixture explicitada); avaliação real exercitada no teste Python. |
| Qualidade | Área visitada; teste Python cobre histórico observado, declarado, atestado e validação. |
| Design | Área visitada, editor acessível pela arquitetura; provedores de prototipagem explicitamente indisponíveis. |
| Extensões | Área visitada; registro declarativo, sem execução. |
| Configurações | Tema e painel persistem, modos não alteram registros do projeto; edição/reconciliação têm autorizações distintas. |

Chromium 156.0.8078.80, CDP, namespace com somente loopback, chave efêmera pelo stdin. 12 áreas, 0 erros JS, 0 origens externas observadas no alvo. Teclado: Tab, link de salto, Ctrl+K, Escape e foco; árvore de acessibilidade consultada. Testes de esquema, importação, exportação e editor: 12/12 no Node. Capturas reais: [Central 1440](../evidence/README.md), [Central 390](../evidence/README.md), [Arquitetura 1440](../evidence/README.md). Na Central estreita os comandos se reorganizam e as etapas descem por rolagem; edição móvel e leitores de tela não foram ensaiados. Contraste Hardlight: 6 pares opacos amostrados, mínimo de texto 5,93:1, mínimo de foco 9,71:1. Não é certificação de acessibilidade, contraste global, estudo com novos usuários nem teste exaustivo de controles. Um primeiro cadastro ainda requer CLI.

## Desempenho local

Probe em Linux 7.3.6-arch1-1, x86-64/ext4, Ryzen 3 2200G, 4 CPUs acessíveis, ~24 GiB RAM, Python 3.14.10/SQLite 3.54.1. Use `/usr/bin/python3 -B -m benchmarks.phase07`. Três amostras por carga, área descartável nova, sem esvaziar caches do SO. `perf_counter_ns` (parede), `process_time_ns` (CPU), `wait4` por processo CLI, `ru_maxrss` no harness. Abertura do servidor é bind + checagem SQLite, não inclui importar Python/JS no navegador; CLI fria é novo processo, não cache frio do SO. Não são números de produção.

| Operação (mediana, ms) | 40 arquivos / 32 notas / 3 projetos | 800 arquivos / 500 notas / 100 projetos |
|---|---:|---:|
| Indexação inicial (parede / CPU) | 94,019 / 85,032 | 1.403,423 / 1.370,699 |
| Reindexar sem mudança (parede) | 5,601 | 53,967 |
| Pesquisa na memória | 1,226 | 1,539 |
| Listar projetos pelo adaptador | 0,700 | 0,882 |
| Abertura de servidor (processo já iniciado) | 1,206 | 0,961 |
| Listar pela CLI em novo processo (parede / CPU) | 271,891 / 268,428 | 241,173 / 238,877 |
| RSS pico mediano da CLI (KiB) | 35.296 | 42.336 |

RSS máximo do harness 42.336 KiB. O maior custo entre as operações medidas de backend foi a indexação inicial da carga maior. Não foram demonstradas meta excedida, regressão de desempenho ou necessidade de otimizar nesta fase. Uma amostra Chromium: Central pronta em 214 ms pelo harness, heap JS 955.540 bytes, `TaskDuration` 0,141885 s, RSS somado 1.359.080 KiB para 13 processos. Este total inclui páginas e processos auxiliares e pode contar memória compartilhada mais de uma vez. O editor foi exercitado quanto a operações, mas não foi obtida distribuição de latências de edição ou de renderização de diagramas grandes.

Controle TIE `ordenacao-v1`: 5 amostras, 4.096 entradas, semente 42, execução aprovada em sandbox Linux/Bubblewrap sem egress; mediana `list.sort` 491.945 ns, `sorted` 507.125 ns. Não alarga as conclusões para uso geral. Dados brutos sem logs privados: [JSONL](../evidence/README.md).

## Segurança, conectores e pendências

Revisão defensiva focal, não uma auditoria de segurança abrangente. Testes existentes e integrados cobrem autorização na sessão, conflito de versão, fronteiras de projeto, recusa de caminho, cancelamento, publicações atômicas, limites de subprocessos fixos e recuperação de recibos. Os testes usam caminhos sintéticos e não exercitam credenciais. As superfícies tratam registros importados e texto de contexto como dados; não há dispatcher genérico, interpretação das instruções importadas, terminal, extensões executáveis ou credencial externa na UI. Não se executam arquivos importados: o harness de demonstração só executa os dois arquivos fixos após conferir os bytes. O agente processa texto fixo com cota; o TIE executa receita fixa confinada. O sistema não é sandbox genérico para código desconhecido, nem separa operadores locais que já possuem acesso ao workspace. Queda de energia, isolamento multiusuário, análise de dependências e comportamento externo não foram atestados.

| Provedor | Autenticação / custos | Disponibilidade e evidência | Rede, limites, isolamento e cancelamento pendentes |
|---|---|---|---|
| Codex | Login oficial ChatGPT usa regras do plano, créditos/franquia; chave API usa cobrança da API. Nenhuma franquia real foi verificada. | Binário localizado agora, não executado. Fase 03.3 testou reconhecimento de login em sandbox offline. | Egress por destino negado até prova, cota sem cobrança não comprovada, recibo do Studio pendente; cancelamento local não comprova cancelamento remoto. |
| Claude Code | Login nativo ou credencial API/provedor; para integração do produto, confirmar condições do provedor e faturamento do usuário. Não reusar OAuth pessoal por intermediação. | Binário localizado agora, não executado. Fase 03.3 observou ajuda/status sem login em perfil descartável. | Fixar conta/modelo/destino autorizados, limites de tokens/tempo/cobrança, isolar credenciais e provar ausência de ferramentas e egress não autorizado. Cancelamento remoto não observado. |
| Hermes | Provedor/modelo precisam ser fixados; OAuth, chave ou endpoint local conforme o provedor. Sem custo/teto/franquia confirmados. | Binário localizado agora, não executado. Fase 03.3 observou bootstrap degradado no ambiente vazio e ajuda com runtime isolado. | Comprovar partida reproduzível sem fallback, ferramentas, MCP/habilidades executáveis nem egress extra. Cancelamento remoto e contabilização não observados. |

Fontes públicas para métodos e condições, não evidência de uso: [OpenAI — Work and Codex](https://help.openai.com/en/articles/20001275-chatgpt-work-and-codex), [Anthropic — Legal and compliance](https://code.claude.com/docs/en/legal-and-compliance), [Nous — LLM and Model Providers](https://hermes-agent.nousresearch.com/docs/integrations/providers). Evidências históricas e proposta não executada: [Fase 03.3](GENESIS-ETAPA-03.3.md), [matriz anterior](../docs/COMPATIBILIDADE-CONECTORES-03.3.md). Nenhuma tarifa antiga é reapresentada como atual. A aprovação de lançamento de um conector exigiria autorização individual com entrada, destino, isolamento, limite e cancelamento; fora desta execução.

## Gates e aceite

- Regressão congelada: `candidate=$(mktemp -d "${TMPDIR:?}/genesis07.XXXXXX"); python3 -B scripts/validar_engenharia_05.py "$candidate" --unificado`. **182/182** no Python 3.14.9 (261,478 s) e **182/182** no Python 3.14.10 (264,375 s), sem pulados: mesmos nomes nos dois runtimes, 180 anteriores e dois novos. Os 62 hashes do snapshot conferem com a entrega. SHA-256 do banco antes/depois idêntico (`9396052b31d02c939dbd08d5d30d613eb9371149973c604fb0cd5839f0eb3902`). [Log com caminhos de runtime removidos](../evidence/README.md).
- Chromium: repetir os comandos de CDP em [STUDIO.md](../docs/STUDIO.md). A primeira execução do harness ampliado falhou por redeclaração de variável JS no teste (não na aplicação); escopo da expressão corrigido; execução seguinte aprovada. `node --test tests/studio_diagram.test.mjs` passou com 12 casos.
- Persistência: backup pela API SQLite, rollback transacional após falha injetada, concorrência, integridade e recusa de versão futura em cópias sintéticas; o banco principal não é destino do procedimento.
- Parecer independente `registro interno arquivado`: o resumo disponível ao revisor não sustentava `TESTED` local. Identificou quatro lacunas de evidência, sem afirmar defeito crítico: atestação humana ausente, regressão Python ainda em andamento, agente demonstrado então apenas em teste e documentação de reprodução não apresentada. Considerou coerentes o parecer inconclusivo do TIE, a ausência de crédito automático do relatório declarado e os limites dos ensaios sintéticos/Linux. Foi revisão do resumo, não do código, dos logs ou do banco; não houve reexecução pelo revisor.
- Encerramento: as quatro lacunas do parecer inicial foram supridas por evidências posteriores (aprovação humana, regressão concluída nos dois runtimes, agente local na mesma demonstração e guia de reprodução). Isso não altera retroativamente o parecer inicial. A reavaliação `registro interno arquivado` foi estática e somente leitura, com veredito **PASS, sem bloqueadores**. O revisor conferiu os 62 hashes no candidato congelado e na entrega, recalculou hashes e vínculos de Engenharia no SQLite descartável, cruzou os logs e as capturas com o candidato e revisou o guia. Não reexecutou os ensaios nem fez nova atestação. Não foram necessárias correções de código.

## Registro do encerramento local

- Projeto `6fc13d2e-791a-45bb-9a7b-3821148536a5`, árvore v1 `e06b0eecc771b629cfa65ba3ee80a477cfdbcb71ee4303475f0aa59b03a2ed59`. O operador conferiu o código, `R1` e a saída dos dois testes, aceitando expressamente o saldo negativo. A íntegra da nota consta no [aceite consolidado](../evidence/README.md), SHA-256 `d93ca2fabc43066717f2e15665bd598304c7ed0b897f6b95adef9c23dbfc1ce1`.
- `C1` passou por observação de sintaxe, sem executar o programa. `C2` passou por atestação humana da árvore, SHA-256 `1e8414b9b848aa88312436564318de57eba73bbd14302d768e3fbbc1078d5c2f`. O relatório dos dois testes é evidência declarada local, sem crédito automático. A tarefa `T1` foi confirmada como `validado_local`; Verificação e Evolução foram concluídas. Releitura em nova conexão confirmou os registros, os eventos 29–31 e 7/7 etapas no mesmo projeto.
- Banco principal: `PRAGMA integrity_check` retornou `ok` e `PRAGMA foreign_key_check` não retornou violações na checagem autorizada em modo somente leitura. SHA-256 antes/depois `9396052b31d02c939dbd08d5d30d613eb9371149973c604fb0cd5839f0eb3902`, sem arquivos auxiliares SQLite antes/depois. Sem migração ou escrita no banco principal.
- As regressões Python, o Chromium (12 áreas) e os benchmarks são evidências recuperadas da execução anterior, não reexecuções do encerramento. A suíte do editor foi reexecutada na retomada: 12/12. A recuperação foi ensaiada em cópias sintéticas; o aceite local não certifica tolerância a perda de energia, isolamento multiusuário, acessibilidade plena ou prontidão para produção.
- Não houve execução de provedores externos, publicação, início da distribuição ou da Fase 08.
