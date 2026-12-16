namespace Loja.Domain.Handlers;
public class SalvarClienteHandler : IRequestHandler<SalvarClienteCommand, bool>
{
    private readonly IClienteRepository _repo;
    public async Task<bool> Handle(SalvarClienteCommand request, CancellationToken ct)
    {
        if (request.Dados == null)
            throw new Exception("Dados obrigatórios");
        await _repo.Salvar(request.Dados);
        return true;
    }
}
