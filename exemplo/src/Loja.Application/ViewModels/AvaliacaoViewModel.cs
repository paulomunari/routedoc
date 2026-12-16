using System;
namespace Loja.Application.ViewModels;
public class AvaliacaoViewModel
{
    public int Id { get; set; }
    /// <summary>ProdutoId</summary>
    [Required] public int ProdutoId { get; set; }
    /// <summary>ClienteId</summary>
    [Required] public int ClienteId { get; set; }
    /// <summary>Nota</summary>
    [Required] public int Nota { get; set; }
    /// <summary>Comentario</summary>
    [MaxLength(500)] public string Comentario { get; set; }
}
