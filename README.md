# RouteDoc

Documentação viva de APIs, entre o Swagger e o Insomnia. O RouteDoc lê o código da sua API (C#/ASP.NET Core) ou um Swagger/OpenAPI e explica cada rota: o que recebe, por onde passa, quais tabelas lê e grava, o que pode dar errado e como corrigir.

**Página:** https://paulomunari.com.br/routedoc/ · **Baixar:** [RouteDoc.zip](https://github.com/paulomunari/routedoc/releases/latest/download/RouteDoc.zip) (sempre a versão mais recente)

![Painel do RouteDoc](screenshot.jpg)

## Como usar
Precisa só do Python 3.10 ou mais novo, sem instalar pacotes.

- **Windows:** dois cliques em `iniciar.bat`.
- **Linux e macOS:** `./iniciar.sh`.
- **Terminal:** `python routedoc.py` (com `--no-open` para não abrir o navegador).

O navegador abre em http://localhost:7777 (ou na próxima porta livre) com um guia rápido, que volta pelo botão **?**. Clique em **Ver um exemplo pronto** para conhecer a ferramenta com uma API de loja fictícia, ou abra o seu projeto:

- **Pasta do código** (C#/ASP.NET Core): análise completa.
- **Link da API**: cole o endereço que você abre no navegador para ver o Swagger. Se a página tiver vários documentos, escolha quais abrir. A última leitura fica salva e continua disponível se a API sair do ar.
- **Arquivo Swagger**: envie o `swagger.json`, mesmo que seja grande.

Para o resumo por IA (opcional), clique em **✦ IA**, escolha um provedor, siga os 3 passos e use **Testar conexão**.

## Principais recursos
- **Rotas explicadas** em linguagem simples, com entrada, saída, regras e fluxo até o banco (controller ou minimal API → serviços → handlers → repositórios → tabelas).
- **Problemas encontrados** por análise estática, com severidade, confiabilidade, trecho de código e correção sugerida; relatório em HTML/PDF, Markdown, CSV ou JSON.
- **Mapa interligado** de grupos, classes, tabelas e tipos, com modo foco e modo diferenças.
- **Cliente HTTP** recolhível, com ambientes, variáveis, encadeamento, histórico e cURL; exporta coleções Postman e Insomnia.
- **Testes automáticos**: roteiros com verificações de status, tempo, campos e contrato; rodam também na linha de comando, para CI, com relatório JUnit.
- **Comparar versões**: rotas novas e removidas, contratos alterados e breaking changes, em Markdown para o PR.
- **Banco de teste** somente leitura (MySQL, SQL Server, PostgreSQL, SQLite), com conexão detectada no projeto e conferência código × banco.
- Tema claro e escuro; interface em português, inglês e espanhol.

## Testes em CI
Na aba **Testes**, exporte o roteiro em **Relatório › Roteiro para CI** e rode no pipeline:

```
python routedoc.py test roteiro.json --var baseUrl=https://api-hml.exemplo.com --junit resultado.xml
```

- Segredos (token, senha, chaves) saem vazios no arquivo: passe com `--var token=...` ou pela variável de ambiente `RD_TOKEN`.
- Passos que gravam dados (POST, PUT, PATCH, DELETE) só rodam com `--allow-writes`.
- Código de saída: `0` passou tudo, `1` algum passo falhou, `2` erro no arquivo ou nos parâmetros.
- Exemplo de GitHub Actions em [`docs/ci-exemplo.yml`](docs/ci-exemplo.yml).

Os testes do próprio RouteDoc rodam com `python -m unittest discover -s tests`.

## Tecnologias
Python 3 (biblioteca padrão, servidor HTTP local), HTML, CSS e JavaScript puro, canvas para o grafo. Drivers de banco em Python puro incluídos em `vendor/` (PyMySQL, python-tds, pg8000).

Senhas e chaves ficam só no arquivo local `routedoc.config.json`, fora do git.

## Licença
[PolyForm Internal Use 1.0.0](LICENSE.md): qualquer pessoa ou empresa pode usar e modificar, inclusive no trabalho. Não é permitido vender nem redistribuir cópias, originais ou modificadas. Sem garantia: o autor não responde por danos causados pelo uso. Resumo nos [termos de uso](https://paulomunari.com.br/termos/).

Feito por [Paulo Munari](https://paulomunari.com.br/).
