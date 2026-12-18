"""Minimal APIs do ASP.NET Core: acha as rotas declaradas com app.MapGet("/x", ...), grupos (MapGroup) e métodos de extensão.

Cada rota vira o mesmo par (classe, método) que o csharp.py usa para controllers, e o fluxo é rastreado do mesmo jeito.
"""
import bisect
import os
import re

VERBS = ('GET', 'POST', 'PUT', 'DELETE', 'PATCH')
BUILDER_TYPES = r'(?:IEndpointRouteBuilder|RouteGroupBuilder|WebApplication|IVersionedEndpointRouteBuilder|IApplicationBuilder)'
SOURCE_RE = re.compile(r'\.\s*Map[A-Z]|\b' + BUILDER_TYPES + r'\b')
MAP_RE = re.compile(r'\.\s*Map(Get|Post|Put|Delete|Patch|Methods)\s*\(')
# método que recebe o app ou o grupo: static void MapClientes(this IEndpointRouteBuilder app) {
OWNER_RE = re.compile(r'\b(\w+)\s*\(([^()]*\b' + BUILDER_TYPES + r'\s+\w+[^()]*)\)\s*(\{|=>)')
MASK_RE = re.compile(r'"(?:[^"\\\n]|\\.)*"')
BRACKET_RE = re.compile(r'[()\[\]{}]')
ROOT_RE = re.compile(r'\s*(?:\(\s*\w+\s*\)\s*)?(\w+)')
CHAIN_RE = re.compile(r'\s*[?!]?\.\s*(\w+)\s*')
LAMBDA_RE = re.compile(r'((?:(?:async|static)\s+)*)(?:(\w+)\s*=>|((?:[\w.]+(?:<[^;(){}=]*>)?\??\s+)?)\()')
ARROW_RE = re.compile(r'\s*=>')
BODY_RE = re.compile(r'\s*(\{|=>)')
OPEN, CLOSE = '([{', ')]}'
USUAL_NAMES = {'app', 'endpoints', 'routes', 'route', 'group', 'api'}


def mask_strings(src):
    """Mesmo texto, com o conteúdo das strings trocado por espaços (as posições não mudam)."""
    return MASK_RE.sub(lambda m: '"' + ' ' * (len(m.group(0)) - 2) + '"', src)


def closing(mask, i):
    depth = 0
    for m in BRACKET_RE.finditer(mask, i):
        depth += 1 if m.group() in OPEN else -1
        if depth == 0:
            return m.start()
    return len(mask) - 1


def statement_end(mask, i):
    j = mask.find(';', i)
    return len(mask) if j < 0 else j


def skip_space(mask, i):
    while i < len(mask) and mask[i].isspace():
        i += 1
    return i


def arg_spans(mask, a, b):
    """Trechos (início, fim) dos argumentos entre a e b, separados por vírgula no primeiro nível."""
    out, depth, start = [], 0, a
    for i in range(a, b):
        c = mask[i]
        if c in OPEN:
            depth += 1
        elif c in CLOSE:
            depth -= 1
        elif c == ',' and depth == 0:
            out.append((start, i))
            start = i + 1
    if mask[start:b].strip():
        out.append((start, b))
    return out


def generic_end(mask, i):
    """Se em i começa um <...>, devolve a posição depois dele; senão, i."""
    if i >= len(mask) or mask[i] != '<':
        return i
    depth = 0
    for j in range(i, min(len(mask), i + 400)):
        if mask[j] == '<':
            depth += 1
        elif mask[j] == '>':
            depth -= 1
            if depth == 0:
                return j + 1
        elif mask[j] in ';{}':
            break
    return i


def chain(mask, i):
    """Chamadas encadeadas a partir de i: .Nome<T>(args).Outra(...) -> [(nome, genérico, início, fim dos argumentos)]."""
    out = []
    while True:
        m = CHAIN_RE.match(mask, i)
        if not m:
            return out
        g = generic_end(mask, m.end())
        j = skip_space(mask, g)
        if j >= len(mask) or mask[j] != '(':
            i = g  # propriedade, não chamada
            continue
        end = closing(mask, j)
        out.append((m.group(1), mask[m.end() + 1:g - 1] if g > m.end() else '', j + 1, end))
        i = end + 1


def receiver_start(mask, dot):
    """Início da expressão antes do ponto: em app.MapGroup("/x").MapGet(...), volta até app."""
    i = dot
    while True:
        while i > 0 and (mask[i - 1].isspace() or mask[i - 1] in '!?'):
            i -= 1
        if i > 0 and mask[i - 1] == ')':
            depth = 0
            while i > 0:
                i -= 1
                depth += 1 if mask[i] in CLOSE else -1 if mask[i] in OPEN else 0
                if depth == 0:
                    break
            while i > 0 and mask[i - 1].isspace():
                i -= 1
            if i > 0 and mask[i - 1] == '>':
                i = max(mask.rfind('<', 0, i), 0)
        start = i
        while i > 0 and (mask[i - 1].isalnum() or mask[i - 1] == '_'):
            i -= 1
        if i == start:
            return i
        j = i
        while j > 0 and mask[j - 1].isspace():
            j -= 1
        if j == 0 or mask[j - 1] != '.':
            return i
        i = j - 1


class Group:
    """O que a rota herda de onde foi declarada: prefixo, tag e exigência de login."""
    def __init__(self, prefix='', tag='', auth=False, anon=False):
        self.prefix, self.tag, self.auth, self.anon = prefix, tag, auth, anon

    def key(self):
        return self.prefix, self.tag, self.auth, self.anon


class MinimalApi:
    def __init__(self, proj, cs):
        self.p, self.cs, self.files = proj, cs, []
        if not any(MAP_RE.search(src) for _, _, src, _ in proj.map_sources):
            return
        for path, rel, src, nls in proj.map_sources:
            mask, owners = mask_strings(src), []
            for m in OWNER_RE.finditer(mask):
                end = closing(mask, m.end() - 1) if m.group(3) == '{' else statement_end(mask, m.end())
                params = []
                for a, b in arg_spans(mask, m.start(2), m.end(2)):
                    words = src[a:b].split('=')[0].split()
                    params.append((words[-1] if words else '', 'this' in words, bool(re.search(BUILDER_TYPES, src[a:b]))))
                owners.append({'name': m.group(1), 'pos': m.start(1), 'a': m.end(), 'b': end, 'params': params})
            self.files.append({'path': path, 'rel': rel, 'src': src, 'mask': mask, 'nls': nls, 'owners': owners, 'assigns': {}, 'setups': {}})

    def line(self, f, pos):
        return bisect.bisect_right(f['nls'], pos) + 1

    # ---------- textos ----------
    def text(self, f, a, b):
        return self.value(f, f['src'][a:b])

    def value(self, f, s, cls='', depth=0):
        """Valor de um texto: literal, constante, soma ou interpolação. None quando só dá para saber executando."""
        out = ''
        mask = mask_strings(s)
        cuts = [-1] + [i for i, c in enumerate(mask) if c == '+'] + [len(mask)]
        for x, y in zip(cuts, cuts[1:]):
            e = s[x + 1:y].strip()
            lit = re.fullmatch(r'([$@]*)"(.*)"', e, re.S)
            if lit:
                v = lit.group(2).replace('\\"', '"').replace('\\\\', '\\')
                if '$' in lit.group(1):
                    v = v.replace('{{', '\0').replace('}}', '\1')
                    v = re.sub(r'\{([^{}]+)\}', lambda m: self.const(f, m.group(1), cls, depth) or '{' + m.group(1) + '}', v)
                    v = v.replace('\0', '{').replace('\1', '}')
            else:
                v = '' if e == 'string.Empty' else self.const(f, e, cls, depth)
            if v is None:
                return None
            out += v
        return out

    def const(self, f, e, cls, depth):
        e = e.strip()
        if not re.fullmatch(r'[\w.]+', e) or depth > 6:
            return None
        key = '.'.join(e.split('.')[-2:]) if '.' in e else f'{cls}.{e}'
        if key in self.p.consts:
            return self.p.consts[key]
        if key in self.p.const_exprs:
            return self.value(f, self.p.const_exprs[key], key.split('.')[0], depth + 1)
        m = re.search(r'const\s+string\s+' + e + r'\s*=\s*([^;]+);', f['src']) if '.' not in e else None
        return self.value(f, m.group(1), cls, depth + 1) if m else None

    # ---------- grupos ----------
    def owner_at(self, f, pos):
        inside = [o for o in f['owners'] if o['a'] <= pos <= o['b']]
        return max(inside, key=lambda o: o['a']) if inside else None

    def assigned(self, f, root, pos, lo):
        """Posição do valor na atribuição mais próxima de root, antes de pos."""
        if root not in f['assigns']:
            f['assigns'][root] = [(m.start(), m.end()) for m in re.finditer(r'\b' + root + r'\s*=(?![=>])\s*', f['mask'])]
        found = f['assigns'][root]
        i = bisect.bisect_left(found, (pos,)) - 1
        return found[i][1] if i >= 0 and found[i][0] >= lo else None

    def is_builder(self, f, root, pos):
        o = self.owner_at(f, pos)
        if root in USUAL_NAMES or (o and any(n == root and b for n, _, b in o['params'])):
            return True
        a = self.assigned(f, root, pos, o['a'] if o else 0)
        return a is not None and bool(re.search(r'\bMapGroup\b|\bBuild\s*\(|\bNewVersionedApi\b', f['mask'][a:statement_end(f['mask'], a)]))

    def resolve(self, f, a, b, depth=0):
        """Grupos possíveis da expressão entre a e b; mais de um quando o método é chamado de vários lugares."""
        mask = f['mask']
        m = ROOT_RE.match(mask, a)
        if not m or depth > 12:
            return [Group()]
        root, pos = m.group(1), m.start(1)
        o = self.owner_at(f, pos)
        lo, hi = (o['a'], o['b']) if o else (0, len(mask))
        at = self.assigned(f, root, pos, lo)
        if at is not None:
            found = self.resolve(f, at, statement_end(mask, at) + 1, depth + 1)
        else:
            idx = next((i for i, (n, _, builder) in enumerate(o['params']) if n == root and builder), None) if o else None
            found = self.callers(f, o, idx, depth + 1) if idx is not None else [Group()]
        # configuração em linha separada: grupo.RequireAuthorization();
        if root not in f['setups']:
            rx = r'[;{}]\s*' + root + r'(?=\s*\.\s*(?:WithTags|RequireAuthorization|AllowAnonymous)\b)'
            f['setups'][root] = [(sm.start(), chain(mask, sm.end())) for sm in re.finditer(rx, mask)]
        for at, calls in f['setups'][root]:
            if lo - 1 <= at <= hi:
                found = [self.apply(f, g, calls) for g in found]
        calls = [c for c in chain(mask, m.end()) if c[3] < b]
        return [self.apply(f, g, calls) for g in found]

    def apply(self, f, g, calls):
        g = Group(*g.key())
        for name, _, a, b in calls:
            spans = arg_spans(f['mask'], a, b)
            if name == 'MapGroup':
                g.prefix += '/' + ((self.text(f, *spans[0]) if spans else '') or '').strip('/')
            elif name == 'WithTags':
                g.tag = (self.text(f, *spans[0]) if spans else '') or g.tag
            elif name == 'RequireAuthorization':
                g.auth = True
            elif name == 'AllowAnonymous':
                g.anon = True
        return g

    def callers(self, f0, owner, idx, depth):
        """De onde um método como MapClientes(this IEndpointRouteBuilder app) é chamado, para herdar o prefixo."""
        found, this = {}, owner['params'][idx][1]
        for f in self.files:
            mask = f['mask']
            for m in re.finditer(r'\b' + owner['name'] + r'\s*\(', mask):
                if any(o['pos'] == m.start() for o in f['owners']):
                    continue  # é a declaração
                dot = m.start() - 1
                while dot >= 0 and mask[dot].isspace():
                    dot -= 1
                spans = arg_spans(mask, m.end(), closing(mask, m.end() - 1))
                if len(spans) == len(owner['params']):
                    a, b = spans[idx]
                elif this and dot >= 0 and mask[dot] == '.':
                    a, b = receiver_start(mask, dot), dot
                else:
                    continue
                root = ROOT_RE.match(mask, a)
                if root and self.is_builder(f, root.group(1), a):
                    for g in self.resolve(f, a, b + 1, depth):
                        found[g.key()] = g
        return list(found.values()) or [Group()]

    # ---------- tratador da rota ----------
    def host(self, f, pos):
        """Classe que contém a posição, ou o próprio arquivo quando o código está solto (Program.cs)."""
        real = self.p.enclosing(f['path'], pos)
        ci = self.cs.ClassInfo(real.name if real else os.path.basename(f['path'])[:-3], f['rel'], real.body if real else '',
                               real.bases if real else [], real.attrs if real else '', 1, real.namespace if real else '', 'class')
        ci.nls, ci.abspath, ci.ctor = f['nls'], f['path'], real.ctor if real else ''
        ci.methods = self.p.methods(real) if real else []
        return ci, real

    def method(self, f, name, params, ret, a, b, start, attrs='', is_async=False):
        return {'name': name, 'ret': ret, 'params': params, 'body': f['src'][a:b], 'attrs': attrs, 'start': start, 'end': b,
                'line': self.line(f, start), 'decl': 'async ' if is_async else '', 'is_async': is_async, 'body_off': a}

    def local_function(self, f, name, lo, hi):
        """Função solta no Program.cs ou método sem modificador de acesso."""
        mask = f['mask']
        for m in re.finditer(r'(?<![\w.])((?:[\w.]+(?:<[^;(){}=]*>)?(?:\[\])?\??\s+)+)' + name + r'\s*\(', mask[lo:hi]):
            words = m.group(1).split()
            if words[0] in ('return', 'await', 'new', 'else', 'throw'):
                continue
            po = lo + m.end() - 1
            pc = closing(mask, po)
            t = BODY_RE.match(mask, pc + 1)
            if not t:
                continue
            end = closing(mask, t.end() - 1) if t.group(1) == '{' else statement_end(mask, t.end())
            ret = ' '.join(w for w in words if w not in ('static', 'async', 'public', 'private', 'internal', 'protected'))
            return self.method(f, name, f['src'][po + 1:pc], ret, t.end(), end, lo + m.start(), is_async='async' in words)
        return None

    def handler(self, f, a, b, pos, label):
        """Lê quem atende a rota: lambda, nome de método ou Classe.Metodo."""
        mask, src = f['mask'], f['src']
        a = start = skip_space(mask, a)
        attrs = ''
        while mask[a] == '[':
            e = closing(mask, a) + 1
            attrs += src[a:e]
            a = skip_space(mask, e)
        ci, real = self.host(f, pos)
        m = LAMBDA_RE.match(mask, a, b)
        if m:
            params, ret, arrow = m.group(2) or '', (m.group(3) or '').strip(), m.end()
            if not m.group(2):
                pc = closing(mask, m.end() - 1)
                params = src[m.end():pc]
                t = ARROW_RE.match(mask, pc + 1)
                arrow = t.end() if t else None
            if arrow:
                arrow = skip_space(mask, arrow)
                s, e = (arrow + 1, closing(mask, arrow)) if mask[arrow] == '{' else (arrow, b)
                return ci, self.method(f, label, params, ret, s, e, start, attrs, 'async' in m.group(1))
        ref = re.fullmatch(r'\s*([\w.]+?)(?:\s*<[^()]*>)?\s*', mask[a:b])
        if ref:
            parts = ref.group(1).split('.')
            label = parts[-1]
            if len(parts) > 1:
                owner = self.p.impl_of(parts[-2])
                tci, tm = self.p.find_method(owner, label)
                if tm:
                    return tci, tm
                for c in self.p.classes.get(owner, []):
                    g = next((x for x in self.files if x['path'] == c.abspath), None)
                    tm = g and self.local_function(g, label, c.off, c.off + len(c.body))
                    if tm:
                        return self.host(g, tm['start'])[0], tm
            else:
                tm = next((x for x in ci.methods if x['name'] == label), None)
                if tm:
                    return real, tm
                tm = self.local_function(f, label, *((real.off, real.off + len(real.body)) if real else (0, len(src))))
                if tm:
                    return ci, tm
        return ci, self.method(f, label, '', '', a, a, start, attrs)

    # ---------- rotas ----------
    def routes(self):
        for f in self.files:
            src, mask = f['src'], f['mask']
            for m in MAP_RE.finditer(mask):
                close = closing(mask, m.end() - 1)
                spans = arg_spans(mask, m.end(), close)
                many = m.group(1) == 'Methods'
                if len(spans) < (3 if many else 2):
                    continue
                pattern = self.text(f, *spans[0])
                if pattern is None:
                    continue
                verbs = [m.group(1).upper()]
                if many:
                    used = ' '.join(re.findall(r'"\w+"|HttpMethods?\.\w+', src[spans[1][0]:spans[1][1]])).upper()
                    verbs = [v for v in VERBS if re.search(r'[".]' + v + r'\b', used)]
                calls = chain(mask, close + 1)
                texts = {name: self.text(f, *arg_spans(mask, x, y)[0]) or '' for name, _, x, y in calls if arg_spans(mask, x, y)}
                ci, hm = self.handler(f, spans[2 if many else 1][0], close, m.start(), texts.get('WithName') or 'Map' + m.group(1))
                host = self.p.enclosing(f['path'], m.start())
                produces = [(gen, src[x:y]) for name, gen, x, y in calls if name == 'Produces' and gen]
                for g in self.resolve(f, receiver_start(mask, m.start()), m.start() + 1):
                    g = self.apply(f, g, calls)
                    # sem RequireAuthorization nem FallbackPolicy, o ASP.NET deixa a rota aberta
                    auth = g.auth or self.p.fallback_policy or bool(re.search(r'\[\s*Authorize\b', hm['attrs']))
                    path = '/' + '/'.join(x.strip('/') for x in (g.prefix, pattern) if x.strip('/'))
                    for verb in verbs:
                        yield {'ci': ci, 'm': hm, 'verb': verb, 'path': path, 'produces': produces,
                               'public': g.anon or bool(self.cs.PUBLIC_ATTR_RE.search(hm['attrs'])) or not auth,
                               'group': g.tag or self.group_name(path, host, f, self.p.root),
                               'summary': texts.get('WithSummary') or self.attr(hm, 'EndpointSummary'),
                               'description': texts.get('WithDescription') or self.attr(hm, 'EndpointDescription'),
                               'line': self.line(f, m.start()), 'file': f['rel'], 'abspath': f['path']}

    @staticmethod
    def attr(m, name):
        x = re.search(name + r'\s*\(\s*"([^"]*)"', m['attrs'])
        return x.group(1) if x else ''

    @staticmethod
    def group_name(path, host, f, root):
        """Sem tag: nome da classe (ClientesEndpoints -> Clientes), primeiro trecho do endereço ou, na raiz, o nome do projeto (como faz o Swagger)."""
        if host and host.name != 'Program':
            short = re.sub(r'(?:Endpoints?|Routes?|Modules?|Extensions?|Api)+$', '', host.name)
            if short:
                return short
        for seg in path.split('/'):
            if seg and seg.lower() != 'api' and not seg.startswith('{') and not re.fullmatch(r'v\d+', seg, re.I):
                return seg
        here = os.path.dirname(f['path'])
        while True:  # projeto mais próximo do arquivo: pasta com .csproj
            proj = next((n[:-7] for n in sorted(os.listdir(here)) if n.endswith('.csproj')), None) if os.path.isdir(here) else None
            if proj or os.path.normcase(here) == os.path.normcase(root) or os.path.dirname(here) == here:
                return proj or os.path.basename(root.rstrip('\\/')) or 'API'
            here = os.path.dirname(here)
