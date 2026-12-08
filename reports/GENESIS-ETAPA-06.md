# Genesis — Fase 06 · Design Studio & Visual Workspace

Estado: TESTED no escopo local Linux/Chromium, com dados sintéticos. Regressão do candidato final aprovada nos dois ambientes Python e última correção aceita em revisão independente focal. A Fase 07 não foi iniciada.

## Escopo entregue neste candidato

- Interface nativa local em `engrenagem/studio_assets`, com 12 áreas, sessão privada, temas, abas, menu recolhível, painel de atividade, foco e paleta. O editor SVG é carregado sob demanda. Não há CDN nem dependência de frontend instalada.
- Adaptador HTTP explícito em `engrenagem/studio.py` e `engrenagem/studio_data.py`: leitura por padrão; edição/cancelamento e reconciliação global têm autorizações distintas. Nenhuma rota para comandos, ferramentas genéricas, migração, publicação, execução de agente ou inferência.
- Editor da arquitetura do plano com nós, conexões, propriedades, arrasto, zoom, undo/redo, importação JSON e exportação JSON/Mermaid. O fluxo calculado e as importações declaradas são consultáveis. A gravação por versão e SHA-256 invalida o aceite anterior; o rascunho não é registro durável.
- Provedores externos permanecem BLOCKED para inferência e DISABLED na fila. Cancelamento e recuperação usam os motores existentes — a interface não lança workers. Terminal, agrupamento persistente, execução de extensões e implementação REA ficam fora desta fatia.
- Documentação: `docs/STUDIO.md`, `docs/STUDIO.en.md` e `docs/arquitetura-studio.md`. Comparação tecnológica e suas limitações: `docs/adr/studio-local.md` e `evidence/genesis-fase06-tie.json`. O TIE registrou 10 candidatos; nenhuma nota de desempenho foi imputada a opções não medidas.

## Evidência do candidato final

- `evidence/genesis-fase06-final.txt`: 180/180 no Python 3.14.9 (352,953 s) e 180/180 no Python 3.14.10 (379,652 s), sem pulados. Os 172 nomes do baseline foram preservados, com 8 casos novos. Os 60 hashes do manifesto conferem com a árvore de entrega.
- `PYTHONPATH=tests python3 -B -W error::ResourceWarning -m unittest test_studio -q`: 7 aprovados após os reparos. Inclui proteção da raiz oficial antes de abrir SQLite, isolamento de permissões, colisões de versão/base, paginação/cancelamento e recuperação sem relançamento.
- `node --test tests/studio_diagram.test.mjs`: 12 aprovados, sem pulados.
- Browser local Chromium 156.0.8078.80, sem Playwright e sem download. Automação por pipes CDP em namespace somente loopback, perfil e SQLite descartáveis. Visitou as 12 áreas, verificou tecla Tab e link de salto, Ctrl+K/Escape, pesquisa de registros, tema e painel persistentes, arrasto e undo/redo, gravação e recarga, cancelamento, leitura sem edição, histórico e árvore de acessibilidade. Zero erros JS e zero origens externas observadas no alvo. O SQLite confirmou a versão 2, revisão pendente e cancelamento.
- Capturas reais e sintéticas: `evidence/studio-06/central-1440.png`, `central-390.png` e `arquitetura-1440.png` no mesmo diretório. Todos os pares opacos amostrados passaram em Hardlight; a menor razão de texto da amostra foi 5,93:1. Consulte `docs/STUDIO.md` para reprodução.
- Rodada final: 359 ms da navegação até conteúdo verificado pelo harness (inclui a sondagem); 956.080 bytes de heap JS e 0,259747 s de tarefas do renderer registrados pelo CDP. A soma de RSS do Chromium foi 1.379.192 KiB para 13 processos; inclui processos auxiliares, perfis e páginas vazias e conta páginas compartilhadas mais de uma vez. Não mede memória incremental do aplicativo, não prova baixo consumo nem representa distribuição de latência. Não há comparação de produtos em condições equivalentes.
- SHA-256 do banco principal antes/depois dos ensaios: `9396052b31d02c939dbd08d5d30d613eb9371149973c604fb0cd5839f0eb3902`. Nenhuma migração do banco principal, inferência externa ou publicação.

## Limites de validação

Testes de teclado, árvore de acessibilidade, pares de contraste e ausência de overflow a 390 px são evidências parciais, não conformidade integral nem teste com leitor de tela. Listas usam cotas/paginação onde indicadas; não há virtualização geral. O servidor HTTP é um serviço local para um operador; não há autorização multiusuário, segurança de produção ou compatibilidade comprovada com outros motores de navegador.

## Revisão independente e reparos

A primeira regressão aprovou 176 casos nos dois runtimes, mas retornou código 1 no gate de entrega: os 58 arquivos do snapshot ainda coincidiam com seu manifesto, enquanto 11 arquivos da árvore de trabalho já haviam recebido reparos. O SHA-256 do banco permaneceu igual. Essa rodada não qualifica o candidato atual.

`registro interno arquivado` apontou bloqueadores no início do servidor, no replay do TIE e no editor. O Studio passou a recusar a raiz oficial antes de abrir SQLite, o replay passou a validar o relatório contra o plano e deixou recibos incompatíveis para triagem, e o rascunho aplicado passou a sobreviver à navegação interna por projeto. O SVG responsivo em leitura e o salto para o conteúdo da área atual foram exercitados no Chromium. O retorno de cancelamento distingue tarefa e processo, a paginação expõe tarefas/arquivos além da primeira página, o módulo só é anunciado como pronto após conferência de esquema e a opção Aprendiz passou a solicitar conteúdo local sem alterar o modo persistido pela CLI.

`registro interno arquivado` conferiu 60 hashes do candidato anterior e aprovou as correções na proteção da raiz, na autorização de recuperação e no rascunho aplicado. Apontou um bloqueador residual no TIE: recibos contraditórios `saida_invalida` com saída diferente de zero ou `sandbox_ou_worker_falhou` com saída zero. O teste reproduziu o problema antes da correção. Depois, ambos os recibos foram preservados como inválidos, sem evento de conclusão nem liberação da vaga. A suíte TIE (23 casos) passou no Python 3.14.9; o teste regressivo e o teste de replay válido passaram no Python 3.14.10. `registro interno arquivado` revalida esse reparo.

A regressão integral foi aprovada com `python3 -B scripts/validar_engenharia_05.py <snapshot-privado-em-TMPDIR> --studio`; `evidence/genesis-fase06-final.txt` identifica a rodada e os hashes das fontes. O E2E foi repetido no candidato final e passou nas 12 áreas, incluindo retorno a um rascunho pelo histórico, conceitos de Aprendiz, cancelamento e navegador estreito em leitura. A edição móvel não foi demonstrada. Texto de propriedades só entra no rascunho ao aplicar o formulário; alterações não aplicadas ou recarga não têm recuperação durável.

O parecer focal `registro interno arquivado` conferiu os hashes de `tie_lab.py` e `test_tie.py` e aceitou o fechamento do achado residual. Não encontrou incompatibilidade no fluxo Linux normal. Ressalva não reproduzida: se o runtime entregar `platform.machine()` fora do contrato (vazio, não imprimível ou acima de 128 caracteres), um recibo de sucesso pode exigir triagem sem liberar a vaga. A revisão é estática; a regressão integral permanece uma condição separada.

A rodada intermediária (`evidence/genesis-fase06-regressao.txt`) também aprovou todos os casos do seu snapshot: 180 por runtime, com 172 preservados e 8 novos. O gate de entrega recusou a rodada porque `tie_lab.py` e `test_tie.py` já continham a última correção na árvore de trabalho. Os 60 hashes do snapshot e o SHA-256 do banco principal permaneceram intactos. Para o fechamento, vale somente o manifesto da rodada final.
