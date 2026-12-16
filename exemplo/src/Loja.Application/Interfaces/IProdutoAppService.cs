namespace Loja.Application.Interfaces;
public interface IProdutoAppService
{
    Task<ProdutoViewModel> Obter(int id);
    Task<List<ProdutoViewModel>> Listar(int pagina);
    Task<bool> Salvar(ProdutoViewModel vm);
    Task<bool> Remover(int id);
}
