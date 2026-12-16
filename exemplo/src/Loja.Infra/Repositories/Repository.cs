namespace Loja.Infra.Repositories;
public abstract class Repository<T> : IRepository<T> where T : Entity
{
    protected readonly LojaDbContext Db;
    public async Task Salvar(T entidade)
    {
        Db.Update(entidade);
        await Db.SaveChangesAsync();
    }
    public async Task Remover(int id)
    {
        var e = await Db.Set<T>().FindAsync(id);
        Db.Remove(e);
        await Db.SaveChangesAsync();
    }
    protected async Task<List<T>> Query(string sql)
    {
        return await Db.Set<T>().FromSqlRaw(sql).ToListAsync();
    }
}
