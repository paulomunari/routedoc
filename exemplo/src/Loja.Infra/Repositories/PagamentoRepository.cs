namespace Loja.Infra.Repositories;
public class PagamentoRepository : Repository<Pagamento>, IPagamentoRepository
{
    public async Task<Pagamento> ObterPorId(int id)
    {
        return await Db.Pagamentos.AsNoTracking().FirstOrDefaultAsync(x => x.Id == id);
    }
    public async Task<List<Pagamento>> Listar(int pagina)
    {
        return await Db.Pagamentos.AsNoTracking().Skip(pagina * 20).Take(20).ToListAsync();
    }
}
