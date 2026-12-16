using System;
namespace Loja.Domain.Models;
[Table("itens_pedido")]
public class ItemPedido : Entity
{
    [Key] [Column("id")]
    public int Id { get; set; }
    [Column("pedidoid")]
    public int PedidoId { get; set; }
    [Column("produtoid")]
    public int ProdutoId { get; set; }
    [Column("quantidade")]
    public int Quantidade { get; set; }
    [Column("precounitario")]
    public decimal PrecoUnitario { get; set; }
}
