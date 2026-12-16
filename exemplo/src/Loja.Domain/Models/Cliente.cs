using System;
namespace Loja.Domain.Models;
[Table("clientes")]
public class Cliente : Entity
{
    [Key] [Column("id")]
    public int Id { get; set; }
    [Column("nome")] [MaxLength(120)]
    public string Nome { get; set; }
    [Column("email")] [MaxLength(150)]
    public string Email { get; set; }
    [Column("cpf")] [MaxLength(14)]
    public string Cpf { get; set; }
    [Column("ativo")]
    public bool Ativo { get; set; }
    [Column("criadoem")]
    public DateTime CriadoEm { get; set; }
}
