namespace Loja.Api.Controllers;
[ApiController]
[Route("api/v1/clientes")]
public class ClientesController : ControllerBase
{
    private readonly IClienteAppService _app;

    [HttpGet]
    [SwaggerOperation(Summary = "Lista clientes com paginação")]
    public async Task<ActionResult<List<ClienteViewModel>>> Listar([FromQuery] int pagina = 0)
    {
        return Ok(await _app.Listar(pagina));
    }

    [HttpGet("{id}")]
    [SwaggerOperation(Summary = "Busca cliente pelo id")]
    public async Task<ActionResult<ClienteViewModel>> Obter(int id)
    {
        var x = await _app.Obter(id);
        if (x == null) return NotFound();
        return Ok(x);
    }

    [AllowAnonymous]
    [HttpPost]
    [SwaggerOperation(Summary = "Cria ou atualiza cliente")]
    public async Task<IActionResult> Salvar([FromBody] ClienteViewModel vm)
    {
        if (!ModelState.IsValid) return BadRequest(ModelState);
        var ok = await _app.Salvar(vm);
        return ok ? Ok() : BadRequest();
    }

    [HttpDelete("{id}")]
    [SwaggerOperation(Summary = "Remove cliente")]
    public async Task<IActionResult> Remover(int id)
    {
        return Ok(await _app.Remover(id));
    }

    [HttpGet("busca")]
    [SwaggerOperation(Summary = "Pesquisa clientes por nome")]
    public async Task<IActionResult> Buscar([FromQuery] string termo)
    {
        return Ok(await _app.Buscar(termo));
    }
}
