namespace Loja.Domain.Handlers;
public class SalvarPagamentoHandler : IRequestHandler<SalvarPagamentoCommand, bool>
{
    private readonly IPagamentoRepository _repo;
    public async Task<bool> Handle(SalvarPagamentoCommand request, CancellationToken ct)
    {
        if (request.Dados == null)
            throw new Exception("Dados obrigatórios");
        try { await _repo.Salvar(request.Dados); }
        catch (Exception ex) { }
        return true;
    }
}
