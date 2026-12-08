"""Adaptadores de exportações locais; nenhum transporte é habilitado."""
from urllib.parse import quote

from ..core.config import CoreError
from .tie_catalog import SOURCES, as_object, ingest, token


def pypi(raw):
    info = raw.get('info', {})
    if not isinstance(info, dict):
        raise CoreError('info PyPI inválido')
    name = token(info.get('name'), 'pacote')
    item = dict(chave=name, nome=name, tipo='biblioteca', versao=info.get('version'),
                referencia='https://pypi.org/project/' + quote(name, safe='') + '/')
    if info.get('license_expression'):
        item['licenca'] = info['license_expression']
    if info.get('requires_python'):
        item['compatibilidade'] = [info['requires_python']]
    if info.get('requires_dist'):
        item['dependencias'] = info['requires_dist']
    return item


def npm(raw):
    name = token(raw.get('name'), 'pacote')
    item: dict[str, object] = dict(chave=name, nome=name, tipo='biblioteca', versao=raw.get('version'),
                referencia='https://www.npmjs.com/package/' + quote(name, safe='@/'))
    for source, target in (('dependencies', 'dependencias'), ('engines', 'compatibilidade')):
        if source in raw:
            values = raw[source]
            if not isinstance(values, dict) or any(not isinstance(v, str) for v in values.values()):
                raise CoreError('metadados npm inválidos')
            item[target] = [f'{k}: {v}' for k, v in sorted(values.items())]
    if raw.get('license'):
        item['licenca'] = raw['license']
    if raw.get('deprecated'):
        item['atividade'] = 'versao_depreciada'
    return item


NATIVE = {'pypi': pypi, 'npm': npm}


def adapters():
    return [{'origem': name, 'contrato': 'json_exportado' if name in NATIVE else 'pagina_normalizada',
             'rede': False, 'execucao_recorrente': False} for name in SOURCES]


def discover(storage, project, source, channel, batch):
    as_object(batch, ('apos', 'proximo', 'itens'), ('apos', 'proximo', 'itens'))
    items = batch['itens']
    if not isinstance(items, list) or len(items) > 100 or any(not isinstance(x, dict) for x in items):
        raise CoreError('página de descoberta inválida')
    adapter = NATIVE.get(source)
    return ingest(storage, project, source, channel, {**batch, 'itens': [adapter(x) for x in items] if adapter else items})
