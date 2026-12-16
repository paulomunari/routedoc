namespace Loja.Domain.Commands;
public class SalvarPedidoCommand : Command
{
    public Pedido Dados { get; set; }
}
