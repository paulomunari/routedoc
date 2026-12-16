using System;
namespace Loja.Application.ViewModels;
public class CupomViewModel
{
    public int Id { get; set; }
    /// <summary>Codigo</summary>
    [Required] [MaxLength(30)] public string Codigo { get; set; }
    /// <summary>Percentual</summary>
    [Required] public decimal Percentual { get; set; }
    /// <summary>ValidoAte</summary>
    public DateTime? ValidoAte { get; set; }
}
