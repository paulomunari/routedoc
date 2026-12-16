namespace Loja.Api.Controllers;
[ApiController]
[Route("api/v1/entregas")]
public class EntregasController : ControllerBase
{
    private readonly IEntregaAppService _app;

    [HttpGet]
    [SwaggerOperation(Summary = "Lista entregas com paginação")]
    public async Task<ActionResult<List<EntregaViewModel>>> Listar([FromQuery] int pagina = 0)
    {
        return Ok(await _app.Listar(pagina));
    }

    [HttpGet("{id}")]
    [SwaggerOperation(Summary = "Busca entrega pelo id")]
    public async Task<ActionResult<EntregaViewModel>> Obter(int id)
    {
        var x = await _app.Obter(id);
        if (x == null) return NotFound();
        return Ok(x);
    }

    [HttpPost]
    [SwaggerOperation(Summary = "Cria ou atualiza entrega")]
    public async Task<IActionResult> Salvar([FromBody] EntregaViewModel vm)
    {
        if (!ModelState.IsValid) BadRequest(ModelState);
        var ok = await _app.Salvar(vm);
        return ok ? Ok() : BadRequest();
    }

    [HttpDelete("{id}")]
    [SwaggerOperation(Summary = "Remove entrega")]
    public async Task<IActionResult> Remover(int id)
    {
        return Ok(await _app.Remover(id));
    }
}
