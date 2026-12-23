"""Adapter ASP.NET Core (C#): extrai rotas e rastreia a lógica por análise estática.

Fluxo rastreado: Controller, minimal API, FastEndpoints ou Wolverine -> (campos injetados) -> implementação via DI -> métodos chamados
-> Commands enviados ao mediator -> Handler.Handle(Command) -> Repositórios ou DbContext -> tabelas.
"""
import bisect
import functools
import hashlib
import os
import pickle
import re
import sys
import threading
import zlib

from . import ef, frameworks, minimal

# o atributo pode dividir os colchetes com outros: [ApiController, Route("api/x")]
HTTP_RE = re.compile(r'[\[,]\s*Http(Get|Post|Put|Delete|Patch)\s*(?:\(\s*(?:(?:template\s*:\s*)?"([^"]*)")?[^)]*\))?\s*(?=[\],])')
ROUTE_RE = re.compile(r'[\[,]\s*Route\s*\(\s*"([^"]*)"[^)]*\)\s*(?=[\],])')
# um tipo termina em { ou, sem corpo, em ;  ->  record CriarPedido(int Id) : IRequest;
# o que um filtro faz para barrar a requisição
DENY_RE = re.compile(r'\.\s*Result\s*=(?!=)|\bthrow\b|\bStatusCode\s*=(?!=)|\.\s*Fail\s*\(')
FILTER_ENTRY_RE = re.compile(r'^(?:On(?:Authorization|ActionExecut|ResourceExecut)\w*|Invoke(?:Async)?)$')
CONTEXT_PARAM_RE = re.compile(r'\b(?:\w*Context|HttpRequest|HttpResponse)\s+(\w+)')
LOCAL_TEXT_RE = re.compile(r'\b(?:string|String|var)\??\s+(\w+)\s*(?:;|=(?![=>])\s*(?:@?"((?:[^"\\]|\\.)*)"\s*;)?)')
NEW_OBJECT_RE = re.compile(r'(?:\b([A-Z][\w.]*)\s+\w+\s*=\s*|\breturn\s+)?\bnew\b\s*([\w.]+)?\s*\(')  # new X(...), X x = new(...), return new(...)
# chamadas comuns do .NET que não barram ninguém, mesmo com o retorno ignorado
HARMLESS_RE = re.compile(r'^(?:Try(?:GetValue|Parse\w*|Add|Remove|Dequeue|Pop|Peek|Format)|Add(?:Range)?|Append\w*|Insert|Remove(?:At|All)?|Clear|Dispose|DisposeAsync|Sort|Reverse|Push|Enqueue|Start|Stop|Restart|Copy|CopyTo|ToString|EnableBuffering)$')
# parametro ?? throw new Argument... e if (parametro == null) throw new Argument...: confere o argumento, não quem acessa
NULL_CHECK_RE = re.compile(r'(?:\b(\w+)\s*\?\?\s*|\bif\s*\(\s*(\w+)\s*(?:==|is)\s*null\s*\)\s*\{?\s*)(?=throw\s+new\s+Argument\w*Exception\b)')
ANY_CALL_RE = re.compile(r'(?<![\w.])((?:\w+\s*[?!]?\.\s*)*\w+)\s*(?:<[^<>()]*>)?\s*\(')
NOT_CALL = {'if', 'while', 'for', 'foreach', 'switch', 'using', 'lock', 'catch', 'return', 'await', 'nameof', 'typeof', 'next', '_next', 'when', 'new', 'default', 'sizeof', 'checked', 'unchecked', 'fixed', 'throw'}
GLOBAL_FILTER_RE = re.compile(r'\bFilters\s*\.\s*Add(?:Service)?\s*(?:<\s*([\w.]+)\s*>|\(\s*(?:typeof\s*\(|new\s+)\s*([\w.]+))')  # filtro que vale para todas as rotas
CLASS_RE = re.compile(r'\b(class|record(?:\s+(?:class|struct))?|interface)\s+(\w+)(?:\s*<[^>{;]*>)?\s*(?:\(((?:[^()]|\([^()]*\))*)\))?\s*(?::\s*([^{;]+)|where\b[^{;]*)?([{;])')
ENUM_RE = re.compile(r'\benum\s+(\w+)')
# IRequestHandler<X, Y>, INotificationHandler<X>, ICommandHandler<X>... na declaração da classe
HANDLER_BASE_RE = re.compile(r'^(?:[\w.]+\.)?(I[A-Z]\w*|Command)Handler\s*<\s*([\w.]+)\s*[,>]')
SERVICE_RE = re.compile(r'Add(?:Scoped|Transient|Singleton|DbContext\w*|HttpClient)\s*<\s*(\w+)\s*[,>]')
CONST_RE = re.compile(r'(?:const|static\s+readonly|readonly\s+static)\s+string\s+(\w+)\s*=\s*((?:@?"(?:[^"\\]|\\.|"")*"\s*\+?\s*)+);', re.S)
CONST_EXPR_RE = re.compile(r'const\s+string\s+(\w+)\s*=\s*([^;]+);')  # const feita de outras: Base + "/x"
# {id}, {id:int?}, {*resto}, {cod:regex(^\d{{3}}$)}
ROUTE_VAR_RE = re.compile(r'\{\**(\w+)(?:[:=](?:[^{}]|\{\{|\}\})*)?\??\}')
FIELD_RE = re.compile(r'(?:private|protected|public|internal)\s+(?:readonly\s+)?([\w<>.,\s?]+?)\s+(_\w+)\s*[;=]')
METHOD_DECL_RE = re.compile(
    r'(?:public|private|protected|internal)\s+(?:static\s+|async\s+|virtual\s+|override\s+|new\s+)*'
    r'((?:[\w<>\[\],.?\s]|(?<=[\s<])\((?:[^()]|\([^()]*\))*\))+?)\s+(\w+)\s*(?:<[\w\s,]+>\s*)?\(')  # o retorno pode ser uma tupla: Task<(Pedido, PedidoCriado)>
PROP_RE = re.compile(r'((?:\[[^\]]*\]\s*)*)public\s+(?:virtual\s+|required\s+|new\s+)*([\w<>\[\],.?\s]+?)\s+(\w+)\s*\{\s*get')
DI_HANDLER_RE = re.compile(r'Add(?:Scoped|Transient|Singleton)\s*<\s*IRequestHandler\s*<\s*(\w+)\s*,[^>]*>\s*,\s*(\w+)\s*>')
DI_RE = re.compile(r'Add(?:Scoped|Transient|Singleton)\s*<\s*(I\w+(?:<[^<>]*>)?)\s*,\s*([\w.]+(?:<[^<>]*>)?)\s*>')
# campo sem _ ou propriedade que entrega um serviço: private LivroService Servico { get { return _s; } }
MEMBER_RE = re.compile(r'(?:private|protected|internal|public)\s+((?:static\s+|readonly\s+|virtual\s+|override\s+|required\s+)*)([\w.]+(?:<[\w<>.,\s]*>)?)\??\s+([A-Za-z]\w*)\s*(?=[;={])')
PUBLIC_ATTR_RE = re.compile(r'[\[,]\s*(?:AllowAnonymous|\w*Public\w*|\w*Publica\w*)\b')
TABLE_RE = re.compile(r'\[\s*\w*Table\w*\s*\(\s*"([^"]+)"')
SQL_TABLE_RE = re.compile(r'\b(FROM|JOIN|INTO|UPDATE)\s+[`\[]?([A-Za-z_][\w.]*)[`\]]?', re.I)
SQL_HINT_RE = re.compile(r'SELECT|INSERT|UPDATE|DELETE|FROM|JOIN|INTO|^\s*,', re.I)  # peneira rápida
SQL_VERB_RE = re.compile(r'\b(SELECT|INSERT|UPDATE|DELETE)\b', re.I)
# pedaço de SQL num texto separado: sql.Append("FROM livros l"); sql.Append("LEFT JOIN autores a ON ...")
SQL_PIECE_RE = re.compile(r'^[\s(]*(?:(?:LEFT|RIGHT|INNER|OUTER|CROSS|FULL)\s+)*(?:FROM|JOIN|INTO)\s|\b(?:FROM|JOIN|INTO)\s')
SQL_SMALL_PIECE_RE = re.compile(r'^[\s(]*(?:(?:left|right|inner|outer|cross|full)\s+)*(?:from|join|into)\s')
SQL_FROM_TAIL_RE = re.compile(r'\bFROM\s+[`\[]?[A-Za-z_][\w.]*[`\]]?(?:\s+(?:AS\s+)?(?!(?:WHERE|ON|ORDER|GROUP|SET|LIMIT|HAVING|UNION)\b)\w+)?(?:[\s\0]*,[\s\0]*[A-Za-z_][\w.]*(?:\s+(?:AS\s+)?\w+)?)*\s*$', re.I)
SQL_COMMA_RE = re.compile(r'(?:\s+(?:AS\s+)?(?!(?:WHERE|ON|ORDER|GROUP|LEFT|RIGHT|INNER|JOIN|CROSS|SET|LIMIT|HAVING|UNION|FOR|USING|NATURAL|FULL|OUTER|FORCE|USE|IGNORE)\b)\w+)?[\s\0]*,[\s\0]*[`\[]?([A-Za-z_][\w.]*)[`\]]?', re.I)
# mensagens: log, exceção e resposta com texto fixo
LOG_RE = re.compile(r'\b(?:(?:_?log|\w*Log)(?:ger|s)?\s*\??\.\s*(?:Log\w*|Write\w*|Info\w*|Warn\w*|Err\w*|Debug\w*|Trace\w*|Fatal\w*|Critical\w*|Verbose\w*|Exception\w*|Aviso\w*|Registrar\w*|Gravar\w*)|(?:Console|Debug|Trace)\s*\.\s*\w+'
                    r'|new\s+\w*Exception|(?:BadRequest|NotFound|Conflict|Problem|AddError|AddNotification|AdicionarErro|Notificar\w*|ThrowError|Ok)(?=\s*\(\s*[$@]*"))\s*\(')
SQL_JOIN_ON_RE = re.compile(r'\bJOIN\s+\S+.*?\bON\b', re.S)
SQL_CTE_RE = re.compile(r'(?:\bWITH(?:\s+RECURSIVE)?|,)\s+(\w+)\s*(?:\([^()]*\)\s*)?AS\s*\(', re.I)
SQL_NOT_UPDATE_RE = re.compile(r'\b(?:FOR|KEY|ON)[\s\0]+$', re.I)
SQL_NOT_FROM_RE = re.compile(r'\b(?:EXTRACT|TRIM|SUBSTRING)\s*\([^()]*$', re.I)
SQL_DELETE_RE = re.compile(r'\bDELETE[\s\0]+(?:[\w.`]+[\s\0]+)?$', re.I)
# catálogo do próprio banco: não é tabela do sistema
SQL_CATALOG_RE = re.compile(r'^(?:information_schema|performance_schema|pg_catalog|mysql|sys)\.|^(?:pg_\w+|sqlite_master|sqlite_schema|sysobjects|syscolumns)$', re.I)

# Wolverine: a classe só precisa terminar em Handler ou Consumer e ter um destes métodos
HANDLE_NAMES = {x + y for x in ('Handle', 'Handles', 'Consume', 'Consumes', 'Execute') for y in ('', 'Async')}
AROUND_RE = re.compile(r'^(?:Load|Before|Validate|After|PostProcess)(?:Async)?$')  # rodam antes ou depois do principal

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


SPLIT_RE = re.compile(r'[<(\[{>)\]},;]')


def split_top(s, sep=','):
    parts, depth, start = [], 0, 0
    for m in SPLIT_RE.finditer(s):
        c = m.group()
        if c in '<([{':
            depth += 1
        elif c in '>)]}':
            depth -= 1
        elif depth == 0 and c == sep:
            parts.append(s[start:m.start()])
            start = m.end()
    if s[start:].strip():
        parts.append(s[start:])
    return parts


def unescape_cs(lit):
    pieces = re.findall(r'@?"((?:[^"\\]|\\.|"")*)"', lit)
    return ''.join(p.replace('""', '"').replace('\\n', '\n').replace('\\"', '"') for p in pieces)


def simple_type(t):
    t = re.sub(r'\s+', '', t or '')
    return t.rstrip('?').split('.')[-1] if '<' not in t else t.rstrip('?')


@functools.lru_cache(maxsize=50000)
def base_name(t):
    t = re.sub(r'\s+', '', t or '').rstrip('?')
    return re.sub(r'<.*', '', t).split('.')[-1]


def attr_names(text):
    """([nomes dos atributos], [filtros citados em ServiceFilter e TypeFilter]): [HttpGet, Chave(1)] -> HttpGet, Chave."""
    mask, names, applied, i = minimal.mask_strings(text), [], [], 0
    while True:
        i = mask.find('[', i)
        if i < 0:
            return names, applied
        end = minimal.closing(mask, i)
        for a, b in minimal.arg_spans(mask, i + 1, end):
            m = re.match(r'\s*(?:\w+\s*:\s*)?([\w.]+)(?:\s*<\s*([\w.]+)\s*>)?', mask[a:b])
            if m:
                name = re.sub(r'Attribute$', '', m.group(1).split('.')[-1])
                names.append(name)
                if name in ('ServiceFilter', 'TypeFilter'):
                    inner = m.group(2) or (re.search(r'typeof\s*\(\s*([\w.]+)', mask[a:b]) or [None, ''])[1]
                    applied.append(inner.split('.')[-1])
        i = end + 1


class ClassInfo:
    __slots__ = ('name', 'file', 'body', 'bases', 'attrs', 'line', 'namespace', 'kind', 'off', 'nls', 'abspath', 'methods', 'ctor')

    def __init__(self, name, file, body, bases, attrs, line, namespace, kind):
        self.name, self.file, self.body, self.bases = name, file, body, bases
        self.attrs, self.line, self.namespace, self.kind = attrs, line, namespace, kind
        self.off, self.nls, self.abspath = 0, [], ''
        self.methods = None  # preenchido na primeira leitura
        self.ctor = ''  # parâmetros do record posicional ou do construtor primário

    def line_at(self, body_pos):
        return bisect.bisect_right(self.nls, self.off + body_pos) + 1


FILE_CACHE = {}  # pasta -> {arquivo: (data e tamanho, o que foi lido)}
CACHE_DIR = None  # onde guardar o que foi lido, para abrir mais rápido depois; None não grava nada
DISK_LOCK = threading.Lock()
SAVING = []  # gravações em andamento


def disk_path(root):
    return os.path.join(CACHE_DIR, hashlib.sha1(os.path.normcase(root).encode()).hexdigest()[:16] + '.bin')


def disk_key():
    """Muda quando o leitor muda, para não usar o que foi lido por outra versão do RouteDoc ou do Python."""
    h = hashlib.sha1(sys.version.encode())
    here = os.path.dirname(os.path.abspath(__file__))
    for name in ('csharp.py', 'ef.py', 'frameworks.py', 'minimal.py'):
        with open(os.path.join(here, name), 'rb') as f:
            h.update(f.read())
    return h.hexdigest()


def disk_load(root):
    if not CACHE_DIR:
        return {}
    try:
        with open(disk_path(root), 'rb') as f:
            if f.read(40).decode() != disk_key():
                return {}
            return pickle.loads(zlib.decompress(f.read()))
    except Exception:  # noqa: BLE001 - arquivo ausente ou estragado: lê o código de novo
        return {}


def result_load(root, state):
    """Análise pronta da última vez, se nenhum arquivo mudou desde então."""
    if not CACHE_DIR:
        return None
    try:
        with open(disk_path(root) + '.res', 'rb') as f:
            if f.read(80).decode() != disk_key() + state:
                return None
            return pickle.loads(zlib.decompress(f.read()))
    except Exception:  # noqa: BLE001 - ausente ou estragado: analisa de novo
        return None


def disk_save(root, files, state, result):
    """Guarda em segundo plano, para não atrasar a tela."""
    if not CACHE_DIR:
        return
    path = disk_path(root)
    ready = pickle.dumps(result, pickle.HIGHEST_PROTOCOL)  # já, porque quem recebe o resultado pode mexer nele

    def run():
        with DISK_LOCK:
            if files is None or FILE_CACHE.get(root) is not files:
                return  # já há uma leitura mais nova, ou a pasta saiu da lista
            try:
                os.makedirs(os.path.dirname(path), exist_ok=True)
                with open(path + '.tmp', 'wb') as f:
                    f.write(disk_key().encode() + zlib.compress(pickle.dumps(files, pickle.HIGHEST_PROTOCOL), 1))
                os.replace(path + '.tmp', path)
                with open(path + '.tmp', 'wb') as f:
                    f.write((disk_key() + state).encode() + zlib.compress(ready, 1))
                os.replace(path + '.tmp', path + '.res')
            except Exception as e:  # noqa: BLE001 - sem espaço ou sem permissão: segue sem guardar
                print('[routedoc] leitura não guardada:', e)

    SAVING[:] = [t for t in SAVING if t.is_alive()]
    SAVING.append(threading.Thread(target=run))
    SAVING[-1].start()


def wait_saved():
    for t in list(SAVING):
        t.join()


def is_link(e):
    """Atalho de pasta (symlink ou junction): não é seguido, para não dar voltas."""
    return e.is_symlink() or (hasattr(e, 'is_junction') and e.is_junction())


def forget(root):
    """Libera a memória e apaga o que foi guardado de uma pasta que saiu da lista."""
    root = os.path.abspath(root)
    FILE_CACHE.pop(root, None)
    if CACHE_DIR:
        with DISK_LOCK:
            for path in (disk_path(root), disk_path(root) + '.res'):
                if os.path.exists(path):
                    os.remove(path)


def cs_files(root, projects=None):
    """Arquivos .cs da pasta, com data e tamanho. O scandir já traz os dois no Windows, sem abrir cada arquivo."""
    stack = [root]
    while stack:
        dirs = []
        try:
            entries = list(os.scandir(stack.pop()))
        except OSError:
            continue
        for e in entries:
            try:
                if e.is_dir():
                    if e.name not in SKIP_DIRS and not e.name.startswith('.') and not is_link(e):
                        dirs.append(e.path)
                elif e.name.endswith('.cs'):
                    st = e.stat()
                    yield e.path, (st.st_mtime_ns, st.st_size)
                elif projects is not None and e.name.endswith('.csproj'):
                    projects.append(e.path)
            except OSError:
                continue
        stack.extend(reversed(dirs))


def read_file(path, root):
    """Tudo o que a análise precisa de um arquivo, sem depender dos outros."""
    try:
        with open(path, 'rb') as f:
            data = f.read()
    except OSError:
        return None
    try:
        raw = data.decode('utf-8-sig')
    except UnicodeDecodeError:
        raw = data.decode('cp1252', errors='replace')
    nls = [m.start() for m in re.finditer('\n', raw)]
    src = strip_comments(raw)
    rel = os.path.relpath(path, root).replace('\\', '/')
    ns_m = re.search(r'namespace\s+([\w.]+)', src)
    ns = ns_m.group(1) if ns_m else ''
    out = {'classes': [], 'requests': [], 'consts': {}, 'const_exprs': {},
           'handlers': [m.groups() for m in DI_HANDLER_RE.finditer(src)],
           'di': [x for x in ((base_name(m.group(1)), base_name(m.group(2))) for m in DI_RE.finditer(src)) if x[0] != 'IRequestHandler'],
           'services': {m.group(1) for m in SERVICE_RE.finditer(src)}, 'enums': {m.group(1) for m in ENUM_RE.finditer(src)},
           'fallback': 'FallbackPolicy' in src, 'snake': 'UseSnakeCaseNamingConvention' in src, 'filters': {(m.group(1) or m.group(2)).split('.')[-1] for m in GLOBAL_FILTER_RE.finditer(src)}, 'fast': None, 'wolverine': None, 'map': (path, rel, src, nls) if minimal.SOURCE_RE.search(src) else None}
    if 'FastEndpoints' in src:
        found = {k: re.search(rx, src) for k, rx in (('prefix', r'\bRoutePrefix\s*=\s*"([^"]*)"'), ('version', r'\bVersioning\s*\.\s*Prefix\s*=\s*"([^"]*)"'),
                                                     ('default', r'\bDefaultVersion\s*=\s*(\d+)'), ('prepend', r'\bPrependToRoute\s*=\s*(true)'))}
        out['fast'] = {k: m.group(1) for k, m in found.items() if m}
    if 'Wolverine' in src:
        prefix = re.search(r'\bMapWolverineEndpoints\s*\([^;]*?\bRoutePrefix\s*\(\s*"([^"]*)"', src)
        out['wolverine'] = {**({'prefix': prefix.group(1)} if prefix else {}), **({'auth': True} if 'RequireAuthorizeOnAll' in src else {})}
    mask = minimal.mask_strings(src)
    for m in CLASS_RE.finditer(src):
        kind = m.group(1).split()[0]
        ob = m.end() - 1
        if m.group(5) == '{':
            cb = match_brace(src, ob)
        elif m.group(3) is not None or m.group(4):
            cb = ob + 1
        else:
            continue
        attr_start = max(mask.rfind(c, 0, m.start()) for c in ';}{')  # as chaves de [Route("api/{id}")] não contam
        attrs = src[attr_start + 1:m.start()]
        bases = [b.strip() for b in split_top(m.group(4) or '') if b.strip()]
        bases = [re.sub(r'\bwhere\b.*', '', b).strip() for b in bases]
        info = ClassInfo(m.group(2), rel, src[ob + 1:cb], bases, attrs, bisect.bisect_right(nls, m.start()) + 1, ns, kind)
        info.off, info.nls, info.abspath, info.ctor = ob + 1, nls, path, m.group(3) or ''
        out['classes'].append(info)
        if kind != 'interface' and 'abstract' not in attrs:
            for b in bases:
                hb = HANDLER_BASE_RE.match(b)
                if hb and not any(q[0] == hb.group(2).split('.')[-1] and q[1] is info for q in out['requests']):
                    out['requests'].append((hb.group(2).split('.')[-1], info, bool(re.search('Notification|Event', hb.group(1)))))
        if kind == 'class':
            for cm in CONST_RE.finditer(info.body):
                out['consts'][f'{info.name}.{cm.group(1)}'] = unescape_cs(cm.group(2))
            for cm in CONST_EXPR_RE.finditer(info.body):
                out['const_exprs'][f'{info.name}.{cm.group(1)}'] = cm.group(2)
    return out


class CSharpProject:
    def __init__(self, root, listing=None):
        self.root = os.path.abspath(root)
        self.listing = listing if listing is not None else cs_files(self.root)
        self.classes = {}
        self.consts, self.const_exprs = {}, {}
        self.di = {}
        self.handlers = {}
        self.files = []
        self.by_request = {}  # comando, consulta ou evento -> classes que o tratam, pela declaração (é o que AddMediatR registra)
        self.services, self.enums = set(), set()
        self.map_sources, self.fallback_policy = [], False
        self.snake_case, self.fast_endpoints, self.wolverine = False, None, None  # None: o projeto não usa a biblioteca
        self._by_file, self._tables, self.global_filters = None, None, set()
        self._ctors, self._reach = {}, {}
        self._events, self._usage, self._found, self._denies, self._guards = {}, {}, {}, {}, {}
        self._fields, self._schemas, self._bodies = {}, {}, {}  # respostas já calculadas nesta análise
        self._load()
        self.sql_names = {k.split('.')[-1] for k, v in (*self.consts.items(), *self.const_exprs.items()) if SQL_VERB_RE.search(v)}  # constantes que guardam SQL
        if self.wolverine is not None:
            self._wolverine_handlers()
        self.ef = ef.EntityFramework(self, sys.modules[__name__])

    # ---------- indexação ----------
    def _load(self):
        """Junta o que cada arquivo declara. Só lê de novo os arquivos que mudaram desde a última análise."""
        old, now = FILE_CACHE.get(self.root), {}
        if old is None:
            old = disk_load(self.root)
        for path, stamp in self.listing:
            self.files.append(path)
            hit = old.get(path)
            if not hit or hit[0] != stamp:
                piece = read_file(path, self.root)
                if piece is None:
                    continue
                hit = (stamp, piece)
            now[path] = hit
            f = hit[1]
            for info in f['classes']:
                self.classes.setdefault(info.name, []).append(info)
            for typ, info, event in f['requests']:
                self.by_request.setdefault(typ, []).append((info, event))
            self.consts.update(f['consts'])
            self.const_exprs.update(f['const_exprs'])
            for k, v in f['handlers']:
                self.handlers.setdefault(k, v)
            for k, v in f['di']:
                self.di.setdefault(k, v)
            self.services |= f['services']
            self.enums |= f['enums']
            self.fallback_policy = self.fallback_policy or f['fallback']
            self.global_filters |= f['filters']
            self.snake_case = self.snake_case or f['snake']
            if f['fast'] is not None:
                self.fast_endpoints = {**(self.fast_endpoints or {}), **f['fast']}
            if f['wolverine'] is not None:
                self.wolverine = {**(self.wolverine or {}), **f['wolverine']}
            if f['map']:
                self.map_sources.append(f['map'])
        FILE_CACHE[self.root] = now

    def _wolverine_handlers(self):
        """Wolverine liga a mensagem ao método pelo nome da classe e pelo primeiro parâmetro, sem interface."""
        for name, infos in list(self.classes.items()):
            for c in infos:
                if c.kind == 'interface' or not (name.endswith(('Handler', 'Consumer')) or 'WolverineHandler' in c.attrs or 'IWolverineHandler' in c.bases):
                    continue
                for m in self.methods(c):
                    first = next(iter(parse_params(m['params'])), None) if m['name'] in HANDLE_NAMES else None
                    if not first or self.enclosing(c.abspath, c.off + m['start']) is not c:
                        continue
                    typ = base_name(first['type'])
                    entries = self.by_request.setdefault(typ, [])
                    if not any(e[0] is c for e in entries):
                        entries.append((c, '.' not in first['type'] and len(self.classes.get(typ, ())) < 2))

    def enclosing(self, path, pos, skip=None):
        """Classe mais interna que contém a posição no arquivo."""
        if self._by_file is None:
            self._by_file = {}
            for infos in self.classes.values():
                for c in infos:
                    self._by_file.setdefault(c.abspath, []).append(c)
        inside = [c for c in self._by_file.get(path, []) if c is not skip and c.off <= pos <= c.off + len(c.body)]
        return max(inside, key=lambda c: c.off) if inside else None

    def is_inside(self, ci, outer):
        return any(q.abspath == ci.abspath and q.off <= ci.off <= q.off + len(q.body) for q in self.classes.get(outer, []))

    def label(self, ci):
        """Nome para mostrar, com a classe de fora quando há vários iguais (CriarPedido.Handler)."""
        outer = self.enclosing(ci.abspath, ci.off - 1, ci) if len(self.classes.get(ci.name, ())) > 1 else None
        return f'{outer.name}.{ci.name}' if outer else ci.name

    def handlers_of(self, typ, caller=None, outer=None):
        """Quem trata um comando, consulta ou evento: [(nome, classe, método)].

        Vale o registro explícito; sem ele, a declaração da classe, que é o que AddMediatR usa. Evento pode ter vários.
        Nome repetido (CriarPedido.Command, ExcluirPedido.Command) só é ligado quando dá para saber qual é."""
        def handle(c):
            rx = re.compile(r'\s*(?:\w+\.)*' + typ + r'\b')
            return next((m for m in self.methods(c) if m['name'] in HANDLE_NAMES and rx.match(m['params'])), None)

        name = self.handlers.get(typ)
        if name:
            found = [(name, c, handle(c)) for c in self.classes.get(name, [])]
            return [x for x in found if x[2]][:1] or [(name, None, None)]
        entries = self.by_request.get(typ, [])
        if len(entries) > 1 and not all(event for _, event in entries):
            if outer:
                entries = [e for e in entries if self.is_inside(e[0], outer)]
            elif caller:
                entries = [e for e in entries if e[0].abspath == caller.abspath]
            if len(entries) != 1:
                return []
        return [(self.label(c), c, handle(c)) for c, _ in entries if handle(c)]

    def cls(self, name, prefer_ns=None):
        cands = self.classes.get(base_name(name)) or []
        if not cands:
            return None
        if len(cands) > 1 and '.' in name:  # CriarPedido.Command: o que está dentro de CriarPedido
            outer = re.sub(r'<.*|\s+', '', name).split('.')[-2]
            for c in cands:
                if self.is_inside(c, outer):
                    return c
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

    def ctor_of(self, typ, nargs):
        """Construtor de uma classe do projeto, no mesmo formato dos métodos: (classe, construtor)."""
        ci = self.cls(typ)
        if not ci or ci.kind != 'class':
            return None, None
        key = (ci.abspath, ci.off)
        if key not in self._ctors:
            found = []
            for m in re.finditer(r'\b(?:public|internal|private|protected)\s+' + ci.name + r'\s*\(', ci.body):
                pc = match_brace(ci.body, m.end() - 1, '(', ')')
                at = re.match(r'\s*(?::\s*(?:base|this)\s*\((?:[^()]|\([^()]*\))*\))?\s*\{', ci.body[pc + 1:pc + 600])
                if at:
                    bo = pc + at.end()
                    end = match_brace(ci.body, bo)
                    found.append({'name': ci.name, 'ret': '', 'params': ci.body[m.end():pc], 'body': ci.body[bo + 1:end], 'attrs': '', 'start': m.start(), 'end': end,
                                  'line': ci.line_at(m.start()), 'decl': m.group(0), 'is_async': False, 'body_off': bo + 1})
            self._ctors[key] = found
        same = [m for m in self._ctors[key] if len(split_top(m['params'])) == nargs]
        return (ci, same[0]) if same else (None, None)

    def find_method(self, cls_name, mname, nargs=None, _seen=None):
        if _seen is None:
            key = (cls_name, mname, nargs)
            if key not in self._found:
                self._found[key] = self.find_method(cls_name, mname, nargs, set())
            return self._found[key]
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
                    for m in cands:  # com parâmetros opcionais
                        params = split_top(m['params'])
                        if len([p for p in params if '=' not in p and not re.match(r'\s*(?:params|this)\b', p)]) <= nargs <= len(params):
                            return ci, m
                return ci, cands[0]
            for b in ci.bases:
                r = self.find_method(b, mname, nargs, _seen)
                if r[1]:
                    return r
        return None, None

    def fields(self, ci, _seen=None):
        if _seen is None and ci:
            if ci not in self._fields:
                self._fields[ci] = self.fields(ci, set())
            return dict(self._fields[ci])
        _seen = set() if _seen is None else _seen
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
        for m in MEMBER_RE.finditer(ci.body):
            if m.group(3) not in out and self.is_service(m.group(2)):
                out[m.group(3)] = re.sub(r'\s+', '', m.group(2))
        if ci.ctor and ci.kind == 'class':  # construtor primário: class X(IRepo repo)
            for p in parse_params(ci.ctor):
                out.setdefault(p['csname'], re.sub(r'\s+', '', p['type']))
        return out

    def is_service(self, typ):
        """Tipo do projeto que tem métodos com corpo, direto ou pela implementação da interface."""
        name = base_name(typ)
        if name not in self.classes and name not in MEDIATORS:
            return False
        if name in MEDIATORS:
            return True
        queue, seen = [self.impl_of(typ)], set()
        while queue:
            n = base_name(queue.pop())
            if n in seen:
                continue
            seen.add(n)
            for c in self.classes.get(n, ()):
                if c.kind != 'interface':
                    if self.methods(c):
                        return True
                    queue += c.bases
        return False

    def const_value(self, owner, name, depth=0):
        """Valor de uma constante de texto, mesmo montada com outras: "SELECT " + Col + " FROM autores"."""
        key = f'{owner}.{name}'
        if key in self.consts or key not in self.const_exprs or depth > 6:
            return self.consts.get(key)

        def other(n):
            parts = n.split('.')
            return self.const_value(parts[-2] if len(parts) > 1 else owner, parts[-1], depth + 1)
        text = fill_consts('"" + ' + self.const_exprs[key].strip() + ';', other).rstrip(';')
        rest = re.sub(r'[$@]*"(?:[^"\\]|\\.)*"', '', text)
        return ''.join(re.findall(r'"((?:[^"\\]|\\.)*)"', text)) if not rest.replace('+', '').strip() else None

    def const_reader(self, ci, m):
        """Função que dá o valor de uma constante de texto vista no método: local, da classe, da base ou Classe.Nome."""
        def value(name, depth=0):
            if name in cache:
                return cache[name]
            cache[name] = None
            parts, v = name.split('.'), None
            if len(parts) > 1:
                v = self.const_value(*parts[-2:])
            else:
                if not local:  # uma passada só, porque há métodos com milhares de linhas
                    local[''] = None
                    for x in LOCAL_TEXT_RE.finditer(m['body']):
                        local[x.group(1)] = None if x.group(1) in local else x.group(2)
                    for x in re.finditer(r'(?<![\w.])(\w+)\s*\+=', m['body']):
                        if x.group(1) in local:
                            local[x.group(1)] = None
                    for x in re.finditer(r'(?<=[;{}])\s*(\w+)\s*=(?![=>])', m['body']):
                        if x.group(1) in local:
                            local[x.group(1)] = None
                    local.update((p['csname'], None) for p in parse_params(m['params']))
                v, hidden = local.get(name), name in local  # a variável esconde a constante de mesmo nome
                owner, seen = ci, set()
                while v is None and not hidden and owner and owner.name not in seen:
                    seen.add(owner.name)
                    v = self.const_value(owner.name, name)
                    owner = next((b for b in map(self.cls, owner.bases) if b and b.kind == 'class'), None)
            cache[name] = v
            return v
        cache, local = {}, {}
        return value

    def static_member(self, cls_name, member):
        """Tipo de Banco.Atual, quando Atual é uma propriedade ou campo estático do projeto."""
        for c in self.classes.get(cls_name, ()):
            for m in MEMBER_RE.finditer(c.body):
                if m.group(3) == member and 'static' in m.group(1) and self.is_service(m.group(2)):
                    return re.sub(r'\s+', '', m.group(2))
        return None

    def table_name(self, name):
        """Livros e livros são a mesma tabela: vale a escrita do modelo ou, sem modelo, a primeira que apareceu."""
        if self._tables is None:
            self._tables = {}
            for n, infos in self.classes.items():
                if n in self.ef.by_set or n in self.ef.explicit or any(TABLE_RE.search(c.attrs) for c in infos):
                    t = self.ef.table(n)
                    if t:
                        self._tables.setdefault(t.lower(), t)
        return self._tables.setdefault(name.lower(), name)

    # ---------- quem pode chamar ----------
    def guard(self, name, seen=()):
        """Classes que barram a requisição por trás de um atributo ou filtro: [Chave] -> ChaveAttribute. Vazio quando não barra."""
        if not seen:
            if name not in self._guards:
                self._guards[name] = self.guard(name, ('',))
            return self._guards[name]
        out = []
        for c in self.classes.get(name) or self.classes.get(name + 'Attribute') or ():
            if c.kind == 'interface' or c.name in seen:
                continue
            bases = ' '.join(c.bases)
            if (re.search(r'\bI(?:Async)?AuthorizationFilter\b', bases) and any(self.denies(c, m) for m in self.methods(c) if FILTER_ENTRY_RE.match(m['name']))) or (
                    re.search(r'\bI(?:Async)?(?:Action|Resource)Filter\b|\bActionFilterAttribute\b', bases)
                    and re.search(r'Unauthorized|Forbid|\b40[13]\b|ChallengeResult', c.body)):
                out.append(c)
            inner = re.findall(r'\btypeof\s*\(\s*([\w.]+)', c.body) if re.search(r'\b(?:Type|Service)FilterAttribute\b', bases) else []
            for n in [*map(base_name, c.bases), *(x.split('.')[-1] for x in inner)]:
                out += self.guard(n, (*seen, c.name))
        return out

    def denies(self, ci, m, depth=0):
        """Posições em que o método pode barrar a requisição, nele ou em quem ele chama.

        Chamada para classe desconhecida que recebe o contexto, ou cujo retorno é ignorado, conta: na dúvida, a rota não é dada como aberta."""
        if (id(m), depth) not in self._denies:
            self._denies[id(m), depth] = m, self._read_denies(ci, m, depth)  # guarda o m junto, para o id continuar valendo
        return self._denies[id(m), depth][1]

    def _read_denies(self, ci, m, depth):
        body = m['body']
        types = {p['csname']: base_name(p['type']) for p in parse_params(m['params'])}
        params = set(types)
        # um texto nulo pode ser a chave que faltou na requisição: exigir que exista também barra
        checks = {x.end() for x in NULL_CHECK_RE.finditer(body) if types.get(x.group(1) or x.group(2), 'string').rstrip('?') not in ('string', 'String', 'StringValues', 'object')}
        out = [x.start() for x in DENY_RE.finditer(body) if x.start() not in checks]
        mask = minimal.mask_strings(body)
        ctx = set(CONTEXT_PARAM_RE.findall(m['params']))
        if not ctx and depth == 0:
            ctx = set(params)
        part = r'\s*(?:\.\s*(?:HttpContext|Request|Response|User)\s*)*'
        names = '|'.join(map(re.escape, ctx)) or r'(?!)'
        for x in re.finditer(r'\b(\w+)\s*=\s*(?:' + names + ')' + part + ';', mask):  # var http = c.HttpContext;
            ctx.add(x.group(1))
        whole = re.compile(r'\s*(?:' + ('|'.join(map(re.escape, ctx)) or r'(?!)') + ')' + part)
        fields = self.fields(ci)
        for x in ANY_CALL_RE.finditer(mask):
            path = re.sub(r'[\s?!]', '', x.group(1)).split('.')
            if path[-1] in NOT_CALL or path[0] == 'base' or LOG_RE.match(mask, x.start()) or path[0] in ('Console', 'Debug', 'Trace'):
                continue
            before = mask[:x.start()].rstrip()
            alone = not before or before[-1] in ';{})' or re.search(r'[;{})]\s*await$|^await$', before)
            end = minimal.closing(mask, x.end() - 1)
            gives = any(whole.fullmatch(mask[a:b]) for a, b in minimal.arg_spans(mask, x.end(), end))
            if not (alone or gives) or before.endswith('new') or (path[0] in ctx and path[-1] in ('Add', 'TryAdd', 'Append', 'Set', 'Remove')):
                continue
            owner = ci.name if len(path) == 1 or path[0] == 'this' and len(path) == 2 else fields.get(path[-2]) or path[-2]
            tci, tm = self.find_method(self.impl_of(owner), path[-1], len(split_top(body[x.end():end])))
            if tm is m or (not tm and not gives and len(path) > 1 and HARMLESS_RE.match(path[-1])):
                continue
            if not tm or depth > 3 or self.denies(tci, tm, depth + 1):
                out.append(x.start())
        for x in NEW_OBJECT_RE.finditer(mask):  # o construtor também pode barrar
            typ = x.group(2) or x.group(1) or m['ret']
            tci, tm = self.ctor_of(typ, len(split_top(body[x.end():minimal.closing(mask, x.end() - 1)])))
            if tm and tm is not m and (depth > 3 or self.denies(tci, tm, depth + 1)):
                out.append(x.start())
        return sorted(out)

    def lets_pass(self, guard, names):
        """O filtro libera quem tem um destes atributos? if (... Marca ...) return;"""
        words = '|'.join(rf'I?{re.escape(n)}(?:Attribute)?' for n in names)
        if not words:
            return False
        entries = [m for m in self.methods(guard) if FILTER_ENTRY_RE.match(m['name'])]
        return bool(entries) and all(self._lets_pass(guard, m, r'\b(?:' + words + r')\b') for m in entries)

    def _lets_pass(self, guard, entry, rx):
        body, denies, safe = entry['body'], self.denies(guard, entry), []
        for m in re.finditer(r'\b(\w+)\s*=(?![=>])[^;]*' + rx, body):  # var livre = ...OfType<Marca>().Any();
            safe.append((m.start(), m.end()))
            rx += r'|\b' + m.group(1) + r'\b'
        inside = []  # trechos que só rodam para quem não tem a marca: if (!livre) { ... }
        for m in IF_RE.finditer(body):
            pc = match_brace(body, m.end() - 1, '(', ')')
            cond = body[m.end():pc]
            hit = re.search(rx, cond)
            if not hit:
                continue
            safe.append((m.end(), pc))
            term = max((x for x in re.split(r'&&|\|\|', cond) if re.search(rx, x)), key=len).strip()
            if term.startswith('!') or re.search(r'==\s*false|\bis\s+(?:null|false)\b|==\s*null', term):
                if '||' not in cond:
                    k = pc + 1 + len(body[pc + 1:]) - len(body[pc + 1:].lstrip())
                    inside.append((k, match_brace(body, k) if body[k:k + 1] == '{' else body.find(';', k)))
                continue
            if '&&' not in cond and re.match(r'\s*(?:\{\s*)?return(?:\s+Task\.CompletedTask)?\s*;', body[pc + 1:]):
                inside.append((pc, len(body)))  # daqui em diante, só quem não tem a marca
        return bool(inside) and all(any(a <= d <= b for a, b in inside + safe) for d in denies)

    def is_open(self, ci, m):
        """Rota de controller aberta a qualquer um. Filtro próprio vale mesmo com [AllowAnonymous], que só dispensa o login do ASP.NET."""
        attrs, todo, seen = m['attrs'], [ci], set()
        while todo:
            c = todo.pop()
            if c.name not in seen:
                seen.add(c.name)
                attrs += '\n' + c.attrs
                todo += [x for x in map(self.cls, c.bases) if x and x.kind != 'interface']
        names, applied = attr_names(attrs)
        marks = [n for n in names if n == 'AllowAnonymous' or re.search('Public', n)]
        if not marks:
            return False
        guards = [g for n in dict.fromkeys([*names, *applied, *self.global_filters]) for g in self.guard(n)]
        if guards:
            return all(self.lets_pass(g, names) for g in guards)
        if 'AllowAnonymous' in marks:
            return True
        for n in marks:
            own = self.classes.get(n + 'Attribute') or self.classes.get(n)
            if not own:  # vem de uma biblioteca: só dá para ir pelo nome
                return True
            if any(re.search(r'\bI?AllowAnonymous(?:Attribute)?\b', ' '.join(c.bases)) for c in own):
                return True
            if any(self.lets_pass(c, [n]) for infos in self.classes.values() for c in infos if n in c.body and c.kind != 'interface'):
                return True  # um middleware ou filtro libera quem tem a marca
        return False

    # ---------- modelos / schemas ----------
    def schema(self, type_name, depth=0, _seen=None):
        t = re.sub(r'\s+', '', type_name or '').rstrip('?')
        if not t:
            return None
        key = (t, depth, frozenset(_seen or ()))
        if key not in self._schemas:
            self._schemas[key] = self._schema(t, depth, set(key[2]))
        return self._schemas[key]

    def _schema(self, t, depth, _seen):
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
        ci = self.cls(t)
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
            found = [(p['attrs'], p['type'], p['csname']) for p in parse_params(c.ctor)] if c.kind == 'record' else []
            found += [pm.groups() for pm in PROP_RE.finditer(c.body)]
            for attrs, ptype, pname in found:
                ptype = re.sub(r'\s+', '', ptype)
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
LOCAL_CALL_RE = re.compile(r'(?<![.\w])([A-Z]\w+)\s*(?:<[^<>()]*>\s*)?\(')
BASE_CALL_RE = re.compile(r'\bbase\s*\.\s*(\w+)\s*(?:<[^<>()]*>\s*)?\(')
LOCAL_OBJECT_RE = re.compile(r'\b(var|[A-Z][\w.]*)\s+(\w+)\s*=(?![=>])\s*(?:new\b\s*([\w.]+)?\s*[({])?')
# d.Registrar(), Caixa.Registrar() e new Dados().Registrar()
OBJECT_CALL_RE = re.compile(r'(?:(?<![\w.])(\w+)|\bnew\s+([\w.]+)\s*\([^()]*\))\s*\.\s*([A-Z]\w*)\s*(?:<[^<>()]*>\s*)?\(')
SINGLETON_RE = re.compile(r'(?<![\w.])([A-Z]\w*)\s*\.\s*([A-Z]\w*)\s*[?!]?\.\s*(\w+)\s*(?:<[^<>()]*>\s*)?\(')  # Banco.Atual.Listar()
NEW_CMD_RE = re.compile(r'new\s+(\w+(?:Command|Event|Query|Request))\s*[({]')
SEND_RE = re.compile(r'\.\s*(?:Send|Publish|Invoke|Schedule)(?:Async|Command|Event|Query)?\s*(?:<[^<>()]*>)?\s*\(\s*(\w+)\s*(?:[,)]|with\b)')
SELF_SEND_RE = re.compile(r'(?<![\w.])(\w+)\s*\.\s*(?:Execute|Publish|QueueJob)Async\s*\(')  # FastEndpoints: comando.ExecuteAsync()
NEW_RE = re.compile(r'\bnew\s+(?:(?:\w+\.)*(\w+)\.)?(\w+)\s*[({]')
QUERY_RE = re.compile(r'Query$|^(?:Get|List|Obter|Listar|Buscar|Consultar|Search|Find)')
MEDIATORS = ('IMediatorHandler', 'IMediator', 'ISender', 'IPublisher', 'IMessageBus', 'IMessageContext', 'ICommandBus')
IF_RE = re.compile(r'\bif\s*\(')
MSG_RE = re.compile(r'(?:AddError|AddNotification|AdicionarErro|AddModelError|NotificarErro|Notificar|ThrowError|throw\s+new\s*\w*)\s*\(\s*(?:[^,()]*,\s*)?\$?@?"([^"]{3,})"')
STATUS_RE = re.compile(r'\b(NotFound|BadRequest|Unauthorized|Forbid|NoContent|Ok|Created|CreatedAtAction|Conflict|StatusCode)\s*\(([^;]{0,40})')
STATUS_MAP = {'NotFound': 404, 'BadRequest': 400, 'Unauthorized': 401, 'Forbid': 403, 'NoContent': 204,
              'Ok': 200, 'Created': 201, 'CreatedAtAction': 201, 'Conflict': 409}
# FastEndpoints: await SendNotFoundAsync() ou await Send.NotFoundAsync()
FAST_STATUS_RE = re.compile(r'(?<![\w.])(?:Send\s*\.\s*|Send)(Ok|Created|CreatedAt|Accepted|NoContent|NotFound|Unauthorized|Forbidden|Errors)Async\s*[<(]|\b(ThrowIfAnyErrors|ThrowError)\s*\(')
FAST_STATUS = {'Ok': 200, 'Created': 201, 'CreatedAt': 201, 'Accepted': 202, 'NoContent': 204, 'NotFound': 404, 'Unauthorized': 401, 'Forbidden': 403}
IGNORED_LOCAL = {'Task', 'Ok', 'NotFound', 'BadRequest', 'Any',
                 'Where', 'Select', 'ToList', 'FirstOrDefault', 'String', 'Convert', 'Math', 'DateTime', 'Guid', 'Unauthorized',
                 'Forbid', 'NoContent', 'Created', 'Conflict', 'StatusCode', 'Exception', 'Enumerable', 'List', 'Dictionary'}


def clean(s, limit=160):
    s = re.sub(r'\s+', ' ', s).strip()
    return s if len(s) <= limit else s[:limit - 1] + '…'


WRITE_METHOD_RE = re.compile(r'^(Salvar|Save|Insert|Inserir|Add|Adicionar|Update|Atualizar|Alterar|Delete|Deletar|Apagar|Excluir|Incluir|Cadastrar|Registrar|Editar|Modificar|Persistir|Persist|(?:Criar|Create)(?!\w*(?:Query|Consulta|Filtro|Command))|Remover|Remove|Gravar|Upsert|Executar|Cancelar|Baixar|Movimentar|Bulk)', re.I)
SQL_KW_RE = re.compile(r'\b(SELECT|INSERT\s+INTO|UPDATE|DELETE\s+FROM|WHERE)\b', re.I)

RULES = {
    'missing-return': ('alta', 'Resultado descartado (falta return)',
                       'O `if` detecta o erro mas não interrompe o fluxo: a execução continua como se estivesse válido.'),
    'empty-catch': ('alta', 'Exceção engolida (catch vazio)',
                    'Erros são silenciados; o chamador recebe sucesso aparente e o problema fica invisível nos logs.'),
    'sql-injection': ('alta', 'SQL montado com concatenação/interpolação',
                      'Valores entram direto na string SQL: risco de SQL injection e de erro com aspas/acentos.'),
    'public-write': ('alta', 'Rota pública que altera dados',
                     'A rota está aberta (marcada como pública ou, em minimal API, sem `RequireAuthorization`) e grava/altera dados sem exigir token.'),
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
    'no-summary': ('baixa', 'Rota sem descrição no Swagger', 'Falta `[SwaggerOperation]` com resumo (ou `.WithSummary(...)`, em minimal API).'),
}
FIXES = {
    'missing-return': lambda ctx: f"if ({ctx.get('cond','...')})\n    return {ctx.get('expr','...')};",
    'empty-catch': lambda ctx: "catch (Exception ex)\n{\n    _logger.LogError(ex, \"Falha ao ...\");\n    throw; // ou retornar erro para o chamador\n}",
    'sql-injection': lambda ctx: "// use parâmetros em vez de concatenar\nvar sql = \"SELECT ... WHERE campo = @valor\";\ncmd.Parameters.AddWithValue(\"@valor\", valor);\n// ou migre a leitura para EF (AppDbContext)",
    'public-write': lambda ctx: "app.MapPost(...)\n   .RequireAuthorization();\n// ou valide o chamador explicitamente" if ctx.get('minimal') else "// remova o atributo de acesso público ([AllowAnonymous] ou equivalente) ou valide o chamador explicitamente",
    'async-void': lambda ctx: "public async Task NomeDoMetodo(...)",
    'blocking-async': lambda ctx: f"var resultado = await {ctx.get('expr','metodoAsync()')};",
    'n-plus-one': lambda ctx: "// busque em lote antes do laço\nvar ids = itens.Select(x => x.Id).ToList();\nvar mapa = (await _repo.GetByIds(ids)).ToDictionary(x => x.Id);\nforeach (var item in itens) { var dado = mapa[item.Id]; ... }",
    'catch-unused': lambda ctx: "catch (Exception ex)\n{\n    _logger.LogError(ex, \"...\");\n    throw;\n}",
    'no-modelstate': lambda ctx: "if (!ModelState.IsValid)\n    return BadRequest(ModelState);",
    'throw-ex': lambda ctx: "throw;",
    'generic-exception': lambda ctx: "throw new InvalidOperationException(\"mensagem clara\");\n// ou DomainException específica do módulo",
    'async-no-await': lambda ctx: "// remova async e retorne Task.FromResult(...) ou aguarde a chamada assíncrona",
    'no-summary': lambda ctx: "app.MapGet(...)\n   .WithSummary(\"O que a rota faz\");" if ctx.get('minimal') else "[SwaggerOperation(XDescriptions.Summary, XDescriptions.Description)]",
}


def make_issue(rule, line, snippet='', **ctx):
    sev, title, detail = RULES[rule]
    return {'rule': rule, 'severity': sev, 'title': title, 'detail': detail, 'line': line,
            'snippet': clean(snippet, 220), 'fix': FIXES[rule](ctx)}


def fill_consts(body, value_of):
    """Troca constantes pelo valor dentro dos textos: $"FROM {Tabela}" e "FROM " + Tabela + " t". As linhas não mudam."""
    def flat(name):
        v = value_of(name)
        return None if v is None else re.sub(r'[\r\n"\\]', ' ', v)

    def text(m):
        return re.sub(r'\{([A-Za-z_][\w.]*)\}', lambda x: x.group(0) if flat(x.group(1)) is None else flat(x.group(1)), m.group(0))

    def joined(m):
        v = flat(m.group(2))
        return m.group(0) if v is None else m.group(1) + v + m.group(3)

    body = re.sub(r'(?:\$@?|@\$)"(?:[^"\\]|\\.)*"', text, body)
    body = re.sub(r'"(\s*)\+\s*([A-Za-z_][\w.]*)\s*\+(\s*)[$@]{0,2}"', joined, body)
    return re.sub(r'"(\s*)\+\s*([A-Za-z_][\w.]*)(\s*)(?=[;,)])', lambda m: joined(m) + ('"' if flat(m.group(2)) is not None else ''), body)


def without_logs(body):
    """Tira o que só vai para o log: mensagem não é SQL."""
    out, last = [], 0
    for m in LOG_RE.finditer(body):
        if m.start() >= last:
            out.append(body[last:m.end()])
            last = match_brace(body, m.end() - 1, '(', ')')
    return ''.join(out) + body[last:]


def sql_tables(body):
    """Tabelas do SQL escrito no método, mesmo dividido em vários textos: {tabela: 'R' ou 'W'}."""
    lits = [x for x in re.findall(r'"((?:[^"\\]|\\.)*)"', body) if SQL_HINT_RE.search(x)]
    if not lits:
        return {}
    lits = [x for x in re.findall(r'"((?:[^"\\]|\\.)*)"', without_logs(body)) if SQL_HINT_RE.search(x)]
    # SQL escrito em minúsculas; com SELECT maiúsculo por perto, "from cache" é só uma mensagem
    small = any(re.match(r'[\s(]*(?:select|insert into|update|delete)\s', x) for x in lits) and not any(re.search(r'\b(?:SELECT|INSERT|UPDATE|DELETE)\b', x) for x in lits)
    sql = any(re.search(r'\bSELECT\b|\bINSERT\b|\bUPDATE\b|\bDELETE\b', x) or (SQL_VERB_RE.search(x) and SQL_TABLE_RE.search(x)) for x in lits)
    text = ''
    for x in lits:
        if SQL_VERB_RE.search(x) or (sql and SQL_PIECE_RE.search(x)) or (small and SQL_SMALL_PIECE_RE.search(x)) or SQL_JOIN_ON_RE.search(x) \
                or (re.match(r'\s*,\s*[A-Za-z_`\[]', x) and SQL_FROM_TAIL_RE.search(text[-300:])):  # ", autores a" logo depois de "FROM livros l"
            text += '\0' + x
    ops, temp = {}, {x.lower() for x in SQL_CTE_RE.findall(text)}
    for m in SQL_TABLE_RE.finditer(text):
        word, t, before = m.group(1).upper(), m.group(2).rstrip('.'), text[max(0, m.start() - 80):m.start()]
        if (word == 'UPDATE' and SQL_NOT_UPDATE_RE.search(before)) or (word == 'FROM' and SQL_NOT_FROM_RE.search(before)):
            continue
        more = SQL_COMMA_RE.match(text, m.end()) if word == 'FROM' else None
        while more:  # FROM livros l, autores a
            other = more.group(1)
            if other.lower() not in temp and other.lower() not in ('lateral', 'unnest', 'select') and not SQL_CATALOG_RE.search(other):
                ef.merge(ops, other, 'R')
            more = SQL_COMMA_RE.match(text, more.end())
        if t.lower() in ('select', 'where', 'set', 'dual', 'on', 'as', 'values', 'lateral', 'unnest') or t.lower() in temp or SQL_CATALOG_RE.search(t):
            continue
        ef.merge(ops, t, 'W' if word in ('INTO', 'UPDATE') or (word == 'FROM' and SQL_DELETE_RE.search(before)) else 'R')
    return ops


def analyze_body(body, line_of=lambda p: 0, fields=None, method=None, value_of=None, sql_names=()):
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
        if re.match(r'^(new\s+\w+|\w*Response|(?:Typed)?Results\.\w+|NotFound|BadRequest|Unauthorized|Forbid|Conflict|Problem|ValidationProblem|StatusCode)\b', first):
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
    for m in FAST_STATUS_RE.finditer(body):
        statuses.add(FAST_STATUS.get(m.group(1), 400))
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
    plain, extra = body, ''
    if value_of and '"' in body:
        body = fill_consts(body, value_of)
    if value_of:  # Banco.Ler(SqlListar), com o SQL inteiro numa constante
        words = [n for n in dict.fromkeys(re.findall(r'(?<![\w."{])[A-Z_][\w]*(?:\.[A-Z]\w*)?(?=\s*[,)+;])', body)) if n.split('.')[-1] in sql_names] if sql_names else ()
        extra = ''.join(f' "{v}"' for v in map(value_of, words)
                        if v and SQL_VERB_RE.search(v)).replace('\\', ' ')
    starts = [0] + [q.end() for q in re.finditer('\n', plain)]

    def sql_line(pos):
        return line_of(starts[min(body.count('\n', 0, pos), len(starts) - 1)])

    for m in re.finditer(r'\$@?"[^"]*?' + SQL_KW_RE.pattern + r'[^"]*?\{[^}]+\}[^"]*"', body, re.I):
        issues.append(make_issue('sql-injection', sql_line(m.start()), m.group(0)))
    for m in re.finditer(r'"[^"\n]*' + SQL_KW_RE.pattern + r'[^"\n]*"\s*\+\s*(?!")[\w(]', body, re.I):
        issues.append(make_issue('sql-injection', sql_line(m.start()), m.group(0)))
    sql_body, body = body + extra, plain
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
    ops.update(sql_tables(sql_body))
    return conds, msgs, statuses, issues, ops


def calls_write(body):
    """O método chama algo que grava, como Orm.Salvar(e)? Add e Remove de listas não contam."""
    return any(WRITE_METHOD_RE.match(n) and not re.match(r'(?:Add|Remove|Criar|Create)', n) or n.startswith('ExecuteNonQuery') for n in re.findall(r'\.\s*(\w+)\s*(?:<[^<>()]*>)?\s*\(', body))


def writes_by_name(m, model):
    """Salvar, Excluir... gravam. Criar só conta quando recebe a entidade ou chama algo que grava: CriarComando(sql) não grava."""
    if not WRITE_METHOD_RE.match(m['name']):
        return False
    if not re.match(r'(?:Criar|Create)', m['name'], re.I):
        return True
    return any(base_name(ef.unwrap(p['type'])) in (model, 'T', 'TEntity') for p in parse_params(m['params'])) or calls_write(m['body'])


class Tracer:
    def __init__(self, proj, max_depth=8, max_steps=200):
        self.p, self.max_depth, self.max_steps = proj, max_depth, max_steps

    def trace(self, ci, method, scope=None):
        """scope: parâmetros de quem atende uma minimal API, que recebem os serviços injetados."""
        self.steps, self.seen, self.scope, self.cut = [], set(), scope, False
        self._walk(ci, method, 0, None, 'controller' if scope is None else 'endpoint')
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

    def reaches(self, target, name, nargs, depth=0):
        """O método chega a alguma tabela? Só assim uma classe auxiliar entra no fluxo; formatar texto ou data não interessa. Sem nome, é o construtor."""
        key = (target, name, nargs)
        if key not in self.p._reach:
            self.p._reach[key] = False  # corta voltas
            tci, tm = self.p.find_method(target, name, nargs) if name else self.p.ctor_of(target, nargs)
            if tm and depth < 6:
                fields = self.p.fields(tci)
                body = tm['body']
                found = '"' in body and bool(sql_tables(fill_consts(body, self.p.const_reader(tci, tm))))
                self.p._reach[key] = found or bool(self.p.ef.usage(tci, tm, fields)[0]) or any(
                    (kind == 'object') or (kind == 'local' and meth != name and self.reaches(typ, meth, n, depth + 1))
                    or (kind == 'field' and base_name(typ) not in MEDIATORS and ('repositor' in typ.lower() or self.reaches(self.p.impl_of(typ), meth, n, depth + 1)))
                    or (kind == 'command' and any(h[2] for h in self.p.handlers_of(typ, tci, fld)))  # SqlCommand não é comando do projeto
                    for _, kind, typ, meth, n, fld in self._events(tci, tm, fields, None))
        return self.p._reach[key]

    def _events(self, ci, m, fields, memo):
        """Chamadas do método, na ordem em que aparecem. Vários caminhos passam pelo mesmo método: guarda a resposta."""
        if memo and memo in self.p._events:
            return self.p._events[memo]
        body = m['body']
        events = []
        for cm in CALL_RE.finditer(body):
            fld = cm.group(1).replace('this.', '')
            if fld not in fields:
                continue
            pc = match_brace(body, cm.end() - 1, '(', ')')
            nargs = len(split_top(body[cm.end():pc]))
            events.append((cm.start(), 'field', fields[fld], cm.group(2), nargs, fld))
        names = [n for n in fields if not n.startswith('_')]
        if names:
            for cm in re.finditer(r'(?<![\w.])(' + '|'.join(map(re.escape, names)) + r')\s*[?!]?\.\s*(\w+)\s*(?:<[^<>()]*>)?\s*\(', body):
                pc = match_brace(body, cm.end() - 1, '(', ')')
                events.append((cm.start(), 'field', fields[cm.group(1)], cm.group(2), len(split_top(body[cm.end():pc])), cm.group(1)))
        sent = set()
        for nm in NEW_CMD_RE.finditer(body):
            events.append((nm.start(), 'command', nm.group(1), None, None, None))
            sent.add(nm.group(1))
        for nm in NEW_RE.finditer(body):  # new Ping { } ou new CriarPedido.Command(...)
            outer, typ = nm.groups()
            if typ in self.p.by_request and (outer or not NEW_CMD_RE.match(body, nm.start())):
                events.append((nm.start(), 'command', typ, None, None, outer))
                sent.add(typ)
        for sm in list(SEND_RE.finditer(body)) + list(SELF_SEND_RE.finditer(body)):  # Send(comando), com o comando vindo de um parâmetro ou variável
            outer, typ = self._type_of(sm.group(1), m, body[:sm.start()])
            if typ in self.p.by_request and typ not in sent:
                events.append((sm.start(), 'command', typ, None, None, outer))
                sent.add(typ)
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
        for bm in BASE_CALL_RE.finditer(body):
            pc = match_brace(body, bm.end() - 1, '(', ')')
            events.append((bm.start(), 'base', ci.name, bm.group(1), len(split_top(body[bm.end():pc])), None))
        for sm in SINGLETON_RE.finditer(body):
            typ = self.p.static_member(sm.group(1), sm.group(2)) if sm.group(1) not in fields else None
            if typ:
                pc = match_brace(body, sm.end() - 1, '(', ')')
                events.append((sm.start(), 'field', typ, sm.group(3), len(split_top(body[sm.end():pc])), f'{sm.group(1)}.{sm.group(2)}'))
        made = {p['csname']: [(-1, base_name(p['type']))] for p in parse_params(m['params'])}  # variável: [(onde foi declarada, tipo)]
        for x in LOCAL_OBJECT_RE.finditer(body):  # var d = new Dados(); d.Registrar();
            typ = x.group(3) or x.group(1)  # IDados d = new Dados(): vale o que foi criado
            made.setdefault(x.group(2), []).append((x.start(), base_name(typ)))
        for x in OBJECT_CALL_RE.finditer(body):
            left, name = x.group(1) or x.group(2), x.group(3)
            if left in fields or (x.group(1) and left not in made and left not in self.p.classes):
                continue
            target = base_name(left)
            if x.group(1) and left in made:  # o mesmo nome pode existir em dois blocos: vale a declaração anterior mais próxima
                target = next((t for at, t in reversed(made[left]) if at < x.start()), None)
            if target not in self.p.classes:
                continue
            at = x.end() - 1
            nargs = len(split_top(body[at + 1:match_brace(body, at, '(', ')')]))
            if self.reaches(target, name, nargs):
                events.append((x.start(), 'object', target, name, nargs, None))
        for x in NEW_OBJECT_RE.finditer(body):
            typ = x.group(2) or x.group(1)
            if typ and base_name(typ) in self.p.classes:
                nargs = len(split_top(body[x.end():match_brace(body, x.end() - 1, '(', ')')]))
                if self.reaches(typ, None, nargs):
                    events.append((x.start(), 'object', typ, None, nargs, None))
        events.sort(key=lambda e: e[0])
        if memo:
            self.p._events[memo] = events
        return events

    def _walk(self, ci, m, depth, parent, via, owner=None, query=False, inject=False):
        # o mesmo método da classe base conta de novo para cada repositório que o herda
        key = (self.p.label(ci), m['name'], m['start'], ci.abspath, owner if owner and owner != ci.name else None)
        if key in self.seen:
            return
        if len(self.steps) >= self.max_steps or depth > self.max_depth:
            self.cut = True
            return
        self.seen.add(key)
        fields = self.p.fields(ci)
        if via == 'endpoint':
            fields.update(self.scope)
        params = parse_params(m['params'])
        if inject or via.startswith('mediator'):  # Wolverine entrega os serviços como parâmetros do método
            fields.update((p['csname'], re.sub(r'\s+', '', p['type'])) for p in params[0 if inject else 1:])
        bo = m.get('body_off', 0)
        hit = self.p._bodies.get(id(m)) if via != 'endpoint' else None
        if not hit:
            hit = (m, analyze_body(m['body'], lambda p: ci.line_at(bo + p), fields, m, self.p.const_reader(ci, m), self.p.sql_names))
            if via != 'endpoint':
                self.p._bodies[id(m)] = hit  # guarda o m junto, para o id continuar valendo
        conds, msgs, statuses, issues, ops = hit[1]
        issues, raw, ops = list(issues), ops, {}
        for t, op in raw.items():
            ef.merge(ops, self.p.table_name(t), op)
        decl = m.get('attrs', '') + ' ' + m['ret']
        if re.search(r'\basync\b', m.get('decl', '')) and 'await' not in m['body']:
            issues.append(make_issue('async-no-await', m.get('line', ci.line), m['signature'] if 'signature' in m else m['name']))
        if re.match(r'void\b', m['ret']) and m.get('is_async'):
            issues.append(make_issue('async-void', m.get('line', ci.line), m['name']))
        idx = len(self.steps)
        step = {
            'id': idx, 'parent': parent, 'depth': depth, 'class': ci.name, 'method': m['name'],
            'layer': self._layer(ci), 'file': ci.file,
            'line': m.get('line', ci.line), 'abspath': ci.abspath, 'via': via, 'signature': f"{m['ret']} {m['name']}({clean(m['params'], 200)})".strip(),
            'conditions': conds, 'messages': msgs, 'statuses': sorted(statuses), 'issues': issues,
            'warnings': [i['title'] for i in issues], 'ops': ops, 'tables': sorted(ops), 'code': m['body'].strip('\n')[:6000], 'calls': [],
        }
        oc = self.p.cls(owner) if owner and owner != ci.name else None
        if oc:
            step['class'] = f'{oc.name} ({ci.name})'
            step['layer'] = self._layer(oc)
        if via == 'endpoint':
            step['layer'] = 'endpoint'
        elif via.startswith('mediator'):
            step['class'], step['layer'] = self.p.label(ci), 'handler'
            if query:
                step['query'] = True  # só consulta: não conta como gravação
        injected = inject or via.startswith('mediator')
        memo = (id(m), injected) if via != 'endpoint' else None  # o id vale porque _bodies segura o m
        used = self.p._usage.get((memo, oc and oc.name)) if memo else None
        if used is None:
            used = self.p.ef.usage(ci, m, fields, oc)
            if memo:
                self.p._usage[memo, oc and oc.name] = used
        used, entity = dict(used[0]), used[1]
        if self.p.wolverine is not None:  # [Entity] Pedido pedido: o Wolverine busca no banco antes; Insert<Pedido> no retorno: grava depois
            for p in params:
                if re.search(r'\[\s*Entity\b', p['attrs']):
                    ef.merge(used, self.p.ef.table(base_name(p['type'])), 'R')
            for t in re.findall(r'\b(?:IStorageAction|Insert|Update|Store|Delete)\s*<\s*([\w.]+)\s*>', m['ret']):
                ef.merge(used, self.p.ef.table(t), 'W')
        if used:
            for t, op in used.items():
                ef.merge(step['ops'], self.p.table_name(t), op)
            step['tables'] = sorted(step['ops'])
            if entity:
                step['model'] = entity
        if step['layer'] == 'repository':
            for b in (oc or ci).bases + ci.bases:
                gm = re.search(r'<\s*(\w+)\s*>', b)
                if gm:
                    model = self.p.cls(gm.group(1))
                    if model:
                        table = self.p.ef.table(model.name)
                        op = 'W' if writes_by_name(m, model.name) else 'R'
                        # sem ver o acesso no código, vale a tabela do repositório e o nome do método
                        if table and (not step['ops'] or (op == 'W' and 'W' not in step['ops'].values() and calls_write(m['body']))):
                            ef.merge(step['ops'], self.p.table_name(table), op)
                            step['tables'] = sorted(step['ops'])
                        step['model'] = model.name
                        break
        self.steps.append(step)
        if self.p.wolverine is not None and (via == 'endpoint' or via.startswith('mediator')) and ci.methods:
            for around in ci.methods:  # LoadAsync, Validate...: o Wolverine chama sozinho
                if AROUND_RE.match(around['name']) and around is not m and self.p.enclosing(ci.abspath, ci.off + around['start']) is ci:
                    self._walk(ci, around, depth + 1, idx, 'método interno', inject=True)
        for _, kind, typ, meth, nargs, fld in self._events(ci, m, fields, memo):
            if len(self.steps) >= self.max_steps:
                self.cut = True
                break
            if kind == 'field':
                if base_name(typ) in MEDIATORS + ('ILogger', 'IMapper', 'IConfiguration', 'IHttpContextAccessor', 'IMemoryCache'):
                    if base_name(typ) in MEDIATORS:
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
                found = self.p.handlers_of(typ, ci, fld)
                step['calls'].append({'type': 'command', 'label': f"new {fld + '.' if fld else ''}{typ}(...)", 'target': ', '.join(x[0] for x in found) or None})
                query = not typ.endswith('Command') and bool(QUERY_RE.search(typ) or (fld and QUERY_RE.search(fld)))
                for handler, hci, hm in found:
                    if hm:
                        self._walk(hci, hm, depth + 1, idx, f'mediator → {handler}', query=query)
            elif kind == 'local':
                tci, tm = self.p.find_method(typ, meth, nargs)
                if tm is m:  # chama a si mesmo ou outra versão com o mesmo nome e a mesma quantidade de parâmetros
                    tm = next((x for x in self.p.methods(ci) if x['name'] == meth and x is not m and len(split_top(x['params'])) == nargs), None)
                if tm:
                    if tci.name == ci.name:
                        self._walk(tci, tm, depth + 1, idx, 'método interno', owner=owner)
                    elif self._layer(tci) == 'repository':  # herdado da base do repositório
                        self._walk(tci, tm, depth + 1, idx, 'método interno', owner=owner or ci.name)
            elif kind == 'object':
                tci, tm = self.p.find_method(typ, meth, nargs) if meth else self.p.ctor_of(typ, nargs)
                if tm and tm is not m:
                    self._walk(tci, tm, depth + 1, idx, 'método interno', owner=base_name(typ))
            elif kind == 'base' and self._layer(ci) == 'repository':
                for b in ci.bases:
                    tci, tm = self.p.find_method(b, meth, nargs)
                    if tm:
                        self._walk(tci, tm, depth + 1, idx, 'método interno', owner=owner or ci.name)
                        break

    @staticmethod
    def _type_of(var, m, before):
        """(classe de fora, tipo) de uma variável, pelo parâmetro do método ou pela atribuição mais próxima."""
        typ = next((p['type'] for p in parse_params(m['params']) if p['csname'] == var), None)
        if not typ:
            found = list(re.finditer(r'([\w.]+)\s+' + var + r'\s*=\s*([^;]*)', before))
            if not found:
                return None, None
            typ, value = found[-1].groups()
            if typ == 'var':  # var cmd = _mapper.Map<CriarPedidoCommand>(vm)
                g = re.search(r'\w+\s*<\s*([\w.]+)\s*>\s*\(', value)
                typ = g.group(1) if g else ''
        parts = re.sub(r'\s+', '', typ).rstrip('?').split('.')
        return (parts[-2] if len(parts) > 1 else None), parts[-1]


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
        for s in ('FromBody', 'FromQuery', 'FromRoute', 'FromHeader', 'FromForm', 'FromServices', 'FromKeyedServices'):
            if s in attrs:
                src = s[4:].lower()
        nm = re.search(r'From\w+\s*\(\s*Name\s*=\s*"([^"]+)"', attrs)
        out.append({'name': nm.group(1) if nm else pname, 'csname': pname, 'type': ptype.strip(), 'source': src,
                    'default': default, 'attrs': attrs})
    return out



# tipos que o ASP.NET entrega prontos a uma minimal API: não vêm da requisição
SPECIAL_TYPES = {'HttpContext', 'HttpRequest', 'HttpResponse', 'CancellationToken', 'ClaimsPrincipal', 'Stream', 'PipeReader'}
SERVICE_NAME_RE = re.compile(r'(?:Service|Repository|DbContext|Context|Validator|Client|Factory|Manager|Options|Handler)$')


def minimal_params(proj, params, path, verb):
    """De onde vem cada parâmetro, pelas regras da minimal API: rota, consulta, corpo ou serviço injetado."""
    in_path = {v.lower(): v for v in re.findall(r'\{\*{0,2}(\w+)', path)}
    out = []

    def simple(t):
        item = COLLECTION_RE.match(t)
        n = base_name(item.group(1) if item else t.replace('[]', ''))
        return n.lower() in PRIMITIVES or n in proj.enums

    def service(t):
        n = base_name(t)
        ci = proj.cls(t)
        if n in SPECIAL_TYPES or n in proj.services or (ci and ci.kind == 'interface'):
            return True
        if not ci:
            return not COLLECTION_RE.match(t) and '[]' not in t and not re.match(r'I?Dictionary<|JsonElement$|JsonDocument$|JsonNode$|JsonObject$|object$', t)
        return bool(SERVICE_NAME_RE.search(n)) or not (proj.schema(t) or {}).get('properties') and bool(proj.methods(ci))

    def add(p):
        t = re.sub(r'\s+', '', p['type']).rstrip('?')
        if p['name'].lower() in in_path and p['source'] in (None, 'route'):
            p = {**p, 'name': in_path[p['name'].lower()], 'source': 'route'}
        elif p['source'] is None:
            if base_name(t) in ('IFormFile', 'IFormFileCollection', 'IFormCollection'):
                p = {**p, 'source': 'form'}
            elif simple(t):
                p = {**p, 'source': 'query'}
            elif service(t) or verb in ('GET', 'DELETE'):
                p = {**p, 'source': 'services'}
            else:
                p = {**p, 'source': 'body'}
        elif p['source'] == 'keyedservices':
            p = {**p, 'source': 'services'}
        out.append(p)

    for p in params:
        if 'AsParameters' in p['attrs']:
            ci = proj.cls(p['type'])
            props = (parse_params(ci.ctor) if ci.kind == 'record' else []) if ci else []
            if ci:
                props += [x for m in PROP_RE.finditer(ci.body) for x in parse_params(f'{m.group(1)} {m.group(2)} {m.group(3)}')]
            for x in props:
                add(x)
        else:
            add(p)
    return out


def minimal_return(ret, produces):
    """Tipo devolvido: .Produces<T>() ou o retorno do método, sem Task, Ok<T> e Results<Ok<T>, NotFound>."""
    for typ, args in produces:
        code = re.search(r'\d{3}', args)
        if not code or code.group(0)[0] == '2':
            return typ.strip()
    t = re.sub(r'\s+', ' ', ret or '').strip()
    t = re.sub(r'^(?:Value)?Task<(.+)>$', r'\1', t)
    union = re.match(r'^Results<(.+)>$', t)
    if union:
        t = next((x.strip() for x in split_top(union.group(1)) if '<' in x), 'IResult')
    ok = re.match(r'^(?:Ok|Created|CreatedAtRoute|Accepted|JsonHttpResult)<(.+)>$', t)
    if ok:
        return ok.group(1)
    return 'IResult' if t in ('', 'ValueTask', 'Ok', 'NoContent', 'Created') else t


def declared_response(attrs):
    """Tipo da resposta de sucesso em [ProducesResponseType(typeof(X), 200)], [SwaggerResponse(200, "ok", typeof(X))] ou [Produces(typeof(X))]."""
    mask = minimal.mask_strings(attrs)
    for m in re.finditer(r'\b(ProducesResponseType|SwaggerResponse|Produces)(?:Attribute)?\s*(?=[<(])', mask):
        g = minimal.generic_end(mask, m.end())
        args = mask[g:minimal.closing(mask, g) + 1] if mask[g:g + 1] == '(' else ''
        typ = mask[m.end() + 1:g - 1] if g > m.end() else (re.search(r'\btypeof\s*\(([^()]*)\)', args) or [None, ''])[1]
        code = re.search(r'(?:\b|Status)([1-5]\d\d)(?!\d)', re.sub(r'\btypeof\s*\([^()]*\)', '', args))
        if typ.strip() not in ('', 'void') and (not code or code.group(1)[0] == '2'):
            return re.sub(r'\s+', ' ', typ).strip()
    return None


def scan(root, base_url_hint=None):
    projects = []
    listing = list(cs_files(os.path.abspath(root), projects))
    state = hashlib.sha1(repr((listing, projects)).encode('utf-8', 'surrogatepass')).hexdigest()
    ready = result_load(os.path.abspath(root), state)
    if ready:
        ready['servers'] = detect_servers(root)
        return ready
    proj = CSharpProject(root, listing)
    tracer = Tracer(proj)
    routes = []
    controllers = []
    seen = set()

    def add_route(ci, m, verb, path, cname, version, summary, description, is_public, mini=None):
        params = parse_params(m['params'])
        scope = None
        if mini:
            scope = {**mini.get('scope', {}), **{p['csname']: re.sub(r'\s+', '', p['type']) for p in params}}
            params = mini.get('params', params)
            if 'params' not in mini or mini.get('infer'):
                params = minimal_params(proj, params, path, verb)
        route_vars = ROUTE_VAR_RE.findall(path)
        path_clean = ROUTE_VAR_RE.sub(r'{\1}', path)
        path_params, query_params, header_params, body = [], [], [], None
        for p in params:
            if p['source'] in ('services', 'keyedservices'):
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
                if p.get('hide') and (sch or {}).get('properties'):  # o que vem da rota, da consulta ou do cabeçalho não vai no corpo
                    sch = {**sch, 'properties': [x for x in sch['properties'] if x['name'].lower() not in p['hide']]}
                body = {'type': p['type'], 'schema': sch, 'example': example_from(sch)}
            elif p['source'] == 'header':
                header_params.append({'name': p['name'], 'type': p['type'], 'description': pdesc})
            elif p['source'] == 'form':
                body = body or {'type': 'multipart/form-data', 'form': True, 'fields': []}
                body.setdefault('fields', []).append({'name': p['name'], 'type': p['type']})
            else:
                if is_simple or (mini and p['source'] == 'query') or '[]' in p['type'] or COLLECTION_RE.match(re.sub(r'\s+', '', p['type'])):
                    query_params.append({'name': p['name'], 'type': p['type'], 'description': pdesc,
                                         'required': p.get('required', p['default'] is None and not p['type'].endswith('?')), 'default': p['default']})
                else:
                    sch = proj.schema(p['type'])
                    for prop in (sch or {}).get('properties', []):
                        query_params.append({'name': prop['name'], 'type': prop['type'], 'description': prop['description'],
                                             'required': 'obrigatório' in prop['rules'], 'from': p['type']})
        ret = mini['ret'] if mini and 'ret' in mini else m['ret']
        if mini:
            ret = minimal_return(ret, mini['produces'])
        inner = re.sub(r'^(?:async\s+)?Task<(.+)>$', r'\1', ret)
        inner = re.sub(r'^ActionResult<(.+)>$', r'\1', inner)
        if not mini and inner in ('IActionResult', 'ActionResult', 'Task', 'IResult'):
            inner = declared_response(m['attrs']) or inner
        paginated = inner.startswith('PaginatedListResponse<')
        rt = re.sub(r'^PaginatedListResponse<(.+)>$', r'\1', inner)
        response = None
        if rt not in ('IActionResult', 'ActionResult', 'Task', 'void', 'IResult', ''):
            sch = proj.schema(rt)
            ex = example_from(sch)
            if paginated:
                ex = {'items': [ex], 'pageIndex': 1, 'totalPages': 1, 'totalCount': 1}
            response = {'type': inner, 'schema': sch, 'example': ex, 'paginated': paginated}
        steps = tracer.trace(ci, m, scope)
        route_issues = []
        for st_ in steps:
            for iss in st_['issues']:
                route_issues.append({**iss, 'step': st_['id'], 'where': f"{st_['class']}.{st_['method']}",
                                     'file': st_['file'], 'abspath': st_['abspath']})
        where = mini.get('where') or f'Map{verb.title()}("{path}")' if mini else f'[AllowAnonymous] [Http{verb.title()}] {m["name"]}'
        ctrl_file = dict(file=ci.file, abspath=ci.abspath, step=0, where=f'{ci.name}.{m["name"]}')
        writes = any(op == 'W' for st_ in steps for op in st_['ops'].values()) or any(st_['layer'] == 'handler' and not st_.get('query') for st_ in steps)
        if is_public and verb in ('POST', 'PUT', 'PATCH', 'DELETE') and writes:
            route_issues.append({**make_issue('public-write', m['line'], where, minimal=bool(mini)), **ctrl_file})
        if not mini and body and not body.get('form') and 'ModelState' not in m['body']:
            route_issues.append({**make_issue('no-modelstate', m['line'], m['name']), **ctrl_file})
        if not summary:
            route_issues.append({**make_issue('no-summary', m['line'], where if mini else m['name'], minimal=bool(mini)), **ctrl_file})
        for iss in route_issues:  # correção na sintaxe da biblioteca que declara a rota
            if mini and iss['rule'] in mini.get('fix', {}):
                iss['fix'] = mini['fix'][iss['rule']]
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
        rid = f'{verb} {path_clean}#{mini.get("id", ci.name) if mini else ci.name}.{m["name"]}'
        if mini and rid in seen:
            return
        seen.add(rid)
        routes.append({
            'id': rid,
            'method': verb, 'path': path_clean, 'controller': cname, 'version': version,
            'action': mini.get('action', m['name']) if mini else m['name'], 'summary': summary, 'description': description,
            'public': is_public, 'deprecated': 'Obsolete' in m['attrs'],
            'pathParams': path_params, 'queryParams': query_params, 'headerParams': header_params,
            'body': body, 'response': response, 'returnType': ret,
            'flow': steps, 'explanation': explain(verb, path_clean, summary, steps, body, response, is_public, tracer.cut),
            'cut': tracer.cut,
            'file': (mini or ctrl_file)['file'], 'abspath': (mini or ctrl_file)['abspath'], 'line': mini['line'] if mini else m['line'], 'issues': route_issues,
            'typesIn': types_used, 'typesOut': types_out,
            'tableOps': merge_ops(steps), 'models': sorted({st_['model'] for st_ in steps if st_.get('model')}),
        })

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
                add_route(ci, m, verb, path, cname, version, summary, description,
                          proj.is_open(ci, m))
    api = minimal.MinimalApi(proj, sys.modules[__name__])
    for r in (*api.routes(), *frameworks.routes(proj, sys.modules[__name__], api)):
        vm = re.search(r'/v(\d+)(?:/|$)', r['path'], re.I)
        add_route(r['ci'], r['m'], r['verb'], r['path'].replace('{version:apiVersion}', '1'), r['group'], f'v{vm.group(1)}' if vm else 'v1',
                  r['summary'], r['description'], r['public'], r)
    out = {
        'project': os.path.basename(os.path.dirname(os.path.abspath(root))) if os.path.basename(root) == 'src' else os.path.basename(os.path.abspath(root)),
        'stack': 'ASP.NET Core (C#)',
        'auth': detect_auth(proj),
        'servers': detect_servers(root),
        'routes': routes,
        'tables': build_tables(proj, routes),
        'types': build_types(proj, routes),
        'stats': {'files': len(proj.files), 'classes': sum(len(v) for v in proj.classes.values()), 'routes': len(routes)},
    }
    disk_save(proj.root, FILE_CACHE.get(proj.root), state, out)  # só no fim, para não disputar tempo com a análise
    return out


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


LAYER_PT = {'controller': 'controller', 'endpoint': 'endpoint', 'appservice': 'serviço de aplicação', 'handler': 'handler de comando',
            'repository': 'repositório', 'service': 'serviço', 'other': 'componente'}


def explain(verb, path, summary, steps, body, response, public, cut=False):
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
            if s['layer'] in ('controller', 'endpoint') and s['depth'] == 0:
                continue
            lbl = f"{LAYER_PT.get(s['layer'], s['layer'])} `{s['class']}.{s['method']}`"
            if lbl not in chain:
                chain.append(lbl)
        if chain:
            parts.append('Caminho da requisição: ' + ' → '.join(chain[:8]) + ('…' if len(chain) > 8 else '') + '.')
        tables = sorted({t for s in steps for t in s['tables']})
        if tables:
            parts.append('Tabelas envolvidas: ' + ', '.join(f'`{t}`' for t in tables[:12]) + '.')
        if cut:
            parts.append('⚠️ O fluxo é maior do que o mostrado: podem faltar etapas e tabelas.')
        writes = [s for s in steps if s['layer'] == 'handler' and not s.get('query')]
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
            tname = proj.ef.table(name) or tm.group(1)
            t = tables.setdefault(tname, {'name': tname, 'models': [], 'columns': [], 'reads': [], 'writes': []})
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
    for name in sorted({*proj.ef.by_set, *proj.ef.explicit, *proj.ef.assumed}):  # entidades do EF sem [Table]
        ci = proj.cls(name)
        if not ci or TABLE_RE.search(ci.attrs):
            continue
        tname = proj.ef.table(name, True)
        t = tables.setdefault(tname, {'name': tname, 'models': [], 'columns': [], 'reads': [], 'writes': []})
        t['models'].append({'name': name, 'file': ci.file, 'abspath': ci.abspath, 'line': ci.line, 'orm': 'EF Core'})
        have = {c['column'].lower() for c in t['columns']}
        t['columns'] += [c for c in proj.ef.table_columns(name) if c['column'].lower() not in have]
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
            table = proj.ef.table(name)
            t = types[name] = {'name': name, 'file': ci.file, 'abspath': ci.abspath, 'line': ci.line,
                               'namespace': ci.namespace, 'bases': ci.bases, 'table': table,
                               'properties': [{k: v for k, v in p.items() if k != 'schema'} | {'ref': (p['schema'] or {}).get('name') or ((p['schema'] or {}).get('items') or {}).get('name')}
                                              for p in (sch or {}).get('properties', [])],
                               'usedIn': [], 'kind': 'model' if table else ('viewmodel' if 'ViewModel' in name else 'dto')}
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
