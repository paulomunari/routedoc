namespace Loja.Domain.Handlers;
public class SalvarPedidoHandler : IRequestHandler<SalvarPedidoCommand, bool>
{
    private readonly IPedidoRepository _repo;
    public async Task<bool> Handle(SalvarPedidoCommand request, CancellationToken ct)
    {
        if (request.Dados == null)
            throw new Exception("Dados obrigatórios");
        await _repo.Salvar(request.Dados);
        return true;
    }
}
