namespace Loja.Domain.Repositories;
public interface ICategoriaRepository : IRepository<Categoria>
{
    Task<Categoria> ObterPorId(int id);
    Task<List<Categoria>> Listar(int pagina);
}
