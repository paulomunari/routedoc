namespace Loja.Api.Controllers;
[ApiController]
[Route("api/v1/categorias")]
public class CategoriasController : ControllerBase
{
    private readonly ICategoriaAppService _app;

    [HttpGet]
    [SwaggerOperation(Summary = "Lista categorias com paginação")]
    public async Task<ActionResult<List<CategoriaViewModel>>> Listar([FromQuery] int pagina = 0)
    {
        return Ok(await _app.Listar(pagina));
    }

    [HttpGet("{id}")]
    [SwaggerOperation(Summary = "Busca categoria pelo id")]
    public async Task<ActionResult<CategoriaViewModel>> Obter(int id)
    {
        var x = await _app.Obter(id);
        if (x == null) return NotFound();
        return Ok(x);
    }

    [HttpPost]
    [SwaggerOperation(Summary = "Cria ou atualiza categoria")]
    public async Task<IActionResult> Salvar([FromBody] CategoriaViewModel vm)
    {
        if (!ModelState.IsValid) return BadRequest(ModelState);
        var ok = await _app.Salvar(vm);
        return ok ? Ok() : BadRequest();
    }

    [HttpDelete("{id}")]
    [SwaggerOperation(Summary = "Remove categoria")]
    public async Task<IActionResult> Remover(int id)
    {
        return Ok(await _app.Remover(id));
    }
}
