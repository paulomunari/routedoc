namespace Loja.Infra.Repositories;
public class EntregaRepository : Repository<Entrega>, IEntregaRepository
{
    public async Task<Entrega> ObterPorId(int id)
    {
        return await Db.Entregas.AsNoTracking().FirstOrDefaultAsync(x => x.Id == id);
    }
    public async Task<List<Entrega>> Listar(int pagina)
    {
        return await Db.Entregas.AsNoTracking().Skip(pagina * 20).Take(20).ToListAsync();
    }
}
