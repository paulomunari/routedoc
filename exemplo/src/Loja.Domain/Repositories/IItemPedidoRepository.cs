namespace Loja.Domain.Repositories;
public interface IItemPedidoRepository : IRepository<ItemPedido>
{
    Task<ItemPedido> ObterPorId(int id);
    Task<List<ItemPedido>> Listar(int pagina);
}
