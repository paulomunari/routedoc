using System;
namespace Loja.Application.ViewModels;
public class CategoriaViewModel
{
    public int Id { get; set; }
    /// <summary>Nome</summary>
    [Required] [MaxLength(80)] public string Nome { get; set; }
    /// <summary>Slug</summary>
    [Required] [MaxLength(80)] public string Slug { get; set; }
}
