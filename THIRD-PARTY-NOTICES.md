# Componentes de terceiros

O RouteDoc inclui os seguintes componentes na pasta `vendor/`, sem modificações, cada um com a sua própria licença. Os textos completos das licenças estão nas pastas `*.dist-info` de cada pacote.

| Componente | Versão | Licença | Uso |
|---|---|---|---|
| [PyMySQL](https://github.com/PyMySQL/PyMySQL) | 1.2.4 | MIT | Conexão somente leitura com MySQL e MariaDB |
| [python-tds](https://github.com/denisenkom/pytds) | 1.17.1 | MIT | Conexão somente leitura com SQL Server |
| [pg8000](https://codeberg.org/tlocke/pg8000) | 1.31.8 | BSD-3-Clause | Conexão somente leitura com PostgreSQL |
| [scramp](https://codeberg.org/tlocke/scramp) | 1.5.0 | MIT-0 | Autenticação SCRAM usada pelo pg8000 |
| [asn1crypto](https://github.com/wbond/asn1crypto) | 1.5.1 | MIT | Dependência do pg8000 e do scramp |
| [python-dateutil](https://github.com/dateutil/dateutil) | 4.0.0 | BSD-3-Clause | Datas e fusos usados pelos drivers |
| [tzdata](https://github.com/python/tzdata) | 2026.6 | Apache-2.0 | Base de fusos horários |

## Serviços opcionais

Só são usados se você configurar, e as chaves ficam apenas no seu computador (`routedoc.config.json`):

| Serviço | Uso |
|---|---|
| Ollama, LM Studio | Resumo das rotas por IA rodando no seu próprio computador |
| Groq, Google Gemini, OpenRouter | Resumo das rotas por IA nos planos gratuitos desses serviços, sujeitos aos termos de cada um |
