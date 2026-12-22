using System;
namespace Loja.Domain.Models;
public class MovimentoEstoque : Entity
{
    public int Id { get; set; }
    public int ProdutoId { get; set; }
    public Produto Produto { get; set; }
    public int Quantidade { get; set; }
    [MaxLength(120)]
    public string Motivo { get; set; }
    public DateTime CriadoEm { get; set; }
}
