namespace Loja.Domain.Handlers;
public class SalvarProdutoHandler : IRequestHandler<SalvarProdutoCommand, bool>
{
    private readonly IProdutoRepository _repo;
    public async Task<bool> Handle(SalvarProdutoCommand request, CancellationToken ct)
    {
        if (request.Dados == null)
            throw new Exception("Dados obrigatórios");
        await _repo.Salvar(request.Dados);
        return true;
    }
}
