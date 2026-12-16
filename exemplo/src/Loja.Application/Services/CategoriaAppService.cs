namespace Loja.Application.Services;
public class CategoriaAppService : ICategoriaAppService
{
    private readonly ICategoriaRepository _repo;
    private readonly IMediator _bus;
    public async Task<CategoriaViewModel> Obter(int id)
    {
        var e = await _repo.ObterPorId(id);
        if (e == null)
            throw new Exception("Categoria não encontrado");
        return Map(e);
    }
    public async Task<List<CategoriaViewModel>> Listar(int pagina)
    {
        return (await _repo.Listar(pagina)).Select(Map).ToList();
    }
    public async Task<bool> Salvar(CategoriaViewModel vm)
    {
        if (vm == null) return false;
        return await _bus.Send(new SalvarCategoriaCommand { Dados = ToEntity(vm) });
    }
    public async Task<bool> Remover(int id)
    {
        return await _bus.Send(new SalvarCategoriaCommand { Dados = null });
    }
}
