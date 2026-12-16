namespace Loja.Api.Controllers;
[ApiController]
[Route("api/v1/avaliacoes")]
public class AvaliacoesController : ControllerBase
{
    private readonly IAvaliacaoAppService _app;

    [HttpGet]
    [SwaggerOperation(Summary = "Lista avaliacoes com paginação")]
    public async Task<ActionResult<List<AvaliacaoViewModel>>> Listar([FromQuery] int pagina = 0)
    {
        return Ok(await _app.Listar(pagina));
    }

    [HttpGet("{id}")]
    [SwaggerOperation(Summary = "Busca avaliacao pelo id")]
    public async Task<ActionResult<AvaliacaoViewModel>> Obter(int id)
    {
        var x = await _app.Obter(id);
        if (x == null) return NotFound();
        return Ok(x);
    }

    [AllowAnonymous]
    [HttpPost]
    [SwaggerOperation(Summary = "Cria ou atualiza avaliacao")]
    public async Task<IActionResult> Salvar([FromBody] AvaliacaoViewModel vm)
    {
        if (!ModelState.IsValid) return BadRequest(ModelState);
        var ok = await _app.Salvar(vm);
        return ok ? Ok() : BadRequest();
    }

    [HttpDelete("{id}")]
    [SwaggerOperation(Summary = "Remove avaliacao")]
    public async Task<IActionResult> Remover(int id)
    {
        return Ok(await _app.Remover(id));
    }

    [HttpPost("detalhes")]
    [SwaggerOperation(Summary = "Carrega vários registros de avaliacao com detalhes")]
    public async Task<IActionResult> Detalhes([FromBody] List<int> ids)
    {
        return Ok(await _app.ListarComDetalhes(ids));
    }
}
