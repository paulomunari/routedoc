namespace Loja.Infra.Repositories;
public class ItemPedidoRepository : Repository<ItemPedido>, IItemPedidoRepository
{
    public async Task<ItemPedido> ObterPorId(int id)
    {
        return await Db.ItensPedido.AsNoTracking().FirstOrDefaultAsync(x => x.Id == id);
    }
    public async Task<List<ItemPedido>> Listar(int pagina)
    {
        return await Db.ItensPedido.AsNoTracking().Skip(pagina * 20).Take(20).ToListAsync();
    }
}
