namespace Loja.Domain.Handlers;
public class SalvarItemPedidoHandler : IRequestHandler<SalvarItemPedidoCommand, bool>
{
    private readonly IItemPedidoRepository _repo;
    public async Task<bool> Handle(SalvarItemPedidoCommand request, CancellationToken ct)
    {
        if (request.Dados == null)
            throw new Exception("Dados obrigatórios");
        await _repo.Salvar(request.Dados);
        return true;
    }
}
