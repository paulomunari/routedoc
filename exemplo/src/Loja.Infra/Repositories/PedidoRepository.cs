namespace Loja.Infra.Repositories;
public class PedidoRepository : Repository<Pedido>, IPedidoRepository
{
    public async Task<Pedido> ObterPorId(int id)
    {
        return await Db.Pedidos.AsNoTracking().FirstOrDefaultAsync(x => x.Id == id);
    }
    public async Task<List<Pedido>> Listar(int pagina)
    {
        return await Db.Pedidos.AsNoTracking().Skip(pagina * 20).Take(20).ToListAsync();
    }
}
