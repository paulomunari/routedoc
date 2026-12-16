namespace Loja.Application.Interfaces;
public interface IItemPedidoAppService
{
    Task<ItemPedidoViewModel> Obter(int id);
    Task<List<ItemPedidoViewModel>> Listar(int pagina);
    Task<bool> Salvar(ItemPedidoViewModel vm);
    Task<bool> Remover(int id);
}
