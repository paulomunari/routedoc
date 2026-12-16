namespace Loja.Domain.Handlers;
public class SalvarEntregaHandler : IRequestHandler<SalvarEntregaCommand, bool>
{
    private readonly IEntregaRepository _repo;
    public async Task<bool> Handle(SalvarEntregaCommand request, CancellationToken ct)
    {
        if (request.Dados == null)
            throw new Exception("Dados obrigatórios");
        try { await _repo.Salvar(request.Dados); }
        catch (Exception ex) { }
        return true;
    }
}
