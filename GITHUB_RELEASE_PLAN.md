# Publicação da branch de portfólio

O snapshot Apache-2.0 é preparado para `release/engrenagem-studio-portfolio` no repositório `OtavioHG/Engrenagem_Studio`. O conteúdo vem da versão consolidada da Operação Genesis. O snapshot começa em um commit raiz independente para que a nova branch não alcance metadados pessoais da história anterior. O histórico anterior permanece no backup privado e nas referências oficiais que já o continham.

A operação está limitada à criação da branch de release e à conferência do SHA remoto. Merge, tags, publicação de uma GitHub Release e alterações de visibilidade ficam fora do escopo.

## Verificação

Confira a árvore, rode os testes essenciais e compare o SHA local com o SHA do ref remoto. Confira no GitHub Actions se o workflow Validation foi disparado e consulte seu resultado. O [relatório de validação](VALIDATION_REPORT.md) descreve o que foi executado localmente e os limites da avaliação. O [relatório de segurança](SECURITY_AUDIT.md) explica como as evidências e o histórico foram tratados.
