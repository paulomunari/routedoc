namespace Loja.Application.Services;
public class ProdutoAppService : IProdutoAppService
{
    private readonly IProdutoRepository _repo;
    private readonly IMediator _bus;
    private readonly ICategoriaRepository _categoriaRepo;
    public async Task<ProdutoViewModel> Obter(int id)
    {
        var e = await _repo.ObterPorId(id);
        if (e == null)
            throw new Exception("Produto não encontrado");
        var categoria = await _categoriaRepo.ObterPorId(e.Id);
        return Map(e);
    }
    public async Task<List<ProdutoViewModel>> Listar(int pagina)
    {
        return (await _repo.Listar(pagina)).Select(Map).ToList();
    }
    public async Task<bool> Salvar(ProdutoViewModel vm)
    {
        if (vm == null) return false;
        return await _bus.Send(new SalvarProdutoCommand { Dados = ToEntity(vm) });
    }
    public async Task<bool> Remover(int id)
    {
        return await _bus.Send(new SalvarProdutoCommand { Dados = null });
    }
    public async Task<List<ProdutoViewModel>> ListarComDetalhes(List<int> ids)
    {
        var lista = new List<ProdutoViewModel>();
        foreach (var id in ids)
        {
            var x = await _repo.ObterPorId(id);
            lista.Add(Map(x));
        }
        return lista;
    }
    public async Task<List<Produto>> Buscar(string termo)
    {
        return await _repo.Buscar(termo);
    }
}
