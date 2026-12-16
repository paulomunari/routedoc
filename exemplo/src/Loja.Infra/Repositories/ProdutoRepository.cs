namespace Loja.Infra.Repositories;
public class ProdutoRepository : Repository<Produto>, IProdutoRepository
{
    public async Task<Produto> ObterPorId(int id)
    {
        return await Db.Produtos.AsNoTracking().FirstOrDefaultAsync(x => x.Id == id);
    }
    public async Task<List<Produto>> Listar(int pagina)
    {
        return await Db.Produtos.AsNoTracking().Skip(pagina * 20).Take(20).ToListAsync();
    }
    public async Task<List<Produto>> Buscar(string termo)
    {
        var sql = "SELECT * FROM produtos WHERE nome LIKE '%" + termo + "%'";
        return await Query(sql);
    }
}
