using System;
namespace Loja.Application.ViewModels;
public class EntregaViewModel
{
    public int Id { get; set; }
    /// <summary>PedidoId</summary>
    [Required] public int PedidoId { get; set; }
    /// <summary>Cep</summary>
    [Required] [MaxLength(9)] public string Cep { get; set; }
    /// <summary>Rastreio</summary>
    [MaxLength(40)] public string Rastreio { get; set; }
    /// <summary>Status</summary>
    [Required] [MaxLength(20)] public string Status { get; set; }
}
