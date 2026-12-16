using System;
namespace Loja.Domain.Models;
[Table("pagamentos")]
public class Pagamento : Entity
{
    [Key] [Column("id")]
    public int Id { get; set; }
    [Column("pedidoid")]
    public int PedidoId { get; set; }
    [Column("valor")]
    public decimal Valor { get; set; }
    [Column("metodo")] [MaxLength(20)]
    public string Metodo { get; set; }
    [Column("aprovado")]
    public bool Aprovado { get; set; }
}
