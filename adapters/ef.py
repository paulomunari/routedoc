"""Entity Framework: descobre as tabelas usadas direto pelo DbContext, como em db.Pedidos.Add(...), sem passar por repositório.

O nome da tabela segue a ordem do EF: ToTable("x"), depois [Table("x")], depois o nome da propriedade DbSet.
"""
import functools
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


@functools.lru_cache(maxsize=20000)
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


# classe do projeto que fala com o banco, pelo nome ou pelo que usa
DATA_CLASS_RE = re.compile(r'DB|Banco|Orm|Dao|Database|Repositor|Conexao|Connection|UnitOfWork|Sql|Dados|^I?Db|Db$')
DATA_BODY_RE = re.compile(r'\b(?:I?Db(?:Connection|Command|Set|Context)|\w+(?:DbContext|SqlConnection|SqlCommand|DataReader)|ExecuteNonQuery|ExecuteReader\w*)\b')
# numa classe de nome qualquer, só estes nomes indicam banco; Adicionar pode ser de uma fila ou lista
SAVE_RE = re.compile(r'^(?:Salvar|Save|Insert|Inserir|Update|Atualizar|Delete|Deletar|Excluir|Gravar|Persist|Upsert|Merge)', re.I)
MEMORY_CLASS_RE = re.compile(r'(?:Fila|Queue|Cache|Lista?|Pilha|Stack|Colecao|Collection|Evento?|Bus|Serializer|Serializador|Json|Xml|Http|Client|Api|Log|Logger|Session|Sessao|Storage|Arquivo|File|Memoria|Memory)s?(?![a-z])')
NOT_DATA_RE = re.compile(r'^(?:Map|Mapear|Conver|Deserial|Serial|Parse|Clon|Cast|OfType|Valid|To[A-Z]|Resolve|GetService|GetRequired|Set$|Log)')
GENERIC_CALL_RE = re.compile(r'(?<![\w.])(?:(\w+)(?:\s*\.\s*([A-Z]\w*))?\s*[?!]?\.\s*)?([A-Z]\w*)\s*(?:<\s*((?:[\w.]|<[\w.]+>)+)\s*>)?\s*\(')


class EntityFramework:
    def __init__(self, proj, cs):
        self.p, self.cs = proj, cs
        self.contexts = {}   # contexto -> {propriedade: entidade}
        self.explicit = {}   # entidade -> nome dado no ToTable
        self.columns = {}    # entidade -> {propriedade: coluna}
        self.by_set = {}     # entidade -> nome da propriedade DbSet
        self.assumed = {}    # entidade sem DbSet, vista numa navegação ou em Set<T>()
        self._class_vars, self._props, self._methods = {}, {}, {}
        self._generics, self._data = None, {}
        self._load()
        known = ''.join(re.escape(n) + '|' for n in sorted(self.contexts, key=len, reverse=True))
        self.hint_rx = re.compile('DbContext' + ''.join('|' + re.escape(n) for n in self.contexts))
        self.type_rx = r'(?<!\w)(' + known + r'\w*DbContext)\b'
        self.var_rx = re.compile(self.type_rx + r'\s*\??\s+(\w+)\s*(?=[;={,)]|$)')
        self.made_rx = re.compile(r'\b(\w+)\s*=\s*(?:await\s+)?(?:new\s+(?:\w+\s*\.\s*)*' + self.type_rx + r'\s*[({]|[^;=]*?\.\s*(?:GetRequiredService|GetService|Resolve)\s*<\s*' + self.type_rx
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
            if self.hint_rx.search(text):
                out.update((m.group(2), m.group(1)) for m in self.var_rx.finditer(text))
        return out

    def generic_usage(self, ci, m, fields, real):
        """Acesso próprio ao banco com métodos genéricos: Banco.Atual.Primeiro<Livro>() lê e Salvar(livro) grava a tabela de Livro."""
        body, ops, first = m['body'], {}, None
        mask, types = mask_strings(body), None
        for x in GENERIC_CALL_RE.finditer(mask):
            left, member, name, gen = x.groups()
            if not left or left in ('this', 'base'):
                target = ci.name if not member else None
            elif member:
                target = self.p.static_member(left, member)
            else:
                target = fields.get(left) or (left if left in self.p.classes else None)
                if not target and name in self._generic_names():  # var banco = new Banco(); banco.Salvar(livro)
                    types = types if types is not None else self._var_types(ci, m, fields, mask, real)
                    target = types.get(left)
            if not target:
                continue
            _, tm = self._data_method(target, name)
            if not tm or NOT_DATA_RE.search(name) or re.search(r'\bnew\s+$', mask[max(0, x.start() - 8):x.start()]):
                continue
            if gen:
                entity = real(gen)
            else:
                spans = arg_spans(mask, x.end(), closing(mask, x.end() - 1))
                arg = mask[slice(*spans[0])].strip() if spans else ''
                want = next(iter(self.cs.parse_params(tm['params'])), None)
                if not arg or not want or not (tm['generic'] or want['type'] == 'object' or self._is_base(want['type'])):
                    continue
                if types is None:
                    types = self._var_types(ci, m, fields, mask, real)
                entity = types.get(arg) or self._value_type(ci, arg, fields, types, real)
            table = self.table(entity) if entity else None
            if table:
                first = first or entity
                op = 'W' if self.cs.WRITE_METHOD_RE.match(name) else 'R'
                if re.match(r'Execut', name, re.I):  # Executar<Livro>("SELECT ..."): quem diz é o SQL
                    sql = body[x.end():closing(mask, x.end() - 1)]
                    sql = sql if self.cs.SQL_VERB_RE.search(sql) else body
                    if self.cs.SQL_VERB_RE.search(sql):
                        op = 'W' if re.search(r'\b(?:INSERT|UPDATE|DELETE|REPLACE|MERGE)\b', sql, re.I) else 'R'
                merge(ops, table, op)
        return ops, first

    def _generic_names(self):
        """Nomes de todos os métodos genéricos do projeto, para não procurar o tipo de toda variável."""
        if self._generics is None:
            self._generics = {n for infos in self.p.classes.values() for c in infos if c.kind != 'interface'
                              for n in re.findall(r'\b([A-Z]\w*)\s*<\s*T\w*\s*>\s*\(', c.body)}
        return self._generics

    def _data_method(self, target, name):
        key = (target, name)
        if key not in self._methods:
            ci, m = self.p.find_method(self.p.impl_of(target), name)
            generic = False
            if m:
                generic = any(x['name'] == name and '<' in x['decl'].rsplit(name, 1)[-1] for x in self.p.methods(ci))
                if not (DATA_CLASS_RE.search(target) or self._is_data(ci)):
                    m = None
            self._methods[key] = (ci, {**m, 'generic': generic}) if m else (None, None)
        return self._methods[key]

    def _is_data(self, ci):
        key = (ci.abspath, ci.off)
        if key not in self._data:  # classes podem ter milhares de linhas: olha uma vez só
            self._data[key] = bool(DATA_CLASS_RE.search(ci.name) or self._reads_and_writes(ci) or DATA_BODY_RE.search(ci.body))
        return self._data[key]

    def _reads_and_writes(self, ci):
        """Classe com nome qualquer que tem métodos genéricos para ler e para gravar: Primeiro<T>() e Salvar<T>(x)."""
        if MEMORY_CLASS_RE.search(ci.name):
            return False
        names = [x['name'] for x in self.p.methods(ci) if '<' in x['decl'].rsplit(x['name'], 1)[-1] and not NOT_DATA_RE.search(x['name'])]
        return any(map(SAVE_RE.match, names)) and any(not self.cs.WRITE_METHOD_RE.match(n) for n in names)

    def _is_base(self, typ):
        """Classe do projeto sem tabela própria, como EntidadeBase."""
        ci = self.p.cls(typ)
        return bool(ci) and not self.table(typ)

    def _value_type(self, ci, value, fields, types, real):
        """Entidade de uma expressão: new Livro(), Primeiro<Livro>(), Montar(), lista.First() ou pedido.Cliente."""
        value = re.sub(r'^\s*(?:await\s+|\(\s*await\s+)?', '', value or '')
        m = re.match(r'new\s+([\w.]+(?:<[\w.<>]+>)?)', value) or re.match(r'\(\s*([\w.]+)\s*\)\s*\w', value)
        if m:
            return real(m.group(1))
        m = re.match(r'(?:this\s*\.\s*)?((?:\w+\s*[?!]?\.\s*)*)(\w+)\s*(?:<\s*([\w.<>]+?)\s*>\s*)?(\()?', value)
        if not m:
            return None
        path, name = re.findall(r'\w+', m.group(1)), m.group(2)
        if m.group(3) and m.group(4):
            return real(m.group(3))
        if path and types.get(path[0]):  # lista.First(), pedido.Cliente
            if m.group(4):
                _, tm = self.p.find_method(types[path[0]], name) if len(path) == 1 else (None, None)
                if tm:  # var d = new Dados(); d.Gerar()
                    return real(tm['ret'])
                return types[path[0]] if re.match(r'(?:First|Single|Last|Find|Where|ToList|OrderBy|Take|Skip|ElementAt|Distinct|Clone)', name) else None
            t = self.props(types[path[0]]).get(name) if len(path) == 1 else None
            return real(t[0]) if t else None
        if not m.group(4):
            return types.get(name) if not path else None
        target = ci.name if not path else fields.get(path[-1]) or (self.p.static_member(path[-2], path[-1]) if len(path) > 1 else None) or path[-1]
        _, tm = self.p.find_method(self.p.impl_of(target), name)
        return real(tm['ret']) if tm else None

    def _var_types(self, ci, m, fields, mask, real):
        types = {p['csname']: real(p['type']) for p in self.cs.parse_params(m['params'])}
        for x in re.finditer(r'\b([\w.]+(?:<[\w.<>,\s]*>)?\??)\s+(\w+)\s*(?:;|=\s*(?![=>])([^;]*))', mask):
            typ, var, value = x.groups()
            if typ in ('return', 'await', 'new', 'throw'):
                continue
            if not types.get(var):
                types[var] = real(typ) if typ != 'var' else self._value_type(ci, value, fields, types, real)
        for x in re.finditer(r'\bforeach\s*\(\s*([\w.<>]+)\s+(\w+)\s+in\s+([^;{]*)', mask):
            types[x.group(2)] = real(x.group(1)) if x.group(1) != 'var' else self._value_type(ci, x.group(3), fields, types, real)
        return types

    def usage(self, ci, m, scope, owner=None):
        """({tabela: 'R' ou 'W'}, primeira entidade) usados no corpo de um método."""
        body, ops, first = m['body'], {}, None
        names = dict(self.class_vars(ci))
        for v, t in scope.items():
            t = self.cs.base_name(t)
            if t in self.contexts or t.endswith('DbContext'):
                names[v] = t
        if self.hint_rx.search(m['params']):
            names.update((x.group(2), x.group(1)) for x in self.var_rx.finditer(m['params']))
        if 'CreateDbContext' in body or self.hint_rx.search(body):
            for x in self.made_rx.finditer(body):
                names[x.group(1)] = x.group(2) or x.group(3) or next(iter(self.contexts), 'DbContext')
        if not body.strip():
            return ops, first
        generic = [g for c in (owner, ci) if c for b in c.bases for g in re.findall(r'[<,]\s*(\w+)\s*(?=[,>])', b) if self.p.cls(g)]

        def real(t):
            """Entidade de verdade: no repositório genérico, T é o tipo com que a classe filha o declarou."""
            t = self.cs.base_name(unwrap(t))
            if self.p.cls(t):
                return t
            return generic[0] if generic and re.fullmatch(r'T\w*', t) else None

        ops, first = self.generic_usage(ci, m, scope, real)
        if not names:
            return ops, first
        mask = mask_strings(body)
        types = {v: t for v, t in self._var_types(ci, m, scope, mask, real).items() if t}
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
