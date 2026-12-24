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
        self.assertEqual(len(self.d['routes']), 44)
        self.assertEqual(len(self.d['tables']), 10)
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

    def test_exemplo_tem_minimal_api_com_dbcontext(self):
        r = self.rotas['POST /api/v1/estoque/entradas']
        self.assertEqual(r['tableOps'], {'produtos': 'W', 'movimentos_estoque': 'W'})
        self.assertFalse(r['public'])
        self.assertEqual(self.rotas['GET /api/v1/estoque/movimentos']['tableOps'], {'produtos': 'R', 'movimentos_estoque': 'R'})
        self.assertEqual([c['column'] for c in self.d['tables']['movimentos_estoque']['columns']],
                         ['Id', 'produto_id', 'Quantidade', 'Motivo', 'criado_em'])

    def test_sem_falso_positivo_em_rota_simples(self):
        r = self.rotas['GET /api/v1/categorias']
        self.assertFalse([i for i in r['issues'] if i['severity'] == 'alta'])


MINIMAL = {
    'Program.cs': """
var builder = WebApplication.CreateBuilder(args);
builder.Services.AddMediatR(cfg => cfg.RegisterServicesFromAssembly(typeof(Program).Assembly));
builder.Services.AddScoped<IEstoqueService, EstoqueService>();
var app = builder.Build();
const string Base = "/api";
app.MapGet("/", () => "ok, {tudo}");
// app.MapGet("/comentada", () => 1);
var v1 = app.MapGroup($"{Base}/v1").RequireAuthorization();
v1.MapPedidos();
var estoque = v1.MapGroup("estoque").WithTags("Estoque");
estoque.MapGet("/{produtoId:int}", async (int produtoId, int? minimo, Situacao? situacao, IEstoqueService service, CancellationToken ct) =>
{
    var saldo = await service.Saldo(produtoId);
    if (saldo == null) return Results.NotFound();
    return Results.Ok(saldo);
}).WithName("ObterSaldo").WithSummary("Saldo de um produto").Produces<SaldoDto>();
app.MapPost("/login", Entrar).AllowAnonymous();
app.MapMethods("/ping", new[] { "GET", "POST" }, () => Results.Ok());
app.Run();

static async Task<Results<Ok<TokenDto>, UnauthorizedHttpResult>> Entrar(LoginDto dados, ISender sender)
{
    return TypedResults.Ok(new TokenDto("x"));
}
public enum Situacao { Ativo, Inativo }
public record LoginDto(string Usuario, [property: JsonPropertyName("password")] string Senha);
public record TokenDto(string Token);
""",
    'PedidosEndpoints.cs': """
namespace Loja.Api;
public static class PedidosEndpoints
{
    public static IEndpointRouteBuilder MapPedidos(this IEndpointRouteBuilder rotas)
    {
        var g = rotas.MapGroup("/pedidos");
        g.MapPost("", async (CriarPedidoCommand comando, IMediator mediator) => Results.Ok(await mediator.Send(comando)));
        g.MapGet("/{id}", Obter);
        g.MapDelete("/{id}", (Guid id, ISender sender) => sender.Send(new ExcluirPedido.Command(id)));
        g.MapPut("/{id}/cancelar", (Guid id, ISender sender) => sender.Send(new CancelarPedido.Command(id)));
        return rotas;
    }
    static async Task<IResult> Obter(Guid id, [FromServices] ISender sender)
    {
        var consulta = new ObterPedidoQuery(id);
        return Results.Ok(await sender.Send(consulta));
    }
}
""",
    'Pedidos.cs': """
namespace Loja.Application;
public record CriarPedidoCommand(Guid ClienteId, List<ItemDto> Itens) : IRequest<Guid>;
public record ItemDto(int ProdutoId, decimal Quantidade);
public class CriarPedidoCommandHandler(IPedidoRepository repo, IPublisher bus) : IRequestHandler<CriarPedidoCommand, Guid>
{
    public async Task<Guid> Handle(CriarPedidoCommand request, CancellationToken ct)
    {
        await repo.Salvar(new Pedido());
        await bus.Publish(new PedidoCriadoEvent(Guid.NewGuid()), ct);
        return Guid.NewGuid();
    }
}
public record PedidoCriadoEvent(Guid Id) : INotification;
public class AvisarCliente : INotificationHandler<PedidoCriadoEvent>
{
    public Task Handle(PedidoCriadoEvent e, CancellationToken ct) { return Task.CompletedTask; }
}
public class BaixarEstoque : INotificationHandler<PedidoCriadoEvent>
{
    public Task Handle(PedidoCriadoEvent e, CancellationToken ct) { return Task.CompletedTask; }
}
public record ObterPedidoQuery(Guid Id) : IRequest<Pedido>;
public class ObterPedidoQueryHandler : IRequestHandler<ObterPedidoQuery, Pedido>
{
    private readonly IPedidoRepository _repo;
    public Task<Pedido> Handle(ObterPedidoQuery request, CancellationToken ct) => _repo.Obter(request.Id);
}
public interface IPedidoRepository { }
public class PedidoRepository : Repositorio<Pedido>, IPedidoRepository
{
    public async Task Salvar(Pedido p) { await Gravar(p); }
    public async Task<Pedido> Obter(Guid id) { return await Ler(id); }
}
[Table("pedidos")]
public class Pedido { public Guid Id { get; set; } }
""",
    'ExcluirPedido.cs': """
public static class ExcluirPedido
{
    public record Command(Guid Id) : IRequest;
    public class Handler : IRequestHandler<Command> { public Task Handle(Command c, CancellationToken ct) { return Excluir(c); } }
}
""",
    'CancelarPedido.cs': """
public static class CancelarPedido
{
    public record Command(Guid Id) : IRequest;
    public class Handler : IRequestHandler<Command> { public Task Handle(Command c, CancellationToken ct) { return Cancelar(c); } }
}
""",
    'Estoque.cs': """
public interface IEstoqueService { Task<SaldoDto> Saldo(int id); }
public class EstoqueService : IEstoqueService
{
    public async Task<SaldoDto> Saldo(int id) { return await Consultar("SELECT saldo FROM estoque WHERE id = @id"); }
}
public class SaldoDto { public decimal Saldo { get; set; } }
""",
}


class MinimalApiEMediatR(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        for nome, texto in MINIMAL.items():
            with open(os.path.join(cls.tmp, nome), 'w', encoding='utf-8') as f:
                f.write(texto)
        cls.d = csharp.scan(cls.tmp)
        cls.rotas = {r['id'].split('#')[0]: r for r in cls.d['routes']}

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp)

    def classes(self, rota):
        return [s['class'] for s in self.rotas[rota]['flow']]

    def test_acha_as_rotas_com_prefixo_dos_grupos(self):
        self.assertEqual(sorted(self.rotas), sorted([
            'GET /', 'GET /api/v1/estoque/{produtoId}', 'POST /login', 'GET /ping', 'POST /ping', 'POST /api/v1/pedidos',
            'GET /api/v1/pedidos/{id}', 'DELETE /api/v1/pedidos/{id}', 'PUT /api/v1/pedidos/{id}/cancelar']))

    def test_parametros_resumo_e_resposta(self):
        r = self.rotas['GET /api/v1/estoque/{produtoId}']
        self.assertEqual([p['name'] for p in r['pathParams']], ['produtoId'])
        self.assertEqual([(p['name'], p['required']) for p in r['queryParams']], [('minimo', False), ('situacao', False)])
        self.assertIsNone(r['body'])
        self.assertEqual((r['action'], r['summary'], r['controller']), ('ObterSaldo', 'Saldo de um produto', 'Estoque'))
        self.assertEqual(r['response']['type'], 'SaldoDto')
        self.assertEqual(r['flow'][0]['statuses'], [200, 404])
        self.assertEqual(r['tableOps'], {'estoque': 'R'})
        linha = MINIMAL['Program.cs'].split('\n').index(next(x for x in MINIMAL['Program.cs'].split('\n') if 'produtoId:int' in x)) + 1
        self.assertEqual(r['line'], linha)

    def test_funcao_solta_e_record_posicional(self):
        r = self.rotas['POST /login']
        self.assertEqual(r['body']['example'], {'usuario': 'string', 'password': 'string'})
        self.assertEqual(r['response']['type'], 'TokenDto')

    def test_rota_aberta_ou_protegida(self):
        self.assertTrue(self.rotas['POST /login']['public'])
        self.assertTrue(self.rotas['GET /']['public'])
        self.assertFalse(self.rotas['POST /api/v1/pedidos']['public'])

    def test_comando_ligado_ao_handler_sem_registro_explicito(self):
        self.assertEqual(self.classes('POST /api/v1/pedidos'),
                         ['PedidosEndpoints', 'CriarPedidoCommandHandler', 'PedidoRepository', 'AvisarCliente', 'BaixarEstoque'])
        self.assertEqual(self.rotas['POST /api/v1/pedidos']['tableOps'], {'pedidos': 'W'})
        self.assertEqual(self.rotas['POST /api/v1/pedidos']['body']['type'], 'CriarPedidoCommand')

    def test_consulta_nao_conta_como_gravacao(self):
        r = self.rotas['GET /api/v1/pedidos/{id}']
        self.assertEqual(self.classes('GET /api/v1/pedidos/{id}'), ['PedidosEndpoints', 'ObterPedidoQueryHandler', 'PedidoRepository'])
        self.assertTrue(r['flow'][1]['query'])
        self.assertEqual(r['tableOps'], {'pedidos': 'R'})

    def test_comandos_de_mesmo_nome_nao_se_misturam(self):
        self.assertEqual(self.classes('DELETE /api/v1/pedidos/{id}')[1:], ['ExcluirPedido.Handler'])
        self.assertEqual(self.classes('PUT /api/v1/pedidos/{id}/cancelar')[1:], ['CancelarPedido.Handler'])


class MinimalApiCasosDificeis(unittest.TestCase):
    def ler(self, program, outros=''):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp)
        for nome, texto in (('Program.cs', 'var app = builder.Build();\n' + program), ('Outros.cs', outros)):
            with open(os.path.join(tmp, nome), 'w', encoding='utf-8') as f:
                f.write(texto)
        return {r['id'].split('#')[0]: r for r in csharp.scan(tmp)['routes']}

    def test_variaveis_da_rota(self):
        r = self.ler("""
app.MapGet("/a/{cod:regex(^\\\\d{{3}}$)}", (string cod) => 1);
app.MapGet("/b/{*resto}", (string resto) => 1);
app.MapGet("/c/{id:int?}", (int? id) => 1);""")
        self.assertEqual(list(r), ['GET /a/{cod}', 'GET /b/{resto}', 'GET /c/{id}'])
        self.assertTrue(all(len(x['pathParams']) == 1 for x in r.values()))

    def test_constante_feita_de_outra(self):
        r = self.ler('app.MapGet(Rotas.Todos, () => 1);',
                     'public static class Rotas { public const string Base = "/api/t"; public const string Todos = Base + "/todos"; }')
        self.assertEqual(list(r), ['GET /api/t/todos'])

    def test_comando_com_with_e_corpo_dicionario(self):
        r = self.ler("""
app.MapPost("/a", async (ISender s, CriarCommand c) => await s.Send(c with { Id = 2 }));
app.MapPut("/b", (Dictionary<string, int> dados) => 1);""", """
public record CriarCommand(int Id) : IRequest;
public class Criar : IRequestHandler<CriarCommand> { public Task Handle(CriarCommand c, CancellationToken t) { return X(); } }""")
        self.assertEqual([s['class'] for s in r['POST /a']['flow']], ['Program', 'Criar'])
        self.assertEqual(r['PUT /b']['body']['type'], 'Dictionary<string, int>')

    def test_rota_na_raiz_fica_no_grupo_do_projeto(self):
        r = self.ler('app.MapGet("/", () => "ok");\napp.MapGet("/ping", () => "pong");')
        self.assertEqual(r['GET /']['controller'], os.path.basename(os.path.dirname(r['GET /']['abspath'])))  # nome da pasta, não 'Program'
        self.assertEqual(r['GET /ping']['controller'], 'ping')

    def test_codigo_incompleto_nao_derruba(self):
        for texto in ('app.MapGet(', 'app.MapGet("/x", (int id =>', 'app.MapGroup("/x").MapGet("/y"'):
            self.ler(texto)


def ler_projeto(caso, **arquivos):
    """Analisa um projeto escrito no próprio teste: ler_projeto(self, Program='...', Pedidos='...')."""
    tmp = tempfile.mkdtemp()
    caso.addCleanup(shutil.rmtree, tmp)
    for nome, texto in arquivos.items():
        with open(os.path.join(tmp, nome + '.cs'), 'w', encoding='utf-8') as f:
            f.write(texto)
    d = csharp.scan(tmp)
    return d, {r['id'].split('#')[0]: r for r in d['routes']}


BANCO = """
public class LojaContext : IdentityDbContext<Usuario>
{
    public DbSet<Pedido> Pedidos { get; set; }
    public DbSet<Cliente> Clientes => Set<Cliente>();
    protected override void OnModelCreating(ModelBuilder modelBuilder) { modelBuilder.Entity<Cliente>().ToTable("tb_cliente", "vendas"); }
}
public class PedidoConfig : IEntityTypeConfiguration<Pedido>
{
    public void Configure(EntityTypeBuilder<Pedido> b) { b.ToTable("tb_pedido"); b.Property(x => x.Total).HasColumnName("vl_total").HasPrecision(10, 2); }
}
public class Base { public int Id { get; set; } }
public class Pedido : Base { public decimal Total { get; set; } public Cliente Cliente { get; set; } public List<Item> Itens { get; set; } public void Cancelar() { } }
public class Cliente : Base { public string Nome { get; set; } }
public class Item : Base { public Produto Produto { get; set; } }
[Table("produtos")] public class Produto : Base { }
"""


class DbContextDireto(unittest.TestCase):
    def tabelas(self, corpo, params='', banco=BANCO):
        d, rotas = ler_projeto(self, Banco=banco, Program='var app = builder.Build();\napp.MapPost("/x", async (LojaContext db' + params + ') => {' + corpo + '});')
        self.d = d
        return rotas['POST /x']['tableOps']

    def test_leitura_e_gravacao(self):
        for corpo, esperado in (
                ('return await db.Pedidos.ToListAsync();', {'tb_pedido': 'R'}),
                ('db.Pedidos.Add(new Pedido());', {'tb_pedido': 'W'}),
                ('await db.Pedidos.Where(x => x.Id == 1).ExecuteDeleteAsync();', {'tb_pedido': 'W'}),
                ('return await db.Set<Cliente>().FindAsync(1);', {'tb_cliente': 'R'}),
                ('return from p in db.Pedidos join c in db.Clientes on p.Id equals c.Id select p;', {'tb_pedido': 'R', 'tb_cliente': 'R'}),
                ('return db.Pedidos.Include(x => x.Cliente).Include(x => x.Itens).ThenInclude(i => i.Produto).ToList();',
                 {'tb_pedido': 'R', 'tb_cliente': 'R', 'Item': 'R', 'produtos': 'R'}),
                ('var s = "db.Pedidos.Add(x)"; return s;', {})):
            self.assertEqual(self.tabelas(corpo), esperado, corpo)

    def test_gravacao_pelo_proprio_contexto(self):
        self.assertEqual(self.tabelas('var c = new Cliente(); db.Add(c); await db.SaveChangesAsync();'), {'tb_cliente': 'W'})
        self.assertEqual(self.tabelas('db.Remove(p);', ', Pedido p'), {'tb_pedido': 'W'})
        self.assertEqual(self.tabelas('db.Entry(p).State = EntityState.Modified;', ', Pedido p'), {'tb_pedido': 'W'})

    def test_entidade_carregada_alterada_e_salva(self):
        busca = 'var p = await db.Pedidos.FirstAsync(x => x.Id == 1); '
        self.assertEqual(self.tabelas(busca + 'p.Total = 2; await db.SaveChangesAsync();'), {'tb_pedido': 'W'})
        self.assertEqual(self.tabelas(busca + 'p.Cancelar(); await db.SaveChangesAsync();'), {'tb_pedido': 'W'})
        self.assertEqual(self.tabelas(busca + 'if (p.Total == 2) return 1; await db.SaveChangesAsync();'), {'tb_pedido': 'R'})
        self.assertEqual(self.tabelas(busca + 'p.Total = 2;'), {'tb_pedido': 'R'})  # sem SaveChanges, nada é gravado

    def test_tabela_e_colunas_do_modelo(self):
        self.tabelas('return 1;')
        self.assertEqual([(c['column'], c['key']) for c in self.d['tables']['tb_pedido']['columns']], [('Id', True), ('vl_total', False)])

    def test_nomes_em_snake_case(self):
        banco = 'public class LojaContext : DbContext { public DbSet<Item> ItensPedido { get; set; } } public class Item { public int ProdutoId { get; set; } } // x\n' \
                'class C { void M() { o.UseSnakeCaseNamingConvention(); } }'
        self.assertEqual(self.tabelas('db.ItensPedido.Add(new Item());', banco=banco), {'itens_pedido': 'W'})
        self.assertEqual(self.d['tables']['itens_pedido']['columns'][0]['column'], 'produto_id')

    def test_repositorio_generico_e_campo_com_outro_nome(self):
        _, rotas = ler_projeto(self, Banco=BANCO, Api="""
public interface IPedidoStore { }
public class Store<T> { private readonly LojaContext contexto; public async Task Gravar(T item) { contexto.Set<T>().Add(item); } }
public class PedidoStore : Store<Pedido>, IPedidoStore { }
[Route("p")] public class PController : ControllerBase
{
    private readonly IPedidoStore _store; private readonly LojaContext contexto;
    [HttpPost] public async Task<IActionResult> Criar([FromBody] Pedido p) { await _store.Gravar(p); return Ok(); }
    [HttpGet] public IActionResult Ver() { return Ok(contexto.Clientes.ToList()); }
}""")
        self.assertEqual(rotas['POST /p']['tableOps'], {'tb_pedido': 'W'})
        self.assertEqual(rotas['GET /p']['tableOps'], {'tb_cliente': 'R'})


class RotasFastEndpoints(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.addCleanup = cls.addClassCleanup
        cls.d, cls.rotas = ler_projeto(cls, Banco=BANCO, Program="""
using FastEndpoints;
app.UseFastEndpoints(c => { c.Endpoints.RoutePrefix = "api"; });""", Pedidos="""
public class Vendas : Group { public Vendas() { Configure("vendas", ep => { ep.Description(x => x.WithTags("Vendas")); }); } }
public class CriarPedidoRequest { public int ClienteId { get; set; } public decimal Total { get; set; } [FromHeader("x-canal")] public string Canal { get; set; } }
public record PedidoResponse(int Id);
public class CriarPedidoEndpoint : Endpoint<CriarPedidoRequest, PedidoResponse>
{
    public LojaContext Db { get; set; }
    public override void Configure()
    {
        Post("/clientes/{ClienteId}/pedidos");
        Group<Vendas>();
        Summary(s => { s.Summary = "Cria um pedido"; });
        Version(2);
    }
    public override async Task HandleAsync(CriarPedidoRequest req, CancellationToken ct)
    {
        if (req.Total <= 0) ThrowError("Total inválido");
        Db.Pedidos.Add(new Pedido());
        await new AvisarCommand { Id = 1 }.ExecuteAsync(ct);
        await SendOkAsync(new PedidoResponse(1), ct);
    }
}
public class AvisarCommand : ICommand { public int Id { get; set; } }
public class AvisarHandler(LojaContext db) : ICommandHandler<AvisarCommand> { public async Task ExecuteAsync(AvisarCommand c, CancellationToken ct) { await db.Clientes.ToListAsync(); } }
public class ListarRequest { public int? Pagina { get; set; } }
public class ListarPedidos : Endpoint<ListarRequest, List<PedidoResponse>>
{
    public override void Configure() { Verbs(Http.GET); Routes("/pedidos", "/pedidos/todos"); AllowAnonymous(); }
    public override async Task HandleAsync(ListarRequest r, CancellationToken ct) { await Send.NotFoundAsync(ct); }
}
public class VerPedido : EndpointWithoutRequest<PedidoResponse>
{
    public override void Configure() { Get("/pedidos/{id}"); }
    public override async Task HandleAsync(CancellationToken ct) { var id = Route<int>("id"); var x = Query<string>("campos"); }
}""")

    def test_rotas_com_prefixo_grupo_e_versao(self):
        self.assertEqual(sorted(self.rotas), ['GET /api/pedidos', 'GET /api/pedidos/todos', 'GET /api/pedidos/{id}',
                                              'POST /api/vendas/clientes/{ClienteId}/pedidos/v2'])

    def test_entrada_saida_e_resumo(self):
        r = self.rotas['POST /api/vendas/clientes/{ClienteId}/pedidos/v2']
        self.assertEqual((r['controller'], r['action'], r['summary'], r['public']), ('Vendas', 'CriarPedido', 'Cria um pedido', False))
        self.assertEqual([p['name'] for p in r['pathParams']], ['ClienteId'])
        self.assertEqual([p['name'] for p in r['headerParams']], ['x-canal'])
        self.assertEqual(r['body']['example'], {'total': 0.0})
        self.assertEqual(r['response']['type'], 'PedidoResponse')
        self.assertEqual(r['flow'][0]['statuses'], [200, 400])

    def test_fluxo_e_tabelas(self):
        r = self.rotas['POST /api/vendas/clientes/{ClienteId}/pedidos/v2']
        self.assertEqual([s['class'] for s in r['flow']], ['CriarPedidoEndpoint', 'AvisarHandler'])
        self.assertEqual(r['tableOps'], {'tb_pedido': 'W', 'tb_cliente': 'R'})

    def test_rota_sem_entrada_declarada(self):
        r = self.rotas['GET /api/pedidos/{id}']
        self.assertEqual([(p['name'], p['type']) for p in r['pathParams'] + r['queryParams']], [('id', 'int'), ('campos', 'string')])
        self.assertIsNone(r['body'])
        lista = self.rotas['GET /api/pedidos']
        self.assertTrue(lista['public'])
        self.assertEqual([p['name'] for p in lista['queryParams']], ['pagina'])

    def test_projeto_sem_a_biblioteca(self):
        d, _ = ler_projeto(self, A='public class X : Endpoint<A, B> { public void Configure() { Get("/x"); } }')
        self.assertEqual(d['routes'], [])


class RotasWolverine(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.addCleanup = cls.addClassCleanup
        cls.d, cls.rotas = ler_projeto(cls, Banco=BANCO, Program="""
using Wolverine.Http;
builder.Host.UseWolverine();
app.MapPost("/direto", (CriarPedido cmd, IMessageBus bus) => bus.InvokeAsync<int>(cmd));
app.MapWolverineEndpoints(o => { o.RoutePrefix("api"); o.RequireAuthorizeOnAll(); });""", Pedidos="""
public record CriarPedido(int ClienteId, decimal Total);
public record PedidoCriado(int Id);
public static class CriarPedidoHandler
{
    public static async Task<Cliente> LoadAsync(CriarPedido cmd, LojaContext db) { return await db.Clientes.FindAsync(cmd.ClienteId); }
    public static (int, PedidoCriado) Handle(CriarPedido cmd, Cliente cliente, LojaContext db)
    {
        db.Pedidos.Add(new Pedido());
        return (1, new PedidoCriado(1));
    }
}
public class EmailHandler { public void Handle(PedidoCriado e, IEmailService email) { email.Enviar(e.Id); } }
public class EstatisticaConsumer { public void Consume(PedidoCriado e) { } }
public interface IEmailService { } public class EmailService : IEmailService { public void Enviar(int id) { } }
public static class PedidoEndpoints
{
    [WolverinePost("/pedidos"), EndpointSummary("Cria pedido")]
    public static async Task<(PedidoCriado, AvisoInterno)> Criar(CriarPedido cmd, IMessageBus bus) { await bus.InvokeAsync(cmd); return (null, null); }
    [AllowAnonymous] [WolverineGet("/pedidos/{id}")]
    public static Pedido Ver([Entity] Pedido pedido) => pedido;
}""")

    def test_rotas_e_contrato(self):
        self.assertEqual(sorted(self.rotas), ['GET /api/pedidos/{id}', 'POST /api/pedidos', 'POST /direto'])
        r = self.rotas['POST /api/pedidos']
        self.assertEqual((r['body']['type'], r['response']['type'], r['summary'], r['public']), ('CriarPedido', 'PedidoCriado', 'Cria pedido', False))
        r = self.rotas['GET /api/pedidos/{id}']
        self.assertEqual(([p['name'] for p in r['pathParams']], r['queryParams'], r['public'], r['tableOps']), (['id'], [], True, {'tb_pedido': 'R'}))

    def test_mensagem_ligada_ao_handler_por_convencao(self):
        for rota in ('POST /api/pedidos', 'POST /direto'):
            r = self.rotas[rota]
            self.assertEqual({s['class'] for s in r['flow'][1:]}, {'CriarPedidoHandler', 'EmailHandler', 'EmailService', 'EstatisticaConsumer'}, rota)
            self.assertEqual(r['tableOps'], {'tb_pedido': 'W', 'tb_cliente': 'R'})


LIVRARIA = """
public class LojaContext : DbContext { public DbSet<Livro> Livros { get; set; } public DbSet<Autor> Autores { get; set; } }
[Table("livros")] public class Livro { public int Id { get; set; } }
[Table("autores")] public class Autor { public int Id { get; set; } }
public class Repository<T> where T : class
{
    protected readonly LojaContext _db;
    public virtual void Salvar(T e) { _db.Set<T>().Add(e); _db.SaveChanges(); }
    public virtual bool Deletar(T e) => Orm.Atual.Deletar(e);
}
public interface ILivroRepository { } public interface IAutorRepository { }
public class LivroRepository : Repository<Livro>, ILivroRepository
{
    public List<Autor> Autores() => _db.Set<Autor>().ToList();
    public void Novo(Livro l) { base.Salvar(l); }
}
public class AutorRepository : Repository<Autor>, IAutorRepository { }
public class LivroService { private readonly ILivroRepository _r; public List<Livro> Listar() { return Banco.Ler("SELECT id FROM livros"); } }
public class LivroVm { public string Nome { get; set; } }
public class Banco { public static Banco Atual { get; } = new Banco(); public int Primeiro() { return Ler("SELECT id FROM livros"); } }
"""


class CasosDeProjetoReal(unittest.TestCase):
    def rota(self, acao, membros='', classe='', outros=''):
        _, rotas = ler_projeto(self, Livraria=LIVRARIA + outros, Api=classe + """
[ApiController, Route("api/{loja}/itens")]
public class ItensController : ControllerBase
{
    private readonly ILivroRepository _livros; private readonly IAutorRepository _autores; private readonly LojaContext _db; private readonly LivroService _s;
    """ + membros + '\n    ' + acao + '\n}')
        self.assertEqual(len(rotas), 1)
        return next(iter(rotas.values()))

    def tabelas(self, corpo, membros='', outros=''):
        return self.rota('[HttpPost] public IActionResult Rodar() { ' + corpo + ' }', membros, outros=outros)['tableOps']

    def test_mesmo_metodo_herdado_por_varios_repositorios(self):
        self.assertEqual(self.tabelas('_livros.Salvar(new Livro()); _autores.Salvar(new Autor()); return Ok();'), {'livros': 'W', 'autores': 'W'})
        self.assertEqual(self.tabelas('_livros.Novo(new Livro()); return Ok();'), {'livros': 'W'})

    def test_deletar_grava_e_tabela_principal_nao_sobra(self):
        self.assertEqual(self.tabelas('_livros.Deletar(new Livro()); return Ok();'), {'livros': 'W'})
        self.assertEqual(self.tabelas('return Ok(_livros.Autores());'), {'autores': 'R'})

    def test_servico_por_propriedade_e_por_objeto_estatico(self):
        for prop in ('private LivroService Servico { get { return _s; } }', 'private LivroService Servico => _s;'):
            self.assertEqual(self.tabelas('return Ok(Servico.Listar());', prop), {'livros': 'R'}, prop)
        self.assertEqual(self.tabelas('return Ok(Banco.Atual.Primeiro());'), {'livros': 'R'})

    def test_tupla_dentro_de_tupla_e_metodo_generico(self):
        self.assertEqual(self.tabelas('return Ok(Buscar());', """private async Task<(List<(Livro Item, DateTime? Em)> Itens, int Total)> Buscar()
    { var l = await _db.Livros.ToListAsync(); return default; }"""), {'livros': 'R'})
        for chamada in ('Executar(new Livro())', 'Executar<Livro>(new Livro())'):
            self.assertEqual(self.tabelas(chamada + '; return Ok();', """private async Task Executar<T>(T l) where T : Livro
    { _db.Livros.Add(l); await _db.SaveChangesAsync(); }"""), {'livros': 'W'}, chamada)

    def test_fluxo_fundo_e_aviso_de_corte(self):
        def passos(n):
            return ''.join(f'public interface IPasso{i} {{ }} public class Passo{i} : IPasso{i} {{ private readonly IPasso{i + 1} _p; public void Fazer() {{ _p.Fazer(); }} }}\n' for i in range(1, n)) + \
                f'public interface IPasso{n} {{ }} public class Passo{n} : IPasso{n} {{ private readonly LojaContext _db; public void Fazer() {{ _db.Livros.Add(new Livro()); }} }}'
        acao = '[HttpPost] public IActionResult Rodar() { _p.Fazer(); return Ok(); }'
        r = self.rota(acao, 'private readonly IPasso1 _p;', outros=passos(6))
        self.assertEqual((r['tableOps'], r['cut']), ({'livros': 'W'}, False))
        self.assertTrue(self.rota(acao, 'private readonly IPasso1 _p;', outros=passos(12))['cut'])

    def test_sql_em_pedacos(self):
        for sql, esperado in (
                (('SELECT l.id, a.nome ', 'FROM livros l ', 'LEFT JOIN autores a ON a.id = l.autor_id'), {'livros': 'R', 'autores': 'R'}),
                (('DELETE ', 'FROM livros ', 'WHERE id = @id'), {'livros': 'W'}),
                (('DELETE FROM livros WHERE autor_id IN (SELECT id FROM autores)',), {'livros': 'W', 'autores': 'R'}),
                (('INSERT INTO livros (id) VALUES (1) ON DUPLICATE KEY UPDATE nome = 1',), {'livros': 'W'}),
                (('SELECT id FROM livros FOR UPDATE', 'skip'), {'livros': 'R'}),
                (('WITH novos AS (SELECT id FROM livros) SELECT id FROM novos',), {'livros': 'R'}),
                (('SELECT EXTRACT(YEAR FROM criado_em) FROM livros',), {'livros': 'R'}),
                (('SELECT 1 FROM information_schema.columns',), {}),
                (('SELECT id FROM Livros',), {'livros': 'R'}),
                (('from cache', 'SELECT id FROM livros'), {'livros': 'R'}),
                (('select l.id ', 'from livros l ', 'left join autores a on a.id = l.id'), {'livros': 'R', 'autores': 'R'}),
                (('SELECT l.id FROM livros l, autores AS a WHERE 1 = 1',), {'livros': 'R', 'autores': 'R'}),
                (('SELECT id FROM livros ORDER BY id, nome',), {'livros': 'R'}),
                (('SELECT l.id FROM livros l', ', autores a', ' WHERE 1 = 1'), {'livros': 'R', 'autores': 'R'}),
                (('SELECT l.id', ', l.nome', ' FROM livros l'), {'livros': 'R'}),
                (('Removed item from list', 'Join us on Monday'), {})):
            corpo = ''.join(f'sql.Append("{x}"); ' for x in sql) + 'return Ok();'
            self.assertEqual(self.tabelas(corpo), esperado, sql)

    def test_acesso_proprio_com_metodo_generico(self):
        banco = """
public class Dados {
  public static Dados Atual { get; } = new Dados();
  public T Primeiro<T>() { return default; }
  public T Converter<T>(string s) { return default; }
  public bool Salvar<T>(T x) { return true; }
  public bool Baixar(int id) { Livro l = Primeiro<Livro>(); l.Id = id; return Salvar(l); }
}
public class Texto { public static Texto Atual { get; } = new Texto(); public T Ler<T>(string s) { return default; } }"""
        for corpo, esperado in (('return Ok(Dados.Atual.Baixar(1));', {'livros': 'W'}), ('return Ok(Dados.Atual.Primeiro<Autor>());', {'autores': 'R'}),
                                ('var a = Dados.Atual.Primeiro<Autor>(); Dados.Atual.Salvar(a); return Ok();', {'autores': 'W'}),
                                ('return Ok(Dados.Atual.Converter<Livro>("x"));', {}), ('return Ok(Texto.Atual.Ler<Livro>("x"));', {}),
                                ('return Ok(Dados.Atual.Primeiro<LivroVm>());', {})):
            self.assertEqual(self.tabelas(corpo, outros=banco), esperado, corpo)

    def test_acesso_proprio_com_qualquer_nome_de_classe(self):
        base = 'public T Primeiro<T>() { return default; } public bool Salvar<T>(T x) { return true; } public int Executar<T>(string sql) { return 0; }'
        for nome in ('Banco', 'LojaDBController', 'Gerente', 'CatalogoLoja', 'ClienteGerente'):
            for metodos, esperado in (
                    ('public bool Baixar(int id) { Livro l = Primeiro<Livro>(); l.Id = id; return Salvar(l); }', {'livros': 'W'}),
                    ('public bool Baixar(int id) { return Baixar(id, "loja"); } public bool Baixar(int id, string origem) { var l = Primeiro<Livro>(); return Salvar(l); }', {'livros': 'W'}),
                    ('public bool Baixar(int id) { return Baixar("x"); } public bool Baixar(string origem) { return Salvar(new Livro()); }', {'livros': 'W'}),
                    ('private Livro Montar() { return new Livro(); } public bool Baixar(int id) { var l = Montar(); return Salvar(l); }', {'livros': 'W'}),
                    ('private List<Livro> Montar() { return null; } public bool Baixar(int id) { foreach (var l in Montar()) Salvar(l); return true; }', {'livros': 'W'}),
                    ('public bool Baixar(int id) { Executar<Livro>("SELECT * FROM livros"); return true; }', {'livros': 'R'}),
                    ('public bool Baixar(int id) { Executar<Livro>("DELETE FROM livros"); return true; }', {'livros': 'W'}),
                    ('public bool Baixar(int id) { var d = new Montador(); var l = d.Gerar(id); return Salvar(l); }', {'livros': 'W'}),
                    ('public bool Baixar(int id) { var d = new Montador(); return Salvar(d.Gerar(id)); }', {'livros': 'W'}),
                    ('public bool Baixar(int id) { return id > 0 && Baixar(id - 1); }', {})):
                extra = f'\npublic class {nome}X {{ public static {nome}X Atual {{ get; }} = new {nome}X(); {base} {metodos} }}\npublic class Montador {{ public Livro Gerar(int n) {{ return new Livro(); }} }}'
                self.assertEqual(self.tabelas(f'return Ok({nome}X.Atual.Baixar(1));', outros=extra), esperado, nome + metodos)

    def test_banco_guardado_em_variavel_e_fila_em_memoria(self):
        banco = '\npublic class Banco2 { public T Primeiro<T>() { return default; } public bool Salvar<T>(T x) { return true; } }'
        self.assertEqual(self.tabelas('var b = new Banco2(); b.Salvar(new Livro()); return Ok();', outros=banco), {'livros': 'W'})
        for nome, grava in (('Fila', 'Adicionar'), ('Turma', 'Adicionar'), ('CacheLocal', 'Salvar')):
            classe = f'\npublic class {nome} {{ public static {nome} Atual {{ get; }} = new {nome}(); public bool {grava}<T>(T x) {{ return true; }} public T Proximo<T>() {{ return default; }} }}'
            self.assertEqual(self.tabelas(f'return Ok({nome}.Atual.{grava}(new Livro()));', outros=classe), {}, nome)

    def test_classe_auxiliar_criada_no_metodo(self):
        extra = """
public class Dados { public object Registrar() { return Banco.Ler("INSERT INTO caixas (id) VALUES (1)"); } public string Formatar(string s) { return s.Trim(); } }
public static class Caixa { public static object Registrar() { return Banco.Ler("INSERT INTO caixas (id) VALUES (1)"); } }
public class Abertura { public Abertura(int id) { Banco.Ler("SELECT id FROM caixas"); } }
public class Volta { public void Um() { var v = new Volta(); v.Dois(); } public void Dois() { var v = new Volta(); v.Um(); } }"""
        for corpo, esperado in (('var d = new Dados(); d.Registrar();', {'caixas': 'W'}), ('Dados d = new(); d.Registrar();', {'caixas': 'W'}), ('new Dados().Registrar();', {'caixas': 'W'}),
                                ('Caixa.Registrar();', {'caixas': 'W'}), ('var a = new Abertura(1);', {'caixas': 'R'}), ('Abertura a = new(1);', {'caixas': 'R'}), ('new Volta().Um();', {})):
            self.assertEqual(self.tabelas(corpo + ' return Ok();', outros=extra), esperado, corpo)
        extra += """
public class Outro { public object Registrar() { return null; } }
public class Consulta { private object _c; public Consulta() { _c = new ComandoCommand(); } public string Texto() { return "x"; } }"""
        self.assertEqual(self.tabelas('if (_db == null) { var d = new Outro(); return Ok(d.Registrar()); } if (_db != null) { var d = new Dados(); d.ToString(); } return Ok();', outros=extra), {})
        self.assertEqual(self.tabelas('if (_db == null) { var d = new Dados(); d.ToString(); } else { var d = Criar(); d.Registrar(); } return Ok();', 'private Outro Criar() { return new Outro(); }', extra), {})
        self.assertEqual(self.tabelas('if (_db == null) { var d = new Outro(); d.Registrar(); } else { var d = new Dados(); d.Registrar(); } return Ok();', outros=extra), {'caixas': 'W'})
        r = self.rota('[HttpGet] public IActionResult Rodar() { var q = new Consulta(); return Ok(q.Texto()); }', outros=extra)
        self.assertEqual(len(r['flow']), 1)  # ComandoCommand é de fora do projeto
        r = self.rota('[HttpGet] public IActionResult Rodar() { var d = new Dados(); return Ok(d.Formatar("x")); }', outros=extra)
        self.assertEqual(len(r['flow']), 1)  # auxiliar que não chega ao banco não polui o fluxo

    def test_nome_do_metodo_nao_vira_gravacao_sozinho(self):
        extra = """
public interface IEstanteRepository { }
public class EstanteRepository : Repository<Livro>, IEstanteRepository {
  public object CriarRelatorio() { return _db.Livros.ToList(); }
  public object CriarComando(string sql) { return new Comando(sql); }
  public object AtualizarNomes() { return _db.Autores.ToList(); }
  public void Criar(Livro l) { Orm.Gravar(l); }
}"""
        for corpo, esperado in (('_e.CriarRelatorio();', {'livros': 'R'}), ('_e.CriarComando("x");', {'livros': 'R'}),
                                ('_e.AtualizarNomes();', {'autores': 'R'}), ('_e.Criar(new Livro());', {'livros': 'W'})):
            self.assertEqual(self.tabelas(corpo + ' return Ok();', 'private readonly IEstanteRepository _e;', extra), esperado, corpo)

    def test_mensagens_nao_sao_sql(self):
        for corpo, esperado in (
                ('if (_db == null) throw new Exception("Falha ao ler FROM cache"); Banco.Ler("SELECT id FROM livros");', {'livros': 'R'}),
                ('_logger.LogError("Falha FROM cache"); Banco.Ler("SELECT id FROM livros");', {'livros': 'R'}),
                ('if (_db == null) return BadRequest("Falha FROM cache"); Banco.Ler("SELECT id FROM livros");', {'livros': 'R'}),
                ('return Ok(Catalog.Ler("SELECT id FROM autores"));', {'autores': 'R'})):
            self.assertEqual(self.tabelas(corpo + ' return Ok();'), esperado, corpo)

    def test_tabela_em_constante(self):
        membros = 'private const string Tab = "precos"; private const string Sql = "SELECT id FROM autores"; private static readonly string Fixa = "vendas";'
        for corpo, esperado in (('Banco.Ler($"SELECT id FROM {Tab} t JOIN livros l ON l.id = t.id");', {'precos': 'R', 'livros': 'R'}),
                                ('Banco.Ler("SELECT id FROM " + Tab + " t");', {'precos': 'R'}), ('Banco.Ler("DELETE FROM " + Fixa);', {'vendas': 'W'}),
                                ('Banco.Ler(Sql);', {'autores': 'R'}), ('var t = "livros"; Banco.Ler($"SELECT id FROM {t}");', {'livros': 'R'})):
            r = self.rota('[HttpGet] public IActionResult Rodar() { ' + corpo + ' return Ok(); }', membros)
            self.assertEqual(r['tableOps'], esperado, corpo)
            self.assertNotIn('sql-injection', [i['rule'] for i in r['issues']], corpo)  # constante não vem de quem chama
        for acao in ('Rodar() { string Tab = Escolher(); Banco.Ler($"SELECT id FROM {Tab} t");', 'Rodar(string Tab) { Banco.Ler($"SELECT id FROM {Tab} t");'):
            self.assertEqual(self.rota('[HttpGet] public IActionResult ' + acao + ' return Ok(); }', membros)['tableOps'], {}, acao)
        self.assertEqual(self.tabelas('Banco.Ler(Sql2); return Ok();', 'private const string Col = "id"; private const string Sql2 = "SELECT " + Col + " FROM autores";'), {'autores': 'R'})
        r = self.rota('[HttpGet] public IActionResult Rodar(string x) { Banco.Ler($"SELECT id FROM {Tab} WHERE n = \'{x}\'"); return Ok(); }', membros)
        self.assertIn('sql-injection', [i['rule'] for i in r['issues']])

    def test_tipo_da_resposta_em_atributo(self):
        for attr, tipo in (('[ProducesResponseType(typeof(LivroVm), 200)]', 'LivroVm'), ('[SwaggerResponse(200, "ok", typeof(List<LivroVm>))]', 'List<LivroVm>'),
                           ('[ProducesResponseType<LivroVm>(StatusCodes.Status200OK)]', 'LivroVm'), ('[ProducesResponseType(404, Type = typeof(LivroVm))]', None)):
            r = self.rota(attr + ' [HttpGet] public IActionResult Um() => Ok(1);')
            self.assertEqual(r['response'] and r['response']['type'], tipo, attr)

    def test_acesso_com_filtro_proprio(self):
        def filtro(corpo=''):
            return 'public class ChaveAttribute : Attribute, IAuthorizationFilter { public void OnAuthorization(AuthorizationFilterContext c) { ' + corpo + ' c.Result = new UnauthorizedResult(); } }\n'
        marca = 'public class RotaPublicaAttribute : Attribute { }\n'
        nega = ('public class ChaveAttribute : Attribute, IAuthorizationFilter { public void OnAuthorization(AuthorizationFilterContext c) { '
                'var livre = c.ActionDescriptor.EndpointMetadata.OfType<IAllowAnonymous>().Any(); if (!livre) ')

        def outra(chamada, metodo):
            return ('public class ChaveAttribute : Attribute, IAuthorizationFilter { public void OnAuthorization(AuthorizationFilterContext pedido) { ' + chamada + ' } }\n'
                    'public static class Porteiro { public static void ' + metodo + ' }\n')
        libera = 'var livre = c.ActionDescriptor.EndpointMetadata.OfType<RotaPublicaAttribute>().Any(); if (livre) return;'
        for nome, attrs, classes, aberta in (
                ('AllowAnonymous sozinho', '[AllowAnonymous]', '', True),
                ('AllowAnonymous com filtro', '[AllowAnonymous] [Chave]', filtro(), False),
                ('AllowAnonymous que o filtro respeita', '[AllowAnonymous] [Chave]', filtro('if (c.Filters.Any(x => x is IAllowAnonymousFilter) || Tem<AllowAnonymousAttribute>(c)) { return; }'), True),
                ('if (!livre) em volta', '[AllowAnonymous] [Chave]', nega + '{ if (chave != "x") c.Result = new UnauthorizedResult(); } } }\n', True),
                ('if (!livre && ...)', '[AllowAnonymous] [Chave]', nega.replace('(!livre)', '(!livre && chave != "x")') + 'c.Result = new UnauthorizedResult(); } }\n', True),
                ('if (!livre) e outro bloqueio fora', '[AllowAnonymous] [Chave]', nega + '{ } c.Result = new UnauthorizedResult(); } }\n', False),
                ('filtro que só registra', '[AllowAnonymous] [Registro]', 'public class RegistroAttribute : Attribute, IAuthorizationFilter { public void OnAuthorization(AuthorizationFilterContext c) { Console.WriteLine(c.HttpContext.Request.Path); } }\n', True),
                ('barra em outra classe', '[AllowAnonymous] [Chave]', outra('Porteiro.Barrar(pedido);', 'Barrar(AuthorizationFilterContext x) { x.Result = new UnauthorizedResult(); }'), False),
                ('barra com HttpContext', '[AllowAnonymous] [Chave]', outra('Porteiro.Exigir(pedido.HttpContext);', 'Exigir(HttpContext h) { throw new Exception(); }'), False),
                ('barra só com o texto da chave', '[AllowAnonymous] [Chave]', outra('var k = pedido.HttpContext.Request.Headers["k"]; Porteiro.Exigir(k);', 'Exigir(string k) { if (k == null) throw new Exception(); }'), False),
                ('chama classe desconhecida', '[AllowAnonymous] [Chave]', outra('Externo.Exigir(pedido.HttpContext);', 'Nada() { }'), False),
                ('chama classe que só anota', '[AllowAnonymous] [Chave]', outra('Porteiro.Anotar(pedido.HttpContext);', 'Anotar(HttpContext h) { Console.WriteLine(h.Request.Path); }'), True),
                ('new() sem o nome da classe', '[AllowAnonymous] [Chave]', 'public class Cabecalho { public Cabecalho(HttpContext h) { } public static Cabecalho Criar(HttpContext h) => new(h); }\n'
                 + filtro('var h = Cabecalho.Criar(c.HttpContext); if (c.HttpContext.GetEndpoint()?.Metadata.GetMetadata<IAllowAnonymous>() != null) return;'), True),
                *((f'construtor que barra: {novo}', '[AllowAnonymous] [Chave]', 'public class Cabecalho { public Cabecalho(HttpContext h) { if (h == null) throw new UnauthorizedAccessException(); } }\n'
                   'public class ChaveAttribute : Attribute, IAuthorizationFilter { public void OnAuthorization(AuthorizationFilterContext c) { ' + novo + ' } }\n', False)
                  for novo in ('Cabecalho h = new(c.HttpContext);', 'var h = new Cabecalho(c.HttpContext);')),
                *((f'chamada comum: {c}', '[AllowAnonymous] [Chave]', 'public class Cabecalho { public Cabecalho(HttpContext h) { ' + c + ' } }\n'
                   'public class ChaveAttribute : Attribute, IAuthorizationFilter { public void OnAuthorization(AuthorizationFilterContext c) { Cabecalho h = new(c.HttpContext); } }\n', True)
                  for c in ('h.Items.TryGetValue("id", out var v); Token = v?.ToString();', 'Guid.TryParse(h.Request.Headers["t"], out var g);', 'if (h == null) throw new ArgumentNullException("h");')),
                *((f'exige que a chave exista: {c}', '[AllowAnonymous] [Chave]', outra('string k = pedido.HttpContext.Request.Headers["t"]; Porteiro.Exigir(k);', 'Exigir(' + c + ' }'), False)
                  for c in ('string chave) { if (chave == null) throw new ArgumentNullException(nameof(chave));', 'string? chave) { _k = chave ?? throw new ArgumentNullException(nameof(chave));')),
                *((f'argumento que barra: {c}', '[AllowAnonymous] [Chave]', filtro(c), False)
                  for c in ('if (c.HttpContext.Request.Headers["t"] != "x") throw new ArgumentException("chave");', 'var t = c.HttpContext.Request.Headers["t"][0] ?? throw new ArgumentNullException("t");')),
                ('construtor que só confere o argumento', '[AllowAnonymous] [Chave]', 'public class Cabecalho { public Cabecalho(HttpContext h) { _h = h ?? throw new ArgumentNullException("h"); } }\n'
                 'public class ChaveAttribute : Attribute, IAuthorizationFilter { public void OnAuthorization(AuthorizationFilterContext c) { var h = new Cabecalho(c.HttpContext); } }\n', True),
                ('barra antes de liberar', '[AllowAnonymous] [Chave]', filtro('if (Bloqueado) c.Result = new ForbidResult(); if (Tem<AllowAnonymousAttribute>(c)) return;'), False),
                ('marca que não libera', '[RotaPublica] [Chave]', filtro() + marca, False),
                ('marca que o filtro respeita', '[RotaPublica, Chave]', filtro(libera) + marca, True),
                ('marca sem filtro', '[RotaPublica]', marca, False),
                ('marca de biblioteca', '[RotaPublica]', '', True),
                ('sem marca', '', '', False)):
            r = self.rota(attrs + ' [HttpGet] public IActionResult Um() { return Ok(); }', classe=classes)
            self.assertEqual(r['public'], aberta, nome)

    def test_filtro_na_classe_base_e_filtro_global(self):
        filtro = 'public class Porteiro : IAsyncAuthorizationFilter { public Task OnAuthorizationAsync(AuthorizationFilterContext c) { c.Result = new ForbidResult(); } }\n'
        for extra in ('[ServiceFilter(typeof(Porteiro))] public abstract class Raiz : ControllerBase { }',
                      'public abstract class Raiz : ControllerBase { } class S { void C() { o.Filters.Add<Porteiro>(); } }'):
            _, rotas = ler_projeto(self, A=filtro + extra + '\n[Route("x")] public class XController : BaseController { [AllowAnonymous] [HttpGet] public IActionResult V() { return Ok(); } }\npublic class BaseController : Raiz { }')
            self.assertFalse(rotas['GET /x']['public'], extra)

    def test_atributos_antes_de_rota_com_chaves(self):
        r = self.rota('[HttpGet("{id}")] public IActionResult Um(int id) { return Ok(); }')
        self.assertEqual(r['path'], '/api/{loja}/itens/{id}')
        for attrs in ('[HttpGet("todos"), AllowAnonymous]', '[AllowAnonymous, HttpGet(template: "todos", Name = "T")]', '[HttpGet(Name = "T"), Route("todos")]'):
            self.assertEqual(self.rota(attrs + ' public IActionResult T() { return Ok(); }')['path'], '/api/{loja}/itens/todos', attrs)

    def test_scan_le_a_pasta_pedida(self):
        with tempfile.TemporaryDirectory() as tmp:
            for n in 'ab':
                os.mkdir(os.path.join(tmp, n))
                with open(os.path.join(tmp, n, 'X.cs'), 'w', encoding='utf-8') as f:
                    f.write('[Route("' + n + '")] public class XController : ControllerBase { [HttpGet] public IActionResult V() { return Ok(); } }')
            antes = routedoc.PROJECTS_PATH, routedoc.CODE_CACHE, snaps.BASE, csharp.CACHE_DIR, sys.argv
            routedoc.PROJECTS_PATH, routedoc.CODE_CACHE, snaps.BASE = (os.path.join(tmp, x) for x in ('p.json', 'codigo', 'fotos'))
            try:
                for n in 'ab':
                    saida = os.path.join(tmp, n + '.json')
                    sys.argv = ['routedoc.py', 'scan', '--src', os.path.join(tmp, n), '-o', saida]
                    routedoc.main()
                    with open(saida, encoding='utf-8') as f:
                        self.assertEqual([r['path'] for r in json.load(f)['routes']], ['/' + n])
                csharp.wait_saved()
            finally:
                routedoc.PROJECTS_PATH, routedoc.CODE_CACHE, snaps.BASE, csharp.CACHE_DIR, sys.argv = antes


class LeituraGuardadaEmDisco(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)
        self.addCleanup(setattr, csharp, 'CACHE_DIR', csharp.CACHE_DIR)
        csharp.CACHE_DIR = os.path.join(self.tmp, 'cache')
        self.pasta = os.path.join(self.tmp, 'api')
        shutil.copytree(EXEMPLO, self.pasta)
        self.antes = csharp.scan(self.pasta)
        csharp.wait_saved()

    def reabrir(self):
        """Como se o RouteDoc tivesse sido fechado e aberto de novo. Devolve (análise, arquivos lidos)."""
        csharp.FILE_CACHE.clear()
        lidos, original = [], csharp.read_file
        csharp.read_file = lambda p, r: lidos.append(p) or original(p, r)
        try:
            return csharp.scan(self.pasta), lidos
        finally:
            csharp.wait_saved()
            csharp.read_file = original

    def test_reabre_sem_ler_de_novo(self):
        self.assertEqual(self.reabrir(), (self.antes, []))

    def test_resultado_pronto_nao_e_alterado_por_quem_usa(self):
        self.antes['routes'].clear()
        self.assertEqual(len(self.reabrir()[0]['routes']), 44)

    def test_le_so_o_que_mudou(self):
        alvo = os.path.join(self.pasta, 'src', 'Loja.Api', 'Controllers', 'ProdutosController.cs')
        with open(alvo, 'a', encoding='utf-8') as f:
            f.write('\n// fim')
        self.assertEqual(self.reabrir()[1], [alvo])

    def test_arquivo_estragado_ou_de_outra_versao(self):
        guardado = csharp.disk_path(os.path.abspath(self.pasta))
        for lixo in (b'', b'x' * 200, csharp.disk_key().encode() + b'lixo'):
            for arq in (guardado, guardado + '.res'):
                with open(arq, 'wb') as f:
                    f.write(lixo)
            depois, lidos = self.reabrir()
            self.assertEqual(depois, self.antes)
            self.assertTrue(lidos)

    def test_projeto_removido_apaga_o_que_foi_guardado(self):
        self.assertEqual(len(os.listdir(csharp.CACHE_DIR)), 2)
        csharp.forget(self.pasta)
        self.assertEqual(os.listdir(csharp.CACHE_DIR), [])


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
        self.assertEqual(len(c['routes']), 44)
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
            self.addCleanup(setattr, csharp, 'CACHE_DIR', csharp.CACHE_DIR)
            self.addCleanup(setattr, routedoc, 'CODE_CACHE', routedoc.CODE_CACHE)
            routedoc.CODE_CACHE = os.path.join(tmp, 'codigo')
            pasta = os.path.join(tmp, 'api')
            shutil.copytree(EXEMPLO, pasta)
            p = routedoc.Project('m1', 'Loja', pasta)
            n = len(p.get()['routes'])
            arq = next(os.path.join(d, 'ProdutosController.cs') for d, _, fs in os.walk(pasta) if 'ProdutosController.cs' in fs)
            os.remove(arq)
            self.assertEqual(len(p.get(wait=False)['routes']), n)  # ainda não é hora de olhar a pasta
            p.next_look = 0
            self.assertLess(len(p.get(wait=False)['routes']), n)
            csharp.wait_saved()


class ReleituraParcial(unittest.TestCase):
    def test_resultado_igual_ao_de_ler_tudo_de_novo(self):
        with tempfile.TemporaryDirectory() as tmp:
            pasta = os.path.join(tmp, 'api')
            shutil.copytree(EXEMPLO, pasta)
            antes = len(csharp.scan(pasta)['routes'])
            alvo = next(os.path.join(d, 'ProdutosController.cs') for d, _, fs in os.walk(pasta) if 'ProdutosController.cs' in fs)

            def confere():
                parcial = csharp.scan(pasta)
                csharp.forget(pasta)
                self.assertEqual(parcial, csharp.scan(pasta))
                return parcial['routes']

            with open(alvo, encoding='utf-8') as f:
                texto = f.read()
            with open(alvo, 'w', encoding='utf-8') as f:
                f.write(texto.replace('[HttpGet', '[HttpPatch', 1))
            self.assertIn('PATCH', {r['method'] for r in confere()})
            with open(os.path.join(pasta, 'Novo.cs'), 'w', encoding='utf-8') as f:
                f.write('[Route("novo")] public class NovoController : ControllerBase { [HttpGet] public IActionResult Ver() { return Ok(); } }')
            self.assertEqual(len(confere()), antes + 1)
            os.remove(alvo)
            self.assertLess(len(confere()), antes)
            csharp.forget(pasta)
            self.assertNotIn(os.path.abspath(pasta), csharp.FILE_CACHE)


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

    def test_novidades_da_versao_atual(self):
        with open(os.path.join(RAIZ, 'web', 'app.js'), encoding='utf-8') as f:
            self.assertRegex(f.read(), r"const NEWS = \[\s*\['" + routedoc.VERSAO.replace('.', r'\.') + "'")

    def test_novidades_vistas(self):
        def app():
            with urllib.request.urlopen(self.url + '/api/app', timeout=10) as r:
                return json.loads(r.read())
        antes = routedoc.SEEN_PATH
        routedoc.SEEN_PATH = os.path.join(self.tmp.name, 'novo', 'novidades.json')
        try:
            self.assertIsNone(app()['vista'])
            self.assertEqual(self.pedir('/api/app/vista', 'POST', {'Content-Type': 'application/json'}, b'{}'), 200)
            self.assertEqual(app()['vista'], routedoc.VERSAO)
            with open(routedoc.SEEN_PATH, 'w', encoding='utf-8') as f:
                f.write('{estragado')
            self.assertIsNone(app()['vista'])
        finally:
            routedoc.SEEN_PATH = antes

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
