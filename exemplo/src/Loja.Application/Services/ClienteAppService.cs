namespace Loja.Application.Services;
public class ClienteAppService : IClienteAppService
{
    private readonly IClienteRepository _repo;
    private readonly IMediator _bus;
    public async Task<ClienteViewModel> Obter(int id)
    {
        var e = await _repo.ObterPorId(id);
        if (e == null)
            throw new Exception("Cliente não encontrado");
        return Map(e);
    }
    public async Task<List<ClienteViewModel>> Listar(int pagina)
    {
        return (await _repo.Listar(pagina)).Select(Map).ToList();
    }
    public async Task<bool> Salvar(ClienteViewModel vm)
    {
        if (vm == null) return false;
        return await _bus.Send(new SalvarClienteCommand { Dados = ToEntity(vm) });
    }
    public async Task<bool> Remover(int id)
    {
        return await _bus.Send(new SalvarClienteCommand { Dados = null });
    }
    public async Task<List<Cliente>> Buscar(string termo)
    {
        return await _repo.Buscar(termo);
    }
}
