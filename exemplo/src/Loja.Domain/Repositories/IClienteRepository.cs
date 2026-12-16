namespace Loja.Domain.Repositories;
public interface IClienteRepository : IRepository<Cliente>
{
    Task<Cliente> ObterPorId(int id);
    Task<List<Cliente>> Listar(int pagina);
}
