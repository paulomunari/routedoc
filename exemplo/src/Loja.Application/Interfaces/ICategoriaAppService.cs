namespace Loja.Application.Interfaces;
public interface ICategoriaAppService
{
    Task<CategoriaViewModel> Obter(int id);
    Task<List<CategoriaViewModel>> Listar(int pagina);
    Task<bool> Salvar(CategoriaViewModel vm);
    Task<bool> Remover(int id);
}
