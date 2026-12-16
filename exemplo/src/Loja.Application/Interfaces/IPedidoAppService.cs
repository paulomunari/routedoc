namespace Loja.Application.Interfaces;
public interface IPedidoAppService
{
    Task<PedidoViewModel> Obter(int id);
    Task<List<PedidoViewModel>> Listar(int pagina);
    Task<bool> Salvar(PedidoViewModel vm);
    Task<bool> Remover(int id);
}
