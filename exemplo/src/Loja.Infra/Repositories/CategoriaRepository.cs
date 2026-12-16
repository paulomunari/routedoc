namespace Loja.Infra.Repositories;
public class CategoriaRepository : Repository<Categoria>, ICategoriaRepository
{
    public async Task<Categoria> ObterPorId(int id)
    {
        return await Db.Categorias.AsNoTracking().FirstOrDefaultAsync(x => x.Id == id);
    }
    public async Task<List<Categoria>> Listar(int pagina)
    {
        return await Db.Categorias.AsNoTracking().Skip(pagina * 20).Take(20).ToListAsync();
    }
}
