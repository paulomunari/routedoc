namespace Loja.Domain.Handlers;
public class SalvarCategoriaHandler : IRequestHandler<SalvarCategoriaCommand, bool>
{
    private readonly ICategoriaRepository _repo;
    public async Task<bool> Handle(SalvarCategoriaCommand request, CancellationToken ct)
    {
        if (request.Dados == null)
            throw new Exception("Dados obrigatórios");
        await _repo.Salvar(request.Dados);
        return true;
    }
}
