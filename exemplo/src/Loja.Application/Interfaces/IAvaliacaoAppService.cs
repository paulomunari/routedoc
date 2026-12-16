namespace Loja.Application.Interfaces;
public interface IAvaliacaoAppService
{
    Task<AvaliacaoViewModel> Obter(int id);
    Task<List<AvaliacaoViewModel>> Listar(int pagina);
    Task<bool> Salvar(AvaliacaoViewModel vm);
    Task<bool> Remover(int id);
}
