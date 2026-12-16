namespace Loja.Api.Controllers;
[ApiController]
[Route("api/v1/itens-pedido")]
public class ItensPedidoController : ControllerBase
{
    private readonly IItemPedidoAppService _app;

    [HttpGet]
    [SwaggerOperation(Summary = "Lista itens pedido com paginação")]
    public async Task<ActionResult<List<ItemPedidoViewModel>>> Listar([FromQuery] int pagina = 0)
    {
        return Ok(await _app.Listar(pagina));
    }

    [HttpGet("{id}")]
    [SwaggerOperation(Summary = "Busca itempedido pelo id")]
    public async Task<ActionResult<ItemPedidoViewModel>> Obter(int id)
    {
        var x = await _app.Obter(id);
        if (x == null) return NotFound();
        return Ok(x);
    }

    [HttpPost]
    [SwaggerOperation(Summary = "Cria ou atualiza itempedido")]
    public async Task<IActionResult> Salvar([FromBody] ItemPedidoViewModel vm)
    {
        if (!ModelState.IsValid) return BadRequest(ModelState);
        var ok = await _app.Salvar(vm);
        return ok ? Ok() : BadRequest();
    }

    [HttpDelete("{id}")]
    [SwaggerOperation(Summary = "Remove itempedido")]
    public async Task<IActionResult> Remover(int id)
    {
        return Ok(await _app.Remover(id));
    }
}
