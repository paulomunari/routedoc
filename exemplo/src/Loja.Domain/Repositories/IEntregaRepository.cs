namespace Loja.Domain.Repositories;
public interface IEntregaRepository : IRepository<Entrega>
{
    Task<Entrega> ObterPorId(int id);
    Task<List<Entrega>> Listar(int pagina);
}
