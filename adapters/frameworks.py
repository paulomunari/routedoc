"""Rotas de FastEndpoints (uma classe por rota) e de Wolverine (métodos com [WolverineGet], [WolverinePost]...).

Cada rota sai no mesmo formato das minimal APIs, e o csharp.py rastreia o fluxo do mesmo jeito.
"""
import re

from .minimal import MinimalApi, arg_spans, chain, closing, mask_strings

VERBS = ('GET', 'POST', 'PUT', 'DELETE', 'PATCH')
ENDPOINT_RE = re.compile(r'^(?:FastEndpoints\s*\.\s*)?Endpoint(WithoutRequest|WithMapper|WithMapping)?\s*(?:<(.*)>)?$', re.S)
FLUENT_RE = re.compile(r'^(?:FastEndpoints\s*\.\s*)?Ep\s*\.\s*(?:NoReq|Req\s*<(?P<req>.+?)>)\s*\.\s*(?:NoRes|Res\s*<(?P<res>.+?)>)\s*(?:\.\s*Map\s*<.*>)?$', re.S)
SETUP_RE = re.compile(r'(?<![\w.])(?:\w+\s*\.\s*)?(Get|Post|Put|Delete|Patch|Verbs|Routes|AllowAnonymous|Group|Version|RoutePrefixOverride)\s*(?:<\s*([\w.]+)\s*>\s*)?\(')
VAR_RE = re.compile(r'\{\**(\w+)')
WOLVERINE_RE = re.compile(r'\[\s*(?:[^\[\]"]*,\s*)?Wolverine(Get|Post|Put|Delete|Patch)\s*\(\s*(@?"[^"]*"|[\w.]+)')


def join(*parts):
    return '/' + '/'.join(x.strip('/') for x in parts if x and x.strip('/'))


def param(name, typ, source, required=None, **kw):
    return {'name': name, 'csname': name, 'type': typ, 'source': source, 'default': None, 'attrs': '',
            'required': not typ.endswith('?') if required is None else required, **kw}


def tag_of(api, src, text):
    m = re.search(r'\bWithTags\s*\(\s*([^,)]+)', text)
    return (api.value(src, m.group(1)) or '') if m else ''


# ---------- FastEndpoints ----------
class FastEndpoints:
    def __init__(self, proj, cs, api):
        self.p, self.cs, self.api = proj, cs, api

    def contract(self, ci, seen=()):
        """(entrada, resposta) declaradas na herança; None quando a classe não é um endpoint."""
        for b in ci.bases:
            m = ENDPOINT_RE.match(b)
            if m:
                args = [a.strip() for a in self.cs.split_top(m.group(2) or '')]
                if m.group(1) == 'WithoutRequest':
                    return '', args[0] if args else ''
                return (args[0] if args else ''), (args[1] if len(args) > 1 else '')
            m = FLUENT_RE.match(b)
            if m:
                return m.group('req') or '', m.group('res') or ''
            base = self.p.cls(b)
            if base and base is not ci and base.name not in seen:  # classe base do projeto que herda de Endpoint
                found = self.contract(base, (*seen, ci.name))
                if found:
                    args = [a.strip() for a in self.cs.split_top(re.sub(r'^[^<]*<|>$', '', b))] if '<' in b else []
                    return tuple(args[i] if i < len(args) else '' for i in (0, 1)) if args else found
        return None

    def setup(self, ci, text):
        """Chamadas de Configure(): {nome: [(genérico, [argumentos])]}."""
        mask, out = mask_strings(text), {}
        for m in SETUP_RE.finditer(mask):
            args = [text[a:b].strip() for a, b in arg_spans(mask, m.end(), closing(mask, m.end() - 1))]
            out.setdefault(m.group(1), []).append((m.group(2) or '', args))
        return out

    def text(self, ci, s):
        v = self.api.value({'src': ci.body}, s, ci.name)
        return v.replace('{@', '{') if v is not None else None

    def group(self, name, seen=()):
        """(prefixo, tag, aberto) de um Group ou SubGroup<Pai>."""
        ci = self.p.cls(name) if name and name not in seen else None
        if not ci:
            return '', '', False
        prefix, tag, anon = '', '', False
        for b in ci.bases:
            sub = re.match(r'(?:\w+\.)*SubGroup\s*<\s*([\w.]+)\s*>', b)
            if sub:
                prefix, tag, anon = self.group(sub.group(1), (*seen, name))
        mask = mask_strings(ci.body)
        m = re.search(r'(?<![\w.])Configure\s*\(', mask)
        if m:
            end = closing(mask, m.end() - 1)
            spans = arg_spans(mask, m.end(), end)
            prefix = join(prefix, self.text(ci, ci.body[slice(*spans[0])]) if spans else '')
            inside = ci.body[m.end():end]
            tag = tag_of(self.api, {'src': ci.body}, inside) or tag
            anon = anon or bool(re.search(r'\bAllowAnonymous\s*\(', mask[m.end():end]))
        return prefix, tag, anon

    def params(self, ci, req, path, verb, body):
        route = {v.lower(): v for v in VAR_RE.findall(path)}
        out, in_body, moved = [], False, set()
        name = self.cs.base_name(req)
        dto = self.p.cls(req) if req and name != 'EmptyRequest' else None
        props = self.p.ef.props(name) if dto else {}
        for prop, (typ, attrs) in props.items():
            camel = prop[:1].lower() + prop[1:]
            alias = re.search(r'\b(?:BindFrom|FromHeader|JsonPropertyName)\s*\(\s*"([^"]+)"', attrs)
            shown = alias.group(1) if alias else camel
            required = bool(re.search(r'\bRequired\b', attrs))
            if re.search(r'\bFromBody\b', attrs):
                out.append(param(camel, typ, 'body'))
                in_body = None  # o corpo inteiro é esta propriedade
            elif re.search(r'\bFromHeader\b', attrs):
                out.append(param(shown, typ, 'header'))
            elif re.search(r'\b(?:FromClaim|HasPermission|FromServices)\b', attrs):
                pass
            elif shown.lower() in route:
                out.append(param(route.pop(shown.lower()), typ, 'route'))
            elif re.search(r'\b(?:QueryParam|FromQuery)\b', attrs) or verb in ('GET', 'DELETE'):
                out.append(param(shown, typ, 'query', required))
            elif 'IFormFile' in typ:
                out.append(param(shown, typ, 'form'))
            else:
                in_body = True if in_body is not None else None
                continue
            moved |= {shown.lower(), camel.lower()}
        if in_body or (req and not props and name != 'EmptyRequest' and verb not in ('GET', 'DELETE')):
            out.append(param('req', req, 'body', hide=moved))
        for typ, q in re.findall(r'(?<![\w.])Query\s*<\s*([\w.\[\]?]+)\s*>\s*\(\s*"([^"]+)"', body):
            out.append(param(q, typ, 'query'))
        kinds = {n.lower(): t for t, n in re.findall(r'(?<![\w.])Route\s*<\s*([\w.?]+)\s*>\s*\(\s*"([^"]+)"', body)}
        out += [param(v, kinds.get(k, 'string'), 'route') for k, v in route.items()]
        return out

    def routes(self):
        conf = self.p.fast_endpoints
        if conf is None:
            return
        for ci in [c for infos in self.p.classes.values() for c in infos]:
            if ci.kind != 'class' or 'abstract' in ci.attrs:
                continue
            contract = self.contract(ci)
            if not contract:
                continue
            req, res = contract
            _, conf_m = self.p.find_method(ci.name, 'Configure')
            conf_m = next((m for m in self.p.methods(ci) if m['name'] == 'Configure'), conf_m)
            text = conf_m['body'] if conf_m else ''
            s = self.setup(ci, text)
            verbs = [v.upper() for v in ('Get', 'Post', 'Put', 'Delete', 'Patch') if v in s]
            paths = [a for v in ('Get', 'Post', 'Put', 'Delete', 'Patch', 'Routes') for _, args in s.get(v, ()) for a in args]
            verbs += [v for _, args in s.get('Verbs', ()) for a in args for v in VERBS if re.search(r'[."]' + v + r'\b', a.upper())]
            for h in self.cs.HTTP_RE.finditer(ci.attrs):  # [HttpGet("/x")] na classe, no lugar de Configure
                verbs.append(h.group(1).upper())
                paths.append('"' + (h.group(2) or '') + '"')
            group = s['Group'][0][0] if 'Group' in s else (re.search(r'\[\s*Group\s*<\s*([\w.]+)', ci.attrs) or [None, ''])[1]
            prefix, tag, anon = self.group(group)
            over = s.get('RoutePrefixOverride')
            root = (self.text(ci, over[0][1][0]) or '' if over[0][1] else '') if over else conf.get('prefix', '')
            number = s['Version'][0][1][0] if s.get('Version') and s['Version'][0][1] else conf.get('default', '')
            number = number if number.isdigit() and number != '0' else ''
            version = conf.get('version', 'v') + number if number else ''
            owner, hm = next(((ci, m) for n in ('HandleAsync', 'ExecuteAsync') for m in self.p.methods(ci) if m['name'] == n), (None, None))
            for n in ('HandleAsync', 'ExecuteAsync'):
                if not hm:
                    owner, hm = self.p.find_method(ci.name, n)
            if not hm:
                owner, hm = ci, {'name': 'HandleAsync', 'ret': '', 'params': '', 'body': '', 'attrs': '', 'start': 0, 'end': 0,
                                 'line': ci.line, 'decl': '', 'is_async': False, 'body_off': 0}
            notes = text + ''.join(c.body for infos in self.p.classes.values() for c in infos
                                   if any(re.match(r'(?:\w+\.)*Summary\s*<\s*(?:\w+\.)*' + ci.name + r'\s*[,>]', b) for b in c.bases))
            summary = re.search(r'\bSummary\s*=\s*("(?:[^"\\]|\\.)*")', notes)
            describe = re.search(r'\bDescription\s*=\s*("(?:[^"\\]|\\.)*")', notes)
            scope = {n: t for n, (t, _) in self.p.ef.props(ci.name).items()}  # serviços recebidos por propriedade
            action = re.sub(r'Endpoint$', '', ci.name) or ci.name
            for raw in dict.fromkeys(paths):
                route = self.text(ci, raw)
                if route is None:
                    continue
                path = join(root, version, prefix, route) if conf.get('prepend') else join(root, prefix, route, version)
                for verb in dict.fromkeys(verbs):
                    yield {'ci': owner, 'm': hm, 'verb': verb, 'path': path, 'produces': [], 'ret': res or 'void', 'scope': scope,
                           'params': self.params(ci, req, path, verb, hm['body']), 'action': action, 'id': ci.name,
                           # FastEndpoints exige login, a não ser que se diga o contrário
                           'public': anon or 'AllowAnonymous' in s or 'AllowAnonymous' in ci.attrs,
                           'group': tag_of(self.api, {'src': ci.body}, text) or tag or MinimalApi.group_name(join(prefix, route), None, {'path': ci.abspath}, self.p.root),
                           'summary': self.cs.unescape_cs(summary.group(1)) if summary else '',
                           'description': self.cs.unescape_cs(describe.group(1)) if describe else '',
                           'line': ci.line, 'file': ci.file, 'abspath': ci.abspath, 'where': f'{verb.title()}("{route}")',
                           'fix': {'no-summary': 'Summary(s => s.Summary = "O que a rota faz");',
                                   'public-write': '// tire o AllowAnonymous() de Configure() e, se precisar, restrinja:\nRoles("Admin");'}}


# ---------- Wolverine ----------
def wolverine(proj, cs, api):
    conf = proj.wolverine
    if conf is None:
        return
    for ci in [c for infos in proj.classes.values() for c in infos]:
        if 'Wolverine' not in ci.body or ci.kind == 'interface':
            continue
        for m in proj.methods(ci):
            h = WOLVERINE_RE.search(m['attrs'])
            if not h or proj.enclosing(ci.abspath, ci.off + m['start']) is not ci:
                continue
            route = api.value({'src': ci.body}, h.group(2), ci.name)
            if route is None:
                continue
            verb, path = h.group(1).upper(), join(conf.get('prefix', ''), route)
            attrs = ci.attrs + m['attrs']
            ret = re.sub(r'\s+', ' ', m['ret']).strip()
            ret = re.sub(r'^(?:Value)?Task\s*<(.+)>$', r'\1', ret)
            if ret.startswith('('):  # (resposta, mensagem, mensagem): só o primeiro vai para quem chamou
                first = cs.split_top(ret[1:-1])[0].split()
                ret = first[0] if first else ''
            params = [{**p, 'source': 'services'} if re.search(r'\[\s*(?:Entity|Aggregate|WriteAggregate|ReadAggregate)\b', p['attrs']) else p for p in cs.parse_params(m['params'])]
            have = {p['name'].lower() for p in params if p['source'] != 'services'}
            params += [param(v, 'string', 'route') for v in VAR_RE.findall(path) if v.lower() not in have]
            auth = conf.get('auth') or proj.fallback_policy or re.search(r'\[\s*Authorize\b', attrs)
            tags = re.search(r'\[\s*Tags\s*\(\s*"([^"]+)"', attrs)
            yield {'ci': ci, 'm': m, 'verb': verb, 'path': path, 'produces': [], 'ret': ret, 'params': params, 'infer': True,
                   'public': bool(cs.PUBLIC_ATTR_RE.search(attrs)) or not auth,
                   'group': tags.group(1) if tags else api.group_name(path, ci, {'path': ci.abspath}, proj.root),
                   'summary': api.attr(m, 'EndpointSummary'), 'description': api.attr(m, 'EndpointDescription'),
                   'line': m['line'], 'file': ci.file, 'abspath': ci.abspath, 'where': f'[Wolverine{h.group(1)}("{route}")]',
                   'fix': {'no-summary': '[EndpointSummary("O que a rota faz")]', 'public-write': '[Authorize]\n// ou, para todas as rotas:\napp.MapWolverineEndpoints(o => o.RequireAuthorizeOnAll());'}}


def routes(proj, cs, api):
    yield from FastEndpoints(proj, cs, api).routes()
    yield from wolverine(proj, cs, api)
