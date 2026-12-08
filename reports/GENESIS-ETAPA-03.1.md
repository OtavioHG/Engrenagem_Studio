# Operação Genesis — Fase 03.1: Agent Engine Hardening

Estado: IN_PROGRESS. Worker textual local TESTED em Linux/ext4 após correções do parecer estático independente. Nenhum conector de inferência foi ativado. Fase 04 não iniciada.

## Cancelamento e limites locais

O checkpoint atualiza a tarefa e invalida o resultado em transação. Um processo já visível passa para `encerramento_solicitado`; o executor consulta a concessão, o estado da tarefa e as permissões em intervalos durante o I/O. A saída do filho reaped confirma `encerrado`, com método observado. Antes de iniciar, o estado é `nao_iniciado`; versões antigas podem apresentar ausência de telemetria. Se não houver observação de saída durante a expiração da concessão no mesmo boot, o estado é `sem_confirmacao`, não um sucesso presumido.

O worker fixo usa sessão/grupo próprios. O supervisor sinaliza apenas o filho, via pidfd, sem sinalizar o grupo inteiro nem buscar PIDs persistidos. Escalona de SIGTERM para SIGKILL após 150 ms sem saída e aguarda mais até 150 ms antes de informar falta de confirmação. O worker Linux pede notificação de morte do pai e recusa dados se o pai esperado não estiver presente. Isso não é sandbox para binários de terceiros, nem manejo de descendentes; o worker não cria descendentes. Não se garante execução exatamente uma vez em perda abrupta do supervisor.

Mantidos: quatro vagas por workspace, prazos de tarefa, até três tentativas, 1 s de CPU e 96 MiB de espaço de endereçamento por worker. O filho reporta CPU e RSS de pico observados, zero tokens de modelo e zero custo de provedor: ele não faz inferência. Ausência de amostra após cancelamento/falha é `null`, não zero. As migrações de agentes ganham tabela de telemetria aditiva com `agentes migrar`; não houve aplicação no banco principal.

## Integrações e aprovação

Hermes Agent 0.23.3, Codex CLI 0.172.0 e Claude Code 2.1.332 responderam a `--version`; as formas CLI foram inspecionadas com `--help`. `ollama`, `llama-cli` e `llama-server` não apareceram no PATH e não havia listener TCP em 11434 no momento da sonda. Isso não demonstra que nenhum motor local possa existir.

`agentes plano-provedor` é uma prévia sem efeitos; não dispara autenticação, rede ou execução de uma CLI externa. Os contratos textuais OpenAI e Ollama foram exercitados via HTTP real a servidor sintético confinando a chamada a `127.0.0.1`. Falhas HTTP, contagem declarada de tokens, recusa de tool calls e cálculo conservador de custo foram testados. Não se valida inferência, cobrança real, auth, isolamento do fornecedor ou compatibilidade de todo endpoint OpenAI. Não há garantia de interrupção remota após fechar o transporte; o cliente não presume que isso interrompa geração ou cobrança.

Antes de qualquer sonda de inferência, aprovar destino/modelo, comando ou payload, permissões, tarifa e teto e validar o confinamento. Entrada proposta única: `Responda somente com OK.`; nunca anexar arquivo do projeto ou transmitir credencial como parte do prompt. CLI de fornecedores é planejamento, não conector de execução. Não há custo aprovado e nenhum provedor foi chamado.

Referências primárias conferidas: [Hermes CLI](https://hermes-agent.nousresearch.com/docs/reference/cli-commands), [Codex CLI](https://developers.openai.com/codex/cli/reference), [Claude Code CLI](https://code.claude.com/docs/en/cli-reference), [OpenAI Chat Completions](https://developers.openai.com/api/reference/java/resources/chat/subresources/completions/methods/create), [Ollama Chat](https://docs.ollama.com/api/chat) e [Ollama Modelfile](https://docs.ollama.com/modelfile). O teto do Claude Code documentado é uma estimativa do cliente, não garantia de faturamento; o modo `read-only` do Codex não prova confidencialidade de leitura. A prévia não concede permissão de executar.

## Validação

- `python3 -B -W error::ResourceWarning -m unittest discover -s tests -v` e equivalente em `/usr/bin/python3`: 81 testes aprovados em cada ambiente (69 anteriores e 12 novos). Evidência: `../evidence/genesis-fase03.1-testes.txt`. SHA-256 do SQLite principal foi idêntico antes/depois; nenhum banco Hermes foi usado pelos ensaios.
- Processos reais: cancelamento sincronizado com instrumentação do Pipe, escalonamento em filho descartável sem afetar outro grupo e saída do filho quando o pai desaparece (pidfd como observador). Simulações declaradas: troca do identificador de boot em banco temporário; resposta inválida injetada; respostas de provedor em servidor sintético. Não houve reboot da máquina.
- Arquivos centrais: `engrenagem/engines/{agent_worker,agent_adapters,agent_schema,agents,provider_contracts}.py`, `engrenagem/agent_cli.py`, `tests/{test_agent_hardening,test_provider_contracts}.py`. AGENTS.md, perfil Hermes e Git não foram alterados.

## Após parecer independente

Os dois P1 foram corrigidos: expiração no mesmo boot não permite repetir a tarefa nem libera vaga de worker sem confirmação de saída; a escrita e leitura não bloqueantes por seletor continuam após escritas parciais e fecham stdin explicitamente. Em caso de supervisor perdido e saída impossível de comprovar no mesmo boot, a vaga permanece reservada até recuperação em outro boot; não se arrisca sinalizar PID recuperado de disco. O limite de aceitação do resultado é rechecado no relógio da concessão, antes da margem reservada para encerramento/registro. Testes incluem pipe de 40.000 bytes com leitor atrasado, três novas vagas quando outra está sem confirmação, e descarte de resultado dentro da margem de finalização.

O consumo local tem campos e tipos validados; a visualização não usa a amostra de uma concessão anterior como se fosse da atual. A tabela mantém somente a última tentativa que iniciou subprocesso. O ensaio HTTP recusa destino externo, alteração do payload sintético, falhas de protocolo e respostas truncadas/inconsistentes nos campos validados. O cálculo de custos permanece planejamento, não mecanismo de faturamento real; nenhum caminho de inferência externa foi habilitado.

Foram aprovados 85 testes em cada runtime após a revisão, sem alteração no SHA-256 do banco principal. Evidência: `../evidence/genesis-fase03.1-pos-revisao.txt`. Os retestes são locais, não um segundo parecer independente.

## Consolidação — orçamento do ensaio HTTP

`agentes plano-provedor` aceita limite de entrada, limite de saída e tarifas explícitas em microusd por milhão de tokens, com teto em microusd. A prévia é passiva. O ensaio integrado exige orçamento; recusa teto insuficiente antes de abrir conexão, valida na resposta o limite de entrada declarado e o limite de saída enviado, e distingue estimativa de custo faturado (desconhecido). O limite de entrada é declaração do operador, não contagem prévia certificada pelo modelo. Nenhuma dessas verificações autoriza execução externa ou garante teto de faturamento.

Comando reproduzido sem rede: `python3 -B -m engrenagem agentes plano-provedor openai-api --modelo modelo-fixture --tokens-saida 8 --tokens-entrada-limite 20 --tarifa-entrada-microusd-por-milhao 1000000 --tarifa-saida-microusd-por-milhao 2000000 --teto-microusd 36`. As unidades e valores desse exemplo são apenas sintéticos. O ensaio de contrato usa `127.0.0.1`, sem autenticação, sem arquivos, com o texto fixo `Responda somente com OK.` e sem a fila de agentes. Nenhum serviço real está aprovado.

Gate: 89 testes passaram em cada um dos dois runtimes, incluindo os 69 da Fase 03. `../evidence/genesis-fase03.1-orcamentos.txt` registra as execuções, sondas de versão e os hashes idênticos do banco principal. Nova revisão independente estática solicitada.

## Segundo parecer — contenção na finalização SQLite

O segundo parecer estático identificou um P1: se a transação falhasse com `SQLITE_BUSY` após a saída observada do filho, a confirmação era perdida e a vaga podia ficar retida no mesmo boot. Reproduzido com locks reais em bancos descartáveis, tanto na abertura da transação quanto no commit. O supervisor agora repete somente a transação de finalização (até três retentativas), sem reiniciar o worker. A retentativa relê concessão, cancelamento, prazo e permissões, e não duplica o evento de saída se a transação anterior sofreu rollback. Nenhuma vaga é liberada sem prova de saída. Se todas as tentativas forem bloqueadas, o erro é reportado e conserva-se a política de retenção; não há fila durável de confirmações fora do SQLite.

Verificação local: 91 testes em cada runtime, incluindo cancelamento entre retentativas e contenção persistente. SHA-256 do banco principal idêntico antes/depois. Evidência: `../evidence/genesis-fase03.1-finalizacao-busy.txt`. O parecer não inclui execução de testes nem revisão desta correção posterior. Não houve alteração de conectores ou início da Fase 04.
