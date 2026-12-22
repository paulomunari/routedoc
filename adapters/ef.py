"""Entity Framework: descobre as tabelas usadas direto pelo DbContext, como em db.Pedidos.Add(...), sem passar por repositório.

O nome da tabela segue a ordem do EF: ToTable("x"), depois [Table("x")], depois o nome da propriedade DbSet.
"""
import re

from .minimal import arg_spans, chain, closing, mask_strings, statement_end

SET_RE = re.compile(r'\bI?DbSet\s*<\s*([\w.]+)\s*>\s*\??\s+(\w+)\s*(?:\{|=>|;)')
ENTITY_RE = re.compile(r'\.\s*Entity\s*<\s*([\w.]+)\s*>\s*\(')
CONFIG_RE = re.compile(r'(?:Configuration|Config|Mapping|Map)\s*<\s*([\w.]+)\s*>$')
TO_TABLE_RE = re.compile(r'\bToTable\s*\(\s*"([^"]+)"')
COLUMN_RE = re.compile(r'\bProperty\s*\(\s*\w+\s*=>\s*\w+\s*\.\s*(\w+)\s*\)((?:(?!\bProperty\s*\()[^;])*?)\.\s*HasColumnName\s*\(\s*"([^"]+)"')
NAV_RE = re.compile(r'=>\s*\w+((?:\s*[!?]?\s*\.\s*\w+)+)')
WRITES = {'Add', 'AddRange', 'Update', 'UpdateRange', 'Remove', 'RemoveRange', 'ExecuteUpdate', 'ExecuteDelete'}
ENTITY_CALLS = {'Add', 'AddRange', 'Update', 'UpdateRange', 'Remove', 'RemoveRange', 'Attach', 'AttachRange'}
WRAPPER_RE = re.compile(r'^(?:\w*(?:List|Collection|Enumerable|HashSet|Set|Queryable)|Nullable|Task|ValueTask)<(.+)>$')
PROJECTIONS = {'Select', 'SelectMany', 'GroupBy', 'Count', 'Any', 'All', 'Sum', 'Max', 'Min', 'Average', 'AsNoTracking', 'ToDictionary'}


def snake(s):
    return re.sub(r'(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])', '_', s).lower()


def unwrap(t):
    """List<Pedido>, Pedido[], Task<Pedido?> -> Pedido."""
    t = re.sub(r'\s+', '', t or '')
    while True:
        t = t.rstrip('?')
        m = WRAPPER_RE.match(t)
        if m:
            t = m.group(1)
        elif t.endswith('[]'):
            t = t[:-2]
        else:
            return t


def merge(ops, table, op):
    if table:
        ops[table] = 'W' if op == 'W' or ops.get(table) == 'W' else 'R'


class EntityFramework:
    def __init__(self, proj, cs):
        self.p, self.cs = proj, cs
        self.contexts = {}   # contexto -> {propriedade: entidade}
        self.explicit = {}   # entidade -> nome dado no ToTable
        self.columns = {}    # entidade -> {propriedade: coluna}
        self.by_set = {}     # entidade -> nome da propriedade DbSet
        self.assumed = {}    # entidade sem DbSet, vista numa navegação ou em Set<T>()
        self._class_vars, self._props = {}, {}
        self._load()
        known = ''.join(re.escape(n) + '|' for n in sorted(self.contexts, key=len, reverse=True))
        self.type_rx = r'(?:\w+\s*\.\s*)*\b(' + known + r'\w*DbContext)\b'
        self.var_rx = re.compile(self.type_rx + r'\s*\??\s+(\w+)\s*(?=[;={,)]|$)')
        self.made_rx = re.compile(r'\b(\w+)\s*=\s*(?:await\s+)?(?:new\s+' + self.type_rx + r'\s*[({]|[^;=]*?\.\s*(?:GetRequiredService|GetService|Resolve)\s*<\s*' + self.type_rx
                                  + r'\s*>|[\w.]+\s*\.\s*CreateDbContext(?:Async)?\s*\()')

    # ---------- o que o projeto declara ----------
    def _load(self):
        every = [c for infos in self.p.classes.values() for c in infos]
        found = {}
        for c in every:
            sets = {m.group(2): m.group(1).split('.')[-1] for m in SET_RE.finditer(c.body)} if 'DbSet' in c.body else {}
            if sets or any(self.cs.base_name(b).endswith('DbContext') for b in c.bases):
                found.setdefault(c.name, {}).update(sets)
            if 'Entity' in c.body and 'odelBuilder' in c.body:
                self._fluent(c)
            for b in c.bases:
                m = CONFIG_RE.search(b)
                if m:
                    self._names(m.group(1), c.body)
        grew = True
        while grew:  # contexto que herda de outro contexto do projeto
            grew = False
            for c in every:
                if c.name not in found and any(self.cs.base_name(b) in found for b in c.bases):
                    found[c.name], grew = {}, True
        for name in found:
            self.contexts[name] = self._sets(name, found, set())
        for sets in self.contexts.values():
            for prop, entity in sets.items():
                self.by_set.setdefault(entity, prop)

    def _sets(self, name, found, seen):
        if name in seen or name not in found:
            return {}
        seen.add(name)
        out = {}
        for c in self.p.classes.get(name, []):
            for b in c.bases:
                out.update(self._sets(self.cs.base_name(b), found, seen))
        return {**out, **found[name]}

    def _fluent(self, c):
        """modelBuilder.Entity<Pedido>().ToTable("x") ou Entity<Pedido>(e => { e.ToTable("x"); })"""
        mask = mask_strings(c.body)
        for m in ENTITY_RE.finditer(mask):
            self._names(m.group(1), c.body[m.start():statement_end(mask, closing(mask, m.end() - 1))])

    def _names(self, entity, text):
        entity = entity.split('.')[-1]
        t = TO_TABLE_RE.search(text)
        if t:
            self.explicit.setdefault(entity, t.group(1))
        for m in COLUMN_RE.finditer(text):
            self.columns.setdefault(entity, {})[m.group(1)] = m.group(3)

    def table(self, entity, assume=False):
        """Nome da tabela de uma entidade. Com assume, vale o padrão do EF para quem não tem DbSet: o nome da classe."""
        entity = (entity or '').split('.')[-1]
        if entity in self.explicit:
            return self.explicit[entity]
        ci = self.p.cls(entity) if entity else None
        attr = self.cs.TABLE_RE.search(ci.attrs) if ci else None
        if attr:
            return attr.group(1)
        name = self.by_set.get(entity)
        if not name and assume and ci and ci.kind != 'interface':
            name = self.assumed[entity] = entity
        return (snake(name) if self.p.snake_case else name) if name else None

    def props(self, entity):
        """Propriedades da entidade, incluindo as herdadas: {nome: (tipo, atributos)}."""
        if entity not in self._props:
            out, name, seen = {}, entity, set()
            while name and name not in seen:
                seen.add(name)
                ci = self.p.cls(name)
                if not ci:
                    break
                own = {m.group(3): (re.sub(r'\s+', '', m.group(2)), m.group(1)) for m in self.cs.PROP_RE.finditer(ci.body)}
                if ci.kind == 'record':
                    own.update({p['csname']: (re.sub(r'\s+', '', p['type']), p['attrs']) for p in self.cs.parse_params(ci.ctor)})
                out = {**own, **out}
                name = next((self.cs.base_name(b) for b in ci.bases if (self.p.cls(b) or ci).kind == 'class' and self.p.cls(b)), None)
            self._props[entity] = out
        return self._props[entity]

    def nav(self, entity, prop):
        """Entidade do outro lado de uma navegação: Pedido.Itens -> ItemPedido."""
        t = self.props(entity).get(prop)
        target = self.cs.base_name(unwrap(t[0])) if t else ''
        return target if target and self.table(target, True) else None

    def table_columns(self, entity):
        out = []
        for prop, (typ, attrs) in self.props(entity).items():
            inner = self.cs.base_name(unwrap(typ))
            ci = self.p.cls(inner)
            if 'NotMapped' in attrs or (ci and inner not in self.p.enums) or (unwrap(typ) != typ.rstrip('?') and typ.rstrip('?') != 'byte[]'):
                continue
            col = re.search(r'Column\s*\(\s*"([^"]+)"', attrs)
            size = re.search(r'(?:MaxLength|StringLength)\s*\(\s*(\d+)', attrs)
            name = self.columns.get(entity, {}).get(prop) or (col.group(1) if col else snake(prop) if self.p.snake_case else prop)
            out.append({'column': name, 'prop': prop, 'type': typ, 'nullable': typ.endswith('?'), 'dbtype': '', 'length': size.group(1) if size else '',
                        'key': bool(re.search(r'\[\s*Key\b', attrs)) or prop.lower() in ('id', entity.lower() + 'id'), 'model': entity})
        return out

    # ---------- o que cada método usa ----------
    def class_vars(self, ci, seen=None):
        """Campos, propriedades e parâmetros da classe (e das classes de que herda) que são um DbContext."""
        if seen is None:
            key = (ci.abspath, ci.off, ci.name)
            if key not in self._class_vars:
                self._class_vars[key] = self.class_vars(ci, set())
            return self._class_vars[key]
        out = {}
        if ci.name in seen:
            return out
        seen.add(ci.name)
        for b in ci.bases:
            bc = self.p.cls(b)
            if bc and bc.kind != 'interface':
                out.update(self.class_vars(bc, seen))
        for text in (ci.ctor, ci.body):
            if 'Context' in text or self.contexts:
                out.update((m.group(2), m.group(1)) for m in self.var_rx.finditer(text))
        return out

    def usage(self, ci, m, scope, owner=None):
        """({tabela: 'R' ou 'W'}, primeira entidade) usados no corpo de um método."""
        body, ops, first = m['body'], {}, None
        names = dict(self.class_vars(ci))
        names.update((v, self.cs.base_name(t)) for v, t in scope.items() if self.cs.base_name(t) in self.contexts or self.cs.base_name(t).endswith('DbContext'))
        names.update((x.group(2), x.group(1)) for x in self.var_rx.finditer(m['params']))
        if 'ontext' in body:
            for x in self.made_rx.finditer(body):
                names[x.group(1)] = x.group(2) or x.group(3) or next(iter(self.contexts), 'DbContext')
        params = self.cs.parse_params(m['params'])
        if not names or not body.strip():
            return ops, first
        generic = [g for c in (owner, ci) if c for b in c.bases for g in re.findall(r'[<,]\s*(\w+)\s*(?=[,>])', b) if self.p.cls(g)]

        def real(t):
            """Entidade de verdade: no repositório genérico, T é o tipo com que a classe filha o declarou."""
            t = self.cs.base_name(unwrap(t))
            if self.p.cls(t):
                return t
            return generic[0] if generic and re.fullmatch(r'T\w*', t) else None

        mask = mask_strings(body)
        types = {p['csname']: real(p['type']) for p in params}
        tracked, uses = set(), []
        for x in re.finditer(r'(?<![\w.])(?:this\s*\.\s*)?(' + '|'.join(map(re.escape, names)) + r')\s*[?!]?\.\s*(\w+)', mask):
            prop, sets = x.group(2), self.contexts.get(names[x.group(1)], {})
            calls = chain(mask, x.end(1))
            if prop in sets:
                entity = sets[prop]
            elif prop == 'Set' and calls:
                entity, calls = real(calls[0][1]), calls[1:]
            elif re.sub('Async$', '', prop) in ENTITY_CALLS | {'Entry'} and calls:
                uses.append((x.start(), 'entity', prop, calls[0]))
                continue
            else:
                continue
            if not entity:
                continue
            first = first or entity
            short = {re.sub('Async$', '', c[0]) for c in calls}
            merge(ops, self.table(entity, True), 'W' if short & WRITES else 'R')
            cur = entity
            for name, _, a, b in calls:
                if name in ('Include', 'ThenInclude'):
                    path = NAV_RE.search(mask, a, b)
                    cur = entity if name == 'Include' else cur
                    for seg in re.findall(r'\w+', path.group(1)) if path else ():
                        target = self.nav(cur, seg)
                        if not target:
                            break
                        cur = target
                        merge(ops, self.table(cur, True), 'R')
            # var pedido = await db.Pedidos.FirstAsync(...): guarda de que entidade é a variável
            begin = max(mask.rfind(c, 0, x.start()) for c in ';{}') + 1
            v = re.search(r'\b(\w+)\s*=\s*(?:await\s+)?\(*\s*(?:await\s+)?$', mask[begin:x.start()])
            if v and not short & (PROJECTIONS - {'AsNoTracking'}):
                types[v.group(1)] = entity
                if 'AsNoTracking' not in short:
                    tracked.add(v.group(1))
        for x in re.finditer(r'\b([\w.]+(?:<[\w.<>,\s]*>)?\??)\s+(\w+)\s*=\s*(?![=>])([^;]*)', mask):  # Pedido p = ..., var p = new Pedido
            typ, var, value = x.groups()
            if var not in types:
                made = re.match(r'\s*new\s+([\w.]+)|.*?\bMap\s*<\s*([\w.<>]+?)\s*>\s*\(', value, re.S)
                types[var] = real(typ) if typ != 'var' else real(made.group(1) or made.group(2)) if made else None
        for x in re.finditer(r'\bforeach\s*\(\s*([\w.<>]+)\s+(\w+)\s+in\s+(\w+)\s*\)', mask):
            types[x.group(2)] = types.get(x.group(3)) if x.group(1) == 'var' else real(x.group(1))
            if x.group(3) in tracked:
                tracked.add(x.group(2))
        for at, _, name, (_, gen, a, b) in uses:  # db.Add(pedido), db.Remove(pedido), db.Entry(pedido).State = ...
            spans = arg_spans(mask, a, b)
            arg = mask[slice(*spans[0])].strip() if spans else ''
            made = re.match(r'new\s+([\w.]+)|.*?\bMap\s*<\s*([\w.<>]+?)\s*>\s*\(', arg, re.S)
            entity = real(gen) if gen else real(made.group(1) or made.group(2)) if made else types.get(arg)
            if name == 'Entry':
                stmt = mask[b:statement_end(mask, b)]
                if not re.search(r'(?<![=!<>])=(?![=>])|\bSetValues\b', stmt):
                    continue
            elif name.startswith('Attach'):
                continue
            if entity:
                first = first or entity
                merge(ops, self.table(entity, True), 'W')
        if 'SaveChanges' in mask:  # entidade carregada, alterada e salva, sem chamar Update
            for v in tracked:
                e = re.escape(v)
                if re.search(r'(?<![\w.])' + e + r'\s*[?!]?(?:\.\s*\w+\s*)+(?:=(?![=>])|[-+*/]=|\+\+|--)', mask) or \
                        re.search(r'(?:^|[;{})])\s*(?:await\s+)?' + e + r'\s*[?!]?\.\s*(?!ForEach\b)\w+\s*\(', mask):
                    merge(ops, self.table(types[v], True), 'W')
                for x in re.finditer(r'(?<![\w.])' + e + r'\s*[?!]?\.\s*(\w+)\s*[?!]?\.\s*(?:Add|AddRange|Remove|RemoveAll|RemoveRange|Clear)\s*\(', mask):
                    target = self.nav(types[v], x.group(1))
                    if target:
                        merge(ops, self.table(target, True), 'W')
        return ops, first
