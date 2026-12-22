namespace Loja.Infra.Data;
public class LojaDbContext : DbContext
{
    public DbSet<Cliente> Clientes { get; set; }
    public DbSet<Produto> Produtos { get; set; }
    public DbSet<Categoria> Categorias { get; set; }
    public DbSet<Pedido> Pedidos { get; set; }
    public DbSet<ItemPedido> ItensPedido { get; set; }
    public DbSet<Pagamento> Pagamentos { get; set; }
    public DbSet<Entrega> Entregas { get; set; }
    public DbSet<Cupom> Cupons { get; set; }
    public DbSet<Avaliacao> Avaliacoes { get; set; }
    public DbSet<MovimentoEstoque> MovimentosEstoque { get; set; }

    protected override void OnModelCreating(ModelBuilder modelBuilder)
    {
        modelBuilder.Entity<MovimentoEstoque>(e =>
        {
            e.ToTable("movimentos_estoque");
            e.Property(x => x.ProdutoId).HasColumnName("produto_id");
            e.Property(x => x.CriadoEm).HasColumnName("criado_em");
        });
    }
}
