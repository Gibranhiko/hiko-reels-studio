"""Mantenimiento local. Ningún archivo se elimina por ser duplicado."""
import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import re
import stat
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1] / 'proyectos'
CACHE = re.compile(r'temporales/(?:escenas/[0-9a-f]{64}\.mp4|[0-9a-f]{16}/(?:concat\.txt|mezcla\.wav|[\w-]+\.(?:done|mp4)|[\w-]+-previous\.png))')
INDEX = 'registros/cache-studio.json'


def guard(path):
    info = path.lstat()
    if stat.S_ISLNK(info.st_mode) or getattr(info, 'st_file_attributes', 0) & 1024:
        raise ValueError(f'Enlace o punto de unión: {path}')
    if not (stat.S_ISREG(info.st_mode) or stat.S_ISDIR(info.st_mode)):
        raise ValueError(f'Archivo especial: {path}')
    return info


def project(name, root=ROOT):
    if not re.fullmatch('[a-z0-9][a-z0-9-]*', name):
        raise ValueError('Nombre de proyecto inválido')
    guard(root)
    path = root / name
    guard(path)
    if not path.is_dir():
        raise ValueError(name)
    return path


def digest(stream):
    h = hashlib.sha256()
    for block in iter(lambda: stream.read(1024 * 1024), b''):
        h.update(block)
    return h.hexdigest()


def sha(path):
    with path.open('rb') as stream:
        return digest(stream)


def walk(folder):
    guard(folder)
    for path in sorted(folder.iterdir()):
        info = guard(path)
        if stat.S_ISDIR(info.st_mode):
            yield from walk(path)
        else:
            yield path


def record(base, files):
    """Solo se llama tras validar el render. Registra rutas concretas del motor."""
    registry = base / INDEX
    registry.parent.mkdir(exist_ok=True)
    guard(registry.parent)
    if registry.exists() or registry.is_symlink():
        guard(registry)
        entries = json.loads(registry.read_text('utf8'))
    else:
        entries = {}
    for f in files:
        rel = f.relative_to(base).as_posix()
        if CACHE.fullmatch(rel) and f.is_file():
            entries[rel] = sha(f)
    with tempfile.NamedTemporaryFile('w', encoding='utf8', dir=registry.parent, delete=False) as out:
        json.dump(entries, out, indent=2)
    Path(out.name).replace(registry)


def inspect(base):
    files = {f.relative_to(base).as_posix(): f for f in walk(base)}
    index = json.loads(files[INDEX].read_text('utf8')) if INDEX in files else {}
    sizes = {k: f.stat().st_size for k, f in files.items()}
    groups = defaultdict(list)
    for key, size in sizes.items():
        if size:
            groups[size].append(key)
    matches = []
    for group in groups.values():
        if len(group) > 1:
            by_hash = defaultdict(list)
            for key in group:
                by_hash[sha(files[key])].append(key)
            matches.extend(g for g in by_hash.values() if len(g) > 1)
    config = files.get('proyecto.json')
    refs = json.dumps(json.loads(config.read_text('utf-8-sig')), ensure_ascii=False).replace('\\','/').lower() if config else ''
    safe = {k: index[k] for k, f in files.items()
            if CACHE.fullmatch(k) and k in index and f.name.lower() not in refs and 'temporales/' not in refs
            and f.stat().st_nlink == 1 and sha(f) == index[k]}
    return dict(files=len(files), bytes=sum(sizes.values()), duplicates=matches,
                duplicate_bytes=sum(sizes[g[0]]*(len(g)-1) for g in matches),
                candidates=safe, clean_bytes=sum(sizes[k] for k in safe))


def clean(base, apply=False):
    report = inspect(base)
    report['removed_bytes'] = 0
    if apply:
        for name, expected in report['candidates'].items():
            f = base / name
            for parent in (base, f.parent.parent, f.parent):
                guard(parent)
            info = guard(f)
            if info.st_nlink != 1 or sha(f) != expected:
                raise ValueError(f'Cambió {name}')
            f.unlink()
            report['removed_bytes'] += info.st_size
    return report


def archive(base, target, apply=False):
    report = inspect(base)
    paths = {}
    for f in walk(base):
        name = f.relative_to(base).as_posix()
        if name in report['candidates']:
            continue
        if any(re.search(r'(^\.env|\.key$|\.pem$|credentials|secretos|^\.git$|-key\.txt$)', x, re.I)
               for x in Path(name).parts):
            raise ValueError(f'Revisa el archivo privado antes de archivar: {name}')
        paths[name] = f
    if target.is_symlink():
        raise ValueError('Destino enlazado')
    target = target.resolve()
    if target.suffix.lower() != '.zip' or target.is_relative_to(base.resolve()) or target.exists():
        raise ValueError('Elige un ZIP nuevo fuera del proyecto')
    result = dict(archive=str(target), files=len(paths), verified=False, excluded=list(report['candidates']))
    if not apply:
        return result
    with zipfile.ZipFile(target, 'x', compression=zipfile.ZIP_DEFLATED, compresslevel=1) as z:
        for name, path in paths.items():
            z.write(path, name)
    with zipfile.ZipFile(target) as z:
        if set(z.namelist()) != set(paths):
            raise ValueError('Archivo incompleto')
        for name, path in paths.items():
            with z.open(name) as stream:
                if digest(stream) != sha(path):
                    raise ValueError(f'No coincide {name}')
    return dict(result, verified=True, sha256=sha(target), bytes=target.stat().st_size)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=('audit', 'clean', 'archive'))
    parser.add_argument('project')
    parser.add_argument('--apply', action='store_true')
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    base = project(args.project)
    if args.action == 'archive':
        if not args.output:
            parser.error('Falta --output archivo.zip')
        result = archive(base, args.output, args.apply)
    elif args.action == 'clean':
        result = clean(base, args.apply)
    else:
        result = inspect(base)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
