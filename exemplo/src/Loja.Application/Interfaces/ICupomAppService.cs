namespace Loja.Application.Interfaces;
public interface ICupomAppService
{
    Task<CupomViewModel> Obter(int id);
    Task<List<CupomViewModel>> Listar(int pagina);
    Task<bool> Salvar(CupomViewModel vm);
    Task<bool> Remover(int id);
}
