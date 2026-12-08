# Genesis — Fase 05 · Software Engineering & Quality Engine

Estado: TESTED no escopo local. A regressão consolidada passou nos dois runtimes e a revalidação estática focal não encontrou bloqueadores nos reparos revisados. Conectores da Fase 03 continuam BLOCKED para inferência e DISABLED na fila. Nenhuma migração no banco principal, inferência externa, instalação, commit, publicação ou início da Fase 06.

## Implementação local

| Entrega | Código | Escopo |
|---|---|---|
| Requisitos, classificação e planejamento | `engrenagem/engines/engineering.py` | Versões, histórias, critérios, riscos, DAG, caminho crítico, classificação D/C/B/A/S, ADRs, diagramas editáveis e exportação |
| Ciclo de engenharia | `engineering_cycle.py` | Gates reavaliados a partir das versões persistidas; revisão humana pelo hash e consulta opcional a Memory/Context |
| Construção | `engineering_build.py` | Árvore transacional, scaffold, diff interoperável, aplicação/rollback por revisão e exportação privada sem sobrescrever |
| Qualidade e evidência | `engineering_quality.py` | Compilação/contrato local sem executar projeto, atestação manual, importação declarada, recuperação por recibos e crédito vinculado ao snapshot; TIE opcional |
| Experiência e extensão | `engineering_experience.py` | Amador/Profissional e Aprendiz independente; contratos de entrada declarativos; fila local do Agent Intelligence sem aprovar |
| Uso e fluxo | `engrenagem/engineering_cli.py` e `engrenagem/__main__.py` | CLI aditiva sem migrar em importação ou consulta |

Documentação: `docs/ENGENHARIA.md`; diagrama offline: `docs/arquitetura-engenharia.html`.

## Evidências

- Candidato final: 172/172 no Python 3.14.9 (260,143 s) e 172/172 no Python 3.14.10 (257,163 s), sem testes pulados. A suíte confirmou os mesmos 172 nomes únicos nos dois runtimes: 155 preservados e 17 novos. Manifesto da cópia e da árvore de entrega conferidos. SHA-256 do banco principal, antes e depois: `9396052b31d02c939dbd08d5d30d613eb9371149973c604fb0cd5839f0eb3902`. Log: `evidence/genesis-fase05-final.txt`.
- `PYTHONPATH=tests python3 -B -W error::ResourceWarning -m unittest test_engineering -v`: 12/12 em 49,963 s. Fixtures descartáveis cobriram histórico/isolamento, ciclos, Git em modo `apply --check`, rollback com revisão, recusa de caminhos, falha transacional em gatilho SQLite, recuperação de evidência, corrupção de spool, erro de sintaxe, modo aprendiz e integrações locais.
- O teste de recuperação usa SQLite e disco reais, com falha de `INSERT` injetada por trigger; o teste de falha de materialização injeta erro de `fsync`. Nenhum destes é interrupção física de energia. O resultado compilado não foi executado.
- A revisão independente `registro interno arquivado` encontrou atestação sem digest esperado, exportação de árvore desatualizada e replay de verificações sem precedência estável. Também identificou sobreposição potencial entre exportação e raízes cadastradas e falta de referências de trechos do índice. Foram corrigidos: digest exato conferido na transação de atestação, gate comum plano–contexto–árvore, recusa de sobreposição, reservas ordenadas por critério com UUID idempotente no replay e referências de caminho/linha sem texto. Os 17 casos focais passaram em 86,324 s, incluindo tentativa pendente e replay tardio sem alterar o resultado vigente. A revalidação independente foi solicitada em `registro interno arquivado` sobre o candidato final congelado.
- As rodadas `evidence/genesis-fase05-regressao.txt` e `evidence/genesis-fase05-revalidacao.txt` falharam nos mesmos nove casos preexistentes porque o empacotador omitia dois módulos de fixtures da Fase 03.3. A causa foi reproduzida na cópia, sem ativar conectores. A lista passou a incluir apenas os dois módulos requeridos, além de fontes e testes. O pré-voo corrigido aprovou 9/9 nos dois runtimes (`evidence/genesis-fase05-preflight.txt`), com manifesto preservado e SHA-256 do banco inalterado.
- O parecer focal `registro interno arquivado` conferiu 13 hashes do manifesto final e não encontrou bloqueadores nos três reparos nem nas duas lacunas complementares. Foi uma revisão estática, sem execução da suíte. Uma interrupção anterior ao recibo exige nova verificação explícita, o diário não autentica atores e reindexar não invalida automaticamente a última contextualização registrada.
- Comando para repetir: criar uma pasta privada vazia sob `$TMPDIR` e rodar `python3 -B scripts/validar_engenharia_05.py <pasta>`. O script usa `unittest discover` com warnings e compara os 155 nomes anteriores, os dois runtimes, o manifesto do candidato e o SHA-256 do banco. A rodada integral está em `evidence/genesis-fase05-final.txt`. Use `--preflight` para verificar rapidamente os nove casos que importam fixtures, não como substituto da regressão.

## Segurança e limitações

Operador local e dono do workspace são a fronteira de confiança; digests e decisões declaradas não equivalem a autenticação multiusuário. A extensão não executa texto importado, não habilita ferramentas ou conectores e não publica no Git. A árvore virtual conscientemente limita o escopo: não edita repositórios existentes diretamente, não resolve merge nem faz commit. Testes de comportamento, cobertura, benchmarking de software arbitrário, auditoria de dependências e análise de segurança de terceiros podem ser registrados como material declarado, não automaticamente executados ou aceitos como validação. O REA é somente envelope de importação. Interface visual e prontidão de produção não foram demonstradas.
