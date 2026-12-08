# Preparação para integração com REA Studio

**Estado:** integração planejada. O Engrenagem Studio aceita um registro local declarativo de origem `rea` pelo contrato v1 de Engenharia. A interface exibe a importação com proveniência e permite consultá-la no editor. O registro tem `executado: false`, `autorizado: false` e `verificacao: "declarada"`.

## Experimente o contrato existente

Use um workspace descartável preparado pelo [quickstart](../README.pt-BR.md) e copie o ID em `PROJETO`.

```sh
python3 -B -m engrenagem --workspace "$area" engenharia importar PROJETO <<'JSON'
{
  "origem": "rea",
  "versao": 1,
  "referencia": "fixture:rea-estoque-v1",
  "diagrama": {
    "nos": [
      {"id": "A", "rotulo": "Inventário", "x": 36, "y": 72},
      {"id": "B", "rotulo": "Saldo", "x": 276, "y": 152}
    ],
    "arestas": [{"de": "A", "para": "B"}]
  }
}
JSON
```

O contrato atual valida o grafo, grava a referência de acordo com o projeto e reaproveita o registro quando o mesmo documento é reenviado. A importação só mantém o diagrama e seus metadados declarados. A alteração de um plano ativo continua sujeita à revisão do Studio.

## Critérios para a integração futura

1. Definir com o REA Studio um formato de exportação, versão e política de proveniência.
2. Definir um mapeamento explícito para o contrato local e testar campos ausentes, grafos inválidos, limites, importação repetida e isolamento por projeto.
3. Começar por fixtures revisadas em pasta temporária. Manter executáveis, arquivos de projeto, credenciais e transportes de rede fora desse fluxo.
4. Validar qualquer sincronização ou serviço autenticado como capacidade separada, com revisão de permissões, isolamento, limites e tratamento de falhas.

O contrato existente serve como fronteira para o futuro adaptador. Exportação nativa REA, engenharia reversa, sincronização, autenticação e troca automática de arquivos estão fora do escopo disponível. Veja [Engenharia](ENGENHARIA.md) e [Arquitetura](pt-BR/ARCHITECTURE.md).
