namespace Loja.Api.Controllers;
[ApiController]
[Route("api/v1/pedidos")]
public class PedidosController : ControllerBase
{
    private readonly IPedidoAppService _app;

    [HttpGet]
    [SwaggerOperation(Summary = "Lista pedidos com paginação")]
    public async Task<ActionResult<List<PedidoViewModel>>> Listar([FromQuery] int pagina = 0)
    {
        return Ok(await _app.Listar(pagina));
    }

    [HttpGet("{id}")]
    [SwaggerOperation(Summary = "Busca pedido pelo id")]
    public async Task<ActionResult<PedidoViewModel>> Obter(int id)
    {
        var x = await _app.Obter(id);
        if (x == null) return NotFound();
        return Ok(x);
    }

    [HttpPost]
    [SwaggerOperation(Summary = "Cria ou atualiza pedido")]
    public async Task<IActionResult> Salvar([FromBody] PedidoViewModel vm)
    {
        if (!ModelState.IsValid) BadRequest(ModelState);
        var ok = await _app.Salvar(vm);
        return ok ? Ok() : BadRequest();
    }

    [HttpDelete("{id}")]
    [SwaggerOperation(Summary = "Remove pedido")]
    public async Task<IActionResult> Remover(int id)
    {
        return Ok(await _app.Remover(id));
    }

    [HttpPost("detalhes")]
    [SwaggerOperation(Summary = "Carrega vários registros de pedido com detalhes")]
    public async Task<IActionResult> Detalhes([FromBody] List<int> ids)
    {
        return Ok(await _app.ListarComDetalhes(ids));
    }
}
