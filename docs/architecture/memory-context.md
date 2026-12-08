# Memory & Context — operação local

A partir da raiz, direcione `--workspace` a um diretório de sua propriedade. O banco começa como Core v1. `migrar-conhecimento` precisa ser chamado explicitamente: `init` e `diagnostico` não migram. Sem uma migração prévia, a CLI de conhecimento informa o pré-requisito. A extensão v1 não altera o Core e a operação é idempotente; `--sem-fts` escolhe busca textual apenas na primeira aplicação. Após escolher FTS5, mantenha um runtime com FTS5 para gravações.

## Memória

```sh
python3 -B -m engrenagem --workspace "$AREA" migrar-conhecimento
printf '%s\n' 'Usar índice incremental.' | python3 -B -m engrenagem --workspace "$AREA" memoria "$PROJETO" registrar decisao 'Busca local' ADR-004 --agente hermes --tarefa GEN-02 --estado confirmado --confianca 90
python3 -B -m engrenagem --workspace "$AREA" memoria "$PROJETO" buscar incremental --agente hermes --tarefa GEN-02
python3 -B -m engrenagem --workspace "$AREA" memoria "$PROJETO" historico "$ID"
python3 -B -m engrenagem --workspace "$AREA" memoria "$PROJETO" exportar "$ID" --markdown
python3 -B -m engrenagem --workspace "$AREA" memoria "$PROJETO" importar nota.md < nota.md
```

Tipos: decisão, conversa, requisito, erro, solução, experimento, benchmark, preferência, conhecimento, evidência, teste, lição e tarefa; a CLI usa nomes sem acentos (por exemplo, `decisao`). Estados: `confirmado`, `hipotese`, `desatualizado`, `rejeitado`. Confiança opcional: 0–100 informado pelo operador, nunca inferido. Versões são imutáveis via API; edição requer `--id` e `--esperada` e cria nova versão. O histórico lê todas as revisões com limite e cursor; busca consulta a última, incluindo todos os estados por padrão (`--estado` filtra). Projeto é a fronteira de consulta; agente e tarefa são metadados/filtros, não identidades autenticadas.

A origem declarada não é uma validação automática. O Markdown puro preserva corpo e wikilinks, mais tipo, título e fonte em comentário HTML. Importar Markdown válido registra SHA-256 do conteúdo e rótulo do arquivo, gera ID novo e entra como hipótese sem confiança atribuída. Não há sincronização com vault; nenhum vault é acessado. Um Markdown pode conter links, HTML, ou instruções: trate como conteúdo não confiável; não renderize HTML ativo em um futuro frontend. Ao gravar a saída em arquivo, escolha um destino novo e privado.

## Contexto

```sh
python3 -B -m engrenagem --workspace "$AREA" contexto "$PROJETO" indexar
python3 -B -m engrenagem --workspace "$AREA" contexto "$PROJETO" mapa --pasta src --limite 20
python3 -B -m engrenagem --workspace "$AREA" contexto "$PROJETO" buscar motor --pasta src --tokens 800
```

O mapa é a árvore implícita de caminhos relativos indexados; diretórios vazios não são armazenados. Use `proximo` inteiro como um único argumento de `--apos`, preservando as aspas, no mesmo projeto e filtro de pasta; após reindexar, recomece a paginação. Em Python há declarações qualificadas e imports estáticos, sem execução ou resolução de dependências. Em Markdown há títulos; outras extensões da lista permitida só têm texto. A geração identifica o índice persistido atual. Uma busca não relê o projeto: use `indexar` para refletir mudanças. Não há histórico do conteúdo antigo. Se dois processos indexarem a mesma geração, um publica e o outro recebe instrução para repetir. Erro de leitura ou extrapolação de limite conserva o índice anterior.

A indexação lê até 96 KiB por arquivo, 24 MiB de fonte por execução, 20 mil entradas e 24 níveis; o limite de arquivos é 3 mil por padrão (máximo 10 mil). Nomes sensíveis, ocultos, binários, links simbólicos, hardlinks, outros dispositivos e sinais reconhecíveis de credenciais são excluídos; estas heurísticas não substituem revisão do projeto. Apenas cadastre árvores confiáveis e autorizadas; a política não promete isolamento de processos hostis, de bind mounts do mesmo dispositivo ou de projetos com raízes sobrepostas. O armazenamento interno não é indexado; dados e relatórios são locais. `--tokens` limita bytes UTF-8 do texto retornado, não a serialização JSON nem os metadados, e não equivale à contagem de um modelo. Não há envio ao exterior ou busca semântica implementada.
