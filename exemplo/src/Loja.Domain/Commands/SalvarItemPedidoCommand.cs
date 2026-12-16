namespace Loja.Domain.Commands;
public class SalvarItemPedidoCommand : Command
{
    public ItemPedido Dados { get; set; }
}
