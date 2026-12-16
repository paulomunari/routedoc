namespace Loja.Application.Interfaces;
public interface IPagamentoAppService
{
    Task<PagamentoViewModel> Obter(int id);
    Task<List<PagamentoViewModel>> Listar(int pagina);
    Task<bool> Salvar(PagamentoViewModel vm);
    Task<bool> Remover(int id);
}
