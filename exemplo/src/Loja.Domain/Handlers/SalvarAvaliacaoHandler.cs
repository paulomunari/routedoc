namespace Loja.Domain.Handlers;
public class SalvarAvaliacaoHandler : IRequestHandler<SalvarAvaliacaoCommand, bool>
{
    private readonly IAvaliacaoRepository _repo;
    public async Task<bool> Handle(SalvarAvaliacaoCommand request, CancellationToken ct)
    {
        if (request.Dados == null)
            throw new Exception("Dados obrigatórios");
        await _repo.Salvar(request.Dados);
        return true;
    }
}
