namespace Loja.Application.Services;
public class ItemPedidoAppService : IItemPedidoAppService
{
    private readonly IItemPedidoRepository _repo;
    private readonly IMediator _bus;
    private readonly IPedidoRepository _pedidoRepo;
    private readonly IProdutoRepository _produtoRepo;
    public async Task<ItemPedidoViewModel> Obter(int id)
    {
        var e = await _repo.ObterPorId(id);
        if (e == null)
            throw new Exception("ItemPedido não encontrado");
        var pedido = await _pedidoRepo.ObterPorId(e.Id);
        var produto = await _produtoRepo.ObterPorId(e.Id);
        return Map(e);
    }
    public async Task<List<ItemPedidoViewModel>> Listar(int pagina)
    {
        return (await _repo.Listar(pagina)).Select(Map).ToList();
    }
    public async Task<bool> Salvar(ItemPedidoViewModel vm)
    {
        if (vm == null) return false;
        return await _bus.Send(new SalvarItemPedidoCommand { Dados = ToEntity(vm) });
    }
    public async Task<bool> Remover(int id)
    {
        return await _bus.Send(new SalvarItemPedidoCommand { Dados = null });
    }
}
