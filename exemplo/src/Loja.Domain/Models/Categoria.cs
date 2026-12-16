using System;
namespace Loja.Domain.Models;
[Table("categorias")]
public class Categoria : Entity
{
    [Key] [Column("id")]
    public int Id { get; set; }
    [Column("nome")] [MaxLength(80)]
    public string Nome { get; set; }
    [Column("slug")] [MaxLength(80)]
    public string Slug { get; set; }
}
