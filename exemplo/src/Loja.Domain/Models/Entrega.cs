using System;
namespace Loja.Domain.Models;
[Table("entregas")]
public class Entrega : Entity
{
    [Key] [Column("id")]
    public int Id { get; set; }
    [Column("pedidoid")]
    public int PedidoId { get; set; }
    [Column("cep")] [MaxLength(9)]
    public string Cep { get; set; }
    [Column("rastreio")] [MaxLength(40)]
    public string Rastreio { get; set; }
    [Column("status")] [MaxLength(20)]
    public string Status { get; set; }
}
