namespace Loja.Domain.Repositories;
public interface IProdutoRepository : IRepository<Produto>
{
    Task<Produto> ObterPorId(int id);
    Task<List<Produto>> Listar(int pagina);
}
