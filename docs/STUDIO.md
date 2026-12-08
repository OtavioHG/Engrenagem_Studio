# Engrenagem Studio — workspace visual local

A interface reaproveita o Core, Engenharia, Memória/Contexto, Agentes e TIE. Não cria nem migra banco na inicialização. Sem dependências web instaladas, sem CDN, sem aplicação de alterações no Git ou acesso a provedores.

## Iniciar no Linux

A partir da raiz do projeto, para criar uma demonstração sintética em área descartável:

```sh
area=$(mktemp -d "${TMPDIR:-/tmp}/genesis06.XXXXXX")
python3 -B -m scripts.demo_studio_06 "$area"
python3 -B -m engrenagem.studio --workspace "$area" --editar
```

Abra no navegador local a URL completa que sai no terminal. Não compartilhe a chave temporária no fragmento; a interface remove o fragmento antes de navegar. `--porta 0` escolhe uma porta livre. `Ctrl+C` encerra o servidor. Sem flags de autorização, a sessão é somente leitura. `--editar` libera salvamento e cancelamento; reconciliação é uma autorização diferente, `--autorizar-reconciliacao`, com alcance global ao banco. A raiz principal é recusada antes de abrir SQLite. Use um perfil de navegador separado para a demonstração e não use dados reais em capturas. A demonstração contém projeto, plano, arquitetura, snapshot, evidência sintática, memória, índice, catálogo e tarefa sem execução.

## Bancada

A Central reúne o projeto ativo e a trilha de engenharia, que reflete estados do backend. A navegação lateral é recolhível e tem controle de largura; o painel de atividades pode mudar de lado ou ser ocultado. Em tela estreita, a navegação usa rótulos e o painel desce. A paleta Ctrl+K ou Cmd+K pesquisa destinos, projetos e uma amostra de registros locais. `Foco` oculta as barras laterais; abas de área são fecháveis. Tema, abas, modo, foco e layout ficam no navegador, não no banco. A interface não abre um shell: terminal é DISABLED.

| Área | Contrato realmente conectado |
|---|---|
| Projetos / planejamento | Cadastro existente em leitura; ciclo, ideia, requisitos, classificação, revisão e plano |
| Arquitetura | Arquitetura versionada, fluxo calculado e importações declaradas (inclusive REA) |
| Desenvolvimento | Explorador em leitura do snapshot virtual; sem leitura arbitrária do filesystem |
| Agentes | Registro, capacidades e permissões conhecidas, fila, investigação e revisões; cancelamento explícito quando autorizado. Início e aprovação continuam pela CLI |
| Memória / Contexto | Consultas locais, mapa/trechos, origem e geração conforme o Core |
| TIE | Catálogo paginado e filtrável, comparação por IDs, evidência, confiança, cobertura, registros de benchmark e monitor local. Sem coleta externa |
| Qualidade / atividade | Histórico, não certificação de estado atual. Reconciliação reaplica recibos disponíveis, sem executar trabalhos |
| Design / Extensões | Tokens, editor e inventário declarativo. Não executa plugins, serviços de design, MCPs ou skills |
| Configurações | Permissões da sessão e opções visuais. Amador orienta, Profissional expõe as áreas técnicas e Aprendiz é independente |

## Edição e recuperação

O contrato visual de diagrama usa `{nos:[{id,rotulo,x,y}],arestas:[{de,para}]}` e preserva o contrato da Fase 05. Uma gravação envia o SHA-256 e a versão do plano visto; dados inválidos, projeto arquivado ou base desatualizada são rejeitados. Uma mudança real cria versão nova do plano e exige revisão humana novamente, invalidando a contextualização e as evidências ligadas à versão anterior como aceite atual. O rascunho não salvo permanece em memória por projeto durante navegação interna; exporte JSON antes de fechar ou recarregar. O aviso do navegador não garante recuperação após falha do processo. Versões salvas ficam no histórico do plano. Agrupamento persistente e edição de schema REA não fazem parte do contrato atual.

## Fronteiras

HTTP IPv4 literal `127.0.0.1`, sem bind externo; valida `Host`, `Origin` e chave aleatória em cabeçalho. Origem e porta exatas importam. Não há CORS, TLS, autenticação multiusuário, proxy ou autorização de rede. A chave dá acesso ao workspace selecionado e não protege contra comprometimento do mesmo navegador ou conta do sistema. Assets são allowlisted; sem rotas genéricas para arquivos, comandos, SQL ou execução. Edição exige pasta privada fora da raiz oficial. Não exponha por túnel, reverse proxy ou rede. A autoridade de aprovação e recuperação permanece no backend. Não use esta interface como fronteira contra outro processo do mesmo UID.

## Design system e extensões

Camadas opacas `#0B1220`, `#111C2E`, `#172337`; azul `#528BFF` para identidade, turquesa `#2DD4BF` para estado local/confirmado, índigo `#818CF8` como complemento, e texto `#E2E8F0`. Seleção exibe texto, cor e marcador. Claro troca papéis por fundo `#F4F7FC`, superfícies `#FFFFFF`/`#E9EFF8` e texto `#14243A`; `style.css` é a fonte dos tokens. UI usa fonte local sans e mono para identificadores/proveniência. Ícone geométrico original inline; sem imagens remotas. Transições de 110 ms só quando não há preferência por movimento reduzido. Navegação usa links reais; ações usam botões; detalhes e paleta usam elementos nativos.

Contrato futuro, ainda não executável: manifesto v1 com ID, versão e tipo (`tema`, `painel`, `comando`, `diagrama`, `adaptador`, `skill`, `mcp`, `ferramenta`), capacidades declaradas, origem, versão de contrato e permissão solicitada. Temas devem referenciar papéis semânticos, não CSS arbitrário. Painéis declaram rota, estados e esquema de dados; comandos declaram argumentos e revisão exigida; diagramas oferecem codec declarativo e migração explícita. Nada é carregado automaticamente; não há registro de código, RPC arbitrário, montagem de assets externos ou concessão de capacidade via manifesto.

## Reproduzir o E2E e as capturas

O harness precisa de Node e de uma distribuição Chromium previamente disponível; não instala Playwright nem baixa navegador. `CHROMIUM_DIR` deve apontar para a pasta local que contém `chrome` e seus recursos. Da raiz do projeto, com `TMPDIR` privado e Bubblewrap disponível:

```sh
out=$(mktemp -d "${TMPDIR:?TMPDIR privado}/studio06-e2e.XXXXXX")
bwrap --unshare-net --unshare-pid --die-with-parent \
  --ro-bind /usr /usr --symlink usr/lib /lib --symlink usr/lib /lib64 --symlink usr/bin /bin \
  --ro-bind "$PWD" /src --ro-bind "${CHROMIUM_DIR:?Chromium local}" /chromium \
  --bind "$TMPDIR" /scratch --bind "$out" /evidence --dir /tmp --dir /home --dir /home/studio \
  --proc /proc --dev /dev --clearenv --setenv HOME /home/studio --setenv PATH /usr/bin:/bin \
  --setenv LC_ALL C.UTF-8 --setenv TMPDIR /scratch --chdir /src -- \
  /usr/bin/python3 -B -W error::ResourceWarning -m scripts.verificar_studio_browser_06 /chromium/chrome /evidence
```

A automação usa pipe CDP, inicia o servidor em portas efêmeras e fornece as chaves pelo stdin. Se houver um banco junto ao checkout, o harness confere seu hash antes e depois. Um checkout limpo usa somente o banco descartável. Métricas do renderer e RSS são amostras locais, não uma promessa de desempenho. `node --test tests/studio_diagram.test.mjs` executa a suíte de componentes separadamente.
