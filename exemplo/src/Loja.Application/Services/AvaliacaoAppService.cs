namespace Loja.Application.Services;
public class AvaliacaoAppService : IAvaliacaoAppService
{
    private readonly IAvaliacaoRepository _repo;
    private readonly IMediator _bus;
    private readonly IProdutoRepository _produtoRepo;
    private readonly IClienteRepository _clienteRepo;
    public async Task<AvaliacaoViewModel> Obter(int id)
    {
        var e = await _repo.ObterPorId(id);
        if (e == null)
            throw new Exception("Avaliacao não encontrado");
        var produto = await _produtoRepo.ObterPorId(e.Id);
        var cliente = await _clienteRepo.ObterPorId(e.Id);
        return Map(e);
    }
    public async Task<List<AvaliacaoViewModel>> Listar(int pagina)
    {
        return (await _repo.Listar(pagina)).Select(Map).ToList();
    }
    public async Task<bool> Salvar(AvaliacaoViewModel vm)
    {
        if (vm == null) return false;
        return await _bus.Send(new SalvarAvaliacaoCommand { Dados = ToEntity(vm) });
    }
    public async Task<bool> Remover(int id)
    {
        return await _bus.Send(new SalvarAvaliacaoCommand { Dados = null });
    }
    public async Task<List<AvaliacaoViewModel>> ListarComDetalhes(List<int> ids)
    {
        var lista = new List<AvaliacaoViewModel>();
        foreach (var id in ids)
        {
            var x = await _repo.ObterPorId(id);
            lista.Add(Map(x));
        }
        return lista;
    }
}
