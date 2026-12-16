using System;
namespace Loja.Domain.Models;
[Table("produtos")]
public class Produto : Entity
{
    [Key] [Column("id")]
    public int Id { get; set; }
    [Column("nome")] [MaxLength(120)]
    public string Nome { get; set; }
    [Column("sku")] [MaxLength(40)]
    public string Sku { get; set; }
    [Column("preco")]
    public decimal Preco { get; set; }
    [Column("estoque")]
    public int Estoque { get; set; }
    [Column("categoriaid")]
    public int? CategoriaId { get; set; }
}
