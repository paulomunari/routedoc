var builder = WebApplication.CreateBuilder(args);
builder.Services.AddControllers();
builder.Services.AddSwaggerGen();
builder.Services.AddDbContext<LojaDbContext>();
var app = builder.Build();
app.MapControllers();
app.MapGroup("/api/v1").MapEstoque();
app.Run();
