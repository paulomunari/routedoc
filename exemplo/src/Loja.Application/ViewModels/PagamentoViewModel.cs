using System;
namespace Loja.Application.ViewModels;
public class PagamentoViewModel
{
    public int Id { get; set; }
    /// <summary>PedidoId</summary>
    [Required] public int PedidoId { get; set; }
    /// <summary>Valor</summary>
    [Required] public decimal Valor { get; set; }
    /// <summary>Metodo</summary>
    [Required] [MaxLength(20)] public string Metodo { get; set; }
    /// <summary>Aprovado</summary>
    [Required] public bool Aprovado { get; set; }
}
