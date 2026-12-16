using System;
namespace Loja.Application.ViewModels;
public class ProdutoViewModel
{
    public int Id { get; set; }
    /// <summary>Nome</summary>
    [Required] [MaxLength(120)] public string Nome { get; set; }
    /// <summary>Sku</summary>
    [Required] [MaxLength(40)] public string Sku { get; set; }
    /// <summary>Preco</summary>
    [Required] public decimal Preco { get; set; }
    /// <summary>Estoque</summary>
    [Required] public int Estoque { get; set; }
    /// <summary>CategoriaId</summary>
    public int? CategoriaId { get; set; }
}
