namespace Loja.Api.Endpoints;
public record EntradaEstoqueDto(int ProdutoId, int Quantidade, string Motivo);
public record SaldoEstoqueDto(int ProdutoId, string Nome, int Saldo);
public static class EstoqueEndpoints
{
    public static IEndpointRouteBuilder MapEstoque(this IEndpointRouteBuilder rotas)
    {
        var estoque = rotas.MapGroup("/estoque").WithTags("Estoque").RequireAuthorization();

        estoque.MapGet("/{produtoId:int}", async (int produtoId, LojaDbContext db) =>
        {
            var produto = await db.Produtos.AsNoTracking().FirstOrDefaultAsync(x => x.Id == produtoId);
            if (produto == null) return Results.NotFound();
            return Results.Ok(new SaldoEstoqueDto(produto.Id, produto.Nome, produto.Estoque));
        }).WithName("ObterSaldo").WithSummary("Mostra o saldo de um produto").Produces<SaldoEstoqueDto>();

        estoque.MapGet("/movimentos", async (LojaDbContext db, int pagina = 0) =>
            await db.MovimentosEstoque.AsNoTracking().Include(x => x.Produto).Skip(pagina * 20).Take(20).ToListAsync())
            .WithName("ListarMovimentos").WithSummary("Lista entradas e saídas do estoque").Produces<List<MovimentoEstoque>>();

        estoque.MapPost("/entradas", RegistrarEntrada).WithSummary("Registra a entrada de um produto");
        return rotas;
    }

    private static async Task<IResult> RegistrarEntrada(EntradaEstoqueDto dto, LojaDbContext db)
    {
        if (dto.Quantidade <= 0) return Results.BadRequest("A quantidade precisa ser maior que zero");
        var produto = await db.Produtos.FindAsync(dto.ProdutoId);
        if (produto == null) return Results.NotFound();
        produto.Estoque += dto.Quantidade;
        db.MovimentosEstoque.Add(new MovimentoEstoque { ProdutoId = produto.Id, Quantidade = dto.Quantidade, Motivo = dto.Motivo });
        await db.SaveChangesAsync();
        return Results.NoContent();
    }
}
