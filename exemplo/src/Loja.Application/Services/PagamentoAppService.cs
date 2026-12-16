namespace Loja.Application.Services;
public class PagamentoAppService : IPagamentoAppService
{
    private readonly IPagamentoRepository _repo;
    private readonly IMediator _bus;
    private readonly IPedidoRepository _pedidoRepo;
    public async Task<PagamentoViewModel> Obter(int id)
    {
        var e = await _repo.ObterPorId(id);
        if (e == null)
            throw new Exception("Pagamento não encontrado");
        var pedido = await _pedidoRepo.ObterPorId(e.Id);
        return Map(e);
    }
    public async Task<List<PagamentoViewModel>> Listar(int pagina)
    {
        return (await _repo.Listar(pagina)).Select(Map).ToList();
    }
    public async Task<bool> Salvar(PagamentoViewModel vm)
    {
        if (vm == null) return false;
        return await _bus.Send(new SalvarPagamentoCommand { Dados = ToEntity(vm) });
    }
    public async Task<bool> Remover(int id)
    {
        return await _bus.Send(new SalvarPagamentoCommand { Dados = null });
    }
}
