using System;
namespace Loja.Application.ViewModels;
public class PedidoViewModel
{
    public int Id { get; set; }
    /// <summary>ClienteId</summary>
    [Required] public int ClienteId { get; set; }
    /// <summary>Total</summary>
    [Required] public decimal Total { get; set; }
    /// <summary>Status</summary>
    [Required] [MaxLength(20)] public string Status { get; set; }
    /// <summary>CriadoEm</summary>
    [Required] public DateTime CriadoEm { get; set; }
}
