"""Construção transacional em árvore virtual; exportação para snapshot privado novo."""
from difflib import unified_diff
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from ..core.config import CoreError, check_local_tree
from ..core.storage import _publish_new, _sync_dir
from .engineering import append, decode, latest, path_of, session, shape
from .engineering_cycle import build_gate
from .text_policy import checked

MAX_FILES = 48
FILE_LIMIT = 16384
TREE_LIMIT = 131072


def tree(conn, project):
    current = latest(conn, project, 'arvore')
    return current or {'versao': 0, 'sha256': None, 'dados': {'arquivos': {}, 'tarefas': {}}}


def current_tree(conn, project):
    plan, context = build_gate(conn, project)
    item = tree(conn, project)
    if (not item['sha256'] or item['dados'].get('plano') != plan['sha256'] or
            item['dados'].get('contexto') != context['sha256']):
        raise CoreError('árvore sem vínculo com plano e contexto atuais')
    return plan, item


def validate_files(files):
    if len(files) > MAX_FILES or sum(len(v.encode()) for v in files.values()) > TREE_LIMIT:
        raise CoreError('árvore excede a cota de construção')
    for name in files:
        parts = name.split('/')
        if any('/'.join(parts[:n]) in files for n in range(1, len(parts))):
            raise CoreError('colisão entre arquivo e diretório')
    return files


def stage(conn, project, plan, context, old, target, task, finished, operation):
    validate_files(target)
    if target == old['dados']['arquivos']:
        raise CoreError('patch não altera a árvore')
    change = dict(base=old['sha256'], plano=plan['sha256'], contexto=context['sha256'], arquivos=target,
                  tarefa=task, tarefas=finished, operacao=operation)
    return append(conn, project, 'patch', uuid4().hex, change, 0)


def propose(storage, project, request, *, initial=False):
    shape(request, ('tarefa', 'arquivos'), ('motivo',))
    if 'motivo' in request:
        checked(request['motivo'], 512, 'motivo')
    changes = request['arquivos']
    if type(changes) is not dict or not 1 <= len(changes) <= 16:
        raise CoreError('patch exige de 1 a 16 mudanças de arquivo')
    edits = {}
    for path, value in changes.items():
        path = path_of(path)
        if value is not None:
            if type(value) is not str:
                raise CoreError('arquivo deve ser texto UTF-8 ou nulo para remover')
            if value:
                checked(value, FILE_LIMIT, 'arquivo', multiline=True)
                if not value.endswith('\n') or '\r' in value:
                    raise CoreError('arquivo não vazio deve terminar em LF e não conter CR')
        edits[path] = value
    with session(storage, project, write=True) as (conn, _):
        plan, context = build_gate(conn, project)
        old = tree(conn, project)
        task = request['tarefa']
        if not isinstance(task, str) or task not in plan['dados']['tarefas']:
            raise CoreError('tarefa fora do plano revisado')
        existing = old['dados']
        if initial and old['versao']:
            raise CoreError('estrutura inicial exige árvore sem versões')
        progress = dict(existing['tarefas']) if existing.get('plano') == plan['sha256'] else {}
        if set(plan['dados']['tarefas'][task]['depende']) - progress.keys():
            raise CoreError('dependência de construção não aplicada')
        contents = dict(existing['arquivos'])
        for path, value in edits.items():
            if value is None:
                if path not in contents:
                    raise CoreError('remoção exige arquivo existente na árvore')
                del contents[path]
            else:
                contents[path] = value
        progress[task] = sorted(edits)
        return stage(conn, project, plan, context, old, contents, task, progress, 'patch')


def scaffold(storage, project, task, recipe):
    templates = {'python': {'app.py': 'def main():\n    return 0\n', 'README.md': '# Projeto Python\n'},
                 'documentacao': {'README.md': '# Projeto\n'}}
    if recipe not in templates:
        raise CoreError('estrutura inicial desconhecida')
    return propose(storage, project, dict(tarefa=task, arquivos=templates[recipe]), initial=True)


def proposed_rollback(storage, project, fingerprint):
    with session(storage, project, write=True) as (conn, _):
        plan, context = build_gate(conn, project)
        old = tree(conn, project)
        if old['sha256'] is None or old['sha256'] != fingerprint:
            raise CoreError('rollback exige SHA-256 da árvore atual')
        prior = tree_version(conn, project, old['versao'] - 1)
        progress = prior['dados']['tarefas'] if prior['dados'].get('plano') == plan['sha256'] else {}
        return stage(conn, project, plan, context, old, prior['dados']['arquivos'], None, progress, 'rollback')


def tree_version(conn, project, number):
    if number == 0:
        return {'sha256': None, 'dados': {'arquivos': {}, 'tarefas': {}}}
    row = conn.execute('''SELECT * FROM eng_registros WHERE projeto=? AND tipo='arvore' AND id='atual' AND versao=?''',
                       (project, number)).fetchone()
    if row is None:
        raise CoreError('snapshot anterior não encontrado')
    return decode(row)


def get_patch(conn, project, identifier):
    item = latest(conn, project, 'patch', identifier)
    if not item:
        raise CoreError('patch não encontrado neste projeto')
    return item


def review(storage, project, identifier, fingerprint, decision):
    with session(storage, project, write=True) as (conn, _):
        item = get_patch(conn, project, identifier)
        if item['sha256'] != fingerprint or decision not in ('aceito', 'rejeitado'):
            raise CoreError('revisão exige SHA-256 exato do patch')
        return append(conn, project, 'revisao-patch', identifier, dict(patch=fingerprint, decisao=decision))


def apply(storage, project, identifier):
    with session(storage, project, write=True) as (conn, _):
        plan, context = build_gate(conn, project)
        item, approval = get_patch(conn, project, identifier), latest(conn, project, 'revisao-patch', identifier)
        old = tree(conn, project)
        data = item['dados']
        if (not approval or approval['dados'] != {'patch': item['sha256'], 'decisao': 'aceito'} or
                data['base'] != old['sha256'] or data['plano'] != plan['sha256'] or data['contexto'] != context['sha256']):
            raise CoreError('patch sem aprovação ou com base, plano ou contexto desatualizados')
        return append(conn, project, 'arvore', 'atual', dict(arquivos=data['arquivos'], tarefas=data['tarefas'],
                      plano=plan['sha256'], contexto=context['sha256'], patch=item['sha256'],
                      revisao=approval['sha256'], operacao=data['operacao']), old['versao'])


def preview(storage, project, identifier):
    with session(storage, project) as (conn, _):
        item = get_patch(conn, project, identifier)['dados']
        base = conn.execute("SELECT dados FROM eng_registros WHERE projeto=? AND tipo='arvore' AND id='atual' AND hash=?",
                            (project, item['base'])).fetchone() if item['base'] else None
        old = json.loads(base[0])['arquivos'] if base else {}
    new = item['arquivos']
    output = []
    for name in sorted(old.keys() | new.keys()):
        if name in old and name in new and old[name] == new[name]:
            continue
        heading = f'diff --git a/{name} b/{name}\n'
        if name not in old:
            heading += 'new file mode 100644\n'
        elif name not in new:
            heading += 'deleted file mode 100644\n'
        output.append(heading)
        def lines(text):
            return [line + '\n' for line in text.split('\n')[:-1]]
        output.extend(unified_diff(lines(old.get(name, '')), lines(new.get(name, '')),
                      fromfile=f'a/{name}' if name in old else '/dev/null', tofile=f'b/{name}' if name in new else '/dev/null'))
    return ''.join(output)


def materialize(storage, project, fingerprint):
    # Exportação explícita em pasta nova, nunca na árvore do projeto cadastrado.
    with session(storage, project, write=True) as (conn, _):
        _, item = current_tree(conn, project)
        if item['sha256'] != fingerprint:
            raise CoreError('materialização exige digest da árvore atual')
        data = storage.settings.workspace / 'data'
        check_local_tree(storage.settings.workspace, data)
        for (root,) in conn.execute('SELECT caminho FROM projetos'):
            registered = Path(root)
            if data.is_relative_to(registered) or data.is_relative_to(registered.resolve()):
                raise CoreError('diretório de exportação sobrepõe raiz cadastrada; use workspace separado')
        directory = data / ('.eng-snapshot-' + uuid4().hex)
        with TemporaryDirectory(prefix='.eng-stage-', dir=data) as stage_name:
            staging = Path(stage_name) / 'payload'
            staging.mkdir(mode=0o700)
            dirs = {staging}
            for name, content in item['dados']['arquivos'].items():
                path = staging / path_of(name)
                for parent in reversed(path.relative_to(staging).parents):
                    folder = staging / parent
                    if folder not in dirs:
                        folder.mkdir(mode=0o700)
                        dirs.add(folder)
                with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600), 'wb') as file:
                    file.write(content.encode())
                    file.flush()
                    os.fsync(file.fileno())
            for folder in sorted(dirs, key=lambda p: -len(p.parts)):
                _sync_dir(folder)
            _publish_new(staging, directory)
            _sync_dir(data)
    return dict(diretorio=str(directory), arvore=fingerprint, arquivos=len(item['dados']['arquivos']), alterou_projeto=False)
