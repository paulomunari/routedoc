namespace Loja.Domain.Repositories;
public interface IAvaliacaoRepository : IRepository<Avaliacao>
{
    Task<Avaliacao> ObterPorId(int id);
    Task<List<Avaliacao>> Listar(int pagina);
}
