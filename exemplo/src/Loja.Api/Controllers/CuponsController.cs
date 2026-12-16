namespace Loja.Api.Controllers;
[ApiController]
[Route("api/v1/cupons")]
public class CuponsController : ControllerBase
{
    private readonly ICupomAppService _app;

    [HttpGet]
    [SwaggerOperation(Summary = "Lista cupons com paginação")]
    public async Task<ActionResult<List<CupomViewModel>>> Listar([FromQuery] int pagina = 0)
    {
        return Ok(await _app.Listar(pagina));
    }

    [HttpGet("{id}")]
    [SwaggerOperation(Summary = "Busca cupom pelo id")]
    public async Task<ActionResult<CupomViewModel>> Obter(int id)
    {
        var x = await _app.Obter(id);
        if (x == null) return NotFound();
        return Ok(x);
    }

    [HttpPost]
    [SwaggerOperation(Summary = "Cria ou atualiza cupom")]
    public async Task<IActionResult> Salvar([FromBody] CupomViewModel vm)
    {
        if (!ModelState.IsValid) BadRequest(ModelState);
        var ok = await _app.Salvar(vm);
        return ok ? Ok() : BadRequest();
    }

    [HttpDelete("{id}")]
    [SwaggerOperation(Summary = "Remove cupom")]
    public async Task<IActionResult> Remover(int id)
    {
        return Ok(await _app.Remover(id));
    }
}
