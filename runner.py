"""Roda roteiros de teste do RouteDoc fora do navegador (CI/linha de comando).

O arquivo vem do botão "Exportar para CI" da aba Testes. Uso:

    python routedoc.py test roteiro.json --var baseUrl=https://api-hml.exemplo.com --junit resultado.xml

Variáveis: --var k=v, ou variável de ambiente RD_<NOME> (ex.: RD_TOKEN para {{token}}).
Passos que gravam dados (POST/PUT/PATCH/DELETE) só rodam com --allow-writes.
Código de saída: 0 tudo passou, 1 algum passo falhou, 2 erro de uso/arquivo.
"""
import json
import os
import re
import ssl
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from xml.sax.saxutils import escape as xesc

VAR_RE = re.compile(r'\{\{(\w+)\}\}')
WRITE = {'POST', 'PUT', 'PATCH', 'DELETE'}


def status_ok(expect, status):
    for e in re.split(r'[,\s]+', str(expect or '2xx')):
        if not e:
            continue
        if re.fullmatch(r'\dxx', e, re.I):
            if str(status)[:1] == e[0]:
                return True
        elif e.isdigit() and int(e) == status:
            return True
    return False


def get_path(obj, path):
    cur = obj
    for k in str(path).split('.'):
        if cur is None:
            return None
        if isinstance(cur, list) and k.isdigit():
            i = int(k)
            cur = cur[i] if i < len(cur) else None
        elif isinstance(cur, dict):
            cur = cur.get(k)
        else:
            return None
    return cur


class Runner:
    def __init__(self, suite, vars_=None, allow_writes=False, timeout=30, insecure=True, out=None):
        self.suite = suite
        self.vars = {**{k: str(v) for k, v in (suite.get('vars') or {}).items()}}
        for k in list(self.vars) + [m for s in suite.get('steps', []) for m in VAR_RE.findall(json.dumps(s))]:
            env = os.environ.get('RD_' + k.upper())
            if env is not None:
                self.vars[k] = env
        self.vars.update(vars_ or {})
        self.allow_writes = allow_writes
        self.timeout = timeout
        self.out = out or sys.stdout
        self.ctx = ssl.create_default_context()
        if insecure:
            self.ctx.check_hostname = False
            self.ctx.verify_mode = ssl.CERT_NONE

    def interp(self, s):
        return VAR_RE.sub(lambda m: self.vars.get(m.group(1), m.group(0)), str(s or ''))

    def build(self, st):
        rq = st['request']
        path = re.sub(r'\{(\w+)\}', lambda m: urllib.parse.quote(self.interp(rq.get('path', {}).get(m.group(1), '')), safe=''), rq['path_template'])
        qs = '&'.join(urllib.parse.quote(q['k']) + '=' + urllib.parse.quote(self.interp(q.get('v', ''))) for q in rq.get('query', []) if q.get('k'))
        base = self.interp('{{baseUrl}}').rstrip('/')
        url = base + path + ('?' + qs if qs else '')
        headers = {}
        for k, v in (rq.get('headers') or {}).items():
            iv = self.interp(v)
            if iv and not VAR_RE.search(iv):
                headers[k] = iv
        body = rq.get('body')
        body = self.interp(body) if body else None
        return {'method': rq['method'], 'url': url, 'headers': headers, 'body': body}

    def send(self, q):
        data = q['body'].encode('utf-8') if q['body'] else None
        r = urllib.request.Request(q['url'], data=data, method=q['method'])
        for k, v in q['headers'].items():
            r.add_header(k, v)
        t = time.time()
        try:
            with urllib.request.urlopen(r, timeout=self.timeout, context=self.ctx) as resp:
                raw, status = resp.read(), resp.status
        except urllib.error.HTTPError as e:
            raw, status = e.read(), e.code
            e.close()
        except Exception as e:  # noqa: BLE001
            return {'error': str(e), 'ms': int((time.time() - t) * 1000)}
        return {'status': status, 'body': raw.decode('utf-8', errors='replace'), 'ms': int((time.time() - t) * 1000)}

    def run_step(self, st):
        rq = st['request']
        if rq['method'] in WRITE and not self.allow_writes:
            return {'state': 'skip', 'checks': [{'ok': None, 'msg': f'{rq["method"]} grava dados: use --allow-writes para rodar'}]}
        q = self.build(st)
        checks = []
        if not q['url'].startswith(('http://', 'https://')):
            return {'state': 'fail', 'req': q, 'checks': [{'ok': False, 'msg': 'baseUrl não definida (use --var baseUrl=...)'}]}
        unresolved = sorted(set(VAR_RE.findall(q['url'] + json.dumps(q['headers']) + (q['body'] or ''))))
        if unresolved:
            checks.append({'warn': True, 'msg': 'Variáveis sem valor: ' + ' '.join('{{%s}}' % u for u in unresolved)})
        res = self.send(q)
        exp = st.get('expect') or {}
        if res.get('error'):
            checks.append({'ok': False, 'msg': 'Falha de conexão: ' + res['error']})
        else:
            checks.append({'ok': status_ok(exp.get('status', '2xx'), res['status']), 'msg': f'Status {res["status"]} (esperado {exp.get("status", "2xx")})'})
            if exp.get('maxMs'):
                checks.append({'ok': res['ms'] <= exp['maxMs'], 'msg': f'Tempo {res["ms"]} ms (máximo {exp["maxMs"]} ms)'})
            try:
                j = json.loads(res['body'])
            except ValueError:
                j = None
            for pth in exp.get('has', []):
                ok = j is not None and get_path(j, pth) is not None
                checks.append({'ok': ok, 'msg': f'Campo "{pth}" {"presente" if ok else "ausente"}'})
            props = st.get('responseProps') or []
            if exp.get('schema') and props and j is not None and res['status'] < 300:
                obj = j[0] if isinstance(j, list) and j else (j.get('items', [None])[0] if isinstance(j, dict) and isinstance(j.get('items'), list) and j['items'] else j)
                if isinstance(obj, dict):
                    keys = {k.lower() for k in obj}
                    miss = [p for p in props if str(p).lower() not in keys]
                    checks.append({'warn': True, 'msg': f'Resposta sem {len(miss)} campo(s) do tipo: {", ".join(miss[:6])}'} if miss else {'ok': True, 'msg': 'Resposta bate com o tipo declarado'})
            for c in st.get('captures', []):
                v = get_path(j, c['p']) if j is not None else None
                if v is not None:
                    self.vars[c['v']] = json.dumps(v) if isinstance(v, (dict, list)) else str(v)
                    checks.append({'ok': True, 'msg': f'{{{{{c["v"]}}}}} capturado'})
                else:
                    checks.append({'ok': False, 'msg': f'Não achei "{c["p"]}" para capturar {{{{{c["v"]}}}}}'})
        failed = any(c.get('ok') is False for c in checks)
        return {'state': 'fail' if failed else 'pass', 'status': res.get('status'), 'ms': res.get('ms'), 'checks': checks, 'req': q}

    def run(self):
        results = []
        for i, st in enumerate(self.suite.get('steps', []), 1):
            r = self.run_step(st)
            results.append(r)
            icon = {'pass': 'OK  ', 'fail': 'FALHA', 'skip': 'PULO'}[r['state']]
            print(f'{icon} {i:>2}. {st["request"]["method"]} {st["request"]["path_template"]}'
                  + (f'  [{r["status"]} · {r["ms"]} ms]' if r.get('status') else ''), file=self.out)
            for c in r['checks']:
                if c.get('ok') is False or c.get('warn') or r['state'] == 'skip':
                    print('       - ' + c['msg'], file=self.out)
        return results


def junit(suite, results):
    steps = suite.get('steps', [])
    fails = sum(r['state'] == 'fail' for r in results)
    skips = sum(r['state'] == 'skip' for r in results)
    tot = sum((r.get('ms') or 0) for r in results) / 1000
    name = xesc(suite.get('name', 'RouteDoc'), {'"': '&quot;'})
    out = [f'<?xml version="1.0" encoding="UTF-8"?>',
           f'<testsuites name="RouteDoc" tests="{len(results)}" failures="{fails}" skipped="{skips}" time="{tot:.3f}">',
           f'  <testsuite name="{name}" tests="{len(results)}" failures="{fails}" skipped="{skips}" time="{tot:.3f}">']
    for i, (st, r) in enumerate(zip(steps, results), 1):
        rq = st['request']
        tn = xesc(f'{i}. {rq["method"]} {rq["path_template"]}', {'"': '&quot;'})
        out.append(f'    <testcase classname="{name}" name="{tn}" time="{(r.get("ms") or 0) / 1000:.3f}">')
        msgs = xesc('\n'.join(c['msg'] for c in r['checks']))
        if r['state'] == 'fail':
            first = xesc(next(c['msg'] for c in r['checks'] if c.get('ok') is False), {'"': '&quot;'})
            out.append(f'      <failure message="{first}">{msgs}</failure>')
        elif r['state'] == 'skip':
            out.append(f'      <skipped message="{xesc(r["checks"][0]["msg"], {chr(34): "&quot;"})}"/>')
        else:
            out.append(f'      <system-out>{msgs}</system-out>')
        out.append('    </testcase>')
    out += ['  </testsuite>', '</testsuites>']
    return '\n'.join(out) + '\n'


def main(argv):
    import argparse
    ap = argparse.ArgumentParser(prog='routedoc.py test', description='Roda um roteiro exportado da aba Testes.')
    ap.add_argument('arquivo', help='JSON exportado pelo botão "Exportar para CI"')
    ap.add_argument('--var', action='append', default=[], metavar='NOME=VALOR', help='define ou sobrescreve uma variável (pode repetir)')
    ap.add_argument('--junit', metavar='ARQ', help='grava o resultado em JUnit XML')
    ap.add_argument('--allow-writes', action='store_true', help='permite passos POST/PUT/PATCH/DELETE')
    ap.add_argument('--timeout', type=int, default=30, help='tempo máximo por requisição, em segundos')
    ap.add_argument('--strict-tls', action='store_true', help='verifica o certificado HTTPS')
    a = ap.parse_args(argv)
    for st in (sys.stdout, sys.stderr):
        try:
            st.reconfigure(encoding='utf-8', errors='replace')
        except (AttributeError, ValueError):
            pass
    try:
        with open(a.arquivo, encoding='utf-8') as f:
            suite = json.load(f)
        if suite.get('format') != 'routedoc-suite/1':
            raise ValueError('arquivo não é um roteiro do RouteDoc (format routedoc-suite/1)')
    except (OSError, ValueError) as e:
        print('erro:', e, file=sys.stderr)
        return 2
    vars_ = {}
    for kv in a.var:
        if '=' not in kv:
            print(f'erro: --var precisa de NOME=VALOR (veio "{kv}")', file=sys.stderr)
            return 2
        k, v = kv.split('=', 1)
        vars_[k.strip()] = v
    print(f'RouteDoc · roteiro "{suite.get("name")}" · {len(suite.get("steps", []))} passo(s)')
    rn = Runner(suite, vars_, a.allow_writes, a.timeout, not a.strict_tls)
    results = rn.run()
    if a.junit:
        with open(a.junit, 'w', encoding='utf-8') as f:
            f.write(junit(suite, results))
    p, fl, sk = (sum(r['state'] == s for r in results) for s in ('pass', 'fail', 'skip'))
    print(f'\n{p} passaram · {fl} falharam · {sk} pulados')
    return 1 if fl else 0
