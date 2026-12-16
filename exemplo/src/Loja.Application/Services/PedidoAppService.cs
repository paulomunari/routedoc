namespace Loja.Application.Services;
public class PedidoAppService : IPedidoAppService
{
    private readonly IPedidoRepository _repo;
    private readonly IMediator _bus;
    private readonly IClienteRepository _clienteRepo;
    private readonly IProdutoRepository _produtoRepo;
    public async Task<PedidoViewModel> Obter(int id)
    {
        var e = await _repo.ObterPorId(id);
        if (e == null)
            throw new Exception("Pedido não encontrado");
        var cliente = await _clienteRepo.ObterPorId(e.Id);
        var produto = await _produtoRepo.ObterPorId(e.Id);
        return Map(e);
    }
    public async Task<List<PedidoViewModel>> Listar(int pagina)
    {
        return (await _repo.Listar(pagina)).Select(Map).ToList();
    }
    public async Task<bool> Salvar(PedidoViewModel vm)
    {
        if (vm == null) return false;
        return await _bus.Send(new SalvarPedidoCommand { Dados = ToEntity(vm) });
    }
    public async Task<bool> Remover(int id)
    {
        return await _bus.Send(new SalvarPedidoCommand { Dados = null });
    }
    public async Task<List<PedidoViewModel>> ListarComDetalhes(List<int> ids)
    {
        var lista = new List<PedidoViewModel>();
        foreach (var id in ids)
        {
            var x = await _repo.ObterPorId(id);
            lista.Add(Map(x));
        }
        return lista;
    }
}
