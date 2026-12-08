# Segurança do Genesis

Limite desta versão: aplicação local de usuário único. A conta do sistema operacional é o principal de confiança; a ferramenta não oferece ACL multiusuário. Escolha workspace e seus diretórios pais confiáveis. Não abra bases recebidas de terceiros, mesmo com a marca esperada: `application_id` identifica o formato, não autentica o arquivo. As verificações de caminho não constituem sandbox contra trocas concorrentes por outro processo que já possa editar o workspace.

O Core não inicia subprocessos, chamadas de rede, agentes ou plugins. O catálogo é declarativo. SQL usa valores parametrizados; esquema/PRAGMAs são definidos pelo produto. Configuração recusa campos desconhecidos e limita o tamanho e o caminho. A pasta e arquivo do banco são criados em modo privado no Linux; permissões existentes não são alteradas. Use uma conta e permissões de diretório adequadas.

JSON de projetos e diagnóstico contém caminhos locais; não compartilhe sua saída bruta sem revisão. A trilha de eventos é operacional e não substitui uma auditoria forense. Logs de operação não registram carga útil; dados e logs MCP originais ficam fora do versionamento por padrão.

Aprovação humana permanece obrigatória para destruição, gastos, publicação, compartilhamento de dados, acesso privado e mudanças significativas. Não habilitar execução de plugins/agentes ou laboratório antes de testar sandbox, ambiente mínimo, política de caminho/rede e limites. O mecanismo de aprovação em software ainda não existe.
