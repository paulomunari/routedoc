namespace Loja.Infra.Repositories;
public class CupomRepository : Repository<Cupom>, ICupomRepository
{
    public async Task<Cupom> ObterPorId(int id)
    {
        return await Db.Cupons.AsNoTracking().FirstOrDefaultAsync(x => x.Id == id);
    }
    public async Task<List<Cupom>> Listar(int pagina)
    {
        return await Db.Cupons.AsNoTracking().Skip(pagina * 20).Take(20).ToListAsync();
    }
}
