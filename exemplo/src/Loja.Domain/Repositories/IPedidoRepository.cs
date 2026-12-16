namespace Loja.Domain.Repositories;
public interface IPedidoRepository : IRepository<Pedido>
{
    Task<Pedido> ObterPorId(int id);
    Task<List<Pedido>> Listar(int pagina);
}
