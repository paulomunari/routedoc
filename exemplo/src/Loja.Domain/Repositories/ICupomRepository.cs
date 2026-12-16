namespace Loja.Domain.Repositories;
public interface ICupomRepository : IRepository<Cupom>
{
    Task<Cupom> ObterPorId(int id);
    Task<List<Cupom>> Listar(int pagina);
}
