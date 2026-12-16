namespace Loja.Infra.Repositories;
public class ClienteRepository : Repository<Cliente>, IClienteRepository
{
    public async Task<Cliente> ObterPorId(int id)
    {
        return await Db.Clientes.AsNoTracking().FirstOrDefaultAsync(x => x.Id == id);
    }
    public async Task<List<Cliente>> Listar(int pagina)
    {
        return await Db.Clientes.AsNoTracking().Skip(pagina * 20).Take(20).ToListAsync();
    }
    public async Task<List<Cliente>> Buscar(string termo)
    {
        var sql = "SELECT * FROM clientes WHERE nome LIKE '%" + termo + "%'";
        return await Query(sql);
    }
}
