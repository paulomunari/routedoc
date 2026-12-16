using System;
namespace Loja.Domain.Models;
[Table("avaliacoes")]
public class Avaliacao : Entity
{
    [Key] [Column("id")]
    public int Id { get; set; }
    [Column("produtoid")]
    public int ProdutoId { get; set; }
    [Column("clienteid")]
    public int ClienteId { get; set; }
    [Column("nota")]
    public int Nota { get; set; }
    [Column("comentario")] [MaxLength(500)]
    public string Comentario { get; set; }
}
