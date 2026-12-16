namespace Loja.Domain.Repositories;
public interface IPagamentoRepository : IRepository<Pagamento>
{
    Task<Pagamento> ObterPorId(int id);
    Task<List<Pagamento>> Listar(int pagina);
}
