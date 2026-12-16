"""Fotos das análises (para comparar versões) e roteiros de teste, guardados por projeto em .cache/."""
import json
import os
import re
import time

HERE = os.path.dirname(os.path.abspath(__file__))
BASE = os.path.join(HERE, '.cache')
MAX_SNAPS = 40


def _safe(pid):
    return re.sub(r'[^\w\-]', '', pid or '') or 'x'


def flat_schema(s, prefix='', out=None, depth=0):
    """Achata um schema em {caminho: 'tipo[!]'} (! = obrigatório)."""
    out = {} if out is None else out
    if not isinstance(s, dict) or depth > 6:
        return out
    if s.get('type') == 'array' and s.get('items'):
        return flat_schema(s['items'], prefix + '[]', out, depth + 1)
    props = s.get('properties') or []
    if isinstance(props, dict):
        props = [{'name': k, **(v if isinstance(v, dict) else {})} for k, v in props.items()]
    for p in props:
        if not isinstance(p, dict):
            continue
        path = (prefix + '.' if prefix else '') + str(p.get('name', '?'))
        req = 'obrigatório' in (p.get('rules') or []) or p.get('required') is True
        out[path] = str(p.get('type') or (p.get('schema') or {}).get('type') or '') + ('!' if req else '')
        if p.get('schema'):
            flat_schema(p['schema'], path, out, depth + 1)
    return out


def compact(data):
    routes = {}
    for r in data.get('routes', []):
        routes[r['id']] = {
            'method': r['method'], 'path': r['path'], 'group': r.get('controller', ''), 'summary': r.get('summary', ''),
            'public': bool(r.get('public')),
            'in': flat_schema((r.get('body') or {}).get('schema')), 'inType': (r.get('body') or {}).get('type', ''),
            'out': flat_schema((r.get('response') or {}).get('schema')), 'outType': (r.get('response') or {}).get('type', ''),
            'params': sorted([p['name'] for p in r.get('pathParams', [])] + ['?' + p['name'] + ('!' if p.get('required') else '') for p in r.get('queryParams', [])]),
            'tables': r.get('tableOps', {}),
            'flow': [f"{s['class'].split(' (')[0]}.{s['method']}" for s in r.get('flow', []) if s.get('depth', 0) > 0][:40],
            'issues': sorted({f"{i['rule']}|{i.get('where', '')}" for i in r.get('issues', [])}),
        }
    issues = {}
    for r in data.get('routes', []):
        for i in r.get('issues', []):
            k = f"{i['rule']}|{i.get('file', '')}|{i.get('where', '')}"
            issues.setdefault(k, {'rule': i['rule'], 'title': i.get('title', ''), 'severity': i.get('severity', ''), 'where': i.get('where', ''), 'file': i.get('file', ''), 'line': i.get('line', 0)})
    return {'routes': routes, 'issues': issues, 'tables': sorted(data.get('tables', {}).keys())}


def _dir(pid):
    d = os.path.join(BASE, 'snaps', _safe(pid))
    os.makedirs(d, exist_ok=True)
    return d


def save_snapshot(pid, data):
    d = _dir(pid)
    snap = {'id': time.strftime('%Y%m%d-%H%M%S'), 'at': data.get('scannedAt'), 'name': '', 'version': data.get('version'),
            'stats': {'routes': len(data.get('routes', [])), 'issues': sum(len(r.get('issues', [])) for r in data.get('routes', []))},
            **compact(data)}
    files = sorted(f for f in os.listdir(d) if f.endswith('.json'))
    if files:
        try:
            last = json.load(open(os.path.join(d, files[-1]), encoding='utf-8'))
            if last.get('routes') == snap['routes'] and last.get('issues') == snap['issues']:
                return last['id']
        except (OSError, ValueError):
            pass
    with open(os.path.join(d, snap['id'] + '.json'), 'w', encoding='utf-8') as f:
        json.dump(snap, f, ensure_ascii=False)
    files = sorted(f for f in os.listdir(d) if f.endswith('.json'))
    named = set()
    for f in files:
        try:
            if json.load(open(os.path.join(d, f), encoding='utf-8')).get('name'):
                named.add(f)
        except (OSError, ValueError):
            pass
    unnamed = [f for f in files if f not in named]
    for f in unnamed[:max(0, len(unnamed) - MAX_SNAPS)]:
        os.remove(os.path.join(d, f))
    return snap['id']


def list_snaps(pid):
    d, out = _dir(pid), []
    for f in sorted(os.listdir(d), reverse=True):
        if f.endswith('.json'):
            try:
                s = json.load(open(os.path.join(d, f), encoding='utf-8'))
                out.append({k: s.get(k) for k in ('id', 'at', 'name', 'version', 'stats')})
            except (OSError, ValueError):
                pass
    return out


def get_snap(pid, sid):
    p = os.path.join(_dir(pid), _safe(sid) + '.json')
    return json.load(open(p, encoding='utf-8')) if os.path.exists(p) else None


def name_snap(pid, sid, name):
    s = get_snap(pid, sid)
    if not s:
        raise ValueError('Foto não encontrada')
    s['name'] = (name or '').strip()[:60]
    with open(os.path.join(_dir(pid), _safe(sid) + '.json'), 'w', encoding='utf-8') as f:
        json.dump(s, f, ensure_ascii=False)
    return {'ok': True}


def _suites_path(pid):
    d = os.path.join(BASE, 'suites')
    os.makedirs(d, exist_ok=True)
    return os.path.join(d, _safe(pid) + '.json')


def get_suites(pid):
    p = _suites_path(pid)
    return json.load(open(p, encoding='utf-8')) if os.path.exists(p) else []


def save_suites(pid, suites):
    with open(_suites_path(pid), 'w', encoding='utf-8') as f:
        json.dump(suites, f, ensure_ascii=False, indent=1)
    return {'ok': True}
