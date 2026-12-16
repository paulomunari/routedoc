namespace Loja.Infra.Repositories;
public class AvaliacaoRepository : Repository<Avaliacao>, IAvaliacaoRepository
{
    public async Task<Avaliacao> ObterPorId(int id)
    {
        return await Db.Avaliacoes.AsNoTracking().FirstOrDefaultAsync(x => x.Id == id);
    }
    public async Task<List<Avaliacao>> Listar(int pagina)
    {
        return await Db.Avaliacoes.AsNoTracking().Skip(pagina * 20).Take(20).ToListAsync();
    }
}
