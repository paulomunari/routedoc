using System;
namespace Loja.Domain.Models;
[Table("cupons")]
public class Cupom : Entity
{
    [Key] [Column("id")]
    public int Id { get; set; }
    [Column("codigo")] [MaxLength(30)]
    public string Codigo { get; set; }
    [Column("percentual")]
    public decimal Percentual { get; set; }
    [Column("validoate")]
    public DateTime? ValidoAte { get; set; }
}
