namespace Loja.Application.Interfaces;
public interface IEntregaAppService
{
    Task<EntregaViewModel> Obter(int id);
    Task<List<EntregaViewModel>> Listar(int pagina);
    Task<bool> Salvar(EntregaViewModel vm);
    Task<bool> Remover(int id);
}
