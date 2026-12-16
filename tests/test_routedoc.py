"""Testes automáticos do RouteDoc. Rode com: python -m unittest discover -s tests -v"""
import http.server
import io
import json
import os
import shutil
import socketserver
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RAIZ)

from adapters import csharp, openapi  # noqa: E402
import ai  # noqa: E402
import routedoc  # noqa: E402
import runner  # noqa: E402
import snaps  # noqa: E402

EXEMPLO = os.path.join(RAIZ, 'exemplo')


def servidor(handler_cls):
    """Sobe um servidor HTTP numa porta livre e devolve (srv, url)."""
    srv = socketserver.ThreadingTCPServer(('127.0.0.1', 0), handler_cls)
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f'http://127.0.0.1:{srv.server_address[1]}'


class AnaliseCSharp(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = csharp.scan(EXEMPLO)
        cls.rotas = {r['id'].split('#')[0]: r for r in cls.d['routes']}

    def test_conta_rotas_tabelas_tipos(self):
        self.assertEqual(len(self.d['routes']), 41)
        self.assertEqual(len(self.d['tables']), 9)
        self.assertGreaterEqual(len(self.d['types']), 18)

    def test_rota_com_chaves_no_atributo(self):
        # regressão: [HttpGet("{id}")] fazia a rota sumir
        self.assertIn('GET /api/v1/pedidos/{id}', self.rotas)
        self.assertIn('DELETE /api/v1/produtos/{id}', self.rotas)

    def test_fluxo_ate_as_tabelas(self):
        r = self.rotas['GET /api/v1/pedidos/{id}']
        self.assertEqual(r['tableOps'].get('pedidos'), 'R')
        self.assertIn('clientes', r['tableOps'])
        classes = [s['class'] for s in r['flow']]
        self.assertIn('PedidoAppService', classes)
        self.assertIn('PedidoRepository', classes)

    def test_gravacao_detectada(self):
        r = self.rotas['POST /api/v1/pedidos']
        self.assertTrue(any(v == 'W' for v in r['tableOps'].values()) or any(t['writes'] for t in self.d['tables'].values()))

    def test_problemas_esperados(self):
        regras = {i['rule'] for r in self.d['routes'] for i in r['issues']}
        for esperado in ('sql-injection', 'n-plus-one', 'empty-catch', 'public-write', 'missing-return', 'no-modelstate'):
            self.assertIn(esperado, regras)

    def test_sem_falso_positivo_em_rota_simples(self):
        r = self.rotas['GET /api/v1/categorias']
        self.assertFalse([i for i in r['issues'] if i['severity'] == 'alta'])


class LeituraDoCodigo(unittest.TestCase):
    def test_chaves_dentro_de_texto_nao_contam(self):
        for txt, fim in (('{ a("}"); { } }x', 14), ('{ "\\"}" }', 8), ('{ "aberta', 8), ('{ { }', 4)):
            self.assertEqual(csharp.match_brace(txt, 0), fim, txt)
        self.assertEqual(csharp.match_brace('(a, ")", (b))c', 0, '(', ')'), 12)

    def test_comentarios_somem_e_textos_ficam(self):
        src = 'a = 1 / 2; // fim }\nb = "http://x"; /* { \n */ c = \'"\'; d = @"c:\\"; e = $"{f}//";'
        out = csharp.strip_comments(src)
        self.assertEqual(len(out), len(src))
        self.assertNotIn('fim', out)
        self.assertNotIn('/*', out)
        for parte in ('1 / 2', '"http://x"', '\'"\'', '@"c:\\"', '$"{f}//"'):
            self.assertIn(parte, out)
        self.assertEqual(out.count('\n'), 2)


class AnaliseOpenAPI(unittest.TestCase):
    def test_le_spec_local(self):
        spec = {'openapi': '3.0.0', 'info': {'title': 'Mini', 'version': '1'},
                'paths': {'/itens/{id}': {'get': {'summary': 'Busca item', 'parameters': [{'name': 'id', 'in': 'path', 'required': True, 'schema': {'type': 'integer'}}],
                                                   'responses': {'200': {'description': 'ok', 'content': {'application/json': {'schema': {'$ref': '#/components/schemas/Item'}}}}}}}},
                'components': {'schemas': {'Item': {'type': 'object', 'properties': {'id': {'type': 'integer'}, 'nome': {'type': 'string'}}}}}}
        with tempfile.TemporaryDirectory() as d:
            arq = os.path.join(d, 'openapi.json')
            with open(arq, 'w', encoding='utf-8') as f:
                json.dump(spec, f)
            self.assertEqual(routedoc.detect_folder(d), 'openapi-file:' + arq)
            res = openapi.scan(arq, spec)
        self.assertEqual(len(res['routes']), 1)
        r = res['routes'][0]
        self.assertEqual((r['method'], r['path']), ('GET', '/itens/{id}'))
        self.assertIn('Item', res['types'])


class Snapshots(unittest.TestCase):
    def test_compacta_rotas(self):
        c = snaps.compact(csharp.scan(EXEMPLO))
        self.assertEqual(len(c['routes']), 41)
        self.assertIn('GET /api/v1/pedidos/{id}#PedidosController.Obter', c['routes'])


class ApiMock(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, obj):
        raw = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        if self.path == '/itens':
            return self._send(200, [{'id': 1, 'nome': 'a'}])
        if self.path == '/itens/7':
            if self.headers.get('Authorization') != 'Bearer abc':
                return self._send(401, {'erro': 'sem token'})
            return self._send(200, {'id': 7, 'nome': 'b'})
        return self._send(404, {'erro': 'não existe'})

    def do_POST(self):
        return self._send(201, {'data': {'id': 7}})


def passo(method, rota, status='2xx', **kw):
    return {'request': {'method': method, 'path_template': rota, 'path': kw.get('path', {}), 'query': [],
                        'headers': kw.get('headers', {}), 'body': kw.get('body')},
            'expect': {'status': status, 'maxMs': kw.get('maxMs', 0), 'has': kw.get('has', []), 'schema': True},
            'captures': kw.get('captures', []), 'responseProps': kw.get('props', [])}


class ExecutorCI(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv, cls.url = servidor(ApiMock)

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()

    def roteiro(self, *passos):
        return {'format': 'routedoc-suite/1', 'name': 'teste', 'vars': {'baseUrl': self.url, 'token': ''}, 'steps': list(passos)}

    def test_status_esperado(self):
        self.assertTrue(runner.status_ok('2xx', 201))
        self.assertTrue(runner.status_ok('200, 404', 404))
        self.assertFalse(runner.status_ok('2xx', 500))

    def test_passa_falha_e_pula(self):
        s = self.roteiro(passo('GET', '/itens', has=['0.nome'], props=['id', 'nome']),
                         passo('GET', '/nada', status='200'),
                         passo('POST', '/itens', status='201'))
        res = runner.Runner(s, out=io.StringIO()).run()
        self.assertEqual([r['state'] for r in res], ['pass', 'fail', 'skip'])

    def test_captura_encadeia_passos(self):
        s = self.roteiro(passo('POST', '/itens', status='201', body='{"nome":"b"}', captures=[{'p': 'data.id', 'v': 'novoId'}]),
                         passo('GET', '/itens/{id}', path={'id': '{{novoId}}'}, headers={'Authorization': 'Bearer {{token}}'}))
        res = runner.Runner(s, {'token': 'abc'}, allow_writes=True, out=io.StringIO()).run()
        self.assertEqual([r['state'] for r in res], ['pass', 'pass'])
        self.assertTrue(res[1]['req']['url'].endswith('/itens/7'))

    def test_variavel_de_ambiente(self):
        os.environ['RD_TOKEN'] = 'abc'
        try:
            s = self.roteiro(passo('GET', '/itens/{id}', path={'id': '7'}, headers={'Authorization': 'Bearer {{token}}'}))
            res = runner.Runner(s, out=io.StringIO()).run()
        finally:
            del os.environ['RD_TOKEN']
        self.assertEqual(res[0]['state'], 'pass')

    def test_junit_valido(self):
        s = self.roteiro(passo('GET', '/itens'), passo('GET', '/nada', status='200'), passo('DELETE', '/itens/{id}'))
        res = runner.Runner(s, out=io.StringIO()).run()
        root = ET.fromstring(runner.junit(s, res))
        ts = root.find('testsuite')
        self.assertEqual((ts.get('tests'), ts.get('failures'), ts.get('skipped')), ('3', '1', '1'))

    def test_codigo_de_saida(self):
        with tempfile.TemporaryDirectory() as d:
            ok, ruim = os.path.join(d, 'ok.json'), os.path.join(d, 'ruim.json')
            for arq, rot in ((ok, self.roteiro(passo('GET', '/itens'))), (ruim, self.roteiro(passo('GET', '/nada', status='200')))):
                with open(arq, 'w', encoding='utf-8') as f:
                    json.dump(rot, f)
            xml = os.path.join(d, 'r.xml')
            saida = sys.stdout
            sys.stdout = io.StringIO()
            try:
                self.assertEqual(runner.main([ok, '--junit', xml]), 0)
                self.assertEqual(runner.main([ruim]), 1)
                self.assertEqual(runner.main([os.path.join(d, 'naoexiste.json')]), 2)
            finally:
                sys.stdout = saida
            self.assertTrue(os.path.exists(xml))


SPEC = {'openapi': '3.0.1', 'info': {'title': 'Loja', 'version': 'v1'}, 'paths': {
    '/itens': {'get': {'tags': ['Itens'], 'summary': 'Lista os itens', 'responses': {'200': {'description': 'ok', 'content': {
        'application/json': {'schema': {'$ref': '#/components/schemas/Pagina'}}}}}}}},
    'components': {'schemas': {
        'Pagina': {'type': 'object', 'properties': {'itens': {'type': 'array', 'items': {'$ref': '#/components/schemas/Item'}}}},
        'Item': {'type': 'object', 'properties': {'id': {'type': 'integer'}, 'nome': {'type': 'string'}}}}}}


class SwaggerMock(http.server.BaseHTTPRequestHandler):
    """Páginas de Swagger fictícias: uma com vários documentos, uma sem nenhum, uma com login e uma API de IA."""
    fora_do_ar = False
    downloads = 0

    def log_message(self, *a):
        pass

    def responde(self, code, texto, tipo='application/json', **headers):
        b = texto if isinstance(texto, bytes) else texto.encode()
        self.send_response(code)
        self.send_header('Content-Type', tipo)
        self.send_header('Content-Length', str(len(b)))
        for k, v in headers.items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        p = self.path
        if SwaggerMock.fora_do_ar:
            return self.responde(503, 'fora do ar', 'text/plain')
        if p == '/swagger/index.html':
            return self.responde(200, '<html><div id="swagger-ui"></div><script src="./index.js"></script></html>', 'text/html')
        if p == '/swagger/index.js':
            urls = {'urls': [{'url': '/swagger/loja/swagger.json', 'name': 'Loja'}, {'url': '/swagger/admin/swagger.json', 'name': 'Admin'}]}
            return self.responde(200, "var configObject = JSON.parse('" + json.dumps(urls) + "');", 'text/javascript')
        if p in ('/swagger/loja/swagger.json', '/swagger/admin/swagger.json'):
            if self.headers.get('If-None-Match') == '"1"':
                return self.responde(304, '')
            SwaggerMock.downloads += 1
            return self.responde(200, json.dumps(SPEC), ETag='"1"')
        if p == '/fechado/swagger.json':
            return self.responde(401, '')
        if p == '/v1/models':
            if self.headers.get('Authorization') != 'Bearer chave-de-teste':
                return self.responde(401, '{"error": {"message": "invalid api key"}}')
            return self.responde(200, '{"data": [{"id": "modelo-a"}, {"id": "modelo-b"}]}')
        self.responde(404, '{}')


class LeituraOnline(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv, cls.url = servidor(SwaggerMock)

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()

    def setUp(self):
        SwaggerMock.fora_do_ar, SwaggerMock.downloads = False, 0
        self.tmp = tempfile.TemporaryDirectory()
        self.antes = routedoc.SPEC_CACHE, snaps.BASE, routedoc.URL_TTL
        routedoc.SPEC_CACHE = os.path.join(self.tmp.name, 'online')
        snaps.BASE = self.tmp.name

    def tearDown(self):
        routedoc.SPEC_CACHE, snaps.BASE, routedoc.URL_TTL = self.antes
        self.tmp.cleanup()

    def test_pagina_com_varios_documentos(self):
        docs = openapi.discover(self.url + '/swagger/index.html')
        self.assertEqual([d['name'] for d in docs], ['Loja', 'Admin'])
        self.assertEqual(docs[0]['url'], self.url + '/swagger/loja/swagger.json')

    def test_erros_explicados(self):
        class SiteComum(SwaggerMock):
            def do_GET(self):
                self.responde(*((200, '<html>site comum</html>', 'text/html') if self.path == '/' else (404, '')))
        sem, url = servidor(SiteComum)
        self.addCleanup(sem.server_close)
        self.addCleanup(sem.shutdown)
        with self.assertRaisesRegex(openapi.SpecError, 'não achei o documento'):
            openapi.discover(url)
        with self.assertRaisesRegex(openapi.SpecError, '(?i)login'):
            openapi.discover(self.url + '/fechado/swagger.json')

    def test_le_de_novo_so_se_mudou(self):
        routedoc.URL_TTL = 0
        p = routedoc.Project('t1', 'Loja', self.url + '/swagger/loja/swagger.json')
        v = p.get()['version']
        self.assertEqual(p.get()['version'], v)
        self.assertEqual(SwaggerMock.downloads, 1)

    def test_abre_pela_copia_e_confere_depois(self):
        fonte = self.url + '/swagger/loja/swagger.json'
        routedoc.Project('t3', 'Loja', fonte).get()
        p = routedoc.Project('t3', 'Loja', fonte)
        antes = SwaggerMock.downloads
        p.open_copy()
        self.assertEqual((len(p.data['routes']), SwaggerMock.downloads), (1, antes))
        self.assertTrue(p.status()['copyAt'])
        v = p.version
        p._refresh()
        self.assertEqual((p.version, p.status()['copyAt']), (v, None))
        self.assertTrue(p.status()['checkedAt'])

    def test_fora_do_ar_usa_a_copia_salva(self):
        fonte = self.url + '/swagger/loja/swagger.json'
        routedoc.Project('t2', 'Loja', fonte).get()
        SwaggerMock.fora_do_ar = True
        p = routedoc.Project('t2', 'Loja', fonte)
        self.assertEqual(len(p.get()['routes']), 1)
        self.assertTrue(p.offline)


class DocumentoSwagger(unittest.TestCase):
    def test_aceita_bom_e_utf16(self):
        txt = json.dumps(SPEC)
        for enc in ('utf-8-sig', 'utf-16'):
            self.assertIn('/itens', openapi.parse_spec(openapi.decode(txt.encode(enc)))['paths'])

    def test_recusa_com_explicacao(self):
        for texto, motivo in (('', 'vazio'), ('<html></html>', 'HTML'), ('openapi: 3.0.0\npaths: {}', 'YAML'),
                              (json.dumps(SPEC)[:-20], 'incompleto'), ('{"a": 1}', 'não parece')):
            with self.assertRaisesRegex(openapi.SpecError, motivo):
                openapi.parse_spec(texto)

    def test_versao_leve_mantem_o_essencial(self):
        r = openapi.scan('http://loja.test/swagger.json', SPEC)['routes'][0]
        leve = openapi.slim_route(r)
        self.assertTrue(leve['slim'])
        self.assertEqual((leve['id'], leve['summary']), (r['id'], r['summary']))
        self.assertLess(len(json.dumps(leve)), len(json.dumps(r)))


class MudancaNoCodigo(unittest.TestCase):
    def test_percebe_arquivo_alterado_sem_percorrer_sempre(self):
        with tempfile.TemporaryDirectory() as tmp:
            antes, snaps.BASE = snaps.BASE, os.path.join(tmp, 'cache')
            self.addCleanup(setattr, snaps, 'BASE', antes)
            pasta = os.path.join(tmp, 'api')
            shutil.copytree(EXEMPLO, pasta)
            p = routedoc.Project('m1', 'Loja', pasta)
            n = len(p.get()['routes'])
            arq = next(os.path.join(d, 'ProdutosController.cs') for d, _, fs in os.walk(pasta) if 'ProdutosController.cs' in fs)
            os.remove(arq)
            self.assertEqual(len(p.get(wait=False)['routes']), n)  # ainda não é hora de olhar a pasta
            p.next_look = 0
            self.assertLess(len(p.get(wait=False)['routes']), n)


class ConfiguracaoIA(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv, cls.url = servidor(SwaggerMock)

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.antes = ai.CFG_PATH
        ai.CFG_PATH = os.path.join(self.tmp.name, 'cfg.json')

    def tearDown(self):
        ai.CFG_PATH = self.antes
        self.tmp.cleanup()

    def cfg(self, preset, **kw):
        return {'preset': preset, 'provider': 'openai', 'base_url': self.url + '/v1', 'model': 'modelo-a', 'api_key': '', **kw}

    def test_chave_fica_so_no_provedor_dela(self):
        ai.save_cfg(self.cfg('groq', api_key='chave-de-teste'))
        ai.save_cfg(self.cfg('gemini'))
        pub = ai.public_cfg()
        self.assertEqual(pub['keys'], ['groq'])
        self.assertNotIn('chave-de-teste', json.dumps(pub))

    def test_testar_conexao(self):
        r = ai.test_cfg(self.cfg('groq', api_key='errada'))
        self.assertFalse(r['ok'])
        self.assertIn('recusada', r['error'])
        r = ai.test_cfg(self.cfg('groq', api_key='chave-de-teste', model='nao-existe'))
        self.assertFalse(r['ok'])
        self.assertEqual(r['models'], ['modelo-a', 'modelo-b'])


class ProtecaoDoServidor(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        routedoc.PROJECTS_PATH = os.path.join(cls.tmp.name, 'projects.json')
        cls.srv, cls.url = servidor(routedoc.make_handler(routedoc.Registry()))

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()
        cls.tmp.cleanup()

    def pedir(self, path, method='GET', headers=None, body=None):
        r = urllib.request.Request(self.url + path, data=body, method=method, headers=headers or {})
        try:
            with urllib.request.urlopen(r, timeout=10) as resp:
                return resp.status
        except urllib.error.HTTPError as e:
            e.close()
            return e.code

    def test_uso_normal(self):
        self.assertEqual(self.pedir('/api/projects'), 200)

    def test_host_estranho(self):
        self.assertEqual(self.pedir('/api/fs', headers={'Host': 'evil.com'}), 403)

    def test_origem_externa(self):
        self.assertEqual(self.pedir('/api/projects/rescan', 'POST', {'Origin': 'https://evil.com', 'Content-Type': 'application/json'}, b'{}'), 403)

    def test_post_sem_json(self):
        self.assertEqual(self.pedir('/api/projects/rescan', 'POST', {'Content-Type': 'text/plain'}, b'{}'), 415)

    def test_json_invalido(self):
        self.assertEqual(self.pedir('/api/suites', 'POST', {'Content-Type': 'application/json'}, b'{x'), 400)


if __name__ == '__main__':
    unittest.main()
