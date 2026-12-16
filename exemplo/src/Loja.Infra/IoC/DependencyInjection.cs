namespace Loja.Infra.IoC;
public static class DependencyInjection
{
    public static void Registrar(IServiceCollection services)
    {
        services.AddScoped<IClienteAppService, ClienteAppService>();
        services.AddScoped<IClienteRepository, ClienteRepository>();
        services.AddScoped<IRequestHandler<SalvarClienteCommand, bool>, SalvarClienteHandler>();
        services.AddScoped<IProdutoAppService, ProdutoAppService>();
        services.AddScoped<IProdutoRepository, ProdutoRepository>();
        services.AddScoped<IRequestHandler<SalvarProdutoCommand, bool>, SalvarProdutoHandler>();
        services.AddScoped<ICategoriaAppService, CategoriaAppService>();
        services.AddScoped<ICategoriaRepository, CategoriaRepository>();
        services.AddScoped<IRequestHandler<SalvarCategoriaCommand, bool>, SalvarCategoriaHandler>();
        services.AddScoped<IPedidoAppService, PedidoAppService>();
        services.AddScoped<IPedidoRepository, PedidoRepository>();
        services.AddScoped<IRequestHandler<SalvarPedidoCommand, bool>, SalvarPedidoHandler>();
        services.AddScoped<IItemPedidoAppService, ItemPedidoAppService>();
        services.AddScoped<IItemPedidoRepository, ItemPedidoRepository>();
        services.AddScoped<IRequestHandler<SalvarItemPedidoCommand, bool>, SalvarItemPedidoHandler>();
        services.AddScoped<IPagamentoAppService, PagamentoAppService>();
        services.AddScoped<IPagamentoRepository, PagamentoRepository>();
        services.AddScoped<IRequestHandler<SalvarPagamentoCommand, bool>, SalvarPagamentoHandler>();
        services.AddScoped<IEntregaAppService, EntregaAppService>();
        services.AddScoped<IEntregaRepository, EntregaRepository>();
        services.AddScoped<IRequestHandler<SalvarEntregaCommand, bool>, SalvarEntregaHandler>();
        services.AddScoped<ICupomAppService, CupomAppService>();
        services.AddScoped<ICupomRepository, CupomRepository>();
        services.AddScoped<IRequestHandler<SalvarCupomCommand, bool>, SalvarCupomHandler>();
        services.AddScoped<IAvaliacaoAppService, AvaliacaoAppService>();
        services.AddScoped<IAvaliacaoRepository, AvaliacaoRepository>();
        services.AddScoped<IRequestHandler<SalvarAvaliacaoCommand, bool>, SalvarAvaliacaoHandler>();
    }
}
