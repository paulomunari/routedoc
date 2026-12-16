using System;
namespace Loja.Application.ViewModels;
public class ItemPedidoViewModel
{
    public int Id { get; set; }
    /// <summary>PedidoId</summary>
    [Required] public int PedidoId { get; set; }
    /// <summary>ProdutoId</summary>
    [Required] public int ProdutoId { get; set; }
    /// <summary>Quantidade</summary>
    [Required] public int Quantidade { get; set; }
    /// <summary>PrecoUnitario</summary>
    [Required] public decimal PrecoUnitario { get; set; }
}
