"""Adapter OpenAPI/Swagger: documenta qualquer API a partir de um link (qualquer linguagem).

Aceita a URL do JSON (ex.: /swagger/v1/swagger.json), da página do Swagger UI ou só a raiz da API:
tenta os caminhos mais comuns até achar o documento.
"""
import gzip
import json
import re
import socket
import ssl
import urllib.error
import urllib.parse
import urllib.request

CANDIDATES = ['/swagger/v1/swagger.json', '/swagger.json', '/openapi.json', '/v3/api-docs', '/api-docs',
              '/swagger/v2/swagger.json', '/docs/openapi.json', '/api/openapi.json']
# scripts em que as páginas de documentação guardam o endereço do JSON
CONFIG_FILES = ['index.js', 'swagger-initializer.js', 'swagger-ui-init.js', 'swagger-config.json', 'v3/api-docs/swagger-config']
EXEMPLO_PADRAO = 'petstore.swagger.io'  # endereço de fábrica do Swagger UI: nunca é a API do usuário


class SpecError(RuntimeError):
    """Falha de leitura com mensagem pronta para o usuário."""


def decode(raw):
    """Bytes -> texto, aceitando BOM e UTF-16 (comum em arquivo salvo no Windows)."""
    if raw[:2] in (b'\xff\xfe', b'\xfe\xff'):
        return raw.decode('utf-16')
    return raw.decode('utf-8-sig', errors='replace')


def parse_spec(text):
    """Texto -> documento OpenAPI/Swagger, com erro claro quando não for um."""
    text = text.lstrip('\ufeff \t\r\n')
    if not text:
        raise SpecError('O documento está vazio.')
    if text[0] == '<':
        raise SpecError('Isso é uma página HTML, não o JSON do Swagger.')
    if re.match(r'(openapi|swagger)\s*:', text):
        raise SpecError('O documento está em YAML. Exporte em JSON e tente de novo.')
    try:
        spec = json.loads(text)
    except ValueError as e:
        raise SpecError(f'O JSON está incompleto ou inválido ({e}).') from None
    if not is_spec(spec):
        raise SpecError('O JSON não parece um documento OpenAPI/Swagger (faltam "openapi"/"swagger" e "paths").')
    return spec


def is_spec(spec):
    return isinstance(spec, dict) and bool(spec.get('openapi') or spec.get('swagger')) and isinstance(spec.get('paths'), dict)


def download(url, headers=None, timeout=90):
    """Baixa uma URL. Devolve (status, texto, cabeçalhos); 304 vem com texto None."""
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    req = urllib.request.Request(url, headers={'Accept': 'application/json, */*;q=0.5', 'Accept-Encoding': 'gzip',
                                               'User-Agent': 'RouteDoc', **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=ctx) as r:
            raw, hdrs = r.read(), {k.lower(): v for k, v in r.headers.items()}
            if hdrs.get('content-encoding') == 'gzip':
                raw = gzip.decompress(raw)
            hdrs['x-final-url'] = r.geturl()
            return r.status, decode(raw), hdrs
    except urllib.error.HTTPError as e:
        e.close()
        if e.code == 304:
            return 304, None, {}
        raise


def explain(e, url):
    """Erro técnico -> frase que diz o que fazer."""
    host = urllib.parse.urlparse(url).netloc
    if isinstance(e, SpecError):
        return str(e)
    if isinstance(e, urllib.error.HTTPError):
        if e.code in (401, 403):
            return f'A API respondeu {e.code}: o Swagger exige login. Baixe o swagger.json pelo navegador e use a opção "Arquivo Swagger".'
        if e.code == 404:
            return 'Endereço não encontrado (404). Confira se o Swagger está ativo nesse ambiente.'
        return f'A API respondeu com erro {e.code}. Tente de novo em instantes.'
    reason = getattr(e, 'reason', e)
    if isinstance(reason, socket.gaierror):
        return f'Não achei o servidor "{host}". Confira o endereço, a internet ou a VPN.'
    if isinstance(reason, ConnectionRefusedError):
        return f'O servidor "{host}" recusou a conexão. A API está rodando?'
    if isinstance(reason, (TimeoutError, socket.timeout)):
        return f'O servidor "{host}" demorou demais para responder.'
    return f'Não consegui ler "{host}": {reason}'


def find_refs(text, page):
    """Endereços de documentos citados numa página ou script (Swagger UI, ReDoc, Scalar, RapiDoc)."""
    out = []

    def add(u, name=''):
        u = u.replace('\\/', '/').replace('\\u002F', '/').strip()
        if not u or EXEMPLO_PADRAO in u or re.search(r'\.(js|css|png|svg|ico|html?)(\?|$)', u):
            return
        u = urllib.parse.urljoin(page, u)
        if u.startswith(('http://', 'https://')) and u not in [o['url'] for o in out]:
            out.append({'url': u, 'name': name})
    q = r'["\']'
    for block in re.findall(r'["\']?urls["\']?\s*:\s*\[(.*?)\]', text, re.S):
        for item in re.findall(r'\{(.*?)\}', block, re.S):
            u = re.search(q + r'?url' + q + r'?\s*:\s*' + q + r'([^"\']+)', item)
            n = re.search(q + r'?name' + q + r'?\s*:\s*' + q + r'([^"\']+)', item)
            if u:
                add(u.group(1), n.group(1) if n else '')
    if not out:
        for m in re.findall(r'(?:["\']?(?:url|configUrl|specUrl|swaggerDoc)["\']?\s*[:=]\s*|(?:spec-url|data-url)\s*=\s*)["\']([^"\']+)["\']', text):
            add(m)
    return out


def discover(url):
    """Acha os documentos OpenAPI de um link: o próprio JSON, a página do Swagger UI ou a raiz da API.

    Devolve [{'url', 'name'}], com 'spec' quando já foi preciso baixar o documento.
    """
    url = url.strip().split('#')[0]
    if not url.lower().startswith(('http://', 'https://')):
        raise SpecError('O link precisa começar com http:// ou https://')
    first_err, seen = None, set()

    def probe(u, timeout=90):
        """-> lista de documentos achados em `u` (vazia se não servir)."""
        if u in seen:
            return [], ''
        seen.add(u)
        _, text, hdrs = download(u, timeout=timeout)
        final = hdrs.get('x-final-url', u)
        if text.lstrip()[:1] in '{[':
            try:
                spec = json.loads(text)
            except ValueError as e:
                raise SpecError(f'O JSON está incompleto ou inválido ({e}).') from None
            if is_spec(spec):
                return [{'url': u, 'name': (spec.get('info') or {}).get('title', ''), 'spec': spec, 'headers': hdrs}], ''
            if isinstance(spec, dict) and (spec.get('urls') or spec.get('url')):
                return find_refs(json.dumps(spec), final), ''
            return [], ''
        return find_refs(text, final), text if '<' in text[:200] else ''

    def confirmed(docs):
        """Um único endereço citado: baixa para confirmar. Vários: deixa o usuário escolher."""
        if len(docs) != 1 or docs[0].get('spec'):
            return docs
        got, _ = probe(docs[0]['url'])
        return got or docs

    html = ''
    try:
        docs, html = probe(url)
        if docs:
            return confirmed(docs)
    except Exception as e:  # noqa: BLE001
        first_err = e
        direct = urllib.parse.urlparse(url).path.lower().endswith('.json')
        if direct or isinstance(e, SpecError) or not isinstance(e, urllib.error.HTTPError):
            # servidor fora do ar ou link direto do JSON: tentar outros caminhos abriria outro documento
            raise SpecError(explain(e, url)) from None
    page = url if html else url.rstrip('/') + '/'
    p = urllib.parse.urlparse(url)
    root = f'{p.scheme}://{p.netloc}'
    folders = [urllib.parse.urljoin(page, '.')] + [root + x for x in ('/swagger/', '/docs/', '/swagger-ui/', '/')]
    scripts = [urllib.parse.urljoin(page, m) for m in re.findall(r'<script[^>]+src=["\']([^"\']+)["\']', html)
               if re.search(r'(index|init|config)[^/]*\.js', m)]
    for u in scripts + [f + c for f in dict.fromkeys(folders) for c in CONFIG_FILES]:
        try:
            docs, _ = probe(u, 20)
            if docs:
                return confirmed(docs)
        except Exception:  # noqa: BLE001
            continue
    base = re.sub(r'/(swagger|docs|swagger-ui|redoc|scalar)(/.*)?$|/index\.html$', '', url.rstrip('/'))
    for b in dict.fromkeys([base, root]):
        for c in CANDIDATES:
            try:
                docs, _ = probe(b + c)
                if docs:
                    return confirmed(docs)
            except Exception:  # noqa: BLE001
                continue
    if first_err:
        raise SpecError(explain(first_err, url))
    raise SpecError('Abri o endereço, mas não achei o documento do Swagger nele. Cole o link direto do JSON '
                    '(no Swagger UI, é o link pequeno abaixo do título da API).')


def fetch_spec(url):
    """Baixa o documento de um link; se a página lista vários, usa o primeiro."""
    doc = discover(url)[0]
    if not doc.get('spec'):
        try:
            doc['spec'] = parse_spec(download(doc['url'])[1])
        except Exception as e:  # noqa: BLE001
            raise SpecError(explain(e, doc['url'])) from None
    return doc['spec'], doc['url']


VERBS = ('get', 'post', 'put', 'delete', 'patch')


class Resolver:
    def __init__(self, spec, max_depth=5):
        self.spec, self.max_depth, self.memo = spec, max_depth, {}
        self.schemas = (spec.get('components') or {}).get('schemas') or spec.get('definitions') or {}

    def ref(self, r):
        return r.split('/')[-1]

    def schema(self, s, depth=0, seen=()):
        if not s:
            return None
        if '$ref' in s:
            name = self.ref(s['$ref'])
            if name in seen or depth > self.max_depth:
                return {'type': name, 'ref': True, 'example': {}}
            # os nomes já abertos acima só importam se este tipo puder chegar neles; a memória guarda por esse conjunto
            key = (name, depth, seen)
            if key in self.memo:
                return self.memo[key]
            out = self.schema(self.schemas.get(name, {}), depth, seen + (name,))
            if out and out.get('type') == 'object':
                out = {**out, 'name': name}
            self.memo[key] = out
            return out
        for comb in ('allOf', 'oneOf', 'anyOf'):
            if comb in s:
                props = []
                for part in s[comb]:
                    sub = self.schema(part, depth, seen)
                    if sub and sub.get('properties'):
                        props += sub['properties']
                    elif sub and comb != 'allOf':
                        return sub
                return {'type': 'object', 'name': '', 'properties': props}
        t = s.get('type')
        if t == 'array':
            return {'type': 'array', 'items': self.schema(s.get('items'), depth, seen)}
        if t == 'object' or 'properties' in s:
            req = set(s.get('required') or [])
            props = []
            for k, v in (s.get('properties') or {}).items():
                sub = self.schema(v, depth + 1, seen)
                rules = ['obrigatório'] if k in req else []
                for key, fmt in (('maxLength', 'máx. {} caracteres'), ('minLength', 'mín. {} caracteres'), ('pattern', 'regex {}'),
                                 ('minimum', 'mín. {}'), ('maximum', 'máx. {}')):
                    if key in v:
                        rules.append(fmt.format(v[key]))
                if v.get('enum'):
                    rules.append('enum: ' + ', '.join(map(str, v['enum'][:8])))
                props.append({'name': k, 'type': type_name(v), 'nullable': bool(v.get('nullable')), 'rules': rules,
                              'description': v.get('description', ''), 'schema': sub})
            return {'type': 'object', 'name': '', 'properties': props}
        ex = s.get('example', s.get('default'))
        if ex is None:
            ex = {'integer': 0, 'number': 0.0, 'boolean': False, 'string': 'string'}.get(t)
            if s.get('format') == 'date-time':
                ex = '2026-01-01T00:00:00'
            if s.get('enum'):
                ex = s['enum'][0]
        return {'type': s.get('format') or t or 'object', 'example': ex}


def type_name(v):
    if '$ref' in v:
        return v['$ref'].split('/')[-1]
    if v.get('type') == 'array':
        return f"List<{type_name(v.get('items') or {})}>"
    return v.get('format') or v.get('type') or 'object'


def example_from(s):
    from adapters.csharp import example_from as ex
    return ex(s)


def scan(url, spec=None):
    """Lê o OpenAPI de uma URL; se `spec` já vier carregado (arquivo local), usa ele direto."""
    spec, used = (spec, url) if spec is not None else fetch_spec(url)
    R = Resolver(spec)
    p = urllib.parse.urlparse(used)
    online = p.scheme in ('http', 'https')
    servers = []
    for s in spec.get('servers') or []:
        servers.append((urllib.parse.urljoin(used, s.get('url', '')) if online else s.get('url', '')).rstrip('/'))
    if spec.get('host'):
        servers.append(f"{(spec.get('schemes') or [p.scheme if online else 'https'])[0]}://{spec['host']}{spec.get('basePath', '')}".rstrip('/'))
    if online:
        servers.append(f'{p.scheme}://{p.netloc}')
    servers = [x for x in servers if x.startswith('http')]
    sec = (spec.get('components') or {}).get('securitySchemes') or spec.get('securityDefinitions') or {}
    headers = [{'name': v.get('name', k), 'description': v.get('description', '')} for k, v in sec.items()
               if v.get('in') == 'header' or v.get('type') == 'apiKey']
    if any(v.get('scheme') == 'bearer' or v.get('type') == 'oauth2' for v in sec.values()):
        headers.append({'name': 'Authorization', 'description': 'Bearer {{token}}'})
    global_sec = spec.get('security')
    routes, types = [], {}
    for path, item in (spec.get('paths') or {}).items():
        common = item.get('parameters', [])
        for verb, op in item.items():
            if verb.lower() not in VERBS:
                continue
            tag = (op.get('tags') or ['Geral'])[0]
            params = common + op.get('parameters', [])
            pp, qp, hp, body = [], [], [], None
            for prm in params:
                if '$ref' in prm:
                    prm = (spec.get('components') or {}).get('parameters', {}).get(prm['$ref'].split('/')[-1], {})
                sch = prm.get('schema') or prm
                entry = {'name': prm.get('name'), 'type': type_name(sch), 'description': prm.get('description', ''),
                         'required': bool(prm.get('required'))}
                where = prm.get('in')
                if where == 'path':
                    pp.append(entry)
                elif where == 'query':
                    qp.append(entry)
                elif where == 'header':
                    hp.append(entry)
                elif where == 'body':
                    s = R.schema(prm.get('schema'))
                    body = {'type': type_name(prm.get('schema') or {}), 'schema': s, 'example': example_from(s)}
            rb = op.get('requestBody')
            if rb:
                content = rb.get('content') or {}
                ct = next((c for c in content if 'json' in c), next(iter(content), None))
                if ct:
                    raw = content[ct].get('schema') or {}
                    s = R.schema(raw)
                    if 'form' in ct:
                        body = {'type': 'multipart/form-data', 'form': True,
                                'fields': [{'name': pr['name'], 'type': pr['type']} for pr in (s or {}).get('properties', [])]}
                    else:
                        body = {'type': type_name(raw), 'schema': s, 'example': example_from(s)}
            response, statuses = None, []
            for code, resp in (op.get('responses') or {}).items():
                if code.isdigit():
                    statuses.append(int(code))
                content = (resp or {}).get('content') or {}
                ct = next((c for c in content if 'json' in c), None)
                raw = (content.get(ct) or {}).get('schema') if ct else resp.get('schema') if resp else None
                if raw and response is None and code.startswith('2'):
                    s = R.schema(raw)
                    response = {'type': type_name(raw), 'schema': s, 'example': example_from(s), 'paginated': False}
            security = op.get('security', global_sec)
            public = security == [] or (security is None and not sec)
            summary = op.get('summary', '')
            for sch_name in collect(body, response):
                if sch_name in R.schemas and sch_name not in types:
                    s = R.schema(R.schemas[sch_name])
                    types[sch_name] = {'name': sch_name, 'file': 'OpenAPI', 'abspath': '', 'line': 0, 'namespace': 'components.schemas',
                                       'bases': [], 'table': None, 'kind': 'dto', 'usedIn': [],
                                       'properties': [{k: v for k, v in pr.items() if k != 'schema'} | {'ref': (pr['schema'] or {}).get('name')}
                                                      for pr in (s or {}).get('properties', [])]}
            rid = f"{verb.upper()} {path}#{op.get('operationId', '')}"
            for n in collect(body, None):
                types.get(n, {}).get('usedIn', []).append({'route': rid, 'role': 'entrada'})
            for n in collect(None, response):
                types.get(n, {}).get('usedIn', []).append({'route': rid, 'role': 'saída'})
            expl = [f"**{verb.upper()} {path}**" + (f" — {summary.rstrip('.')}" if summary else '') + '.',
                    'Rota **pública**.' if public else 'Rota **protegida** (exige autenticação).']
            if body:
                expl.append(f"Recebe no corpo um `{body['type']}`.")
            if statuses:
                expl.append('Respostas documentadas: ' + ', '.join(map(str, sorted(statuses))) + '.')
            expl.append('Documentação importada de OpenAPI: o fluxo interno não está disponível (abra o projeto pela pasta para ver a lógica).')
            routes.append({
                'id': rid, 'method': verb.upper(), 'path': path, 'controller': tag, 'version': 'api', 'action': op.get('operationId', ''),
                'summary': summary, 'description': op.get('description', ''), 'public': public, 'deprecated': bool(op.get('deprecated')),
                'pathParams': pp, 'queryParams': qp, 'headerParams': hp, 'body': body, 'response': response,
                'returnType': response['type'] if response else '', 'flow': [], 'explanation': expl, 'file': used, 'abspath': '',
                'line': 0, 'issues': [], 'typesIn': collect(body, None), 'typesOut': collect(None, response), 'tableOps': {},
                'models': [], 'statuses': sorted(statuses),
            })
    info = spec.get('info') or {}
    return {'project': info.get('title') or p.netloc, 'stack': 'OpenAPI ' + str(spec.get('openapi') or spec.get('swagger')),
            'auth': {'headers': headers}, 'servers': list(dict.fromkeys(servers)), 'routes': routes, 'tables': {}, 'types': types,
            'stats': {'files': 1, 'classes': len(R.schemas), 'routes': len(routes)}, 'source': used}


def collect(body, response):
    out, done = [], {}

    def walk(s, d=0):
        if not s or d > 5 or done.get(id(s), 9) <= d:  # os schemas são compartilhados: já visto nesta altura ou acima
            return
        done[id(s)] = d
        if s.get('type') == 'array':
            return walk(s.get('items'), d)
        if s.get('name') and s['name'] not in out:
            out.append(s['name'])
        for p in s.get('properties') or []:
            walk(p.get('schema'), d + 1)
    for x in (body, response):
        if x and x.get('schema'):
            walk(x['schema'])
    return out


def shallow(s):
    """Só o primeiro nível de um schema: campos e tipos, sem abrir os objetos de dentro."""
    if not s:
        return s
    if s.get('type') == 'array':
        return {**s, 'items': shallow(s.get('items'))}
    if not s.get('properties'):
        return s
    return {**s, 'properties': [{k: v for k, v in p.items() if k != 'schema'} for p in s['properties']]}


def slim_route(r):
    """Versão leve de uma rota para listas; o navegador busca a completa ao abrir."""
    out = {**r, 'slim': True}
    if r.get('response'):
        out['response'] = {k: v for k, v in r['response'].items() if k != 'example'} | {'schema': shallow(r['response'].get('schema'))}
    if r.get('body') and r['body'].get('schema'):
        out['body'] = {**r['body'], 'schema': shallow(r['body']['schema'])}
    return out
