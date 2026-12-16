namespace Loja.Api.Controllers;
[ApiController]
[Route("api/v1/pagamentos")]
public class PagamentosController : ControllerBase
{
    private readonly IPagamentoAppService _app;

    [HttpGet]
    [SwaggerOperation(Summary = "Lista pagamentos com paginação")]
    public async Task<ActionResult<List<PagamentoViewModel>>> Listar([FromQuery] int pagina = 0)
    {
        return Ok(await _app.Listar(pagina));
    }

    [HttpGet("{id}")]
    [SwaggerOperation(Summary = "Busca pagamento pelo id")]
    public async Task<ActionResult<PagamentoViewModel>> Obter(int id)
    {
        var x = await _app.Obter(id);
        if (x == null) return NotFound();
        return Ok(x);
    }

    [HttpPost]
    [SwaggerOperation(Summary = "Cria ou atualiza pagamento")]
    public async Task<IActionResult> Salvar([FromBody] PagamentoViewModel vm)
    {
        if (!ModelState.IsValid) return BadRequest(ModelState);
        var ok = await _app.Salvar(vm);
        return ok ? Ok() : BadRequest();
    }

    [HttpDelete("{id}")]
    [SwaggerOperation(Summary = "Remove pagamento")]
    public async Task<IActionResult> Remover(int id)
    {
        return Ok(await _app.Remover(id));
    }
}
