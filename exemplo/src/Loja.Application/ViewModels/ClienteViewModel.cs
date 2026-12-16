using System;
namespace Loja.Application.ViewModels;
public class ClienteViewModel
{
    public int Id { get; set; }
    /// <summary>Nome</summary>
    [Required] [MaxLength(120)] public string Nome { get; set; }
    /// <summary>Email</summary>
    [Required] [MaxLength(150)] public string Email { get; set; }
    /// <summary>Cpf</summary>
    [MaxLength(14)] public string Cpf { get; set; }
    /// <summary>Ativo</summary>
    [Required] public bool Ativo { get; set; }
    /// <summary>CriadoEm</summary>
    [Required] public DateTime CriadoEm { get; set; }
}
