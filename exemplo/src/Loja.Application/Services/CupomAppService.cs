namespace Loja.Application.Services;
public class CupomAppService : ICupomAppService
{
    private readonly ICupomRepository _repo;
    private readonly IMediator _bus;
    private readonly IPedidoRepository _pedidoRepo;
    public async Task<CupomViewModel> Obter(int id)
    {
        var e = await _repo.ObterPorId(id);
        if (e == null)
            throw new Exception("Cupom não encontrado");
        var pedido = await _pedidoRepo.ObterPorId(e.Id);
        return Map(e);
    }
    public async Task<List<CupomViewModel>> Listar(int pagina)
    {
        return (await _repo.Listar(pagina)).Select(Map).ToList();
    }
    public async Task<bool> Salvar(CupomViewModel vm)
    {
        if (vm == null) return false;
        return await _bus.Send(new SalvarCupomCommand { Dados = ToEntity(vm) });
    }
    public async Task<bool> Remover(int id)
    {
        return await _bus.Send(new SalvarCupomCommand { Dados = null });
    }
}
