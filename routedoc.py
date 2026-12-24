"""RouteDoc: documentador de rotas com explicação lógica, mapa interligado e cliente HTTP.

Uso:
  python routedoc.py                         # abre no navegador com os projetos salvos
  python routedoc.py serve --no-open         # só sobe o servidor
  python routedoc.py serve --src C:/proj/src # já adiciona/abre esta pasta
  python routedoc.py serve --src https://localhost:7001/swagger
  python routedoc.py scan --src C:/proj/src -o routes.json
"""
import argparse
import contextlib
import gc
import hashlib
import http.server
import json
import os
import re
import socketserver
import ssl
import string
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser

if sys.version_info < (3, 10):
    sys.exit('O RouteDoc precisa do Python 3.10 ou mais novo. Baixe em https://www.python.org/downloads/')

VERSAO = '1.2.0'  # único lugar; as páginas mostram a versão da última release
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import ai  # noqa: E402
import db  # noqa: E402
import snaps  # noqa: E402

PROJECTS_PATH = os.path.join(HERE, 'projects.json')
SEEN_PATH = os.path.join(HERE, '.cache', 'novidades.json')  # aqui e não no navegador, que esquece se a porta mudar
SKIP = ('bin', 'obj', 'node_modules', '.git', '.vs', 'wwwroot')


def is_url(s):
    return s.strip().lower().startswith(('http://', 'https://'))


def detect_folder(src):
    for dp, dns, fns in os.walk(src):
        dns[:] = [d for d in dns if d not in SKIP]
        if any(f.endswith(('.csproj', '.cs')) for f in fns):
            return 'csharp'
    for dp, dns, fns in os.walk(src):
        dns[:] = [d for d in dns if d not in SKIP]
        for f in fns:
            if f.lower() in ('openapi.json', 'swagger.json'):
                return 'openapi-file:' + os.path.join(dp, f)
    return None


def signature(src):
    """Muda quando algum .cs ou .json é criado, apagado ou salvo."""
    total, latest, size, stack = 0, 0, 0, [src]
    while stack:
        try:
            entries = list(os.scandir(stack.pop()))
        except OSError:
            continue
        for e in entries:
            try:
                if e.is_dir():
                    if e.name not in SKIP and not (e.is_symlink() or (hasattr(e, 'is_junction') and e.is_junction())):
                        stack.append(e.path)
                elif e.name.endswith(('.cs', '.json')):
                    st = e.stat()  # no Windows já vem com a listagem, sem abrir o arquivo
                    total += 1
                    latest = max(latest, st.st_mtime_ns)
                    size += st.st_size
            except OSError:
                continue
    return f'{total}-{latest}-{size}'


URL_TTL = 300        # segundos até conferir de novo um Swagger online
SLIM_ABOVE = 300     # acima disso, a lista vai leve e o detalhe de cada rota vai sob demanda
SPEC_CACHE = os.path.join(HERE, '.cache', 'online')
CODE_CACHE = os.path.join(HERE, '.cache', 'codigo')  # o que já foi lido de cada pasta, para abrir mais rápido


@contextlib.contextmanager
def no_gc():
    """Pausa o coletor de lixo: a análise cria milhões de objetos que continuam em uso."""
    on = gc.isenabled()
    gc.disable()
    try:
        yield
    finally:
        if on:
            gc.enable()


class Project:
    def __init__(self, pid, name, source, focus=None):
        self.id, self.name, self.source, self.focus = pid, name, source, focus
        self.kind = 'openapi' if is_url(source) else 'folder'
        self.lock = threading.Lock()
        self.sig, self.data, self.version, self.error = None, None, 0, None
        self.raw = None            # JSON já pronto para o navegador
        self.checked = 0.0         # última conferência do link
        self.offline = None        # motivo, quando está usando a cópia salva
        self.refreshing = False
        self.copy_at = None        # data da cópia em uso, enquanto o link ainda não foi conferido
        self.next_look = 0.0       # quando vale a pena percorrer a pasta de novo

    def info(self):
        return {'id': self.id, 'name': self.name, 'source': self.source, 'focus': self.focus, 'kind': self.kind,
                'routes': len(self.data['routes']) if self.data else None, 'error': self.error}

    def status(self):
        return {'version': self.version, 'error': self.error, 'offline': self.offline, 'copyAt': self.copy_at,
                'checkedAt': time.strftime('%H:%M', time.localtime(self.checked)) if self.checked else None}

    def _cache_path(self):
        return os.path.join(SPEC_CACHE, self.id + '.json')

    def _read_online(self):
        """Lê o Swagger do link. Sem rede, usa a última cópia salva. Devolve None se nada mudou."""
        from adapters import openapi
        saved = {}
        if os.path.exists(self._cache_path()):
            try:
                with open(self._cache_path(), encoding='utf-8') as f:
                    saved = json.load(f)
            except ValueError:
                saved = {}
        try:
            spec = None
            if saved.get('url'):
                cond = {k: v for k, v in (('If-None-Match', saved.get('etag')), ('If-Modified-Since', saved.get('modified'))) if v}
                try:
                    code, text, hdrs = openapi.download(saved['url'], cond)
                    spec = saved['spec'] if code == 304 else openapi.parse_spec(text)
                    url = saved['url']
                except (openapi.SpecError, urllib.error.HTTPError):
                    spec = None  # o documento mudou de lugar: procura de novo
            if spec is None:
                doc = openapi.discover(self.source)[0]
                url = doc['url']
                if doc.get('spec'):
                    spec, hdrs = doc['spec'], doc.get('headers') or {}
                else:
                    _, text, hdrs = openapi.download(url)
                    spec = openapi.parse_spec(text)
            self.offline, self.checked, self.copy_at = None, time.time(), None
            if self.data and spec == saved.get('spec'):
                return None
            os.makedirs(SPEC_CACHE, exist_ok=True)
            tmp = self._cache_path() + '.tmp'
            with open(tmp, 'w', encoding='utf-8') as f:
                json.dump({'url': url, 'etag': hdrs.get('etag'), 'modified': hdrs.get('last-modified'),
                           'at': time.strftime('%d/%m/%Y %H:%M'), 'spec': spec}, f, ensure_ascii=False)
            os.replace(tmp, self._cache_path())
            return openapi.scan(url, spec)
        except Exception as e:  # noqa: BLE001
            why = openapi.explain(e, self.source)
            if not saved.get('spec'):
                raise openapi.SpecError(why) from None
            self.offline, self.checked = {'why': why, 'at': saved.get('at', '')}, time.time()
            self.copy_at = None
            return None if self.data else openapi.scan(saved['url'], saved['spec'])

    def _scan(self):
        if self.kind == 'openapi':
            return self._read_online()
        det = detect_folder(self.source)
        if det == 'csharp':
            from adapters import csharp
            csharp.CACHE_DIR = CODE_CACHE
            data = csharp.scan(self.source)
            if self.focus:
                f = os.path.normcase(os.path.abspath(self.focus)) + os.sep
                data['routes'] = [r for r in data['routes'] if os.path.normcase(r.get('abspath') or '').startswith(f)]
                keep = {r['id'] for r in data['routes']}
                for t in data['tables'].values():
                    t['reads'] = [x for x in t['reads'] if x in keep]
                    t['writes'] = [x for x in t['writes'] if x in keep]
            return data
        if det and det.startswith('openapi-file:'):
            from adapters import openapi
            path = det.split(':', 1)[1]
            with open(path, 'rb') as f:
                return openapi.scan(path, openapi.parse_spec(openapi.decode(f.read())))
        raise RuntimeError('Nenhuma stack suportada nesta pasta (C#/ASP.NET Core ou arquivo openapi.json).')

    def get(self, wait=True):
        """Análise atual. Com wait=False, um link vencido é conferido em segundo plano."""
        if self.kind == 'openapi' and self.data and self.sig is not None:
            if time.time() - self.checked < URL_TTL:
                return self.data
            if not wait:
                if not self.refreshing:
                    self.refreshing = True
                    threading.Thread(target=self._refresh, daemon=True).start()
                return self.data
        if self.kind == 'folder' and not wait and self.data and self.sig is not None and time.time() < self.next_look:
            return self.data
        with self.lock:
            sig = 'url' if self.kind == 'openapi' else self._look()
            stale = self.kind == 'openapi' and time.time() - self.checked >= URL_TTL
            if sig != self.sig or stale:
                t = time.time()
                try:
                    with no_gc():
                        data = self._scan()
                    self.error = None
                except Exception as e:  # noqa: BLE001
                    self.error = str(e)
                    if self.data:
                        return self.data
                    raise
                if data is None:
                    self.sig = sig
                    return self.data
                h = self._hash(data)
                if self.data and h == (self.data.get('_hash') or self._hash(self.data)):
                    self.sig = sig
                    return self.data
                self._publish(data, sig, h, t)
            return self.data

    def _look(self):
        """Assinatura da pasta. Pastas grandes são percorridas com menos frequência (cerca de 3% do tempo)."""
        t = time.time()
        sig = signature(self.source)
        self.next_look = time.time() + min(30, max(3, (time.time() - t) * 30))
        return sig

    def open_copy(self):
        """Projeto por link: abre já com a última cópia salva. O link é conferido depois, em segundo plano."""
        if self.kind != 'openapi' or self.data or not os.path.exists(self._cache_path()):
            return
        with self.lock:
            if self.data:
                return
            from adapters import openapi
            t = time.time()
            try:
                with no_gc(), open(self._cache_path(), encoding='utf-8') as f:
                    saved = json.load(f)
                    data = openapi.scan(saved['url'], saved['spec'])
            except Exception as e:  # noqa: BLE001
                print(f'[routedoc] {self.name}: cópia salva ignorada ({e})')
                return
            self.copy_at = saved.get('at') or '?'
            self._publish(data, 'url', None, t, snap=False)  # a foto já foi tirada quando a cópia foi lida

    @staticmethod
    def _hash(data):
        return hashlib.sha1(json.dumps([data['routes'], data['types']]).encode()).hexdigest()

    def _publish(self, data, sig, h, t, snap=True):
        prev = {r['id'] for r in (self.data or {}).get('routes', [])}
        cur = {r['id'] for r in data['routes']}
        data['changes'] = {'added': sorted(cur - prev) if self.data else [], 'removed': sorted(prev - cur) if self.data else []}
        self.version += 1
        data.update(version=self.version, scannedAt=time.strftime('%Y-%m-%d %H:%M:%S'),
                    scanMs=int((time.time() - t) * 1000), projectId=self.id, projectName=self.name,
                    source=data.get('source', self.source), _hash=h)
        self.raw = self._payload(data)
        self.data, self.sig = data, sig
        try:
            if snap:
                snaps.save_snapshot(self.id, data)
        except Exception as e:  # noqa: BLE001
            print('[routedoc] foto não salva:', e)
        print(f"[routedoc] {self.name}: v{self.version}, {len(data['routes'])} rotas em {data['scanMs']} ms")

    def _refresh(self):
        try:
            self.get()
        except Exception as e:  # noqa: BLE001
            self.error = str(e)
        finally:
            self.refreshing = False

    @staticmethod
    def _payload(data):
        if data['stack'].startswith('OpenAPI') and len(data['routes']) > SLIM_ABOVE:
            from adapters import openapi
            data = {**data, 'routes': [openapi.slim_route(r) for r in data['routes']]}
        return json.dumps(data, ensure_ascii=False, separators=(',', ':')).encode('utf-8')


class Registry:
    def __init__(self):
        self.projects = {}
        self.lock = threading.Lock()
        self.used_before = os.path.exists(PROJECTS_PATH) or os.path.exists(ai.CFG_PATH)  # antes de gravar qualquer coisa
        if os.path.exists(PROJECTS_PATH):
            with open(PROJECTS_PATH, encoding='utf-8') as f:
                for p in json.load(f):
                    self.projects[p['id']] = Project(p['id'], p['name'], p['source'], p.get('focus'))

    def save(self):
        with open(PROJECTS_PATH, 'w', encoding='utf-8') as f:
            json.dump([{'id': p.id, 'name': p.name, 'source': p.source, 'focus': p.focus} for p in self.projects.values()], f, indent=2, ensure_ascii=False)

    def add(self, source, name=None, focus=None):
        source = source.strip().strip('"')
        if not is_url(source):
            source = os.path.abspath(os.path.expanduser(source))
            if not os.path.isdir(source):
                raise RuntimeError('Pasta não encontrada: ' + source)
        if focus:
            focus = os.path.abspath(focus)
            name = name or os.path.basename(focus)
        for p in self.projects.values():
            if p.source.lower() == source.lower() and (p.focus or '').lower() == (focus or '').lower():
                return p
        if not name:
            if is_url(source):
                name = urllib.parse.urlparse(source).netloc
            else:
                parts = os.path.normpath(source).split(os.sep)
                name = parts[-2] if parts[-1].lower() == 'src' and len(parts) > 1 else parts[-1]
        pid = hashlib.sha1((source + '|' + (focus or '')).lower().encode()).hexdigest()[:8] if focus else hashlib.sha1(source.lower().encode()).hexdigest()[:8]
        with self.lock:
            self.projects[pid] = Project(pid, name, source, focus)
            self.save()
        return self.projects[pid]

    def remove(self, pid):
        with self.lock:
            p = self.projects.pop(pid, None)
            self.save()
            if p and p.kind == 'folder' and all(x.source != p.source for x in self.projects.values()):
                from adapters import csharp
                csharp.CACHE_DIR = CODE_CACHE
                csharp.forget(p.source)
            if p and os.path.exists(p._cache_path()):
                os.remove(p._cache_path())

    def get(self, pid):
        if pid and pid in self.projects:
            return self.projects[pid]
        return next(iter(self.projects.values()), None)


def why_failed(e):
    """Motivo de uma requisição que nem chegou a ter resposta, para explicar em palavras simples."""
    r = getattr(e, 'reason', e)
    text = f'{e} {r}'.lower()
    if isinstance(r, ConnectionRefusedError) or '10061' in text or 'refused' in text:
        return 'refused'
    if isinstance(r, TimeoutError) or 'timed out' in text or '10060' in text:
        return 'timeout'
    if 'getaddrinfo' in text or '11001' in text or 'name or service' in text or 'nodename' in text:
        return 'dns'
    if isinstance(r, ssl.SSLError) or 'ssl' in text or 'certificate' in text:
        return 'ssl'
    if 'unknown url type' in text or 'no host given' in text:
        return 'url'
    return 'other'


def news_seen():
    """Versão das últimas novidades já vistas, ou None."""
    try:
        with open(SEEN_PATH, encoding='utf-8') as f:
            return json.load(f).get('versao')
    except (OSError, ValueError, AttributeError):
        return None


def mark_news_seen():
    try:
        os.makedirs(os.path.dirname(SEEN_PATH), exist_ok=True)
        with open(SEEN_PATH, 'w', encoding='utf-8') as f:
            json.dump({'versao': VERSAO}, f)
        return True
    except OSError:
        return False


def list_dir(path):
    if not path:
        if os.name == 'nt':
            drives = [f'{d}:\\' for d in string.ascii_uppercase if os.path.exists(f'{d}:\\')]
            home = os.path.expanduser('~')
            return {'path': '', 'parent': None, 'dirs': [{'name': 'Desktop', 'path': os.path.join(home, 'Desktop')},
                                                         {'name': 'Home', 'path': home}] + [{'name': d, 'path': d} for d in drives]}
        path = '/'
    path = os.path.abspath(path)
    dirs = []
    try:
        for e in sorted(os.scandir(path), key=lambda e: e.name.lower()):
            if e.is_dir() and not e.name.startswith('.') and e.name not in SKIP:
                dirs.append({'name': e.name, 'path': e.path})
    except OSError as e:
        return {'path': path, 'parent': os.path.dirname(path), 'dirs': [], 'error': str(e)}
    parent = os.path.dirname(path)
    marks = [f for f in os.listdir(path) if f.endswith(('.sln', '.csproj', 'package.json', 'openapi.json', 'swagger.json'))] if os.path.isdir(path) else []
    return {'path': path, 'parent': parent if parent != path else '', 'dirs': dirs[:400], 'marks': marks}


API_HINT = re.compile(r'AddControllers|MapControllers|MapGet\(|MapPost\(|AddSwaggerGen|WebApplication\.CreateBuilder|UseMvc', re.I)


def find_apis(root, max_depth=5):
    """Lista projetos de API dentro de uma pasta (solução com vários projetos, monorepo etc.)."""
    out = []
    root = os.path.abspath(root)
    if not os.path.isdir(root):
        return out
    base = root.count(os.sep)
    for dp, dns, fns in os.walk(root):
        dns[:] = [d for d in dns if d not in SKIP and not d.startswith('.')]
        if dp.count(os.sep) - base >= max_depth:
            dns[:] = []
        low = [f.lower() for f in fns]
        csproj = [f for f in fns if f.endswith('.csproj')]
        if csproj:
            ctrl = os.path.isdir(os.path.join(dp, 'Controllers'))
            hint = False
            for f in ('Program.cs', 'Startup.cs'):
                fp = os.path.join(dp, f)
                if os.path.isfile(fp):
                    try:
                        hint = hint or bool(API_HINT.search(open(fp, encoding='utf-8', errors='ignore').read()))
                    except OSError:
                        pass
            if ctrl or hint:
                n = sum(1 for _, _, fs in os.walk(os.path.join(dp, 'Controllers')) for f in fs if f.endswith('.cs')) if ctrl else 0
                out.append({'name': csproj[0][:-7], 'path': dp, 'kind': 'csharp', 'detail': f'ASP.NET Core · {n} controllers' if n else 'ASP.NET Core (minimal API)'})
        for f, fl in zip(fns, low):
            if fl in ('openapi.json', 'swagger.json') or (fl.endswith('.json') and ('openapi' in fl or 'swagger' in fl)):
                out.append({'name': f, 'path': dp, 'kind': 'openapi', 'detail': 'documento OpenAPI/Swagger'})
        if 'package.json' in low:
            try:
                pk = open(os.path.join(dp, 'package.json'), encoding='utf-8', errors='ignore').read()
                if re.search(r'"(express|fastify|@nestjs/core|koa|hono)"', pk):
                    out.append({'name': os.path.basename(dp), 'path': dp, 'kind': 'node', 'detail': 'API Node: use o link do Swagger dela'})
            except OSError:
                pass
        if len(out) > 60:
            break
    return out


def save_spec(text, name):
    from adapters import openapi
    spec = openapi.parse_spec(text)
    title = name or (spec.get('info') or {}).get('title') or 'api'
    d = os.path.join(HERE, '.cache', 'specs', re.sub(r'[^\w\-]+', '-', title.lower()).strip('-') or 'api')
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, 'openapi.json'), 'w', encoding='utf-8') as f:
        json.dump(spec, f)
    return d, title


def make_handler(reg):
    class H(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *a, **kw):
            super().__init__(*a, directory=os.path.join(HERE, 'web'), **kw)

        def log_message(self, fmt, *args):
            pass

        def end_headers(self):
            if not self.path.startswith('/api/'):
                self.send_header('Cache-Control', 'no-cache')
            super().end_headers()

        def _json(self, obj, code=200):
            raw = obj if isinstance(obj, bytes) else json.dumps(obj, ensure_ascii=False).encode('utf-8')
            self.send_response(code)
            self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.send_header('Content-Length', str(len(raw)))
            self.send_header('Cache-Control', 'no-store')
            self.end_headers()
            self.wfile.write(raw)

        def _guard(self, write):
            """Bloqueia sites de fora: aceita só Host/Origin locais e, em escrita, corpo JSON.
            Evita que uma página aberta no navegador use a API local (CSRF e DNS rebinding)."""
            local = ('127.0.0.1', 'localhost', '[::1]')
            host = (self.headers.get('Host') or '').rsplit(':', 1)[0].lower()
            if host not in local:
                self._json({'error': 'host não permitido'}, 403)
                return False
            origin = self.headers.get('Origin')
            if origin and urllib.parse.urlparse(origin).hostname not in ('127.0.0.1', 'localhost', '::1'):
                self._json({'error': 'origem não permitida'}, 403)
                return False
            if write and self.command == 'POST' and 'application/json' not in (self.headers.get('Content-Type') or ''):
                self._json({'error': 'envie JSON'}, 415)
                return False
            return True

        def _q(self):
            return {k: v[0] for k, v in urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query).items()}

        def _project(self):
            p = reg.get(self._q().get('p'))
            if not p:
                self._json({'error': 'nenhum projeto', 'noProject': True}, 404)
            return p

        def do_GET(self):
            path = urllib.parse.urlparse(self.path).path
            if not self._guard(False):
                return
            if path == '/api/projects':
                return self._json([p.info() for p in reg.projects.values()])
            if path == '/api/app':
                return self._json({'versao': VERSAO, 'pasta': HERE, 'vista': news_seen(), 'usado': reg.used_before})
            if path == '/api/fs':
                return self._json(list_dir(self._q().get('path', '')))
            if path == '/api/snaps':
                return self._json(snaps.list_snaps(self._q().get('p', '')))
            if path == '/api/snap':
                return self._json(snaps.get_snap(self._q().get('p', ''), self._q().get('id', '')) or {'error': 'não encontrada'})
            if path == '/api/suites':
                return self._json(snaps.get_suites(self._q().get('p', '')))
            if path == '/api/apis':
                return self._json(find_apis(self._q().get('path', '')))
            if path == '/api/ai/config':
                return self._json(ai.public_cfg())
            if path.startswith('/api/db'):
                proj = reg.get(self._q().get('p')) or Project('', '', '')
                pid, root = proj.id, (proj.source if proj.kind == 'folder' else '')
                try:
                    if path == '/api/db':
                        conn = db.auto_connect(pid, root) if root else db.public_conn(pid)
                        return self._json({'drivers': db.available(), 'conn': conn, 'detected': db.detect(root) if root else []})
                    if path == '/api/db/preview':
                        sql = db.preview_sql(pid, self._q().get('table', ''), int(self._q().get('n', 50)))
                        return self._json({**db.run(pid, sql), 'sql': sql})
                    if path == '/api/db/columns':
                        return self._json({'columns': db.columns(pid, self._q().get('table', ''))})
                except Exception as e:  # noqa: BLE001
                    return self._json({'error': str(e)})
            if path in ('/api/routes', '/api/route', '/api/version'):
                p = self._project()
                if not p:
                    return
                try:
                    p.open_copy()
                    d = p.get(wait=False)
                except Exception as e:  # noqa: BLE001
                    return self._json({'error': str(e), 'project': p.info()}, 500)
                if path == '/api/route':
                    rid = self._q().get('id')
                    r = next((x for x in d['routes'] if x['id'] == rid), None)
                    return self._json(r or {'error': 'rota não encontrada'}, 200 if r else 404)
                return self._json(p.raw if path == '/api/routes' else p.status())
            return super().do_GET()

        def do_DELETE(self):
            if not self._guard(True):
                return
            if urllib.parse.urlparse(self.path).path == '/api/projects':
                reg.remove(self._q().get('id'))
                return self._json({'ok': True})
            return self._json({'error': 'not found'}, 404)

        def do_POST(self):
            if not self._guard(True):
                return
            ln = int(self.headers.get('Content-Length') or 0)
            try:
                req = json.loads(self.rfile.read(ln) or b'{}')
            except ValueError:
                return self._json({'error': 'JSON inválido'}, 400)
            path = urllib.parse.urlparse(self.path).path
            if path == '/api/app/vista':
                return self._json({'ok': mark_news_seen()})
            if path == '/api/snaps/name':
                return self._json(snaps.name_snap(req.get('p', ''), req.get('id', ''), req.get('name', '')))
            if path == '/api/suites':
                return self._json(snaps.save_suites(req.get('p', ''), req.get('suites', [])))
            if path == '/api/projects/rename':
                p = reg.get(req.get('id'))
                if not p:
                    return self._json({'error': 'projeto não encontrado'}, 404)
                p.name = (req.get('name') or p.name).strip()[:80]
                with reg.lock:
                    reg.save()
                return self._json(p.info())
            if path == '/api/projects/rescan':
                p = reg.get(req.get('id'))
                if p:
                    p.sig, p.checked = None, 0.0
                    try:
                        p.get()
                    except Exception as e:  # noqa: BLE001
                        return self._json({'error': str(e)})
                return self._json({'ok': bool(p), **(p.status() if p else {})})
            if path == '/api/discover':
                from adapters import openapi
                try:
                    return self._json({'docs': [{'url': d['url'], 'name': d['name']} for d in openapi.discover(req.get('url', ''))]})
                except Exception as e:  # noqa: BLE001
                    return self._json({'error': openapi.explain(e, req.get('url', ''))})
            if path == '/api/projects':
                try:
                    before = set(reg.projects)
                    if req.get('example'):
                        p = reg.add(os.path.join(HERE, 'exemplo'), 'Loja API (exemplo)')
                    elif req.get('spec'):
                        src, title = save_spec(req['spec'], req.get('name'))
                        p = reg.add(src, req.get('name') or title)
                    else:
                        p = reg.add(req.get('source', ''), req.get('name'), req.get('focus'))
                    p.get()
                    return self._json(p.info())
                except Exception as e:  # noqa: BLE001
                    if 'p' in locals() and p.id not in before:
                        reg.remove(p.id)
                    return self._json({'error': str(e)}, 400)
            if path == '/api/ai/config':
                return self._json(ai.save_cfg(req))
            if path == '/api/ai/test':
                return self._json(ai.test_cfg(req))
            if path.startswith('/api/db'):
                proj = reg.get(req.get('p')) or Project('', '', '')
                pid = proj.id
                try:
                    if path == '/api/db/use':
                        return self._json({'conn': db.use_detected(pid, proj.source, req.get('id'))})
                    if path == '/api/db/config':
                        return self._json({'conn': db.save_conn(pid, req)})
                    if path == '/api/db/test':
                        return self._json(db.test(pid))
                    if path == '/api/db/query':
                        return self._json(db.run(pid, req.get('sql', ''), req.get('max_rows')))
                except Exception as e:  # noqa: BLE001
                    return self._json({'error': str(e)})
            if path == '/api/ai/summary':
                p = reg.get(req.get('p'))
                route = next((r for r in p.get()['routes'] if r['id'] == req.get('id')), None) if p else None
                if not route:
                    return self._json({'error': 'rota não encontrada'}, 404)
                try:
                    return self._json(ai.summarize(route, bool(req.get('force')), req.get('lang', 'pt')))
                except Exception as e:  # noqa: BLE001
                    return self._json({'error': str(e)})
            if path != '/api/proxy':
                return self._json({'error': 'not found'}, 404)
            body = req.get('body')
            data = body.encode('utf-8') if isinstance(body, str) and body != '' else None
            r = urllib.request.Request(req['url'], data=data, method=req.get('method', 'GET'))
            for k, v in (req.get('headers') or {}).items():
                if k and v is not None:
                    r.add_header(k, str(v))
            ctx = ssl.create_default_context()
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE
            t = time.time()
            try:
                with urllib.request.urlopen(r, timeout=req.get('timeout', 60), context=ctx) as resp:
                    raw, status, hdrs, reason = resp.read(), resp.status, dict(resp.headers), resp.reason
            except urllib.error.HTTPError as e:
                raw, status, hdrs, reason = e.read(), e.code, dict(e.headers or {}), e.reason
                e.close()
            except Exception as e:  # noqa: BLE001
                return self._json({'error': str(e), 'kind': why_failed(e), 'ms': int((time.time() - t) * 1000)})
            return self._json({'status': status, 'reason': reason, 'headers': hdrs,
                               'body': raw.decode('utf-8', errors='replace'), 'size': len(raw),
                               'ms': int((time.time() - t) * 1000)})
    return H


def warm_up(projects):
    """Na abertura: primeiro as cópias salvas (rápido), depois a leitura de verdade."""
    for p in projects:
        p.open_copy()
    for p in projects:
        p._refresh()


def main():
    if len(sys.argv) > 1 and sys.argv[1] == 'test':
        import runner
        sys.exit(runner.main(sys.argv[2:]))
    ap = argparse.ArgumentParser()
    ap.add_argument('cmd', nargs='?', default='serve', choices=['serve', 'scan'])
    ap.add_argument('--src', help='pasta do projeto ou URL do Swagger/OpenAPI')
    ap.add_argument('--port', type=int, default=7777)
    ap.add_argument('--open', action='store_true', help='abre o navegador (já é o padrão)')
    ap.add_argument('--no-open', action='store_true', help='não abre o navegador')
    ap.add_argument('--version', action='version', version=f'RouteDoc {VERSAO}')
    ap.add_argument('-o', '--out', default='routes.json')
    a = ap.parse_args()
    reg = Registry()
    p = reg.add(a.src) if a.src else reg.get(None)
    if a.cmd == 'scan':
        if not p:
            sys.exit('Diga qual projeto ler: --src PASTA')
        with open(a.out, 'w', encoding='utf-8') as f:
            json.dump(p.get(), f, ensure_ascii=False, indent=1)
        print('gerado', a.out)
        return
    for st in (sys.stdout, sys.stderr):
        try:
            st.reconfigure(encoding='utf-8', errors='replace')
        except (AttributeError, ValueError):
            pass
    socketserver.ThreadingTCPServer.allow_reuse_address = os.name != 'nt'  # no Windows, deixaria dois servidores na mesma porta
    srv = None
    for port in range(a.port, a.port + 10):
        try:
            srv = socketserver.ThreadingTCPServer(('127.0.0.1', port), make_handler(reg))
            break
        except OSError:
            print(f'A porta {port} está ocupada (outro RouteDoc aberto?). Tentando a próxima…')
    if not srv:
        sys.exit('Nenhuma porta livre. Feche outras janelas do RouteDoc ou use --port.')
    url = f'http://localhost:{srv.server_address[1]}'
    print(f"""
  RouteDoc {VERSAO} no ar: {url}

  1. O navegador abre sozinho. Se não abrir, copie o endereço acima.
  2. Na primeira vez, escolha a pasta do código, o link do Swagger ou o arquivo JSON.
  3. Deixe esta janela aberta enquanto usa. Para encerrar: Ctrl+C.
""", flush=True)
    with srv:
        srv.daemon_threads = True
        threading.Thread(target=warm_up, args=(list(reg.projects.values()),), daemon=True).start()
        if not a.no_open:
            webbrowser.open(url)
        try:
            srv.serve_forever()
        except KeyboardInterrupt:
            print('RouteDoc encerrado.')


if __name__ == '__main__':
    main()
