# Auditoria de segurança

## Escopo e método

Foram inventariados os arquivos locais, inclusive os ignorados relevantes, os dois commits alcançáveis na base Git e os arquivos candidatos. A busca de conteúdo ocorreu localmente e reportou locais e classes de correspondência. Como Gitleaks e TruffleHog estavam indisponíveis, a revisão usou padrões para tokens reconhecíveis, chaves privadas, autenticação literal, contatos, caminhos e URLs autenticadas, além de inspeção direcionada. Essa cobertura é específica aos padrões e materiais revisados.

Foram examinados `config/`, `data/`, `evidence/`, `reports/`, `docs/`, registros do Codex e MCP, assets e capturas. O SQLite original foi aberto em modo imutável apenas para inventário e conferência, sem migrar. Logs e bases não integram o candidato. As três novas capturas foram inspecionadas quanto a conteúdo visível e chunks PNG. Cada imagem contém somente `IHDR`, `IDAT` e `IEND`.

| Situação | Resultado | Tratamento |
|---|---|---|
| Logs históricos de Codex e MCP | Metadados de autenticação, integração, ambiente e caminhos do host | Mantidos no backup privado. Os sumários publicados usam contexto histórico revisado. |
| Caminhos fixos de máquina | Presentes no código e nos documentos locais | Substituídos por detecção do checkout, parâmetro local ou descrição portátil. |
| Dados persistidos | Banco operacional local | Excluído do Git e do pacote. O backup privado completo preserva o original. |
| Histórico oficial | Endereço pessoal de coautor/autor em metadados de commit. Nenhuma credencial confirmada nos objetos alcançáveis revisados. | Valores omitidos do relatório. Mantenedor deve avaliar a exposição já existente. Histórico preservado. |
| Fixtures de segurança | Exemplos sintéticos de segredo e URL com informação de usuário | Mantidos para testar rejeições. Revisados no contexto dos testes. |
| Conectores externos | Inferência não validada e autenticadores reais fora da validação | Fila desabilitada para provedores externos. E2E em namespace de rede local. |
| Studio | Postagens limitadas por host, origem, chave e operação. Escritas exigem opt-in e área privada. | Mantidas barreiras. Validação da porta ocorre antes de abrir SQLite. |
| TIE | Sandbox e receita fixa. Não há execução genérica de tool importada. | O laboratório requer controles Linux. A avaliação externa permanece pendente. |

Os testes de segurança cobrem isolamento por projeto, symlinks e caminhos, histórico de eventos, tamanho/forma de payload, autorização, revogação, recibos, orçamento e armazenamento. Veja [resultados](VALIDATION_REPORT.md). As responsabilidades para publicar novas evidências constam da [política](docs/security/publication.md).

## Reauditoria para publicação

A branch de referência `55ac84a` contém 190 objetos Git alcançáveis, com 3 commits, 29 árvores e 158 blobs. A reauditoria leu e recalculou o identificador de cada objeto, checou o tipo e o modo das entradas de árvore e verificou os chunks e CRC das três capturas. A árvore preparada foi verificada separadamente e contém 151 blobs e 23 árvores. Nenhuma entrada correspondeu aos caminhos bloqueados. As correspondências de autenticação no conteúdo são exemplos dos testes ou uma URL de loopback gerada; nenhum segredo real foi confirmado. Gitleaks e TruffleHog permaneceram indisponíveis.

A auditoria anterior encontrou um e-mail pessoal nos cabeçalhos de um commit da base oficial. O snapshot autorizado usa um commit raiz com o endereço noreply escolhido pelo mantenedor. A base histórica original permanece nas referências anteriores e no bundle privado. Veja [procedimento de publicação](GITHUB_RELEASE_PLAN.md).
