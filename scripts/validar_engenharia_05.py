"""Repete a regressão em uma cópia privada de fontes, testes e fixtures locais."""
from hashlib import sha256
from pathlib import Path
import os
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
BASELINES = ROOT / 'docs/validation/baselines'
DB = ROOT / 'data/studio.sqlite3'
CASE = re.compile(r'^(test_\S+) \(([^)]+)\)(?: \S.*)? \.\.\. ok$', re.M)
FIXTURES = (Path('scripts/validar_codex_033.py'), Path('scripts/validar_confinamento_033.py'))


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def main():
    mode = sys.argv[2] if len(sys.argv) == 3 else ''
    unified = mode == '--unificado'
    preflight, studio = mode == '--preflight', mode == '--studio' or unified
    if len(sys.argv) != 2 and not (preflight or studio):
        raise SystemExit('uso: validar_engenharia_05.py <candidato-privado> [--preflight|--studio|--unificado]')
    snapshot = Path(sys.argv[1]).resolve(strict=True)
    scratch = Path(tempfile.gettempdir()).resolve()
    if snapshot.parent != scratch or snapshot == ROOT or any(snapshot.iterdir()) or snapshot.stat().st_mode & 0o077:
        raise SystemExit('candidato deve ser uma pasta privada vazia dentro de TMPDIR')
    patterns = ['engrenagem/**/*.py', 'tests/*.py', 'engrenagem/studio_assets/*']
    if studio:
        patterns.extend(('tests/studio*.mjs', 'scripts/demo_studio_06.py', 'scripts/verificar_studio_browser_06.py'))
    if (ROOT / 'tests/test_unified.py').is_file():
        patterns.append('scripts/demo_unificada_07.py')
    files = sorted({*FIXTURES, *(p.relative_to(ROOT) for pattern in patterns for p in ROOT.glob(pattern))})
    for path in files:
        source = ROOT / path
        if not source.is_file() or source.resolve() != source:
            raise SystemExit(f'fonte ausente ou com symlink: {path}')
    manifest = {p: digest(ROOT / p) for p in files}
    for path in files:
        target = snapshot / path
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / path, target)
        if digest(target) != manifest[path]:
            raise SystemExit(f'snapshot divergente: {path}')
        target.chmod(0o400)
        print(manifest[path], ' ', path, sep='')
    print(f'candidato privado: {snapshot.name}')
    phase, expected = (6, 180) if unified else (5, 172) if studio else (4, 155)
    baseline = set((BASELINES / f'phase{phase:02}.txt').read_text(encoding='utf-8').splitlines())
    if len(baseline) != expected:
        raise SystemExit(f'baseline não contém os {expected} nomes esperados')
    before = digest(DB) if DB.exists() else None
    print('banco antes:', before, flush=True)
    runs, success = [], True
    for python in (sys.executable, '/usr/bin/python3'):
        version = subprocess.run([python, '--version'], capture_output=True, text=True, check=True).stdout.strip()
        argv = [python, '-B', '-W', 'error::ResourceWarning', '-m', 'unittest']
        if preflight:
            argv.extend(('-v', 'test_codex_smoke', 'test_connector_gate.ContainmentProbeTests'))
        else:
            argv.extend(('discover', '-s', 'tests', '-v'))
        print(f'\n$ {argv}\n{version}', flush=True)
        env = {key: os.environ[key] for key in ('HOME', 'TMPDIR', 'PATH', 'LANG', 'LC_ALL') if key in os.environ}
        env.update(GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL=os.devnull)
        if preflight:
            env['PYTHONPATH'] = 'tests'
        result = subprocess.run(argv, cwd=snapshot, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                text=True, errors='replace', timeout=450, check=False)
        print(result.stdout, end='', flush=True)
        cases = [f'{cls}.{test}' for test, cls in CASE.findall(result.stdout)]
        unique = set(cases)
        count = re.search(r'^Ran (\d+) tests? in ', result.stdout, re.M)
        passed = (result.returncode == 0 and bool(count) and len(unique) == len(cases) == int(count[1])
                  and (unique <= baseline and len(unique) == 9 if preflight else baseline <= unique)
                  and '\nOK\n' in result.stdout and 'ResourceWarning:' not in result.stdout)
        success &= passed
        runs.append(unique)
        print(f'GATE {version}: {"PASS" if passed else "FAIL"}; casos={len(unique)}; novos={len(unique - baseline)}', flush=True)
    after = digest(DB) if DB.exists() else None
    unchanged = all(digest(ROOT / path) == expected and digest(snapshot / path) == expected
                    for path, expected in manifest.items())
    print(f'banco depois: {after}\nmanifesto preservado: {unchanged}', flush=True)
    return 0 if success and runs[0] == runs[1] and before == after and unchanged else 1


if __name__ == '__main__':
    raise SystemExit(main())
