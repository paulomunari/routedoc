namespace Loja.Domain.Handlers;
public class SalvarCupomHandler : IRequestHandler<SalvarCupomCommand, bool>
{
    private readonly ICupomRepository _repo;
    public async Task<bool> Handle(SalvarCupomCommand request, CancellationToken ct)
    {
        if (request.Dados == null)
            throw new Exception("Dados obrigatórios");
        await _repo.Salvar(request.Dados);
        return true;
    }
}
