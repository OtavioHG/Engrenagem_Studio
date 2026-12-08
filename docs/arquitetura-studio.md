# Arquitetura do Visual Workspace

```mermaid
flowchart LR
    U[Operador local] --> B[Navegador: navegação, temas e preferências]
    B --> V[Áreas com contratos explícitos]
    V --> D[Editor SVG carregado sob demanda]
    V -->|POST JSON na mesma origem| H[Servidor 127.0.0.1: Host, Origin, chave e cotas]
    H --> R[Contratos HTTP allowlisted: leitura por padrão]
    R --> P[Projetos, engenharia e qualidade]
    R --> K[Memória e contexto]
    R --> A[Agentes e TIE locais]
    P --> DB[(SQLite do workspace escolhido)]
    K --> DB
    A --> DB
    P -. replay de evidência .-> J[Diários duráveis existentes]
    A -. replay de recibos .-> J
    D -. versão e hash esperados .-> R
```

## Fronteiras e transições

- O navegador configura apenas apresentação e rascunho; nunca concede uma permissão. O servidor valida origem exata e chave por sessão e recusa operações fora da lista. O token não é persistido no banco.
- Leitura não habilita cancelamento, reconciliação ou salvamento. `--editar` habilita edição e cancelamento no workspace privado; `--autorizar-reconciliacao` habilita a recuperação global separadamente. A política dos motores continua valendo. Shell, execução de agentes, aprovação, rede externa, extensões executáveis e migrações não têm endpoints.
- O editor separa arquitetura do plano (editável), fluxo calculado e importações declarativas (leitura). Salvar a arquitetura compara versão e hash na transação; alteração efetiva cria nova versão, sem herdar o aceite. Falha ou conflito não confirma a gravação. O recibo de replay é do motor, não do navegador.
- A interface não é uma fronteira multiusuário e não deve ser publicada em rede. O navegador deve estar sob controle do operador. O diagrama descreve a camada visual, não substitui o diagrama da recuperação operacional das fases anteriores.
