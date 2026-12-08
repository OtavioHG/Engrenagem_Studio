# ADR — Base local do Design Studio (Fase 06)

**Estado: decisão provisória do implementador.** Começar com HTML/CSS/JS nativo no browser e backend Python stdlib em `127.0.0.1`. Usar Playwright apenas se o binding e um navegador utilizável já estiverem disponíveis localmente, sem instalação ou download. Esta avaliação não aprova uma migração, não libera a Fase 06 e não comprova a prontidão da UI.

## Contexto e comparação

A primeira fatia deve reutilizar o Core Python/SQLite, funcionar sem rede externa e não exigir um pipeline adicional de build. As opções não estão todas na mesma camada: Tauri é uma opção de empacotamento, as bibliotecas cobrem necessidades específicas, e Playwright é uma ferramenta de teste. A coluna de custo e gatilho contém considerações de arquitetura, não notas ou estimativas de desempenho.

| Candidato | Papel, custo e condição para reconsiderar | Evidência nesta rodada |
|---|---|---|
| Browser HTML/CSS/JS + Python stdlib | Base da fatia local; reaproveita o Core sem toolchain de frontend. Composição de UI e acessibilidade ficam a cargo do projeto. Se complexidade de estado ou manutenção crescer, fazer comparação no mesmo fluxo. | Spike HTTP com HTML, CSS, JS e API que lê o catálogo TIE real. Sem renderização ou execução de JS no browser. |
| Tauri / Rust / WebKitGTK | Embalagem desktop, não substituto direto do frontend. Reconsiderar com requisito de distribuição desktop e medir build, IPC e compatibilidade no alvo. [A] | `rustc`/`cargo` no PATH e `webkit2gtk-4.1` encontrado por `pkg-config` (2.54.3). Não prova toolchain completa nem build ou funcionamento do app. |
| React / TypeScript | Outra base para componentes, estado de UI e contratos tipados, com pipeline e manutenção adicionais. Comparar uma fatia equivalente se o estado ou a composição justificarem o custo. [B] | Node/npm no PATH; não houve app, build ou benchmark React/TypeScript. |
| Tailwind / shadcn / Radix / Lucide | Tailwind para estilo, shadcn para composição de componentes, Radix para primitivas de interação, Lucide para ícones. Avaliar por necessidade, contra tokens CSS, HTML semântico e SVG local; componentes não dispensam teste de teclado e foco. | Nenhum componente, bundle ou teste de acessibilidade executado. |
| React Flow | Candidato a edição interativa de nós e conexões se um quadro em React for necessário. Não resolve a mesma necessidade de diagramas declarativos. | Sem grafo implementado ou medida de interação. |
| Monaco | Candidato se houver necessidade de edição semelhante a IDE. Medir inicialização, workers e empacotamento antes de adotar. | Sem editor, build ou medição. |
| CodeMirror | Candidato a edição extensível; comparar com Monaco na mesma carga, incluindo teclado e extensões. Não inferir custo menor sem medir. | Sem editor, build ou medição. |
| Mermaid | Candidato a exibição de diagramas declarativos, não a edição de grafos. Testar política de conteúdo e representação textual acessível antes de renderizar entradas. | Sem diagrama ou medida de renderização. |
| Motion | Comparar com CSS somente se transições nativas não atenderem às interações; manter estados claros com movimento reduzido. | Sem animação e sem medida de fluidez ou consumo. |
| Playwright | Verificação E2E isolada, não dependência de execução da UI. Exige binding e browser previamente utilizáveis; não instalar nem baixar nesta fase. [C] | Ausente nas sondagens de binding Python, resolução dos pacotes Node na raiz e CLI no PATH. Firefox aparece no PATH, mas não foi lançado. **E2E não executado**; HTTP não substitui browser, navegação por teclado ou teste de temas. |

[A] [Pré-requisitos Tauri v2](https://v2.tauri.app/start/prerequisites/). [B] [Adicionar React a um projeto existente](https://react.dev/learn/add-react-to-an-existing-project). [C] [Browsers no Playwright para Python](https://playwright.dev/python/docs/browsers). Os três são metadados públicos conferidos pelo coordenador, não atestados de execução. Os outros links no catálogo são ponteiros bibliográficos não abertos nesta rodada; não houve nova consulta nem transferência de dados. Nenhuma versão de produto foi fixada pelo catálogo.

## O que foi verificado

**TIE real.** Conforme [docs/TIE.md](../TIE.md), o script inicializa o Core, cadastra um projeto sintético e migra o TIE em `TemporaryDirectory`. `ingest` importou 10 entradas; reimportar o lote devolveu o mesmo recibo e não criou outro evento. `evaluate` persistiu 10 avaliações e `recommend` leu as 10 de volta. O diário retornou um `tie.migrado`, um `tie.lote_importado` e dez `tie.avaliado`. `PRAGMA integrity_check` retornou `ok`; o diretório do banco descartável foi removido.

**Parecer TIE: inconclusivo, inclusive para nativo.** Todos têm cobertura 0, pontuação `null` e confiança `null`. O contrato só aceita HTTPS ou um `ensaio:<id>` concluído do próprio projeto como evidência de um critério. A prova HTTP local não é esse ensaio, a receita TIE de ordenação não mede Studio e links bibliográficos não provam desempenho nem adequação. Nenhuma nota foi preenchida para contornar a lacuna. O motor retorna `comparavel: true` para avaliações com os mesmos pesos e conjuntos de critérios vazios; isso é equivalência formal, **não** comparação de desempenho nem ranking. A escolha provisória decorre da adequação às restrições da fase e da viabilidade observada do caminho mínimo, não de uma recomendação positiva do TIE.

**Spike HTTP.** Com `/usr/bin/python3` 3.14.10, SQLite 3.54.1, Linux x86_64, porta efêmera e apenas a interface `lo` no namespace, a prova iniciou o servidor e sua thread em 3.163,4 µs. Cada rota recebeu 20 GETs sequenciais do `http.client`, com uma conexão nova por amostra; o tempo vai do envio até a leitura completa do corpo (p95 por posto mais próximo). O endpoint JSON lê a quantidade de tecnologias do SQLite descartável a cada requisição.

| Rota | HTTP 200 | Bytes de corpo | p50 (µs) | p95 (µs) |
|---|---:|---:|---:|---:|
| `/` | 20/20 | 263 | 537,3 | 611,7 |
| `/studio.css` | 20/20 | 45 | 399,3 | 638,7 |
| `/studio.js` | 20/20 | 319 | 382,6 | 437,4 |
| `/api/estado` | 20/20 | 13 | 2.015,3 | 2.575,4 |

Também foram verificados os controles `404` (rota inexistente) e `421` (Host inesperado). Latências não são SLA e podem variar. Não foram medidos uso de RAM/CPU/VRAM, concorrência, desempenho de UI, build, empacotamento ou segurança de produção. `http.server` aqui é somente um fixture descartável, não uma avaliação de prontidão do servidor final.

**Banco principal.** `data/studio.sqlite3` foi lido apenas para SHA-256 antes/depois, ambos `9396052b31d02c939dbd08d5d30d613eb9371149973c604fb0cd5839f0eb3902`. O script nunca passou esse banco ao SQLite nem rodou migrações nele. Sem instalações, downloads, serviços externos ou operações de escrita no Git.

## Condições para avançar ou rever

Implementar primeiro uma fatia local de leitura. Para uma interface além do spike, validar bind estrito de loopback, `Host`, origens e proteção contra requisições cruzadas, limites de entrada, exposição de dados e encerramento do servidor. Não confundir loopback com autenticação, nem permitir comandos ou acesso genérico ao sistema de arquivos. Verificar temas, foco, navegação por teclado e movimento reduzido em navegador quando houver um runner aprovado já disponível; documentar a lacuna enquanto não houver E2E.

Reabrir o ADR se distribuição desktop for necessária ou se a fatia nativa não cumprir fluxos representativos de edição, acessibilidade ou manutenção. Nessa rodada futura, comparar a mesma tarefa e dados sob a mesma política, medindo startup, tamanho de artefato, latência de interação e recursos conforme aplicável. O rollback da escolha é retirar a camada Studio sem migrar o Core ou alterar sua CLI.

## Reprodução offline

Evidência registrada: [`evidence/genesis-fase06-tie.json`](../../evidence/README.md). Da raiz, com o Bubblewrap local e `TMPDIR` já apontando para uma pasta privada gravável, o comando abaixo emite um JSON novo em stdout; o repo fica somente leitura dentro do namespace. Não sobrescreva a evidência anterior até o comando sair com sucesso. IDs do catálogo e corpos da fixture são reproduzíveis com os mesmos dados; UTC, tempos e sondagens dependem da execução.

```sh
bwrap --unshare-net --ro-bind /usr /usr \
  --symlink usr/lib /lib --symlink usr/lib /lib64 --symlink usr/bin /bin \
  --ro-bind "$PWD" "$PWD" --bind "${TMPDIR:?use uma pasta privada}" /scratch \
  --setenv TMPDIR /scratch --proc /proc --dev /dev --chdir "$PWD" -- \
  /usr/bin/python3 -B -W error::ResourceWarning scripts/avaliar_studio_06.py
```
