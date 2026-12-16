namespace Loja.Application.Interfaces;
public interface IClienteAppService
{
    Task<ClienteViewModel> Obter(int id);
    Task<List<ClienteViewModel>> Listar(int pagina);
    Task<bool> Salvar(ClienteViewModel vm);
    Task<bool> Remover(int id);
}
