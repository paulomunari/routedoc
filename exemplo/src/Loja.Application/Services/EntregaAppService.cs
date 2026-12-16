namespace Loja.Application.Services;
public class EntregaAppService : IEntregaAppService
{
    private readonly IEntregaRepository _repo;
    private readonly IMediator _bus;
    private readonly IPedidoRepository _pedidoRepo;
    private readonly IClienteRepository _clienteRepo;
    public async Task<EntregaViewModel> Obter(int id)
    {
        var e = await _repo.ObterPorId(id);
        if (e == null)
            throw new Exception("Entrega não encontrado");
        var pedido = await _pedidoRepo.ObterPorId(e.Id);
        var cliente = await _clienteRepo.ObterPorId(e.Id);
        return Map(e);
    }
    public async Task<List<EntregaViewModel>> Listar(int pagina)
    {
        return (await _repo.Listar(pagina)).Select(Map).ToList();
    }
    public async Task<bool> Salvar(EntregaViewModel vm)
    {
        if (vm == null) return false;
        return await _bus.Send(new SalvarEntregaCommand { Dados = ToEntity(vm) });
    }
    public async Task<bool> Remover(int id)
    {
        return await _bus.Send(new SalvarEntregaCommand { Dados = null });
    }
}
