using System;
namespace Loja.Domain.Models;
[Table("pedidos")]
public class Pedido : Entity
{
    [Key] [Column("id")]
    public int Id { get; set; }
    [Column("clienteid")]
    public int ClienteId { get; set; }
    [Column("total")]
    public decimal Total { get; set; }
    [Column("status")] [MaxLength(20)]
    public string Status { get; set; }
    [Column("criadoem")]
    public DateTime CriadoEm { get; set; }
}
