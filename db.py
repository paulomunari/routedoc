"""Consulta somente leitura a bancos de teste, para conferir dados das tabelas documentadas.

Drivers opcionais (instale só o que usar):
  MySQL/MariaDB  pip install pymysql
  SQL Server     pip install pymssql      (ou pyodbc + ODBC Driver 17/18)
  PostgreSQL     pip install psycopg2-binary
  Firebird       pip install firebird-driver   (ou fdb)
  SQLite         nativo

Proteções: só aceita uma instrução SELECT/WITH/SHOW/DESCRIBE/EXPLAIN, sem `;` extras, sem palavras de escrita,
com limite de linhas e timeout, e sempre faz rollback. Use um usuário de banco só-leitura sempre que possível.
"""
import datetime
import hashlib
import decimal
import json
import os
import re
import time
import sys

_VENDOR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'vendor')
if os.path.isdir(_VENDOR) and _VENDOR not in sys.path:
    sys.path.append(_VENDOR)

HERE = os.path.dirname(os.path.abspath(__file__))
CFG = os.path.join(HERE, 'routedoc.config.json')

DRIVERS = {
    'mysql': {'label': 'MySQL / MariaDB', 'port': 3306, 'pip': 'pymysql', 'mods': ['pymysql']},
    'sqlserver': {'label': 'SQL Server', 'port': 1433, 'pip': 'pymssql', 'mods': ['pymssql', 'pyodbc', 'pytds']},
    'postgres': {'label': 'PostgreSQL', 'port': 5432, 'pip': 'psycopg2-binary', 'mods': ['psycopg2', 'psycopg', 'pg8000']},
    'firebird': {'label': 'Firebird', 'port': 3050, 'pip': 'firebird-driver', 'mods': ['firebird.driver', 'fdb']},
    'sqlite': {'label': 'SQLite', 'port': 0, 'pip': '', 'mods': ['sqlite3']},
}
FORBIDDEN = re.compile(r'\b(INSERT|UPDATE|DELETE|MERGE|DROP|ALTER|CREATE|TRUNCATE|GRANT|REVOKE|EXEC|EXECUTE|CALL|LOCK|UNLOCK|INTO|LOAD_FILE|ATTACH|PRAGMA|COMMIT|SHUTDOWN|KILL|HANDLER|RENAME|OPENROWSET|OPENQUERY|OPENDATASOURCE|BULK|SLEEP|PG_SLEEP|BENCHMARK|WAITFOR|XP_\w+|SP_\w+)\b', re.I)
ALLOWED_START = re.compile(r'^\s*(SELECT|WITH|SHOW|DESCRIBE|DESC|EXPLAIN)\b', re.I)


def _load():
    if os.path.exists(CFG):
        with open(CFG, encoding='utf-8') as f:
            return json.load(f)
    return {}


def _save(cfg):
    with open(CFG, 'w', encoding='utf-8') as f:
        json.dump(cfg, f, indent=2)


def available():
    import importlib
    out = {}
    for k, d in DRIVERS.items():
        mod = None
        for m in d['mods']:
            try:
                importlib.import_module(m)
                mod = m
                break
            except Exception:  # noqa: BLE001
                continue
        out[k] = {'label': d['label'], 'port': d['port'], 'installed': mod, 'pip': d['pip']}
    return out


def get_conn_cfg(pid):
    return (_load().get('db') or {}).get(pid)


def public_conn(pid):
    c = get_conn_cfg(pid)
    if not c:
        return None
    return {k: v for k, v in c.items() if k != 'password'} | {'has_password': bool(c.get('password'))}


def parse_conn_string(s):
    """Aceita connection string ADO/.NET (Server=..;Database=..;User Id=..;Password=..) ou URL (mysql://u:p@h:3306/db)."""
    s = s.strip()
    m = re.match(r'^(\w+)://(?:([^:@/]+)(?::([^@/]*))?@)?([^:/?]+)(?::(\d+))?/([^?]+)', s)
    if m:
        t = {'mysql': 'mysql', 'mariadb': 'mysql', 'postgres': 'postgres', 'postgresql': 'postgres', 'mssql': 'sqlserver',
             'sqlserver': 'sqlserver', 'firebird': 'firebird'}.get(m.group(1).lower(), m.group(1).lower())
        return {'type': t, 'user': m.group(2) or '', 'password': m.group(3) or '', 'host': m.group(4), 'port': int(m.group(5) or DRIVERS.get(t, {}).get('port', 0)), 'database': m.group(6)}
    kv = {}
    for part in s.split(';'):
        if '=' in part:
            k, v = part.split('=', 1)
            kv[k.strip().lower().replace(' ', '')] = v.strip()
    host = kv.get('server') or kv.get('host') or kv.get('datasource') or kv.get('address') or ''
    port = kv.get('port')
    if ',' in host:
        host, port = host.split(',', 1)
    db = kv.get('database') or kv.get('initialcatalog') or kv.get('dbname') or ''
    t = 'firebird' if db.lower().endswith('.fdb') or 'dialect' in kv else ('sqlserver' if 'initialcatalog' in kv or 'trustservercertificate' in kv or 'integratedsecurity' in kv else 'mysql')
    return {'type': t, 'host': host, 'port': int(port) if port else DRIVERS[t]['port'], 'database': db,
            'user': kv.get('userid') or kv.get('uid') or kv.get('user') or kv.get('username') or '',
            'password': kv.get('password') or kv.get('pwd') or ''}


def save_conn(pid, data):
    cfg = _load()
    dbs = cfg.setdefault('db', {})
    if data.get('remove'):
        dbs.pop(pid, None)
        _save(cfg)
        return None
    if data.get('connstr'):
        data = {**parse_conn_string(data['connstr']), **{k: v for k, v in data.items() if k not in ('connstr',) and v}}
    old = dbs.get(pid) or {}
    new = {k: data.get(k, old.get(k)) for k in ('type', 'host', 'port', 'database', 'user')}
    new['password'] = data['password'] if data.get('password') else old.get('password', '')
    new['max_rows'] = int(data.get('max_rows') or old.get('max_rows') or 200)
    dbs[pid] = new
    _save(cfg)
    return public_conn(pid)


def _connect(c):
    t = c['type']
    if t == 'mysql':
        import pymysql
        return pymysql.connect(host=c['host'], port=int(c['port'] or 3306), user=c['user'], password=c['password'], database=c['database'],
                               connect_timeout=8, read_timeout=30, charset='utf8mb4')
    if t == 'sqlserver':
        try:
            import pymssql
            return pymssql.connect(server=c['host'], port=str(c['port'] or 1433), user=c['user'], password=c['password'], database=c['database'], login_timeout=8, timeout=30)
        except ImportError:
            pass
        try:
            import pyodbc
        except ImportError:
            import pytds
            return pytds.connect(server=c['host'], port=int(c['port'] or 1433), database=c['database'], user=c['user'], password=c['password'], login_timeout=8, timeout=30, autocommit=False)
        if True:
            drv = next((d for d in pyodbc.drivers() if 'SQL Server' in d), 'ODBC Driver 17 for SQL Server')
            return pyodbc.connect(f"DRIVER={{{drv}}};SERVER={c['host']},{c['port'] or 1433};DATABASE={c['database']};UID={c['user']};PWD={c['password']};TrustServerCertificate=yes", timeout=8)
    if t == 'postgres':
        try:
            import psycopg2 as pg
        except ImportError:
            try:
                import psycopg as pg
            except ImportError:
                import pg8000.dbapi as p8
                conn = p8.connect(host=c['host'], port=int(c['port'] or 5432), user=c['user'], password=c['password'], database=c['database'], timeout=8)
                conn.cursor().execute('SET SESSION CHARACTERISTICS AS TRANSACTION READ ONLY')
                return conn
        conn = pg.connect(host=c['host'], port=int(c['port'] or 5432), user=c['user'], password=c['password'], dbname=c['database'], connect_timeout=8)
        try:
            conn.set_session(readonly=True)
        except Exception:  # noqa: BLE001
            pass
        return conn
    if t == 'firebird':
        try:
            from firebird.driver import connect
            return connect(f"{c['host']}/{c['port'] or 3050}:{c['database']}", user=c['user'], password=c['password'])
        except ImportError:
            import fdb
            return fdb.connect(host=c['host'], port=int(c['port'] or 3050), database=c['database'], user=c['user'], password=c['password'])
    if t == 'sqlite':
        import sqlite3
        return sqlite3.connect(f"file:{c['database']}?mode=ro", uri=True, timeout=8)
    raise RuntimeError('Tipo de banco não suportado: ' + t)


def check_sql(sql):
    s = re.sub(r'--[^\n]*|/\*.*?\*/', ' ', sql, flags=re.S)
    s = re.sub(r"'(?:[^']|'')*'", "''", s).strip().rstrip(';').strip()
    if ';' in s:
        raise RuntimeError('Só uma instrução por vez.')
    if not ALLOWED_START.match(s):
        raise RuntimeError('Somente consultas de leitura (SELECT, WITH, SHOW, DESCRIBE, EXPLAIN).')
    bad = FORBIDDEN.search(s)
    if bad:
        raise RuntimeError(f'Palavra não permitida em modo leitura: {bad.group(0).upper()}')
    return sql.strip().rstrip(';')


def _val(v):
    if isinstance(v, (datetime.date, datetime.datetime, datetime.time)):
        return v.isoformat()
    if isinstance(v, decimal.Decimal):
        return float(v)
    if isinstance(v, (bytes, bytearray, memoryview)):
        b = bytes(v)
        return f'<{len(b)} bytes>' if len(b) > 32 else b.hex()
    return v


def run(pid, sql, max_rows=None):
    c = get_conn_cfg(pid)
    if not c:
        raise RuntimeError('Nenhuma conexão de banco configurada para este projeto.')
    sql = check_sql(sql)
    limit = min(int(max_rows or c.get('max_rows') or 200), 2000)
    t = time.time()
    conn = _connect(c)
    try:
        cur = conn.cursor()
        cur.execute(sql)
        cols = [d[0] for d in (cur.description or [])]
        rows = [[_val(v) for v in r] for r in (cur.fetchmany(limit + 1) if cols else [])]
        more = len(rows) > limit
        try:
            conn.rollback()
        except Exception:  # noqa: BLE001
            pass
    finally:
        conn.close()
    return {'columns': cols, 'rows': rows[:limit], 'truncated': more, 'ms': int((time.time() - t) * 1000)}


def q(c, name):
    return {'mysql': f'`{name}`', 'sqlserver': f'[{name}]', 'postgres': f'"{name}"', 'firebird': name.upper(), 'sqlite': f'"{name}"'}[c['type']]


def preview_sql(pid, table, n=50):
    c = get_conn_cfg(pid)
    if not c:
        raise RuntimeError('Nenhuma conexão configurada.')
    if not re.match(r'^[\w.$]+$', table):
        raise RuntimeError('Nome de tabela inválido.')
    t = q(c, table)
    return {'mysql': f'SELECT * FROM {t} LIMIT {n}', 'postgres': f'SELECT * FROM {t} LIMIT {n}', 'sqlite': f'SELECT * FROM {t} LIMIT {n}',
            'sqlserver': f'SELECT TOP {n} * FROM {t}', 'firebird': f'SELECT FIRST {n} * FROM {t}'}[c['type']]


def columns(pid, table):
    """Colunas reais da tabela no banco, para comparar com o mapeamento do código."""
    c = get_conn_cfg(pid)
    if not c:
        raise RuntimeError('Nenhuma conexão configurada.')
    if not re.match(r'^[\w.$]+$', table):
        raise RuntimeError('Nome de tabela inválido.')
    conn = _connect(c)
    try:
        cur = conn.cursor()
        tp = c['type']
        if tp in ('mysql', 'postgres', 'sqlserver'):
            ph = '%s' if tp != 'sqlserver' or 'pymssql' in type(conn).__module__ else '?'
            sch = 'AND table_schema = DATABASE()' if tp == 'mysql' else ''
            cur.execute(f"SELECT column_name, data_type, is_nullable, character_maximum_length FROM information_schema.columns WHERE table_name = {ph} {sch} ORDER BY ordinal_position", (table,))
            out = [{'name': r[0], 'type': r[1], 'nullable': str(r[2]).upper() == 'YES', 'length': r[3]} for r in cur.fetchall()]
        elif tp == 'firebird':
            cur.execute("SELECT TRIM(rf.RDB$FIELD_NAME), f.RDB$FIELD_TYPE, rf.RDB$NULL_FLAG, f.RDB$CHARACTER_LENGTH FROM RDB$RELATION_FIELDS rf JOIN RDB$FIELDS f ON f.RDB$FIELD_NAME = rf.RDB$FIELD_SOURCE WHERE rf.RDB$RELATION_NAME = ? ORDER BY rf.RDB$FIELD_POSITION", (table.upper(),))
            FB = {7: 'smallint', 8: 'integer', 10: 'float', 12: 'date', 13: 'time', 14: 'char', 16: 'bigint', 27: 'double', 35: 'timestamp', 37: 'varchar', 261: 'blob'}
            out = [{'name': r[0], 'type': FB.get(r[1], str(r[1])), 'nullable': not r[2], 'length': r[3]} for r in cur.fetchall()]
        else:
            cur.execute(f'PRAGMA table_info({q(c, table)})')
            out = [{'name': r[1], 'type': r[2], 'nullable': not r[3], 'length': None} for r in cur.fetchall()]
        try:
            conn.rollback()
        except Exception:  # noqa: BLE001
            pass
        return out
    finally:
        conn.close()


def test(pid):
    c = get_conn_cfg(pid)
    if not c:
        raise RuntimeError('Nenhuma conexão configurada.')
    t = time.time()
    conn = _connect(c)
    conn.close()
    return {'ok': True, 'ms': int((time.time() - t) * 1000)}


# ---------- conexões detectadas na pasta do projeto ----------
SKIP_DIRS = {'node_modules', 'bin', 'obj', '.git', '.vs', 'packages', 'dist', 'build', '__pycache__', '.cache'}
CONN_FILES = re.compile(r'^(appsettings[\w.\-]*\.json|web[\w.\-]*\.config|app[\w.\-]*\.config|[\w.\-]*\.ini|\.env[\w.\-]*|connectionstrings?\.\w+|database\.\w+)$', re.I)
CS_RE = re.compile(r'(?:(?:server|data\s*source|host|address)\s*=[^;"\'<>]+;[^"\'<>\r\n]*?(?:database|initial\s*catalog|dbname)\s*=[^"\'<>\r\n]+|(?:mysql|mariadb|postgres(?:ql)?|mssql|sqlserver|firebird)://[^\s"\'<>]+)', re.I)
INI_KEYS = {'host': ('host', 'server', 'servidor', 'hostname', 'ip'), 'port': ('port', 'porta'),
            'database': ('database', 'banco', 'db', 'dbname', 'base', 'catalog'),
            'user': ('user', 'usuario', 'username', 'uid', 'login', 'userid'),
            'password': ('password', 'senha', 'pwd', 'pass'), 'type': ('type', 'tipo', 'driver', 'provider', 'sgbd')}
SAFE_ENV = re.compile(r'dev|test|teste|homolog|hml|qa|stag|local|sandbox', re.I)
_DETECTED = {}


def _type_hint(text):
    t = text.lower()
    for k, ws in (('sqlserver', ('sqlserver', 'mssql', 'sql server')), ('postgres', ('postgres', 'npgsql')), ('firebird', ('firebird', '.fdb')), ('sqlite', ('sqlite',)), ('mysql', ('mysql', 'mariadb'))):
        if any(w in t for w in ws):
            return k
    return None


def _from_ini(text):
    out, sec, cur = [], 'geral', {}
    def flush():
        if cur.get('host') and cur.get('database'):
            out.append((sec, dict(cur)))
    for line in text.splitlines():
        line = line.strip()
        if not line or line[0] in ';#':
            continue
        m = re.match(r'^\[(.+)\]$', line)
        if m:
            flush(); sec, cur = m.group(1), {}
            continue
        if '=' in line:
            k, v = (x.strip().strip('"\'') for x in line.split('=', 1))
            kl = k.lower().replace('_', '').replace('-', '')
            for f, names in INI_KEYS.items():
                if kl in names or any(kl.endswith(n) for n in names if len(n) > 3):
                    cur.setdefault(f, v)
    flush()
    return out


def detect(root):
    """Procura connection strings nos arquivos de configuração do projeto. Nada sai da máquina."""
    found = {}
    if not root or not os.path.isdir(root):
        return []
    for dp, dns, fns in os.walk(root):
        dns[:] = [d for d in dns if d not in SKIP_DIRS]
        for fn in fns:
            if not CONN_FILES.match(fn) or 'token' in fn.lower():
                continue
            fp = os.path.join(dp, fn)
            try:
                if os.path.getsize(fp) > 512_000:
                    continue
                raw = open(fp, 'rb').read()
                text = raw.decode('utf-8-sig', errors='replace')
            except OSError:
                continue
            rel = os.path.relpath(fp, root).replace('\\', '/')
            cands = []
            for m in CS_RE.finditer(text):
                cs = m.group(0).rstrip('",\'')
                key = re.search(r'"?([\w.\-]+)"?\s*[:=]\s*"?[^"\n]*$', text[max(0, m.start() - 120):m.start()])
                label = key.group(1) if key else 'connection string'
                c = parse_conn_string(cs.replace('\\\\', '\\'))
                c['type'] = _type_hint(cs) or _type_hint(text[max(0, m.start() - 300):m.end() + 100]) or c['type']
                cands.append((label, c))
            if fn.lower().endswith('.ini') or fn.lower().startswith('.env'):
                for sec, d in _from_ini(text):
                    t = _type_hint(d.get('type', '')) or _type_hint(text) or ('firebird' if d['database'].lower().endswith('.fdb') else 'mysql')
                    port = d.get('port') if str(d.get('port', '')).isdigit() else DRIVERS[t]['port']
                    cands.append((sec, {'type': t, 'host': d['host'], 'port': int(port or 0), 'database': d['database'], 'user': d.get('user', ''), 'password': d.get('password', '')}))
            for label, c in cands:
                if not c.get('host') or not c.get('database') or '{' in c['host']:
                    continue
                cid = hashlib.sha1(f"{rel}|{label}|{c['host']}|{c['database']}|{c['user']}".encode()).hexdigest()[:12]
                found[cid] = {'id': cid, 'file': rel, 'label': label, **c,
                              'safe': bool(SAFE_ENV.search(label + ' ' + rel)), 'prod': bool(re.search(r'prod|produc', label + rel, re.I))}
    _DETECTED[root] = found
    return [public_detected(d) for d in sorted(found.values(), key=lambda d: (not d['safe'], d['prod'], d['file']))]


def public_detected(d):
    return {k: v for k, v in d.items() if k != 'password'} | {'has_password': bool(d.get('password'))}


def use_detected(pid, root, cid):
    d = (_DETECTED.get(root) or {}).get(cid)
    if not d:
        detect(root); d = (_DETECTED.get(root) or {}).get(cid)
    if not d:
        raise ValueError('Conexão detectada não encontrada; reabra o diálogo.')
    cfg = _load(); dbs = cfg.setdefault('db', {})
    dbs[pid] = {k: d[k] for k in ('type', 'host', 'port', 'database', 'user', 'password')} | {'max_rows': (dbs.get(pid) or {}).get('max_rows', 200), 'source': f"{d['file']} [{d['label']}]"}
    _save(cfg)
    return public_conn(pid)


def auto_connect(pid, root):
    """Ao abrir um projeto sem conexão, liga sozinho na conexão de desenvolvimento/teste se houver só uma candidata segura."""
    if get_conn_cfg(pid):
        return public_conn(pid)
    safe = [d for d in detect(root) if d['safe'] and not d['prod']]
    if len(safe) == 1 or (safe and len({(d['host'], d['database']) for d in safe}) == 1):
        return use_detected(pid, root, safe[0]['id'])
    return None
