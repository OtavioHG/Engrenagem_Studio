# Publicação de evidências

1. Gere evidência em workspace descartável, com dados fictícios e integrações externas desativadas. Use perfil temporário de navegador e mantenha chaves de sessão fora da gravação.
2. Guarde logs, bancos, dumps, perfis, evidências intermediárias e inventários de conectores em área privada fora do conjunto versionado. Guarde o backup anterior à auditoria com acesso restrito.
3. Publique agregados de testes e benchmarks que indiquem comando, ambiente, carga, unidades, repetições e resultado. Revise cada arquivo para excluir caminhos do host, identificadores internos, cabeçalhos, URLs de sessão e dados pessoais ou corporativos.
4. Inspecione todos os pixels de cada captura e os metadados de imagem. Exporte apenas capturas derivadas de fixtures revisadas para `assets/screenshots/`. Para PNG de interface, preserve os chunks necessários à apresentação e descarte texto, EXIF, tempo e chunks privados.
5. Revise a lista de arquivos staged, alterações binárias, metadados do commit e histórico que será publicado. Use scanner local com saída redigida quando disponível. Revise manualmente os achados sem reproduzir valores.
6. Gere o pacote portátil com uma lista de arquivos versionados revisados. Confira a lista, o SHA-256, a extração e um quickstart em workspace descartável.
7. Se houver exposição de uma credencial, comunique de forma privada e solicite revogação e rotação ao responsável. Trate eventual reescrita de histórico como decisão separada.
