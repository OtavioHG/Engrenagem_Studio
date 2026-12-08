# ADR 0001 — Monólito modular em Python, sem dependências de runtime

Estado: ACCEPTED (escopo Genesis).

Contexto: em 5 de dezembro de 2026, a raiz local continha somente `evidence/`; nenhum código ou ADR anterior foi encontrado. Linux é o alvo inicial; portabilidade futura e baixa pressão de recursos importam. A carga inicial é uma CLI de execução curta; não há benefício demonstrado em adicionar serviço residente.

Decisão: Python ≥3.11 (`tomllib`, introduzido nessa versão) e o módulo `sqlite3` da biblioteca padrão.[1][2] Usar também `argparse` e `unittest`. CLI chama serviços de aplicação internos; cada motor futuro terá um limite explícito. Não instalar runtime ou dependências para rodar da fonte. Disponibilidade foi observada em Python 3.14; a compatibilidade declarada com 3.11 permanece sem teste nessa versão nesta máquina.

Alternativas: Rust fornece binário nativo e controle de recursos, mas exigiria compilar e decidir a distribuição do SQLite; Go facilita binário e concorrência, mas também exige escolher/validar driver SQLite; Node favorece compartilhamento com uma UI, porém não há UI nesta fase e forçar um runtime compartilhado agora criaria acoplamento. Nenhuma comparação de desempenho foi executada entre essas alternativas.

Riscos: custo de partida do interpretador, dependência do módulo `sqlite3` da distribuição e contratos internos ainda jovens. Medir antes de separar processos; validar matriz de Linux/Windows no empacotamento. Sem HTTP, daemon, PostgreSQL ou frontend nesta etapa.

## Sources

[1] https://docs.python.org/3.11/library/tomllib.html — Python 3.11: tomllib
[2] https://docs.python.org/3.11/library/sqlite3.html — Python 3.11: sqlite3
