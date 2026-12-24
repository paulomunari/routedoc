"""Gera as páginas de apresentação (index.html, en/index.html, es/index.html) a partir de um só modelo.

Uso: python tools/gerar_paginas.py
"""
import json
import os

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE = 'https://paulomunari.com.br/routedoc/'
REPO = 'https://github.com/paulomunari/routedoc'
ZIP = REPO + '/releases/latest/download/RouteDoc.zip'
SUB = {'pt': '', 'en': 'en/', 'es': 'es/'}  # pasta das capturas de cada idioma
GA = 'G-0KH0N44Y2N'

LANGS = {
    'pt': {'dir': '', 'html': 'pt-BR', 'og': 'pt_BR', 'nome': 'Português'},
    'en': {'dir': 'en/', 'html': 'en', 'og': 'en_US', 'nome': 'English'},
    'es': {'dir': 'es/', 'html': 'es', 'og': 'es_ES', 'nome': 'Español'},
}

T = {
    'pt': {
        'title': 'RouteDoc: documentar API C# grátis | Paulo Munari',
        'desc': 'Ferramenta grátis que lê sua API em C# ou o Swagger e explica cada rota, do controller às tabelas do banco, com problemas apontados e testes.',
        'ogt': 'RouteDoc: sua API explicada, rota por rota',
        'ogalt': 'Painel do RouteDoc com rotas, problemas e tabelas de uma API de exemplo',
        'voltar': 'paulomunari.com.br', 'nav': ['Recursos', 'Galeria', 'Como usar'],
        'menu': 'Abrir menu', 'fecharmenu': 'Fechar menu', 'tema': 'Alternar tema claro e escuro', 'idioma': 'Idioma',
        'h1': 'Sua API explicada, <span class="g">rota por rota</span>',
        'lead': 'O RouteDoc lê o código da sua API e mostra o que cada rota faz, por onde passa, quais tabelas lê e grava, o que pode dar errado e como corrigir. Com cliente HTTP, testes automáticos e comparação de versões.',
        'dl': 'Baixar grátis', 'versao': 'Versão', 'dlinfo': 'ZIP · Windows, macOS e Linux (Python 3.10+)',
        'code': 'Ver código no GitHub',
        'apponly': 'A ferramenta tem interface em português, inglês e espanhol.',
        'galt': 'Galeria', 'gsub': 'Capturas com dados fictícios, da API de exemplo que acompanha o download.',
        'shots': [
            ('painel', 'Painel', 'Painel com números do projeto, rotas por grupo, problemas por tipo e tabelas mais usadas'),
            ('rota', 'Rota explicada', 'Detalhe de uma rota GET com explicação em linguagem simples, fluxo e cliente HTTP ao lado'),
            ('mapa', 'Mapa interligado', 'Mapa em grafo ligando grupos de rotas às tabelas que compartilham'),
            ('problemas', 'Problemas', 'Lista de problemas no tema claro, com severidade, trecho de código e correção sugerida'),
        ],
        'rect': 'Recursos',
        'feats': [
            ('Rotas em linguagem simples', 'O que a rota recebe, o que acontece por dentro, quando recusa e o que devolve.'),
            ('Fluxo até o banco', 'Controller, minimal API, FastEndpoints ou Wolverine → serviços → handlers (inclusive MediatR) → repositórios ou Entity Framework → tabelas, com leitura e gravação.'),
            ('Problemas com correção', 'SQL concatenado, exceção engolida, consulta em laço e mais, com severidade e confiabilidade.'),
            ('Mapa interligado', 'Grafo de grupos, classes, tabelas e tipos, com foco e modo diferenças.'),
            ('Cliente e testes', 'Ambientes, variáveis, encadeamento e roteiros automáticos com relatório JUnit.'),
            ('Comparar versões', 'Rotas novas e removidas, contratos alterados e breaking changes, prontos para o PR.'),
            ('Banco de teste', 'Consulta somente leitura (MySQL, SQL Server, PostgreSQL, SQLite) e conferência código × banco.'),
            ('Qualquer stack via Swagger', 'Node, Java, Python, Go: cole o endereço da página do Swagger ou envie o swagger.json. Funciona com APIs de mais de mil rotas.'),
        ],
        'howt': 'Como usar',
        'steps': [
            '<b>Baixe</b> e descompacte. Precisa só do Python 3.10 ou mais novo, sem instalar pacotes.',
            '<b>Abra</b> o <code>iniciar.bat</code> (Windows) ou rode o comando abaixo; o navegador abre em localhost:7777.',
            '<b>Escolha a pasta</b> da solução (ou cole o link do Swagger). Para conhecer, clique em <b>Ver um exemplo pronto</b>.',
        ],
        'faqt': 'Perguntas frequentes',
        'faq': [
            ('Como documentar uma API em C# que não tem documentação?', 'Escolha a pasta da solução ASP.NET Core. O RouteDoc lê os controllers, serviços e repositórios e gera a documentação da API a partir do próprio código, mesmo sem comentários nem Swagger.'),
            ('Dá para mapear as rotas e as tabelas que cada uma usa?', 'Dá. Cada rota mostra o caminho do controller até o banco, e o mapa interligado mostra quais rotas usam a mesma tabela.'),
            ('Qual é a diferença para o Swagger?', 'O Swagger descreve a entrada e a saída. O RouteDoc mostra também o que acontece entre uma e outra: regras, consultas, tabelas e possíveis problemas. Se você já tem um Swagger, ele pode ser o ponto de partida.'),
            ('É gratuito?', 'Sim. Pessoas e empresas podem usar e modificar de graça, inclusive no trabalho; só não é permitido vender nem redistribuir. O código está no GitHub e não é preciso criar conta.'),
        ],
        'privacy': 'O RouteDoc roda no seu computador e guarda projetos, senhas e histórico só nele, na pasta do programa e no navegador. O código só vai para a internet se você usar o resumo por IA na nuvem.',
        'lic': 'Licença PolyForm Internal Use', 'tm': 'Termos de uso', 'tmu': 'https://paulomunari.com.br/termos/', 'issue': 'Relatar problema', 'ck': 'cookies',
        'ckt': 'Uso o Google Analytics só para saber quantas pessoas visitam e quais projetos chamam a atenção. Nada de anúncios.',
        'cka': 'Aviso de cookies', 'ckn': 'Recusar', 'cks': 'Aceitar',
        'sug': 'Esta página também está em português.', 'sugbtn': 'Ver em português', 'sugx': 'Dispensar',
        'lb': 'Galeria de imagens', 'lbx': 'Fechar', 'lbp': 'Imagem anterior', 'lbn': 'Próxima imagem', 'lbz': 'Ampliar ou reduzir',
        'abrir': 'Abrir imagem: ',
    },
    'en': {
        'title': 'RouteDoc: free C# API documentation | Paulo Munari',
        'desc': 'Free tool that reads your C# API or Swagger file and explains each route, from the controller to the database tables, with issues found and tests.',
        'ogt': 'RouteDoc: your API explained, route by route',
        'ogalt': 'RouteDoc dashboard with routes, issues and tables from a sample API',
        'voltar': 'paulomunari.com.br', 'nav': ['Features', 'Gallery', 'How to use'],
        'menu': 'Open menu', 'fecharmenu': 'Close menu', 'tema': 'Toggle light and dark theme', 'idioma': 'Language',
        'h1': 'Your API explained, <span class="g">route by route</span>',
        'lead': 'RouteDoc reads your API source code and shows what each route does, where it goes, which tables it reads and writes, what can go wrong and how to fix it. With an HTTP client, automated tests and version comparison.',
        'dl': 'Download free', 'versao': 'Version', 'dlinfo': 'ZIP · Windows, macOS and Linux (Python 3.10+)',
        'code': 'View code on GitHub',
        'apponly': 'The tool itself is available in English, Portuguese and Spanish. The sample API and its code comments are in Portuguese.',
        'galt': 'Gallery', 'gsub': 'Screenshots with fictional data, from the sample API included in the download (its names are in Portuguese).',
        'shots': [
            ('painel', 'Dashboard', 'Dashboard with project numbers, routes per group, issues by type and most used tables'),
            ('rota', 'Route explained', 'A GET route explained in plain language, with its flow and the HTTP client beside it'),
            ('mapa', 'Linked map', 'Graph map linking route groups to the tables they share'),
            ('problemas', 'Issues', 'Issue list in light theme, with severity, code snippet and suggested fix'),
        ],
        'rect': 'Features',
        'feats': [
            ('Routes in plain language', 'What the route receives, what happens inside, when it refuses and what it returns.'),
            ('Flow down to the database', 'Controller, minimal API, FastEndpoints or Wolverine → services → handlers (MediatR included) → repositories or Entity Framework → tables, with reads and writes.'),
            ('Issues with fixes', 'Concatenated SQL, swallowed exceptions, queries in loops and more, with severity and confidence.'),
            ('Linked map', 'Graph of groups, classes, tables and types, with focus and diff mode.'),
            ('Client and tests', 'Environments, variables, chaining and automated scripts with a JUnit report.'),
            ('Compare versions', 'New and removed routes, changed contracts and breaking changes, ready for the PR.'),
            ('Test database', 'Read-only queries (MySQL, SQL Server, PostgreSQL, SQLite) and a code × database check.'),
            ('Any stack via Swagger', 'Node, Java, Python, Go: paste the Swagger page address or upload swagger.json. Works with APIs of over a thousand routes.'),
        ],
        'howt': 'How to use',
        'steps': [
            '<b>Download</b> and unzip. Only Python 3.10+ is needed, no packages to install.',
            '<b>Open</b> <code>iniciar.bat</code> (Windows) or run the command below; the browser opens at localhost:7777.',
            '<b>Pick the folder</b> of your solution (or paste the Swagger link). To look around, click <b>See a ready-made example</b>.',
        ],
        'faqt': 'Frequently asked questions',
        'faq': [
            ('How do I document a C# API that has no documentation?', 'Pick the folder of your ASP.NET Core solution. RouteDoc reads the controllers, services and repositories and builds the API documentation from the code itself, even without comments or Swagger.'),
            ('Can it map routes and the tables each one uses?', 'Yes. Each route shows its path from the controller down to the database, and the linked map shows which routes share a table.'),
            ('How is it different from Swagger?', 'Swagger describes the input and the output. RouteDoc also shows what happens in between: rules, queries, tables and possible issues. If you already have a Swagger file, you can start from it.'),
            ('Is it free?', 'Yes. People and companies can use and modify it for free, also at work; selling or redistributing it is not allowed. The code is on GitHub and there is no sign-up.'),
        ],
        'privacy': 'RouteDoc runs on your computer and keeps projects, passwords and history only there, in the program folder and in the browser. Your code only goes to the internet if you use the cloud AI summary.',
        'lic': 'PolyForm Internal Use license', 'tm': 'Terms of use', 'tmu': 'https://paulomunari.com.br/termos/en/', 'issue': 'Report an issue', 'ck': 'cookies',
        'ckt': 'I use Google Analytics only to know how many people visit and which projects get attention. No ads.',
        'cka': 'Cookie notice', 'ckn': 'Decline', 'cks': 'Accept',
        'sug': 'This page is also available in English.', 'sugbtn': 'View in English', 'sugx': 'Dismiss',
        'lb': 'Image gallery', 'lbx': 'Close', 'lbp': 'Previous image', 'lbn': 'Next image', 'lbz': 'Zoom in or out',
        'abrir': 'Open image: ',
    },
    'es': {
        'title': 'RouteDoc: documentar API C# gratis | Paulo Munari',
        'desc': 'Herramienta gratis que lee tu API en C# o el Swagger y explica cada ruta, del controller a las tablas de la base, con problemas detectados y pruebas.',
        'ogt': 'RouteDoc: tu API explicada, ruta por ruta',
        'ogalt': 'Panel de RouteDoc con rutas, problemas y tablas de una API de ejemplo',
        'voltar': 'paulomunari.com.br', 'nav': ['Funciones', 'Galería', 'Cómo usar'],
        'menu': 'Abrir menú', 'fecharmenu': 'Cerrar menú', 'tema': 'Cambiar entre tema claro y oscuro', 'idioma': 'Idioma',
        'h1': 'Tu API explicada, <span class="g">ruta por ruta</span>',
        'lead': 'RouteDoc lee el código de tu API y muestra qué hace cada ruta, por dónde pasa, qué tablas lee y escribe, qué puede fallar y cómo corregirlo. Con cliente HTTP, pruebas automáticas y comparación de versiones.',
        'dl': 'Descargar gratis', 'versao': 'Versión', 'dlinfo': 'ZIP · Windows, macOS y Linux (Python 3.10+)',
        'code': 'Ver código en GitHub',
        'apponly': 'La herramienta está disponible en español, portugués e inglés. La API de ejemplo y los comentarios del código están en portugués.',
        'galt': 'Galería', 'gsub': 'Capturas con datos ficticios, de la API de ejemplo incluida en la descarga (sus nombres están en portugués).',
        'shots': [
            ('painel', 'Panel', 'Panel con números del proyecto, rutas por grupo, problemas por tipo y tablas más usadas'),
            ('rota', 'Ruta explicada', 'Una ruta GET explicada en lenguaje simple, con su flujo y el cliente HTTP al lado'),
            ('mapa', 'Mapa interconectado', 'Mapa en grafo que une grupos de rutas con las tablas que comparten'),
            ('problemas', 'Problemas', 'Lista de problemas en tema claro, con severidad, fragmento de código y corrección sugerida'),
        ],
        'rect': 'Funciones',
        'feats': [
            ('Rutas en lenguaje simple', 'Qué recibe la ruta, qué pasa por dentro, cuándo rechaza y qué devuelve.'),
            ('Flujo hasta la base de datos', 'Controller, minimal API, FastEndpoints o Wolverine → servicios → handlers (incluido MediatR) → repositorios o Entity Framework → tablas, con lectura y escritura.'),
            ('Problemas con corrección', 'SQL concatenado, excepciones ignoradas, consultas en bucle y más, con severidad y confiabilidad.'),
            ('Mapa interconectado', 'Grafo de grupos, clases, tablas y tipos, con foco y modo diferencias.'),
            ('Cliente y pruebas', 'Entornos, variables, encadenamiento y guiones automáticos con informe JUnit.'),
            ('Comparar versiones', 'Rutas nuevas y eliminadas, contratos modificados y breaking changes, listos para el PR.'),
            ('Base de datos de prueba', 'Consultas de solo lectura (MySQL, SQL Server, PostgreSQL, SQLite) y verificación código × base.'),
            ('Cualquier stack vía Swagger', 'Node, Java, Python, Go: pega la dirección de la página de Swagger o sube el swagger.json. Funciona con API de más de mil rutas.'),
        ],
        'howt': 'Cómo usar',
        'steps': [
            '<b>Descarga</b> y descomprime. Solo necesita Python 3.10 o superior, sin instalar paquetes.',
            '<b>Abre</b> <code>iniciar.bat</code> (Windows) o ejecuta el comando de abajo; el navegador abre en localhost:7777.',
            '<b>Elige la carpeta</b> de la solución (o pega el enlace del Swagger). Para conocerla, haz clic en <b>Ver un ejemplo listo</b>.',
        ],
        'faqt': 'Preguntas frecuentes',
        'faq': [
            ('¿Cómo documentar una API en C# que no tiene documentación?', 'Elige la carpeta de la solución ASP.NET Core. RouteDoc lee los controllers, servicios y repositorios y genera la documentación de la API a partir del propio código, incluso sin comentarios ni Swagger.'),
            ('¿Se pueden mapear las rutas y las tablas que usa cada una?', 'Sí. Cada ruta muestra el camino del controller hasta la base de datos, y el mapa interconectado muestra qué rutas usan la misma tabla.'),
            ('¿En qué se diferencia de Swagger?', 'Swagger describe la entrada y la salida. RouteDoc muestra también lo que pasa entre una y otra: reglas, consultas, tablas y posibles problemas. Si ya tienes un Swagger, puedes partir de él.'),
            ('¿Es gratis?', 'Sí. Personas y empresas pueden usarlo y modificarlo gratis, también en el trabajo; no se permite venderlo ni redistribuirlo. El código está en GitHub y no hace falta crear una cuenta.'),
        ],
        'privacy': 'RouteDoc se ejecuta en tu computadora y guarda proyectos, contraseñas e historial solo en ella, en la carpeta del programa y en el navegador. Tu código solo va a internet si usas el resumen por IA en la nube.',
        'lic': 'Licencia PolyForm Internal Use', 'tm': 'Términos de uso', 'tmu': 'https://paulomunari.com.br/termos/es/', 'issue': 'Reportar un problema', 'ck': 'cookies',
        'ckt': 'Uso Google Analytics solo para saber cuántas personas visitan y qué proyectos llaman la atención. Sin anuncios.',
        'cka': 'Aviso de cookies', 'ckn': 'Rechazar', 'cks': 'Aceptar',
        'sug': 'Esta página también está en español.', 'sugbtn': 'Ver en español', 'sugx': 'Descartar',
        'lb': 'Galería de imágenes', 'lbx': 'Cerrar', 'lbp': 'Imagen anterior', 'lbn': 'Imagen siguiente', 'lbz': 'Ampliar o reducir',
        'abrir': 'Abrir imagen: ',
    },
}

FLAGS = {
    'pt': '<svg viewBox="0 0 20 14" aria-hidden="true"><rect width="20" height="14" fill="#009c3b"/><path d="M10 1.6 18.2 7 10 12.4 1.8 7z" fill="#ffdf00"/><circle cx="10" cy="7" r="3.3" fill="#002776"/><path d="M6.8 6.3c2.2-.5 4.5-.2 6.4.9" stroke="#fff" stroke-width=".7" fill="none"/></svg>',
    'en': '<svg viewBox="0 0 20 14" aria-hidden="true"><rect width="20" height="14" fill="#fff"/><path d="M0 0h20v1.08H0zM0 2.15h20v1.08H0zM0 4.3h20v1.08H0zM0 6.46h20v1.08H0zM0 8.62h20v1.08H0zM0 10.77h20v1.08H0zM0 12.92h20V14H0z" fill="#b22234"/><rect width="8.5" height="7.54" fill="#3c3b6e"/></svg>',
    'es': '<svg viewBox="0 0 20 14" aria-hidden="true"><rect width="20" height="14" fill="#aa151b"/><rect y="3.5" width="20" height="7" fill="#f1bf00"/></svg>',
}

CSS = r'''
:root{--bg:#0d0f14;--panel:#141821;--line:#262c3a;--text:#e7e9f0;--muted:#8b93a7;--link:#a8b4ff;--grad:linear-gradient(135deg,#4f6bff,#8b5cf6 55%,#c026d3);color-scheme:dark}
html[data-tema=claro]{--bg:#f5f6fa;--panel:#fff;--line:#dfe2ea;--text:#151823;--muted:#5d6477;--link:#4f46e5;color-scheme:light}
[hidden]{display:none!important}
*{box-sizing:border-box}
html{scroll-behavior:smooth;scroll-padding-top:80px}
body{margin:0;background:var(--bg);color:var(--text);font:16px/1.6 "Segoe UI",system-ui,sans-serif;overflow-x:hidden}
a{color:var(--link)}
img{max-width:100%}
.wrap{max-width:1080px;margin:0 auto;padding:0 20px}
.topo{position:sticky;top:0;z-index:40;background:color-mix(in srgb,var(--bg) 85%,transparent);backdrop-filter:blur(10px);border-bottom:1px solid var(--line)}
.topo .wrap{display:flex;align-items:center;gap:12px;height:64px}
.menu{align-items:center}
.menu .div{width:1px;height:22px;background:var(--line)}
.voltar{white-space:nowrap;font-size:14px!important}
.marca{display:flex;align-items:center;gap:8px;text-decoration:none;color:var(--text);font-weight:700;font-size:18px}
.marca img{width:30px;height:30px;border-radius:8px}
.g{background:var(--grad);-webkit-background-clip:text;background-clip:text;color:transparent}
.sp{flex:1}
.menu{display:flex;gap:18px}
.menu a{color:var(--muted);text-decoration:none;font-size:15px}
.menu a:hover{color:var(--text)}
.nr{display:flex;align-items:center;gap:8px}
.lg{display:flex;gap:2px;padding:3px;border:1px solid var(--line);border-radius:999px;background:var(--panel);font:700 12px/1 "Segoe UI",system-ui,sans-serif}
.lg a{color:var(--muted);padding:6px 10px;border-radius:999px;text-decoration:none;letter-spacing:.04em;display:flex;align-items:center;gap:6px}
.lg svg{width:20px;height:14px;border-radius:3px;box-shadow:0 0 0 1px rgba(0,0,0,.18);flex-shrink:0;opacity:.75}
.lg a.on svg,.lg a:hover svg{opacity:1}
.lg a.on{background:var(--grad);color:#fff}
.lg a:not(.on):hover{color:var(--text)}
.tg,.mb{position:relative;width:40px;height:40px;border:1px solid var(--line);border-radius:50%;background:var(--panel);color:var(--text);cursor:pointer;display:grid;place-items:center;padding:0;overflow:hidden;font-size:18px}
.tg:hover,.mb:hover{border-color:#8b5cf6}
.tg svg{position:absolute;width:20px;height:20px;fill:none;stroke:currentColor;stroke-width:2;stroke-linecap:round;transition:transform .55s cubic-bezier(.5,1.6,.4,1),opacity .35s}
.tg .sol{transform:rotate(90deg) scale(.4);opacity:0}
html[data-tema=claro] .tg .sol{transform:none;opacity:1}
html[data-tema=claro] .tg .lua{transform:rotate(-90deg) scale(.4);opacity:0}
.mb{display:none}
.sug{background:var(--panel);border-bottom:1px solid var(--line);font-size:14px;color:var(--muted)}
.sug .wrap{display:flex;gap:12px;align-items:center;justify-content:center;flex-wrap:wrap;padding:8px 20px}
.sug button{background:none;border:0;color:var(--muted);cursor:pointer;font-size:18px;line-height:1}
header{padding:56px 0 20px;text-align:center}
h1{font-size:46px;line-height:1.1;letter-spacing:-.03em;margin:0 0 14px}
.lead{color:var(--muted);font-size:18px;max-width:720px;margin:0 auto 26px}
.cta{display:flex;gap:12px;justify-content:center;flex-wrap:wrap}
.btn{display:inline-block;padding:12px 22px;border-radius:12px;font-weight:600;text-decoration:none;border:1px solid var(--line);color:var(--text)}
.btn.p{background:var(--grad);border:0;color:#fff;box-shadow:0 8px 24px #8b5cf640}
.info{color:var(--muted);font-size:13px;margin:12px 0 0}
.hero{margin:34px auto 0;display:block;border:0;padding:0;background:none;cursor:zoom-in;width:100%}
.hero .cla,html[data-tema=claro] .hero .esc{display:none!important}
html[data-tema=claro] .hero .cla{display:block!important;box-shadow:0 30px 80px #4f46e522}
.hero img{display:block;width:100%;height:auto;border-radius:14px;border:1px solid var(--line);box-shadow:0 30px 80px #0008}
h2{font-size:28px;letter-spacing:-.02em;margin:64px 0 8px}
.sub{color:var(--muted);margin:0 0 18px}
.gal{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:14px}
.gal button{border:1px solid var(--line);background:var(--panel);border-radius:12px;padding:0;overflow:hidden;cursor:zoom-in;color:var(--text);text-align:left;font:inherit}
.gal img{display:block;width:100%;height:auto;aspect-ratio:16/9;object-fit:cover}
.gal span{display:block;padding:8px 12px;font-size:14px;font-weight:600}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(230px,1fr));gap:14px}
.card{background:var(--panel);border:1px solid var(--line);border-radius:14px;padding:18px}
.card h3{margin:0 0 6px;font-size:16px}.card p{margin:0;color:var(--muted);font-size:14px}
pre{background:var(--panel);border:1px solid var(--line);border-radius:10px;padding:14px 16px;overflow:auto;font:14px Consolas,monospace}
ol{padding-left:22px}ol li{margin:6px 0;color:var(--muted)}ol li b{color:var(--text)}
.nota{color:var(--muted);font-size:14px}
footer{border-top:1px solid var(--line);margin-top:64px;padding:24px 0 40px;color:var(--muted);font-size:14px}
footer .wrap{display:flex;gap:8px 16px;flex-wrap:wrap;align-items:center}
footer a{color:var(--muted)}footer a:hover{color:var(--text)}
#avisoLgpd{position:fixed;left:16px;right:16px;bottom:16px;z-index:60;max-width:560px;margin:0 auto;background:var(--panel);border:1.5px solid var(--line);border-radius:16px;padding:14px 16px;display:flex;gap:14px;align-items:center;box-shadow:0 18px 40px rgba(0,0,0,.35);font-size:14px;line-height:1.45;animation:sobe .45s cubic-bezier(.3,1.4,.5,1)}
@keyframes sobe{from{transform:translateY(140%)}to{transform:none}}
#avisoLgpd p{flex:1;margin:0;color:var(--muted)}
#avisoLgpd div{display:flex;gap:8px;flex-shrink:0}
#avisoLgpd button{font:700 14px inherit;font-family:inherit;padding:10px 14px;border-radius:10px;border:1.5px solid var(--line);background:none;color:var(--text);cursor:pointer;white-space:nowrap}
#avisoLgpd button.p{background:var(--grad);border:0;color:#fff}
#lb{position:fixed;inset:0;width:100vw;height:100dvh;max-width:none;max-height:none;margin:0;padding:0;border:0;background:rgba(5,6,10,.94);color:#fff}
#lb::backdrop{background:transparent}
#lb[open]{display:flex;flex-direction:column}
.lbtop{display:flex;align-items:center;gap:12px;padding:10px 14px;font-size:14px}
.lbtop b{font-weight:600}
.lbtop .sp{flex:1}
.lbtop button{background:rgba(255,255,255,.1);border:0;color:#fff;width:40px;height:40px;border-radius:10px;cursor:pointer;font-size:18px}
#lbs{flex:1;position:relative;overflow:hidden;touch-action:none;display:grid;place-items:center}
#lbi{max-width:94vw;max-height:100%;transform-origin:0 0;user-select:none;-webkit-user-drag:none;cursor:zoom-in;will-change:transform}
#lbs.z #lbi{cursor:grab}#lbs.arr #lbi{cursor:grabbing}
button.nv{position:absolute;top:50%;transform:translateY(-50%);z-index:2;width:46px;height:46px;border-radius:50%;border:0;background:rgba(255,255,255,.14);color:#fff;font-size:24px;cursor:pointer}
button.nv:hover{background:rgba(255,255,255,.25)}
#lbp{left:12px}#lbn{right:12px}
#lbt{display:flex;gap:8px;justify-content:center;padding:10px;overflow-x:auto}
#lbt img{width:96px;height:54px;object-fit:cover;border-radius:6px;opacity:.5;cursor:pointer;border:2px solid transparent}
#lbt img.on{opacity:1;border-color:#8b5cf6}
@media(max-width:820px){
  .mb{display:grid}
  .menu{display:none;position:absolute;top:64px;left:0;right:0;flex-direction:column;gap:0;background:var(--bg);border-bottom:1px solid var(--line);padding:6px 20px 14px}
  .menu.open{display:flex}
  .menu a{padding:12px 0;border-bottom:1px solid var(--line)}
  .menu .div{display:none}
  .menu{align-items:stretch}
  h1{font-size:34px}
}
@media(max-width:560px){
  .lg span{display:none}.lg a{padding:8px 7px}
  .topo .wrap{gap:8px}
  .marca b{display:none}
  #avisoLgpd{flex-direction:column;align-items:stretch}#avisoLgpd div button{flex:1}
  h1{font-size:30px}.lead{font-size:16px}
  button.nv{width:38px;height:38px;font-size:20px}
  #lbt img{width:64px;height:36px}
}
@media(prefers-reduced-motion:reduce){*,*::before,*::after{animation:none!important;transition:none!important;scroll-behavior:auto!important}}
'''

JS = r'''
(function(){
var P=window.PAGINA, $=function(s){return document.querySelector(s)};
function evento(n,p){try{gtag("event",n,Object.assign({projeto:"routedoc"},p||{}))}catch(e){}}
// tema
function corTema(){var m=document.querySelector('meta[name="theme-color"]');if(m)m.content=document.documentElement.dataset.tema==="claro"?"#f5f6fa":"#0d0f14"}
corTema();
$("#tg").onclick=function(){var h=document.documentElement,t=h.dataset.tema==="claro"?"escuro":"claro";h.dataset.tema=t;try{localStorage.setItem("tema",t)}catch(e){}corTema()};
// idioma: guarda a escolha
[].forEach.call(document.querySelectorAll("#lg a"),function(a){a.onclick=function(){try{localStorage.setItem("lingua",a.dataset.l)}catch(e){}}});
// sugestão discreta de idioma (sem redirecionar)
try{var esc=localStorage.getItem("lingua"),nav=(navigator.language||"").slice(0,2).toLowerCase();
 var alvo=esc||(nav==="pt"||nav==="es"||nav==="en"?nav:null);
 if(alvo&&alvo!==P.lang&&!sessionStorage.getItem("sugIdioma")&&P.sug[alvo]){var s=$("#sug");s.querySelector("span").textContent=P.sug[alvo][0];var a=s.querySelector("a");a.textContent=P.sug[alvo][1];a.href=P.sug[alvo][2];a.lang=P.sug[alvo][3];s.hidden=false;
  s.querySelector("button").onclick=function(){s.hidden=true;try{sessionStorage.setItem("sugIdioma","1")}catch(e){}}}}catch(e){}
// menu mobile
var mb=$("#mb"),menu=$("#menu");
function fecharMenu(){menu.classList.remove("open");mb.setAttribute("aria-expanded","false");mb.textContent="☰";mb.setAttribute("aria-label",P.t.menu)}
mb.onclick=function(e){e.stopPropagation();var o=menu.classList.toggle("open");mb.setAttribute("aria-expanded",o);mb.textContent=o?"×":"☰";mb.setAttribute("aria-label",o?P.t.fecharmenu:P.t.menu)};
[].forEach.call(menu.querySelectorAll("a"),function(a){a.addEventListener("click",fecharMenu)});
document.addEventListener("click",function(e){if(menu.classList.contains("open")&&!menu.contains(e.target)&&e.target!==mb)fecharMenu()});
// eventos
[].forEach.call(document.querySelectorAll("[data-ev]"),function(a){a.addEventListener("click",function(){evento(a.dataset.ev,{destino:a.dataset.dest||a.href})})});
// cookies
var av=$("#avisoLgpd");
function consentir(v){try{localStorage.setItem("consentimento",v)}catch(e){}gtag("consent","update",{analytics_storage:v==="sim"?"granted":"denied"});av.hidden=true}
var c=null;try{c=localStorage.getItem("consentimento")}catch(e){}
if(!c)av.hidden=false;
$("#cks").onclick=function(){consentir("sim")};$("#ckn").onclick=function(){consentir("nao")};
$("#ckr").onclick=function(e){e.preventDefault();av.hidden=true;void av.offsetWidth;av.hidden=false};
$("#ano").textContent=new Date().getFullYear();
// versão e tamanho vêm da última release; sem resposta, fica só o texto fixo
(function(){var el=$("#rel"),k="release:routedoc";if(!el)return;
 function mostra(r){var n=(r.b/1048576).toLocaleString(document.documentElement.lang,{maximumFractionDigits:1});el.textContent=P.t.versao+" "+r.v+" · "+n+" MB · "}
 try{var g=JSON.parse(sessionStorage.getItem(k));if(g&&g.v)return mostra(g)}catch(e){}
 fetch("https://api.github.com/repos/paulomunari/routedoc/releases/latest").then(function(r){if(!r.ok)throw 0;return r.json()}).then(function(d){
  var a=d.assets.filter(function(x){return x.name==="RouteDoc.zip"})[0],r={v:d.tag_name.replace(/^v/,""),b:a.size};mostra(r);try{sessionStorage.setItem(k,JSON.stringify(r))}catch(e){}}).catch(function(){});
})();
// galeria
var lb=$("#lb"),lbs=$("#lbs"),lbi=$("#lbi"),G=P.shots,gi=0,z={s:1,x:0,y:0},scrollY0=0;
var tb=$("#lbt");G.forEach(function(g,j){var im=new Image();im.src=g.src;im.alt=g.alt;im.width=96;im.height=54;im.loading="lazy";im.dataset.j=j;im.onclick=function(){mostrar(j)};tb.appendChild(im)});
function aplicar(){lbi.style.transform="translate("+z.x+"px,"+z.y+"px) scale("+z.s+")";lbs.classList.toggle("z",z.s>1.01)}
function reset(){z={s:1,x:0,y:0};aplicar()}
function limitar(){if(z.s<=1){z.s=1;z.x=0;z.y=0;return}var w=lbi.offsetWidth,h=lbi.offsetHeight;z.x=Math.min(0,Math.max(w-w*z.s,z.x));z.y=Math.min(0,Math.max(h-h*z.s,z.y))}
function zoomEm(ns,cx,cy){ns=Math.max(1,Math.min(5,ns));var r=lbi.getBoundingClientRect(),px=cx-r.left+0,py=cy-r.top;var ox=(px)/z.s,oy=(py)/z.s;z.x=z.x+px-ox*ns;z.y=z.y+py-oy*ns;z.s=ns;limitar();aplicar()}
function mostrar(j){gi=(j+G.length)%G.length;reset();lbi.src=G[gi].src;lbi.alt=G[gi].alt;$("#lbc").textContent=(gi+1)+" / "+G.length;$("#lbl").textContent=G[gi].tit;
 [].forEach.call(tb.children,function(t,k){t.classList.toggle("on",k===gi)});var on=tb.children[gi];on&&on.scrollIntoView({block:"nearest",inline:"center"})}
window.abrirGaleria=function(j){mostrar(j);scrollY0=window.scrollY;document.documentElement.style.overflow="hidden";document.body.style.overflow="hidden";lb.showModal();evento("abrir_galeria",{imagem:G[gi].src})};
function fechar(){lb.close()}
lb.addEventListener("close",function(){document.documentElement.style.overflow="";document.body.style.overflow="";reset()});
$("#lbx").onclick=fechar;$("#lbp").onclick=function(e){e.stopPropagation();mostrar(gi-1)};$("#lbn").onclick=function(e){e.stopPropagation();mostrar(gi+1)};
$("#lbz").onclick=function(){var r=lbi.getBoundingClientRect();zoomEm(z.s>1.01?1:2.5,r.left+r.width/2,r.top+r.height/2)};
lb.addEventListener("keydown",function(e){if(e.key==="ArrowLeft")mostrar(gi-1);else if(e.key==="ArrowRight")mostrar(gi+1)});
lbs.addEventListener("wheel",function(e){e.preventDefault();zoomEm(z.s*(e.deltaY<0?1.2:1/1.2),e.clientX,e.clientY)},{passive:false});
// fecha ao tocar fora da imagem
lbs.addEventListener("click",function(e){if(e.target===lbs&&!moveu)fechar()});
// arrastar, pinça, toque duplo, deslizar
var pts={},ini=null,moveu=false,ultToque=0,pinca=null;
lbs.addEventListener("pointerdown",function(e){if(e.target.closest("button"))return;pts[e.pointerId]={x:e.clientX,y:e.clientY};lbs.setPointerCapture(e.pointerId);moveu=false;
 var ids=Object.keys(pts);if(ids.length===2){var a=pts[ids[0]],b=pts[ids[1]];pinca={d:Math.hypot(a.x-b.x,a.y-b.y),s:z.s};ini=null}else{ini={x:e.clientX,y:e.clientY,zx:z.x,zy:z.y};lbs.classList.add("arr")}});
lbs.addEventListener("pointermove",function(e){if(!pts[e.pointerId])return;pts[e.pointerId]={x:e.clientX,y:e.clientY};var ids=Object.keys(pts);
 if(ids.length===2&&pinca){var a=pts[ids[0]],b=pts[ids[1]];zoomEm(pinca.s*Math.hypot(a.x-b.x,a.y-b.y)/pinca.d,(a.x+b.x)/2,(a.y+b.y)/2);moveu=true;return}
 if(!ini)return;var dx=e.clientX-ini.x,dy=e.clientY-ini.y;if(Math.abs(dx)+Math.abs(dy)>6)moveu=true;if(z.s>1.01){z.x=ini.zx+dx;z.y=ini.zy+dy;limitar();aplicar()}});
function solta(e){if(!pts[e.pointerId])return;delete pts[e.pointerId];lbs.classList.remove("arr");if(Object.keys(pts).length<2)pinca=null;
 if(ini&&z.s<=1.01){var dx=e.clientX-ini.x;if(Math.abs(dx)>60&&Math.abs(dx)>Math.abs(e.clientY-ini.y)){mostrar(gi+(dx<0?1:-1));ini=null;return}}
 if(ini&&!moveu&&e.target===lbi){var ag=Date.now();if(e.pointerType==="touch"){if(ag-ultToque<300){zoomEm(z.s>1.01?1:2.5,e.clientX,e.clientY);ultToque=0}else ultToque=ag}else zoomEm(z.s>1.01?1:2.5,e.clientX,e.clientY)}
 ini=null}
lbs.addEventListener("pointerup",solta);lbs.addEventListener("pointercancel",solta);
})();
'''


def pagina(lang):
    t = T[lang]
    L = LANGS[lang]
    pre = '../' if L['dir'] else ''
    url = BASE + L['dir']
    def u(l): return BASE + LANGS[l]['dir']
    hreflang = '\n'.join(f'<link rel="alternate" hreflang="{LANGS[l]["html"]}" href="{u(l)}">' for l in LANGS) + f'\n<link rel="alternate" hreflang="x-default" href="{BASE}">'
    oglocs = '\n'.join(f'<meta property="og:locale:alternate" content="{LANGS[l]["og"]}">' for l in LANGS if l != lang)
    ld = {'@context': 'https://schema.org', '@graph': [
        {'@type': 'WebSite', '@id': 'https://paulomunari.com.br/#website', 'url': 'https://paulomunari.com.br/', 'name': 'Paulo Munari',
         'inLanguage': ['pt-BR', 'en', 'es'], 'publisher': {'@id': 'https://paulomunari.com.br/#pessoa'}},
        {'@type': 'Person', '@id': 'https://paulomunari.com.br/#pessoa', 'name': 'Paulo Munari', 'alternateName': 'PauloMunari',
         'url': 'https://paulomunari.com.br/', 'sameAs': ['https://github.com/paulomunari', 'https://www.linkedin.com/in/paulomunari']},
        {'@type': 'WebPage', '@id': url + '#pagina', 'url': url, 'name': t['title'], 'description': t['desc'], 'inLanguage': L['html'],
         'isPartOf': {'@id': 'https://paulomunari.com.br/#website'}, 'about': {'@id': BASE + '#app'},
         'primaryImageOfPage': BASE + 'img/og.jpg', 'author': {'@id': 'https://paulomunari.com.br/#pessoa'}},
        {'@type': 'SoftwareApplication', '@id': BASE + '#app', 'name': 'RouteDoc', 'url': BASE, 'description': t['desc'],
         'applicationCategory': 'DeveloperApplication', 'operatingSystem': 'Windows, macOS, Linux',
         'downloadUrl': ZIP, 'image': BASE + 'img/og.jpg',
         'screenshot': [BASE + f'img/{SUB[lang]}{s[0]}.jpg' for s in t['shots']], 'license': REPO + '/blob/main/LICENSE.md',
         'isAccessibleForFree': True, 'inLanguage': ['pt-BR', 'en', 'es'],
         'offers': {'@type': 'Offer', 'price': '0', 'priceCurrency': 'BRL'},
         'author': {'@type': 'Person', '@id': 'https://paulomunari.com.br/#pessoa', 'name': 'Paulo Munari', 'url': 'https://paulomunari.com.br/'}},
    ]}
    ATIVO = ' class="on" aria-current="page"'
    flags = ''.join(f'<a href="{pre}{LANGS[l]["dir"]}" data-l="{l}" lang="{LANGS[l]["html"]}" hreflang="{LANGS[l]["html"]}" title="{LANGS[l]["nome"]}"{ATIVO if l == lang else ""}>{FLAGS[l]}<span>{l.upper()}</span></a>' for l in LANGS)
    shots = [{'src': f'{pre}img/{SUB[lang]}{s[0]}.jpg', 'tit': s[1], 'alt': s[2]} for s in t['shots']]
    gal = ''.join(f'<button type="button" onclick="abrirGaleria({i})" aria-label="{t["abrir"]}{s[1]}"><img src="{pre}img/{SUB[lang]}{s[0]}.jpg" alt="{s[2]}" width="1280" height="720" loading="lazy"><span>{s[1]}</span></button>' for i, s in enumerate(t['shots']))
    feats = ''.join(f'<div class="card"><h3>{a}</h3><p>{b}</p></div>' for a, b in t['feats'])
    steps = ''.join(f'<li>{s}</li>' for s in t['steps'])
    sug = {l: [T[l]['sug'], T[l]['sugbtn'], pre + LANGS[l]['dir'], LANGS[l]['html']] for l in LANGS}
    pdata = {'lang': lang, 'shots': shots, 'sug': sug, 't': {k: t[k] for k in ('menu', 'fecharmenu', 'versao')}}
    n = t['nav']
    return f'''<!DOCTYPE html>
<html lang="{L['html']}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<script>(function(){{try{{var t=localStorage.getItem("tema");if(!t)t=matchMedia("(prefers-color-scheme: light)").matches?"claro":"escuro";document.documentElement.dataset.tema=t}}catch(e){{}}}})()</script>
<title>{t['title']}</title>
<meta name="description" content="{t['desc']}">
<meta name="robots" content="index,follow,max-image-preview:large">
<meta name="author" content="Paulo Munari">
<link rel="canonical" href="{url}">
{hreflang}
<meta property="og:type" content="website">
<meta property="og:site_name" content="Paulo Munari">
<meta property="og:locale" content="{L['og']}">
{oglocs}
<meta property="og:title" content="{t['ogt']}">
<meta property="og:description" content="{t['desc']}">
<meta property="og:url" content="{url}">
<meta property="og:image" content="{BASE}img/og.jpg">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta property="og:image:alt" content="{t['ogalt']}">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{t['ogt']}">
<meta name="twitter:description" content="{t['desc']}">
<meta name="twitter:image" content="{BASE}img/og.jpg">
<meta name="twitter:image:alt" content="{t['ogalt']}">
<meta name="theme-color" content="#0d0f14">
<link rel="icon" type="image/png" sizes="48x48" href="{pre}img/favicon-48.png">
<link rel="icon" type="image/svg+xml" href="{pre}web/favicon.svg">
<link rel="apple-touch-icon" href="{pre}img/apple-touch-icon.png">
<script type="application/ld+json">{json.dumps(ld, ensure_ascii=False)}</script>
<script>
window.dataLayer=window.dataLayer||[];function gtag(){{dataLayer.push(arguments)}}
var _c=null;try{{_c=localStorage.getItem("consentimento")}}catch(e){{}}
gtag("consent","default",{{ad_storage:"denied",ad_user_data:"denied",ad_personalization:"denied",analytics_storage:_c==="sim"?"granted":"denied",wait_for_update:500}});
gtag("js",new Date());gtag("config","{GA}",{{anonymize_ip:true}});
</script>
<script async src="https://www.googletagmanager.com/gtag/js?id={GA}"></script>
<style>{CSS}</style>
</head>
<body>
<div class="topo"><div class="wrap">
  <a class="marca" href="#topo"><img src="{pre}web/logo.svg" alt="" width="30" height="30"><b>Route<span class="g">Doc</span></b></a>
  <span class="sp"></span>
  <nav class="menu" id="menu"><a href="#recursos">{n[0]}</a><a href="#galeria">{n[1]}</a><a href="#como-usar">{n[2]}</a><a href="{REPO}" data-ev="link_projeto" data-dest="github">GitHub</a><span class="div" aria-hidden="true"></span><a class="voltar" href="https://paulomunari.com.br/" data-ev="link_projeto" data-dest="portfolio">← paulomunari.com.br</a></nav>
  <div class="nr"><div class="lg" id="lg" role="group" aria-label="{t['idioma']}">{flags}</div>
  <button class="tg" id="tg" type="button" aria-label="{t['tema']}" title="{t['tema']}"><svg class="sol" viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="4.2"/><path d="M12 2.5v2.2M12 19.3v2.2M2.5 12h2.2M19.3 12h2.2M5.3 5.3l1.6 1.6M17.1 17.1l1.6 1.6M5.3 18.7l1.6-1.6M17.1 6.9l1.6-1.6"/></svg><svg class="lua" viewBox="0 0 24 24" aria-hidden="true"><path d="M20 14.5A8 8 0 1 1 9.5 4a6.5 6.5 0 0 0 10.5 10.5z"/></svg></button>
  <button class="mb" id="mb" type="button" aria-label="{t['menu']}" aria-expanded="false" aria-controls="menu">☰</button></div>
</div></div>
<div class="sug" id="sug" hidden><div class="wrap"><span></span><a href="#"></a><button type="button" aria-label="{t['sugx']}">×</button></div></div>
<main class="wrap" id="topo">
<header>
  <h1>{t['h1']}</h1>
  <p class="lead">{t['lead']}</p>
  <div class="cta"><a class="btn p" href="{ZIP}" data-ev="baixar_projeto" data-dest="RouteDoc.zip">{t['dl']}</a><a class="btn" href="{REPO}" data-ev="link_projeto" data-dest="github">{t['code']}</a></div>
  <p class="info"><span id="rel"></span>{t['dlinfo']}</p>
  <button class="hero" type="button" onclick="abrirGaleria(0)" aria-label="{t['abrir']}{t['shots'][0][1]}"><img class="esc" src="{pre}img/{SUB[lang]}painel.jpg" width="1280" height="720" alt="{t['shots'][0][2]}"><img class="cla" src="{pre}img/{SUB[lang]}painel-claro.jpg" width="1280" height="720" alt="{t['shots'][0][2]}"></button>
</header>
<h2 id="recursos">{t['rect']}</h2>
<div class="grid">{feats}</div>
<h2 id="galeria">{t['galt']}</h2>
<p class="sub">{t['gsub']}</p>
<div class="gal">{gal}</div>
<h2 id="como-usar">{t['howt']}</h2>
<ol>{steps}</ol>
<pre>python routedoc.py</pre>
<p class="nota">{t['privacy']} {t['apponly']}</p>
<h2 id="perguntas">{t['faqt']}</h2>
<div class="grid">{''.join(f'<div class="card"><h3>{q}</h3><p>{r}</p></div>' for q, r in t['faq'])}</div>
</main>
<footer><div class="wrap">
  <span>© <span id="ano">2026</span> Paulo Munari</span>
  <a href="{REPO}/blob/main/LICENSE.md">{t['lic']}</a>
  <a href="{t['tmu']}">{t['tm']}</a>
  <a href="https://paulomunari.com.br/">paulomunari.com.br</a>
  <a href="mailto:contato@paulomunari.com.br">contato@paulomunari.com.br</a>
  <a href="https://www.linkedin.com/in/paulomunari" rel="me">LinkedIn</a>
  <a href="https://paulomunari.com.br/relatar/?projeto=routedoc&amp;lang={lang}" data-ev="link_projeto" data-dest="relatar">{t['issue']}</a>
  <a href="#" id="ckr">{t['ck']}</a>
</div></footer>
<div id="avisoLgpd" role="region" aria-label="{t['cka']}" hidden><p>{t['ckt']}</p><div><button type="button" id="ckn">{t['ckn']}</button><button type="button" class="p" id="cks">{t['cks']}</button></div></div>
<dialog id="lb" aria-label="{t['lb']}">
  <div class="lbtop"><b id="lbl"></b><span id="lbc"></span><span class="sp"></span><button type="button" id="lbz" aria-label="{t['lbz']}" title="{t['lbz']}">⤢</button><button type="button" id="lbx" aria-label="{t['lbx']}" title="{t['lbx']}">✕</button></div>
  <div id="lbs"><button type="button" class="nv" id="lbp" aria-label="{t['lbp']}">‹</button><img id="lbi" alt="" draggable="false"><button type="button" class="nv" id="lbn" aria-label="{t['lbn']}">›</button></div>
  <div id="lbt"></div>
</dialog>
<script>window.PAGINA={json.dumps(pdata, ensure_ascii=False)};{JS}</script>
</body>
</html>
'''


for lang, L in LANGS.items():
    destino = os.path.join(RAIZ, L['dir'], 'index.html')
    os.makedirs(os.path.dirname(destino), exist_ok=True)
    with open(destino, 'w', encoding='utf-8', newline='\n') as f:
        f.write(pagina(lang))
    print('ok', destino)
