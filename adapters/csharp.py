"""Adapter ASP.NET Core (C#): extrai rotas e rastreia a lógica por análise estática.

Fluxo rastreado: Controller -> (campos injetados) -> implementação via DI -> métodos chamados
-> Commands enviados ao mediator -> Handler.Handle(Command) -> Repositórios -> tabelas.
"""
import bisect
import os
import re

HTTP_RE = re.compile(r'\[\s*Http(Get|Post|Put|Delete|Patch)\s*(?:\(\s*(?:template\s*:\s*)?"([^"]*)"[^)]*\))?\s*\]')
ROUTE_RE = re.compile(r'\[\s*Route\s*\(\s*"([^"]*)"\s*\)\s*\]')
CLASS_RE = re.compile(r'\b(?:class|record|interface)\s+(\w+)(?:\s*<[^>{]*>)?\s*(?:\(([^)]*)\))?\s*(?::\s*([^{]+))?\{')
CONST_RE = re.compile(r'const\s+string\s+(\w+)\s*=\s*((?:@?"(?:[^"\\]|\\.|"")*"\s*\+?\s*)+);', re.S)
FIELD_RE = re.compile(r'(?:private|protected|public|internal)\s+(?:readonly\s+)?([\w<>.,\s?]+?)\s+(_\w+)\s*[;=]')
METHOD_DECL_RE = re.compile(
    r'(?:public|private|protected|internal)\s+(?:static\s+|async\s+|virtual\s+|override\s+|new\s+)*'
    r'([\w<>\[\],.?\s]+?)\s+(\w+)\s*\(')
PROP_RE = re.compile(r'((?:\[[^\]]*\]\s*)*)public\s+(?:virtual\s+|required\s+|new\s+)*([\w<>\[\],.?\s]+?)\s+(\w+)\s*\{\s*get')
DI_HANDLER_RE = re.compile(r'Add(?:Scoped|Transient|Singleton)\s*<\s*IRequestHandler\s*<\s*(\w+)\s*,[^>]*>\s*,\s*(\w+)\s*>')
DI_RE = re.compile(r'Add(?:Scoped|Transient|Singleton)\s*<\s*(I\w+(?:<[^<>]*>)?)\s*,\s*([\w.]+(?:<[^<>]*>)?)\s*>')
PUBLIC_ATTR_RE = re.compile(r'\[\s*(?:AllowAnonymous|\w*Public\w*|\w*Publica\w*)\b')
TABLE_RE = re.compile(r'\[\s*\w*Table\w*\s*\(\s*"([^"]+)"')
SQL_TABLE_RE = re.compile(r'\b(FROM|JOIN|INTO|UPDATE)\s+`?([A-Za-z_][\w.]*)`?', re.I)

SKIP_DIRS = {'bin', 'obj', '.git', '.vs', 'node_modules', 'wwwroot', 'packages'}
PRIMITIVES = {
    'int': 0, 'long': 0, 'short': 0, 'byte': 0, 'uint': 0, 'ulong': 0,
    'decimal': 0.0, 'double': 0.0, 'float': 0.0,
    'string': 'string', 'char': 'a', 'bool': False, 'boolean': False,
    'datetime': '2026-01-01T00:00:00', 'dateonly': '2026-01-01', 'timespan': '00:00:00',
    'guid': '00000000-0000-0000-0000-000000000000', 'object': {}, 'dynamic': {},
    'iformfile': '(arquivo)', 'jobject': {}, 'jtoken': {},
}
COLLECTION_RE = re.compile(r'^(?:List|IList|IEnumerable|ICollection|IReadOnlyList|IReadOnlyCollection|HashSet|Collection)<(.+)>$')


PLAIN_RE = re.compile(r'[^/"@$\']+')  # trecho sem comentário nem texto entre aspas


def strip_comments(src):
    out, i, n = [], 0, len(src)
    while i < n:
        c = src[i]
        if c == '/' and i + 1 < n and src[i + 1] == '/':
            j = src.find('\n', i)
            j = n if j < 0 else j
            out.append(' ' * (j - i))
            i = j
        elif c == '/' and i + 1 < n and src[i + 1] == '*':
            j = src.find('*/', i + 2)
            j = n if j < 0 else j + 2
            out.append(re.sub(r'[^\n]', ' ', src[i:j]))
            i = j
        elif c == '"' or (c == '@' and i + 1 < n and src[i + 1] == '"') or (c == '$' and i + 1 < n and src[i + 1] in '"@'):
            j = i
            verbatim = False
            while j < n and src[j] != '"':
                if src[j] == '@':
                    verbatim = True
                j += 1
            j += 1
            while j < n:
                if verbatim and src[j] == '"' and j + 1 < n and src[j + 1] == '"':
                    j += 2
                    continue
                if not verbatim and src[j] == '\\':
                    j += 2
                    continue
                if src[j] == '"':
                    break
                if not verbatim and src[j] == '\n':
                    break
                j += 1
            out.append(src[i:j + 1])
            i = j + 1
        elif c == "'" and i + 2 < n:
            j = i + 1
            if src[j] == '\\':
                j += 1
            j = src.find("'", j + 1)
            if j < 0 or j - i > 8:
                out.append(c)
                i += 1
            else:
                out.append(src[i:j + 1])
                i = j + 1
        else:
            m = PLAIN_RE.match(src, i)
            j = m.end() if m else i + 1
            out.append(src[i:j])
            i = j
    return ''.join(out)


BRACE_RE = {p: re.compile(r'"(?:[^"\\]|\\.)*(?:"|\\?\Z)|[' + re.escape(p) + ']', re.S) for p in ('{}', '()')}


def match_brace(text, open_idx, open_ch='{', close_ch='}'):
    """Posição do fechamento que casa com open_idx, pulando o que está dentro de aspas."""
    depth = 0
    for m in BRACE_RE[open_ch + close_ch].finditer(text, open_idx):
        c = m.group()
        if c == open_ch:
            depth += 1
        elif c == close_ch:
            depth -= 1
            if depth == 0:
                return m.start()
    return len(text) - 1


def split_top(s, sep=','):
    parts, depth, cur = [], 0, []
    for c in s:
        if c in '<([{':
            depth += 1
        elif c in '>)]}':
            depth -= 1
        if c == sep and depth == 0:
            parts.append(''.join(cur))
            cur = []
        else:
            cur.append(c)
    if ''.join(cur).strip():
        parts.append(''.join(cur))
    return parts


def unescape_cs(lit):
    pieces = re.findall(r'@?"((?:[^"\\]|\\.|"")*)"', lit)
    return ''.join(p.replace('""', '"').replace('\\n', '\n').replace('\\"', '"') for p in pieces)


def simple_type(t):
    t = re.sub(r'\s+', '', t or '')
    return t.rstrip('?').split('.')[-1] if '<' not in t else t.rstrip('?')


def base_name(t):
    t = re.sub(r'\s+', '', t or '').rstrip('?')
    return re.sub(r'<.*', '', t).split('.')[-1]


class ClassInfo:
    __slots__ = ('name', 'file', 'body', 'bases', 'attrs', 'line', 'namespace', 'kind', 'off', 'nls', 'abspath', 'methods')

    def __init__(self, name, file, body, bases, attrs, line, namespace, kind):
        self.name, self.file, self.body, self.bases = name, file, body, bases
        self.attrs, self.line, self.namespace, self.kind = attrs, line, namespace, kind
        self.off, self.nls, self.abspath = 0, [], ''
        self.methods = None  # preenchido na primeira leitura

    def line_at(self, body_pos):
        return bisect.bisect_right(self.nls, self.off + body_pos) + 1


class CSharpProject:
    def __init__(self, root):
        self.root = os.path.abspath(root)
        self.classes = {}
        self.consts = {}
        self.di = {}
        self.handlers = {}
        self.files = []
        self._load()

    # ---------- indexação ----------
    def _load(self):
        for dp, dns, fns in os.walk(self.root):
            dns[:] = [d for d in dns if d not in SKIP_DIRS and not d.startswith('.')]
            for fn in fns:
                if fn.endswith('.cs'):
                    self.files.append(os.path.join(dp, fn))
        for path in self.files:
            try:
                with open(path, 'rb') as f:
                    data = f.read()
            except OSError:
                continue
            try:
                raw = data.decode('utf-8-sig')
            except UnicodeDecodeError:
                raw = data.decode('cp1252', errors='replace')
            nls = [m.start() for m in re.finditer('\n', raw)]
            src = strip_comments(raw)
            rel = os.path.relpath(path, self.root).replace('\\', '/')
            ns_m = re.search(r'namespace\s+([\w.]+)', src)
            ns = ns_m.group(1) if ns_m else ''
            for m in CLASS_RE.finditer(src):
                kind_m = re.search(r'(class|record|interface)\s+\w+\s*', src[m.start():m.end()])
                kind = kind_m.group(1) if kind_m else 'class'
                ob = m.end() - 1
                cb = match_brace(src, ob)
                attr_start = max(src.rfind(';', 0, m.start()), src.rfind('}', 0, m.start()), src.rfind('{', 0, m.start()))
                attrs = src[attr_start + 1:m.start()]
                bases = [b.strip() for b in split_top(m.group(3) or '') if b.strip()]
                bases = [re.sub(r'\bwhere\b.*', '', b).strip() for b in bases]
                info = ClassInfo(m.group(1), rel, src[ob + 1:cb], bases, attrs,
                                 bisect.bisect_right(nls, m.start()) + 1, ns, kind)
                info.off, info.nls, info.abspath = ob + 1, nls, path
                self.classes.setdefault(m.group(1), []).append(info)
                if kind == 'class':
                    for cm in CONST_RE.finditer(info.body):
                        self.consts[f'{info.name}.{cm.group(1)}'] = unescape_cs(cm.group(2))
            for m in DI_HANDLER_RE.finditer(src):
                self.handlers.setdefault(m.group(1), m.group(2))
            for m in DI_RE.finditer(src):
                iface = base_name(m.group(1))
                if iface != 'IRequestHandler':
                    self.di.setdefault(iface, base_name(m.group(2)))

    def cls(self, name, prefer_ns=None):
        cands = self.classes.get(base_name(name)) or []
        if not cands:
            return None
        if prefer_ns:
            for c in cands:
                if prefer_ns in c.namespace:
                    return c
        for c in cands:
            if c.kind != 'interface':
                return c
        return cands[0]

    def impl_of(self, iface):
        name = base_name(iface)
        if name in self.di:
            return self.di[name]
        if name.startswith('I') and name[1:] in self.classes:
            return name[1:]
        return name

    # ---------- métodos ----------
    def methods(self, ci):
        if ci.methods is None:
            ci.methods = self._read_methods(ci)
        return ci.methods

    def _read_methods(self, ci):
        res = []
        body = ci.body
        masked = re.sub(r'@?"(?:[^"\\\n]|\\.)*"', lambda q: '"' + ' ' * (len(q.group(0)) - 2) + '"', body)
        for m in METHOD_DECL_RE.finditer(body):
            ret, name = m.group(1).strip(), m.group(2)
            if ret in ('class', 'record', 'interface', 'struct', 'enum', 'new', 'return') or name in ('if', 'while', 'for', 'foreach', 'switch', 'using', 'catch', 'lock'):
                continue
            po = m.end() - 1
            pc = match_brace(body, po, '(', ')')
            rest = body[pc + 1:pc + 400]
            k = 0
            while k < len(rest) and rest[k] in ' \t\r\n':
                k += 1
            seg = rest[k:]
            if seg.startswith('where') or seg.startswith(':'):
                k2 = rest.find('{', k)
                arrow = rest.find('=>', k)
                k = k2 if (arrow < 0 or (0 <= k2 < arrow)) else arrow
                seg = rest[k:] if k >= 0 else ''
            if seg.startswith('{'):
                bo = pc + 1 + k
                bc = match_brace(body, bo)
                mbody = body[bo + 1:bc]
                end = bc
            elif seg.startswith('=>'):
                semi = body.find(';', pc + 1 + k)
                mbody = 'return ' + body[pc + 1 + k + 2:semi].strip() + ';'
                end = semi
            else:
                continue
            prev = max(masked.rfind('}', 0, m.start()), masked.rfind(';', 0, m.start()), masked.rfind('{', 0, m.start()))
            res.append({
                'name': name, 'ret': re.sub(r'\s+', ' ', ret), 'params': body[po + 1:pc],
                'body': mbody, 'attrs': body[prev + 1:m.start()], 'start': m.start(), 'end': end,
                'line': ci.line_at(m.start()), 'decl': m.group(0), 'is_async': bool(re.search(r'\basync\b', m.group(0))), 'body_off': (bo + 1) if seg.startswith('{') else pc,
            })
        return res

    def find_method(self, cls_name, mname, nargs=None, _seen=None):
        _seen = _seen or set()
        if cls_name in _seen:
            return None, None
        _seen.add(cls_name)
        for ci in self.classes.get(base_name(cls_name), []):
            if ci.kind == 'interface':
                continue
            cands = [m for m in self.methods(ci) if m['name'] == mname]
            if cands:
                if nargs is not None:
                    exact = [m for m in cands if len(split_top(m['params'])) == nargs]
                    if exact:
                        return ci, exact[0]
                return ci, cands[0]
            for b in ci.bases:
                r = self.find_method(b, mname, nargs, _seen)
                if r[1]:
                    return r
        return None, None

    def fields(self, ci, _seen=None):
        _seen = _seen or set()
        out = {}
        if not ci or ci.name in _seen:
            return out
        _seen.add(ci.name)
        for b in ci.bases:
            bc = self.cls(b)
            if bc:
                out.update(self.fields(bc, _seen))
        for m in FIELD_RE.finditer(ci.body):
            t = re.sub(r'\s+', '', m.group(1))
            if t not in ('return', 'var', 'await'):
                out[m.group(2)] = t
        return out

    # ---------- modelos / schemas ----------
    def schema(self, type_name, depth=0, _seen=None):
        _seen = set(_seen or ())
        t = re.sub(r'\s+', '', type_name or '').rstrip('?')
        if not t:
            return None
        low = base_name(t).lower()
        if t.endswith('[]'):
            inner = self.schema(t[:-2], depth, _seen)
            return {'type': 'array', 'items': inner}
        cm = COLLECTION_RE.match(t)
        if cm:
            return {'type': 'array', 'items': self.schema(cm.group(1), depth, _seen)}
        if re.match(r'^(Dictionary|IDictionary)<', t):
            return {'type': 'object', 'example': {}}
        if re.match(r'^Nullable<', t):
            return self.schema(t[9:-1], depth, _seen)
        if low in PRIMITIVES:
            return {'type': low, 'example': PRIMITIVES[low]}
        name = base_name(t)
        ci = self.cls(name)
        if not ci:
            return {'type': name, 'example': None}
        if 'enum ' in ci.attrs or re.search(r'\benum\s+' + name, ci.attrs + ' ' + ci.name):
            return {'type': 'enum', 'example': 0}
        if name in _seen or depth > 4:
            return {'type': name, 'ref': True, 'example': {}}
        _seen.add(name)
        props = []
        chain, cur, guard = [], ci, 0
        while cur and guard < 6:
            chain.insert(0, cur)
            nb = next((b for b in cur.bases if not b.startswith('I') or b in ('Identity',)), None)
            cur = self.cls(nb) if nb else None
            guard += 1
        seen_props = set()
        for c in chain:
            for pm in PROP_RE.finditer(c.body):
                attrs, ptype, pname = pm.group(1), re.sub(r'\s+', '', pm.group(2)), pm.group(3)
                if pname in seen_props or '[JsonIgnore' in attrs:
                    continue
                seen_props.add(pname)
                jn = re.search(r'Json(?:Property(?:Name)?)\s*\(\s*"([^"]+)"', attrs)
                json_name = jn.group(1) if jn else pname[:1].lower() + pname[1:]
                rules = []
                if re.search(r'\[\s*Required|Required\b', attrs):
                    rules.append('obrigatório')
                for rx, fmt in ((r'MaxLength\s*\(\s*(\d+)', 'máx. {} caracteres'), (r'MinLength\s*\(\s*(\d+)', 'mín. {} caracteres'),
                                (r'StringLength\s*\(\s*(\d+)', 'até {} caracteres'), (r'Range\s*\(\s*([^)]*)\)', 'intervalo {}'),
                                (r'EmailAddress', 'e-mail válido'), (r'RegularExpression\s*\(\s*@?"([^"]*)"', 'regex {}')):
                    mm = re.search(rx, attrs)
                    if mm:
                        rules.append(fmt.format(*mm.groups()) if mm.groups() else fmt)
                desc = re.search(r'(?:SwaggerSchema|Description|Display\s*\(\s*Name\s*=)\s*\(?\s*"([^"]+)"', attrs)
                props.append({
                    'name': json_name, 'type': ptype, 'nullable': ptype.endswith('?'),
                    'rules': rules, 'description': desc.group(1) if desc else '',
                    'schema': self.schema(ptype, depth + 1, _seen),
                })
        return {'type': 'object', 'name': name, 'file': ci.file, 'properties': props}


def example_from(schema):
    if not schema:
        return None
    t = schema.get('type')
    if t == 'object' and 'properties' in schema:
        return {p['name']: example_from(p['schema']) for p in schema['properties']}
    if t == 'array':
        item = example_from(schema.get('items'))
        return [item] if item is not None else []
    return schema.get('example')


# ---------- análise de lógica ----------
CALL_RE = re.compile(r'\b(_\w+|this\.\w+)\s*\.\s*(\w+)\s*(?:<[^<>()]*>)?\s*\(')
LOCAL_CALL_RE = re.compile(r'(?<![.\w])([A-Z]\w+)\s*\(')
NEW_CMD_RE = re.compile(r'new\s+(\w+(?:Command|Event|Query|Request))\s*[({]')
IF_RE = re.compile(r'\bif\s*\(')
MSG_RE = re.compile(r'(?:AddError|AddNotification|AdicionarErro|AddModelError|NotificarErro|Notificar|throw\s+new\s*\w*)\s*\(\s*(?:[^,()]*,\s*)?\$?@?"([^"]{3,})"')
STATUS_RE = re.compile(r'\b(NotFound|BadRequest|Unauthorized|Forbid|NoContent|Ok|Created|CreatedAtAction|Conflict|StatusCode)\s*\(([^;]{0,40})')
STATUS_MAP = {'NotFound': 404, 'BadRequest': 400, 'Unauthorized': 401, 'Forbid': 403, 'NoContent': 204,
              'Ok': 200, 'Created': 201, 'CreatedAtAction': 201, 'Conflict': 409}
IGNORED_LOCAL = {'Task', 'Ok', 'NotFound', 'BadRequest', 'Any',
                 'Where', 'Select', 'ToList', 'FirstOrDefault', 'String', 'Convert', 'Math', 'DateTime', 'Guid', 'Unauthorized',
                 'Forbid', 'NoContent', 'Created', 'Conflict', 'StatusCode', 'Exception', 'Enumerable', 'List', 'Dictionary'}


def clean(s, limit=160):
    s = re.sub(r'\s+', ' ', s).strip()
    return s if len(s) <= limit else s[:limit - 1] + '…'


WRITE_METHOD_RE = re.compile(r'^(Salvar|Save|Insert|Inserir|Add|Adicionar|Update|Atualizar|Alterar|Delete|Excluir|Remover|Remove|Gravar|Upsert|Executar|Cancelar|Baixar|Movimentar|Bulk)', re.I)
SQL_KW_RE = re.compile(r'\b(SELECT|INSERT\s+INTO|UPDATE|DELETE\s+FROM|WHERE)\b', re.I)

RULES = {
    'missing-return': ('alta', 'Resultado descartado (falta return)',
                       'O `if` detecta o erro mas não interrompe o fluxo: a execução continua como se estivesse válido.'),
    'empty-catch': ('alta', 'Exceção engolida (catch vazio)',
                    'Erros são silenciados; o chamador recebe sucesso aparente e o problema fica invisível nos logs.'),
    'sql-injection': ('alta', 'SQL montado com concatenação/interpolação',
                      'Valores entram direto na string SQL: risco de SQL injection e de erro com aspas/acentos.'),
    'public-write': ('alta', 'Rota pública que altera dados',
                     'A rota está marcada como pública e grava/altera dados sem exigir token.'),
    'async-void': ('alta', '`async void`', 'Exceções em `async void` derrubam o processo e não podem ser aguardadas.'),
    'blocking-async': ('media', 'Bloqueio síncrono em código assíncrono',
                       '`.Result`/`.Wait()` bloqueiam a thread e podem causar deadlock e queda de throughput.'),
    'n-plus-one': ('media', 'Consulta ao banco dentro de laço (N+1)',
                   'Um repositório é chamado a cada iteração: muitas idas ao banco para listas grandes.'),
    'catch-unused': ('media', 'Exceção capturada e ignorada',
                     'O `catch (Exception ex)` não usa, registra nem relança `ex`.'),
    'no-modelstate': ('media', 'Corpo recebido sem validar ModelState',
                      'A ação recebe `[FromBody]` mas não verifica `ModelState.IsValid`.'),
    'throw-ex': ('baixa', '`throw ex;` perde o stack trace', 'Use `throw;` para relançar preservando a origem.'),
    'generic-exception': ('baixa', 'Exceção genérica', '`throw new Exception(...)`/`throw new(...)` dificulta tratar erros específicos.'),
    'async-no-await': ('baixa', '`async` sem `await`', 'O método é `async` mas não aguarda nada: overhead desnecessário e aviso CS1998.'),
    'no-summary': ('baixa', 'Rota sem descrição no Swagger', 'Falta `[SwaggerOperation]` com resumo.'),
}
FIXES = {
    'missing-return': lambda ctx: f"if ({ctx.get('cond','...')})\n    return {ctx.get('expr','...')};",
    'empty-catch': lambda ctx: "catch (Exception ex)\n{\n    _logger.LogError(ex, \"Falha ao ...\");\n    throw; // ou retornar erro para o chamador\n}",
    'sql-injection': lambda ctx: "// use parâmetros em vez de concatenar\nvar sql = \"SELECT ... WHERE campo = @valor\";\ncmd.Parameters.AddWithValue(\"@valor\", valor);\n// ou migre a leitura para EF (AppDbContext)",
    'public-write': lambda ctx: "// remova o atributo de acesso público ([AllowAnonymous] ou equivalente) ou valide o chamador explicitamente",
    'async-void': lambda ctx: "public async Task NomeDoMetodo(...)",
    'blocking-async': lambda ctx: f"var resultado = await {ctx.get('expr','metodoAsync()')};",
    'n-plus-one': lambda ctx: "// busque em lote antes do laço\nvar ids = itens.Select(x => x.Id).ToList();\nvar mapa = (await _repo.GetByIds(ids)).ToDictionary(x => x.Id);\nforeach (var item in itens) { var dado = mapa[item.Id]; ... }",
    'catch-unused': lambda ctx: "catch (Exception ex)\n{\n    _logger.LogError(ex, \"...\");\n    throw;\n}",
    'no-modelstate': lambda ctx: "if (!ModelState.IsValid)\n    return BadRequest(ModelState);",
    'throw-ex': lambda ctx: "throw;",
    'generic-exception': lambda ctx: "throw new InvalidOperationException(\"mensagem clara\");\n// ou DomainException específica do módulo",
    'async-no-await': lambda ctx: "// remova async e retorne Task.FromResult(...) ou aguarde a chamada assíncrona",
    'no-summary': lambda ctx: "[SwaggerOperation(XDescriptions.Summary, XDescriptions.Description)]",
}


def make_issue(rule, line, snippet='', **ctx):
    sev, title, detail = RULES[rule]
    return {'rule': rule, 'severity': sev, 'title': title, 'detail': detail, 'line': line,
            'snippet': clean(snippet, 220), 'fix': FIXES[rule](ctx)}


def analyze_body(body, line_of=lambda p: 0, fields=None, method=None):
    fields = fields or {}
    conds, msgs, statuses, issues = [], [], set(), []
    for m in IF_RE.finditer(body):
        pc = match_brace(body, m.end() - 1, '(', ')')
        cond = body[m.end():pc]
        after = body[pc + 1:].lstrip()
        if after.startswith('{'):
            ab = match_brace(after, 0)
            action = after[1:ab]
        else:
            action = after[:after.find(';') + 1] if ';' in after else after[:120]
        a = action.strip()
        first = a.split(';')[0].strip()
        if re.match(r'^(new\s+\w+|\w*Response|NotFound|BadRequest|Unauthorized|Forbid|Conflict|Problem|ValidationProblem|StatusCode)\b', first):
            issues.append(make_issue('missing-return', line_of(m.start()), f'if ({cond}) {first};', cond=clean(cond, 80), expr=first))
        conds.append({'cond': clean(cond, 140), 'action': clean(a, 160), 'line': line_of(m.start())})
    for m in MSG_RE.finditer(body):
        if m.group(1) not in msgs:
            msgs.append(m.group(1))
    for m in STATUS_RE.finditer(body):
        if m.group(1) in STATUS_MAP:
            statuses.add(STATUS_MAP[m.group(1)])
        elif m.group(1) == 'StatusCode':
            sc = re.search(r'\d{3}', m.group(2))
            if sc:
                statuses.add(int(sc.group(0)))
    for m in re.finditer(r'catch\s*(\(\s*([\w.]+)(?:\s+(\w+))?\s*\))?\s*\{', body):
        cb = match_brace(body, m.end() - 1)
        inner = body[m.end():cb]
        if not inner.strip():
            issues.append(make_issue('empty-catch', line_of(m.start()), m.group(0) + ' }'))
        elif m.group(3) and not re.search(r'\b' + m.group(3) + r'\b', inner) and 'throw' not in inner:
            issues.append(make_issue('catch-unused', line_of(m.start()), m.group(0) + clean(inner, 80) + '}'))
        if m.group(3) and re.search(r'throw\s+' + m.group(3) + r'\s*;', inner):
            issues.append(make_issue('throw-ex', line_of(m.start()), f'throw {m.group(3)};'))
    for m in re.finditer(r'(\w+(?:\([^()]*\))?)\s*\.\s*(Result\b(?!\s*\()|Wait\s*\(\s*\)|GetAwaiter\s*\(\s*\)\s*\.\s*GetResult\s*\(\s*\))', body):
        if m.group(2).startswith('Result') and not re.search(r'Async|Task|_\w+\.\w+\(', m.group(1)):
            continue
        issues.append(make_issue('blocking-async', line_of(m.start()), m.group(0), expr=m.group(1)))
    for m in re.finditer(r'throw\s+new\s*(Exception)?\s*\(', body):
        issues.append(make_issue('generic-exception', line_of(m.start()), body[m.start():body.find(';', m.start()) + 1]))
        break
    for m in re.finditer(r'\$@?"[^"]*?' + SQL_KW_RE.pattern + r'[^"]*?\{[^}]+\}[^"]*"', body, re.I):
        issues.append(make_issue('sql-injection', line_of(m.start()), m.group(0)))
    for m in re.finditer(r'"[^"\n]*' + SQL_KW_RE.pattern + r'[^"\n]*"\s*\+\s*(?!")[\w(]', body, re.I):
        issues.append(make_issue('sql-injection', line_of(m.start()), m.group(0)))
    for m in re.finditer(r'\b(foreach|for|while)\s*\(', body):
        pc = match_brace(body, m.end() - 1, '(', ')')
        rest = body[pc + 1:].lstrip()
        off = len(body) - len(rest)
        loop_body = rest[:match_brace(rest, 0) + 1] if rest.startswith('{') else rest[:rest.find(';') + 1]
        for cm in CALL_RE.finditer(loop_body):
            fld = cm.group(1).replace('this.', '')
            if 'repositor' in fields.get(fld, '').lower() or 'repositor' in fld.lower():
                issues.append(make_issue('n-plus-one', line_of(off + cm.start()), f'{m.group(1)} (...) {{ {cm.group(0)}... }}'))
                break
    if method and 'async' in method.get('attrs', '') + method.get('ret', ''):
        pass
    ops = {}
    for lit in re.findall(r'"((?:[^"\\]|\\.)*)"', body):
        if re.search(r'\b(SELECT|INSERT|UPDATE|DELETE)\b', lit, re.I):
            for k, t in SQL_TABLE_RE.findall(lit):
                if t.lower() in ('select', 'where', 'set', 'dual'):
                    continue
                op = 'W' if k.upper() in ('INTO', 'UPDATE') or re.search(r'\bDELETE\b', lit, re.I) else 'R'
                ops[t] = 'W' if op == 'W' or ops.get(t) == 'W' else 'R'
    return conds, msgs, statuses, issues, ops


class Tracer:
    def __init__(self, proj, max_depth=4, max_steps=40):
        self.p, self.max_depth, self.max_steps = proj, max_depth, max_steps

    def trace(self, ci, method):
        self.steps, self.seen = [], set()
        self._walk(ci, method, 0, None, 'controller')
        return self.steps

    def _layer(self, ci):
        f = ci.file.lower()
        n = ci.name
        if n.endswith('Controller'):
            return 'controller'
        if 'handler' in n.lower():
            return 'handler'
        if 'appservice' in n.lower():
            return 'appservice'
        if 'repositor' in n.lower() or 'repositor' in f:
            return 'repository'
        if 'service' in n.lower():
            return 'service'
        return 'other'

    def _walk(self, ci, m, depth, parent, via, owner=None):
        key = (ci.name, m['name'], len(split_top(m['params'])))
        if key in self.seen or len(self.steps) >= self.max_steps:
            return
        self.seen.add(key)
        fields = self.p.fields(ci)
        bo = m.get('body_off', 0)
        conds, msgs, statuses, issues, ops = analyze_body(m['body'], lambda p: ci.line_at(bo + p), fields, m)
        decl = m.get('attrs', '') + ' ' + m['ret']
        if re.search(r'\basync\b', m.get('decl', '')) and 'await' not in m['body']:
            issues.append(make_issue('async-no-await', m.get('line', ci.line), m['signature'] if 'signature' in m else m['name']))
        if re.match(r'void\b', m['ret']) and m.get('is_async'):
            issues.append(make_issue('async-void', m.get('line', ci.line), m['name']))
        idx = len(self.steps)
        step = {
            'id': idx, 'parent': parent, 'depth': depth, 'class': ci.name, 'method': m['name'],
            'layer': self._layer(ci), 'file': ci.file,
            'line': m.get('line', ci.line), 'abspath': ci.abspath, 'via': via, 'signature': f"{m['ret']} {m['name']}({clean(m['params'], 200)})",
            'conditions': conds, 'messages': msgs, 'statuses': sorted(statuses), 'issues': issues,
            'warnings': [i['title'] for i in issues], 'ops': ops, 'tables': sorted(ops), 'code': m['body'].strip('\n')[:6000], 'calls': [],
        }
        oc = self.p.cls(owner) if owner and owner != ci.name else None
        if oc:
            step['class'] = f'{oc.name} ({ci.name})'
            step['layer'] = self._layer(oc)
        if step['layer'] == 'repository':
            for b in (oc or ci).bases + ci.bases:
                gm = re.search(r'<\s*(\w+)\s*>', b)
                if gm and 'model' not in step:
                    model = self.p.cls(gm.group(1))
                    if model:
                        tm = TABLE_RE.search(model.attrs)
                        if tm:
                            op = 'W' if WRITE_METHOD_RE.match(m['name']) else 'R'
                            step['ops'][tm.group(1)] = 'W' if op == 'W' or step['ops'].get(tm.group(1)) == 'W' else 'R'
                            step['tables'] = sorted(step['ops'])
                        step['model'] = model.name
        self.steps.append(step)
        if depth >= self.max_depth:
            return
        body = m['body']
        events = []
        for cm in CALL_RE.finditer(body):
            fld = cm.group(1).replace('this.', '')
            if fld not in fields:
                continue
            pc = match_brace(body, cm.end() - 1, '(', ')')
            nargs = len(split_top(body[cm.end():pc]))
            events.append((cm.start(), 'field', fields[fld], cm.group(2), nargs, fld))
        for nm in NEW_CMD_RE.finditer(body):
            events.append((nm.start(), 'command', nm.group(1), None, None, None))
        for lm in LOCAL_CALL_RE.finditer(body):
            name = lm.group(1)
            if name in IGNORED_LOCAL or name.endswith('Response'):
                continue
            pre = body[max(0, lm.start() - 4):lm.start()]
            if 'new ' in pre:
                continue
            pc = match_brace(body, lm.end() - 1, '(', ')')
            nargs = len(split_top(body[lm.end():pc]))
            events.append((lm.start(), 'local', ci.name, name, nargs, None))
        events.sort(key=lambda e: e[0])
        for _, kind, typ, meth, nargs, fld in events:
            if len(self.steps) >= self.max_steps:
                break
            if kind == 'field':
                if base_name(typ) in ('IMediatorHandler', 'IMediator', 'ILogger', 'IMapper', 'IConfiguration', 'IHttpContextAccessor', 'IMemoryCache'):
                    if base_name(typ) in ('IMediatorHandler', 'IMediator'):
                        step['calls'].append({'type': 'mediator', 'label': f'{fld}.{meth}()'})
                    continue
                impl = self.p.impl_of(typ)
                tci, tm = self.p.find_method(impl, meth, nargs)
                label = f'{fld}.{meth}()'
                if tm:
                    step['calls'].append({'type': 'call', 'label': label, 'target': f'{tci.name}.{meth}', 'iface': base_name(typ)})
                    self._walk(tci, tm, depth + 1, idx, f'{base_name(typ)} → {impl}', owner=impl)
                else:
                    step['calls'].append({'type': 'external', 'label': label, 'iface': base_name(typ)})
            elif kind == 'command':
                handler = self.p.handlers.get(typ)
                step['calls'].append({'type': 'command', 'label': f'new {typ}(...)', 'target': handler})
                if handler:
                    hci = None
                    for c in self.p.classes.get(handler, []):
                        for hm in self.p.methods(c):
                            if hm['name'] == 'Handle' and re.match(r'\s*' + typ + r'\b', hm['params']):
                                self._walk(c, hm, depth + 1, idx, f'mediator → {handler}')
                                hci = c
                                break
                        if hci:
                            break
            elif kind == 'local' and depth < self.max_depth:
                tci, tm = self.p.find_method(typ, meth, nargs)
                if tm and tci.name == ci.name and tm['name'] != m['name']:
                    self._walk(tci, tm, depth + 1, idx, 'método interno')


# ---------- extração de rotas ----------
def parse_params(param_text):
    out = []
    for p in split_top(param_text):
        p = p.strip()
        if not p:
            continue
        attrs = ' '.join(re.findall(r'\[[^\]]*\]', p))
        rest = re.sub(r'\[[^\]]*\]', '', p).strip()
        default = None
        if '=' in rest:
            rest, default = [x.strip() for x in rest.split('=', 1)]
        toks = rest.rsplit(None, 1)
        if len(toks) != 2:
            continue
        ptype, pname = toks
        src = None
        for s in ('FromBody', 'FromQuery', 'FromRoute', 'FromHeader', 'FromForm', 'FromServices'):
            if s in attrs:
                src = s[4:].lower()
        nm = re.search(r'From\w+\s*\(\s*Name\s*=\s*"([^"]+)"', attrs)
        out.append({'name': nm.group(1) if nm else pname, 'csname': pname, 'type': ptype.strip(), 'source': src,
                    'default': default, 'attrs': attrs})
    return out


def scan(root, base_url_hint=None):
    proj = CSharpProject(root)
    tracer = Tracer(proj)
    routes = []
    controllers = []
    for name, infos in proj.classes.items():
        for ci in infos:
            if ci.kind != 'class' or not name.endswith('Controller') or 'abstract' in ci.attrs:
                continue
            if not any('Controller' in b for b in ci.bases):
                continue
            controllers.append(ci)
    for ci in sorted(controllers, key=lambda c: c.file):
        vm = re.search(r'\.V(\d+)', ci.namespace, re.I)
        version = f'v{vm.group(1)}' if vm else 'v1'
        cname = ci.name[:-len('Controller')]
        rm = ROUTE_RE.search(ci.attrs)
        prefix = rm.group(1) if rm else f'api/{version}/{cname.lower()}'
        prefix = prefix.replace('[controller]', cname.lower()).replace('{version:apiVersion}', version.lstrip('v'))
        class_public = bool(PUBLIC_ATTR_RE.search(ci.attrs))
        for m in proj.methods(ci):
            hm = list(HTTP_RE.finditer(m['attrs']))
            if not hm:
                continue
            arm = ROUTE_RE.search(m['attrs'])
            for h in hm:
                verb = h.group(1).upper()
                tmpl = h.group(2) if h.group(2) is not None else (arm.group(1) if arm else '')
                if tmpl.startswith('/') or tmpl.startswith('~/'):
                    path = '/' + tmpl.lstrip('~/').lstrip('/')
                else:
                    path = '/' + '/'.join(x.strip('/') for x in (prefix, tmpl) if x.strip('/'))
                path = path.replace('[action]', m['name'].lower())
                summary, description = '', ''
                so = re.search(r'SwaggerOperation\s*\(([^\]]*)\)\s*\]', m['attrs'], re.S)
                if so:
                    args = [a.strip() for a in split_top(so.group(1))]
                    vals = []
                    for a in args:
                        a = re.sub(r'^(Summary|Description)\s*=\s*', '', a)
                        if a.startswith('"') or a.startswith('@"'):
                            vals.append(unescape_cs(a))
                        else:
                            vals.append(proj.consts.get(a.split('.')[-2] + '.' + a.split('.')[-1], a) if '.' in a else a)
                    summary = vals[0] if vals else ''
                    description = vals[1] if len(vals) > 1 else ''
                params = parse_params(m['params'])
                route_vars = re.findall(r'\{(\w+)(?::[^}]*)?\??\}', path)
                path_clean = re.sub(r'\{(\w+)(?::[^}]*)?(\??)\}', r'{\1}', path)
                path_params, query_params, header_params, body = [], [], [], None
                for p in params:
                    if p['source'] == 'services':
                        continue
                    sp = re.search(r'SwaggerParameter\s*\(\s*([^,)]+)', p['attrs'])
                    pdesc = ''
                    if sp:
                        a = sp.group(1).strip()
                        pdesc = unescape_cs(a) if a.startswith('"') else proj.consts.get('.'.join(a.split('.')[-2:]), '')
                    low = base_name(p['type']).lower()
                    is_simple = low in PRIMITIVES or (proj.cls(p['type']) and 'enum' in (proj.cls(p['type']).attrs + proj.cls(p['type']).kind))
                    if p['name'] in route_vars or p['source'] == 'route':
                        path_params.append({'name': p['name'], 'type': p['type'], 'description': pdesc, 'required': True})
                    elif p['source'] == 'body' or (p['source'] is None and not is_simple and verb in ('POST', 'PUT', 'PATCH')):
                        sch = proj.schema(p['type'])
                        body = {'type': p['type'], 'schema': sch, 'example': example_from(sch)}
                    elif p['source'] == 'header':
                        header_params.append({'name': p['name'], 'type': p['type'], 'description': pdesc})
                    elif p['source'] == 'form':
                        body = body or {'type': 'multipart/form-data', 'form': True, 'fields': []}
                        body.setdefault('fields', []).append({'name': p['name'], 'type': p['type']})
                    else:
                        if is_simple or '[]' in p['type'] or COLLECTION_RE.match(re.sub(r'\s+', '', p['type'])):
                            query_params.append({'name': p['name'], 'type': p['type'], 'description': pdesc,
                                                 'required': p['default'] is None and not p['type'].endswith('?'), 'default': p['default']})
                        else:
                            sch = proj.schema(p['type'])
                            for prop in (sch or {}).get('properties', []):
                                query_params.append({'name': prop['name'], 'type': prop['type'], 'description': prop['description'],
                                                     'required': 'obrigatório' in prop['rules'], 'from': p['type']})
                ret = m['ret']
                inner = re.sub(r'^(?:async\s+)?Task<(.+)>$', r'\1', ret)
                inner = re.sub(r'^ActionResult<(.+)>$', r'\1', inner)
                paginated = inner.startswith('PaginatedListResponse<')
                rt = re.sub(r'^PaginatedListResponse<(.+)>$', r'\1', inner)
                response = None
                if rt not in ('IActionResult', 'ActionResult', 'Task', 'void'):
                    sch = proj.schema(rt)
                    ex = example_from(sch)
                    if paginated:
                        ex = {'items': [ex], 'pageIndex': 1, 'totalPages': 1, 'totalCount': 1}
                    response = {'type': inner, 'schema': sch, 'example': ex, 'paginated': paginated}
                steps = tracer.trace(ci, m)
                is_public = class_public or bool(PUBLIC_ATTR_RE.search(m['attrs']))
                route_issues = []
                for st_ in steps:
                    for iss in st_['issues']:
                        route_issues.append({**iss, 'step': st_['id'], 'where': f"{st_['class']}.{st_['method']}",
                                             'file': st_['file'], 'abspath': st_['abspath']})
                ctrl_file = dict(file=ci.file, abspath=ci.abspath, step=0, where=f'{ci.name}.{m["name"]}')
                writes = any(op == 'W' for st_ in steps for op in st_['ops'].values()) or any(st_['layer'] == 'handler' for st_ in steps)
                if is_public and verb in ('POST', 'PUT', 'PATCH', 'DELETE') and writes:
                    route_issues.append({**make_issue('public-write', m['line'], f'[AllowAnonymous] [Http{verb.title()}] {m["name"]}'), **ctrl_file})
                if body and not body.get('form') and 'ModelState' not in m['body']:
                    route_issues.append({**make_issue('no-modelstate', m['line'], m['name']), **ctrl_file})
                if not summary:
                    route_issues.append({**make_issue('no-summary', m['line'], m['name']), **ctrl_file})
                sev_order = {'alta': 0, 'media': 1, 'baixa': 2}
                route_issues.sort(key=lambda x: sev_order[x['severity']])
                types_used = []
                if body and body.get('schema'):
                    collect_types(body['schema'], types_used)
                for qp in query_params:
                    if qp.get('from') and qp['from'] not in types_used:
                        types_used.append(base_name(qp['from']))
                types_out = []
                if response and response.get('schema'):
                    collect_types(response['schema'], types_out)
                routes.append({
                    'id': f'{verb} {path_clean}#{ci.name}.{m["name"]}',
                    'method': verb, 'path': path_clean, 'controller': cname, 'version': version,
                    'action': m['name'], 'summary': summary, 'description': description,
                    'public': is_public, 'deprecated': 'Obsolete' in m['attrs'],
                    'pathParams': path_params, 'queryParams': query_params, 'headerParams': header_params,
                    'body': body, 'response': response, 'returnType': ret,
                    'flow': steps, 'explanation': explain(verb, path_clean, summary, steps, body, response, is_public),
                    'file': ci.file, 'abspath': ci.abspath, 'line': m['line'], 'issues': route_issues,
                    'typesIn': types_used, 'typesOut': types_out,
                    'tableOps': merge_ops(steps), 'models': sorted({st_['model'] for st_ in steps if st_.get('model')}),
                })
    return {
        'project': os.path.basename(os.path.dirname(os.path.abspath(root))) if os.path.basename(root) == 'src' else os.path.basename(os.path.abspath(root)),
        'stack': 'ASP.NET Core (C#)',
        'auth': detect_auth(proj),
        'servers': detect_servers(root),
        'routes': routes,
        'tables': build_tables(proj, routes),
        'types': build_types(proj, routes),
        'stats': {'files': len(proj.files), 'classes': sum(len(v) for v in proj.classes.values()), 'routes': len(routes)},
    }


def detect_auth(proj):
    headers = []
    for ci_list in proj.classes.values():
        for ci in ci_list:
            if ci.name in ('SwaggerConfig',):
                for name, desc in re.findall(r'\(\s*"(\w+)"\s*,\s*"([^"]+)"\s*\)', ci.body):
                    headers.append({'name': name, 'description': desc})
    return {'headers': headers}


def detect_servers(root):
    urls = []
    for dp, dns, fns in os.walk(root):
        dns[:] = [d for d in dns if d not in SKIP_DIRS]
        if 'launchSettings.json' in fns:
            with open(os.path.join(dp, 'launchSettings.json'), encoding='utf-8-sig', errors='replace') as f:
                for u in re.findall(r'https?://localhost[:\w/.]*', f.read()):
                    if u not in urls:
                        urls.append(u.rstrip('/'))
    return urls


LAYER_PT = {'controller': 'controller', 'appservice': 'serviço de aplicação', 'handler': 'handler de comando',
            'repository': 'repositório', 'service': 'serviço', 'other': 'componente'}


def explain(verb, path, summary, steps, body, response, public):
    acts = {'GET': 'consulta', 'POST': 'cria/processa', 'PUT': 'atualiza', 'PATCH': 'atualiza parcialmente', 'DELETE': 'remove'}
    parts = []
    parts.append(f"**{verb} {path}** {acts.get(verb, 'executa')} dados" + (f" — {summary.rstrip('.')}" if summary else '') + '.')
    parts.append('Rota **pública** (marcada com `[AllowAnonymous]` ou atributo público equivalente).' if public
                 else 'Rota **protegida**: exige os cabeçalhos de autenticação (Token, DbConnection…).')
    if body:
        parts.append(f"Recebe no corpo um `{body['type']}`.")
    if steps:
        chain = []
        for s in steps:
            if s['layer'] in ('controller',) and s['depth'] == 0:
                continue
            lbl = f"{LAYER_PT.get(s['layer'], s['layer'])} `{s['class']}.{s['method']}`"
            if lbl not in chain:
                chain.append(lbl)
        if chain:
            parts.append('Caminho da requisição: ' + ' → '.join(chain[:8]) + ('…' if len(chain) > 8 else '') + '.')
        tables = sorted({t for s in steps for t in s['tables']})
        if tables:
            parts.append('Tabelas envolvidas: ' + ', '.join(f'`{t}`' for t in tables[:12]) + '.')
        writes = [s for s in steps if s['layer'] == 'handler']
        if writes:
            parts.append('A gravação passa pelo mediator (padrão Command/Handler): ' + ', '.join(f"`{s['class']}`" for s in writes) + '.')
        nconds = sum(len(s['conditions']) for s in steps)
        if nconds:
            parts.append(f'Possui {nconds} ponto(s) de decisão ao longo do fluxo (veja "Regras e validações").')
        st = sorted({c for s in steps for c in s['statuses']})
        if st:
            parts.append('Respostas explícitas possíveis: ' + ', '.join(str(x) for x in st) + '.')
        w = sum(len(s['warnings']) for s in steps)
        if w:
            parts.append(f'⚠️ {w} alerta(s) de código encontrado(s) no fluxo.')
    if response:
        parts.append(f"Retorna `{response['type']}`" + (' paginado.' if response.get('paginated') else '.'))
    return parts


def collect_types(schema, acc, depth=0):
    if not schema or depth > 5:
        return
    if schema.get('type') == 'array':
        return collect_types(schema.get('items'), acc, depth)
    if schema.get('name') and schema['name'] not in acc:
        acc.append(schema['name'])
    for p in schema.get('properties', []) or []:
        collect_types(p.get('schema'), acc, depth + 1)


def merge_ops(steps):
    ops = {}
    for st in steps:
        for t, op in st['ops'].items():
            ops[t] = 'W' if op == 'W' or ops.get(t) == 'W' else 'R'
    return ops


COL_EF_RE = re.compile(r'((?:\[[^\]]*\]\s*)*)public\s+(?:virtual\s+)?([\w<>\[\],.?]+)\s+(\w+)\s*\{\s*get')
VS_FIELD_RE = re.compile(r'\w*Field\w*Attr\w*\s*\(\s*"([^"]+)"\s*(?:,\s*DbType\.(\w+))?\s*(?:,\s*(\d+))?')


def build_tables(proj, routes):
    tables = {}
    for name, infos in proj.classes.items():
        for ci in infos:
            tm = TABLE_RE.search(ci.attrs)
            if not tm or ci.kind != 'class':
                continue
            t = tables.setdefault(tm.group(1), {'name': tm.group(1), 'models': [], 'columns': [], 'reads': [], 'writes': []})
            t['models'].append({'name': ci.name, 'file': ci.file, 'abspath': ci.abspath, 'line': ci.line,
                                'orm': 'EF Core' if re.search(r'\[\s*Table\s*\(', ci.attrs) else 'atributo próprio'})
            have = {c['column'].lower() for c in t['columns']}
            for pm in COL_EF_RE.finditer(ci.body):
                attrs, ptype, pname = pm.group(1), pm.group(2), pm.group(3)
                if 'NotMapped' in attrs or 'ForeignKey' in attrs and '<' in ptype:
                    continue
                cm = re.search(r'Column\s*\(\s*"([^"]+)"', attrs)
                vm = VS_FIELD_RE.search(attrs)
                col = (cm.group(1) if cm else vm.group(1) if vm else None)
                if not col and not re.search(r'\[\s*Table\s*\(', ci.attrs):
                    continue
                col = col or pname
                if col.lower() in have:
                    continue
                have.add(col.lower())
                ln = re.search(r'(?:MaxLength|StringLength)\s*\(\s*(\d+)', attrs)
                t['columns'].append({
                    'column': col, 'prop': pname, 'type': ptype, 'nullable': ptype.endswith('?'),
                    'dbtype': vm.group(2) if vm and vm.group(2) else '', 'length': (vm.group(3) if vm and vm.group(3) else (ln.group(1) if ln else '')),
                    'key': bool(re.search(r'\[\s*Key\b|IsKey\s*=\s*true|PrimaryKey', attrs)), 'model': ci.name,
                })
    for r in routes:
        for tname, op in r['tableOps'].items():
            t = tables.setdefault(tname, {'name': tname, 'models': [], 'columns': [], 'reads': [], 'writes': [], 'sqlOnly': True})
            (t['writes'] if op == 'W' else t['reads']).append(r['id'])
    return dict(sorted(tables.items()))


def build_types(proj, routes):
    types = {}

    def add(name, role, rid):
        ci = proj.cls(name)
        if not ci:
            return
        t = types.get(name)
        if not t:
            sch = proj.schema(name)
            tm = TABLE_RE.search(ci.attrs)
            t = types[name] = {'name': name, 'file': ci.file, 'abspath': ci.abspath, 'line': ci.line,
                               'namespace': ci.namespace, 'bases': ci.bases, 'table': tm.group(1) if tm else None,
                               'properties': [{k: v for k, v in p.items() if k != 'schema'} | {'ref': (p['schema'] or {}).get('name') or ((p['schema'] or {}).get('items') or {}).get('name')}
                                              for p in (sch or {}).get('properties', [])],
                               'usedIn': [], 'kind': 'model' if tm else ('viewmodel' if 'ViewModel' in name else 'dto')}
        if not any(u['route'] == rid and u['role'] == role for u in t['usedIn']):
            t['usedIn'].append({'route': rid, 'role': role})

    for r in routes:
        for n in r['typesIn']:
            add(n, 'entrada', r['id'])
        for n in r['typesOut']:
            add(n, 'saída', r['id'])
        for n in r['models']:
            add(n, 'modelo', r['id'])
    return dict(sorted(types.items()))
