namespace Loja.Api.Controllers;
[ApiController]
[Route("api/v1/produtos")]
public class ProdutosController : ControllerBase
{
    private readonly IProdutoAppService _app;

    [HttpGet]
    [SwaggerOperation(Summary = "Lista produtos com paginação")]
    public async Task<ActionResult<List<ProdutoViewModel>>> Listar([FromQuery] int pagina = 0)
    {
        return Ok(await _app.Listar(pagina));
    }

    [HttpGet("{id}")]
    [SwaggerOperation(Summary = "Busca produto pelo id")]
    public async Task<ActionResult<ProdutoViewModel>> Obter(int id)
    {
        var x = await _app.Obter(id);
        if (x == null) return NotFound();
        return Ok(x);
    }

    [HttpPost]
    [SwaggerOperation(Summary = "Cria ou atualiza produto")]
    public async Task<IActionResult> Salvar([FromBody] ProdutoViewModel vm)
    {
        if (!ModelState.IsValid) return BadRequest(ModelState);
        var ok = await _app.Salvar(vm);
        return ok ? Ok() : BadRequest();
    }

    [HttpDelete("{id}")]
    [SwaggerOperation(Summary = "Remove produto")]
    public async Task<IActionResult> Remover(int id)
    {
        return Ok(await _app.Remover(id));
    }

    [HttpGet("busca")]
    [SwaggerOperation(Summary = "Pesquisa produtos por nome")]
    public async Task<IActionResult> Buscar([FromQuery] string termo)
    {
        return Ok(await _app.Buscar(termo));
    }

    [HttpPost("detalhes")]
    [SwaggerOperation(Summary = "Carrega vários registros de produto com detalhes")]
    public async Task<IActionResult> Detalhes([FromBody] List<int> ids)
    {
        return Ok(await _app.ListarComDetalhes(ids));
    }
}
