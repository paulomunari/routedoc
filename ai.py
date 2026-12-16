"""Resumo por IA com provedores gratuitos.

- ollama: local, grátis, sem conta, o código não sai da máquina (https://ollama.com).
- openai: qualquer endpoint compatível com OpenAI (Groq, Google Gemini, OpenRouter, LM Studio…).
  Groq e Gemini têm camada gratuita com chave criada numa conta comum (não precisa de plano pago).

A configuração fica em routedoc.config.json (fora do git). A chave nunca é devolvida ao navegador.
"""
import hashlib
import json
import os
import socket
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
CFG_PATH = os.path.join(HERE, 'routedoc.config.json')
CACHE_DIR = os.path.join(HERE, '.cache', 'ai')

PRESETS = {
    'ollama': {'provider': 'ollama', 'base_url': 'http://localhost:11434', 'model': 'qwen2.5-coder:7b'},
    'groq': {'provider': 'openai', 'base_url': 'https://api.groq.com/openai/v1', 'model': 'llama-3.3-70b-versatile'},
    'gemini': {'provider': 'openai', 'base_url': 'https://generativelanguage.googleapis.com/v1beta/openai', 'model': 'gemini-2.0-flash'},
    'openrouter': {'provider': 'openai', 'base_url': 'https://openrouter.ai/api/v1', 'model': 'deepseek/deepseek-chat-v3-0324:free'},
    'lmstudio': {'provider': 'openai', 'base_url': 'http://localhost:1234/v1', 'model': 'local-model'},
}


def load_cfg():
    cfg = dict(PRESETS['ollama'], preset='ollama', api_key='')
    if os.path.exists(CFG_PATH):
        with open(CFG_PATH, encoding='utf-8') as f:
            cfg.update(json.load(f))
    # uma chave e um modelo por provedor: trocar de provedor nunca manda a chave de um para o outro
    cfg['keys'] = dict(cfg.get('keys') or {})
    cfg['models'] = dict(cfg.get('models') or {})
    if cfg.get('api_key') and cfg.get('preset') not in cfg['keys']:
        cfg['keys'][cfg['preset']] = cfg['api_key']
    cfg['api_key'] = cfg['keys'].get(cfg.get('preset'), '') or os.environ.get('ROUTEDOC_AI_KEY', '')
    return cfg


def public_cfg():
    c = load_cfg()
    return {'preset': c.get('preset'), 'provider': c['provider'], 'base_url': c['base_url'], 'model': c['model'],
            'has_key': bool(c.get('api_key')), 'keys': [k for k, v in c['keys'].items() if v], 'models': c['models'],
            'ready': bool(c.get('ready')), 'presets': PRESETS}


def save_cfg(new):
    c = load_cfg()
    for k in ('preset', 'provider', 'base_url', 'model'):
        if new.get(k):
            c[k] = new[k].strip()
    if new.get('api_key'):
        c['keys'][c['preset']] = new['api_key'].strip()
    if new.get('clear_key'):
        c['keys'].pop(c['preset'], None)
    c['models'][c['preset']] = c['model']
    c['ready'] = bool(new.get('ready'))
    c.pop('api_key', None)
    with open(CFG_PATH, 'w', encoding='utf-8') as f:
        json.dump(c, f, indent=2)
    return public_cfg()


def _call(url, key='', payload=None, timeout=25):
    headers = {'Content-Type': 'application/json', 'User-Agent': 'RouteDoc'}
    if key:
        headers['Authorization'] = 'Bearer ' + key
    req = urllib.request.Request(url, data=json.dumps(payload).encode('utf-8') if payload else None, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode('utf-8'))


def friendly(e, preset, base_url, model):
    """Erro técnico -> o que fazer para resolver."""
    local = preset in ('ollama', 'lmstudio')
    if isinstance(e, urllib.error.HTTPError):
        detail = e.read().decode('utf-8', 'replace')[:300]
        e.close()
        if e.code in (401, 403) or (e.code == 400 and 'key' in detail.lower()):
            return 'A chave foi recusada. Copie de novo no site do provedor e cole sem espaços.'
        if e.code == 404:
            return (f'O modelo "{model}" não está instalado. No terminal, rode: ollama pull {model}' if preset == 'ollama'
                    else f'O modelo "{model}" não existe nesse provedor. Escolha outro da lista.')
        if e.code == 429:
            return 'O limite gratuito do provedor foi atingido. Espere um pouco ou troque de modelo.'
        if e.code == 413:
            return 'Esta rota tem código demais para o modelo escolhido. Tente um modelo com contexto maior.'
        return f'O provedor respondeu com erro {e.code}: {detail}'
    reason = getattr(e, 'reason', e)
    if isinstance(reason, (TimeoutError, socket.timeout)):
        return 'O modelo demorou demais para responder. Tente um modelo menor.' if local else 'O provedor demorou demais para responder.'
    if preset == 'ollama':
        return f'O Ollama não está aberto em {base_url}. Instale em ollama.com, abra o programa e teste de novo.'
    if preset == 'lmstudio':
        return f'O LM Studio não respondeu em {base_url}. Abra o programa, carregue um modelo e ligue o servidor na aba Developer.'
    return f'Não consegui falar com o provedor: {reason}'


def test_cfg(new):
    """Confere endereço, chave e modelo. Devolve {ok, models, error}."""
    c = load_cfg()
    preset = new.get('preset') or c['preset']
    base = (new.get('base_url') or PRESETS[preset]['base_url']).strip().rstrip('/')
    model, key = (new.get('model') or '').strip(), (new.get('api_key') or '').strip() or c['keys'].get(preset, '')
    ollama, local, models = preset == 'ollama', preset in ('ollama', 'lmstudio'), []
    if not local and not key:
        return {'ok': False, 'models': [], 'error': 'Falta a chave deste provedor. Siga o passo 1 para criar uma grátis.'}
    try:
        if ollama:
            models = [m['name'] for m in _call(base + '/api/tags').get('models', [])]
        else:
            models = [m['id'].removeprefix('models/') for m in _call(base + '/models', key).get('data', [])]
            models = [m for m in models if not any(x in m.lower() for x in ('embed', 'whisper', 'tts', 'image', 'guard', 'imagen', 'veo', 'audio'))]
            if preset == 'openrouter':
                models = [m for m in models if m.endswith(':free')]
        models.sort()
        if local:
            if not models:
                return {'ok': False, 'models': [], 'error': f'Conectado, mas sem nenhum modelo instalado. No terminal, rode: ollama pull {model}' if ollama
                        else 'Conectado, mas sem modelo carregado. Baixe e carregue um modelo no LM Studio.'}
            if model not in models and model + ':latest' not in models:
                return {'ok': False, 'models': models, 'error': f'Conectado, mas o modelo "{model}" não está instalado. Escolha um da lista.'}
            return {'ok': True, 'models': models}
        if models and model not in models:
            return {'ok': False, 'models': models, 'error': f'Chave aceita, mas o modelo "{model}" não existe mais nesse provedor. Escolha um da lista.'}
        _call(base + '/chat/completions', key, {'model': model, 'messages': [{'role': 'user', 'content': 'Responda apenas: ok'}], 'max_tokens': 16}, 60)
        return {'ok': True, 'models': models}
    except Exception as e:  # noqa: BLE001
        return {'ok': False, 'models': models, 'error': friendly(e, preset, base, model)}


SYSTEM = (
    'Você é um engenheiro de software sênior documentando uma API ASP.NET Core para o time. '
    'Responda em português do Brasil, em Markdown, objetivo e sem inventar comportamento que não está no código. '
    'Use exatamente estas seções:\n'
    '## Resumo\n(2-3 frases do que a rota faz em termos de negócio)\n'
    '## Passo a passo\n(lista numerada do fluxo real, citando classes)\n'
    '## Regras de negócio e validações\n'
    '## Dados\n(tabelas lidas/gravadas e o que muda nelas)\n'
    '## Riscos e o que corrigir\n(priorize os problemas detectados, explique o impacto e a correção)\n'
    '## Exemplo de uso\n(um JSON de requisição realista, se houver corpo)'
)


# projeto aberto por Swagger: não há código, só o contrato
SYSTEM_API = (
    'Você é um engenheiro de software sênior explicando uma rota de API para quem vai consumi-la. '
    'Você só tem o contrato (Swagger), sem o código: não invente comportamento interno e diga quando algo for suposição. '
    'Responda em português do Brasil, em Markdown, objetivo. Use exatamente estas seções:\n'
    '## Resumo\n## O que enviar\n## O que volta\n## Cuidados\n(campos obrigatórios, erros documentados, lacunas da documentação)\n'
    '## Exemplo de uso\n(uma chamada realista)'
)
LANGS = {'en': 'English', 'es': 'español'}


def system_for(route, lang):
    text = SYSTEM if route.get('flow') else SYSTEM_API
    if lang in LANGS:
        text += f'\n\nIMPORTANT: write the whole answer, including the section titles, in {LANGS[lang]}.'
    return text


def build_prompt(route):
    parts = [f"Rota: {route['method']} {route['path']}",
             f"Resumo Swagger: {route.get('summary') or '-'} | {route.get('description') or ''}",
             f"Pública: {'sim' if route.get('public') else 'não'}",
             f"Tabelas: {json.dumps(route.get('tableOps', {}), ensure_ascii=False)}"]
    if route.get('body'):
        parts.append(f"Corpo: {route['body']['type']} exemplo={json.dumps(route['body'].get('example'), ensure_ascii=False)[:1500]}")
    if not route.get('flow'):
        parts.append('Parâmetros: ' + json.dumps([[p['name'], p['type'], p.get('required')] for k in ('pathParams', 'queryParams', 'headerParams') for p in route.get(k, [])], ensure_ascii=False)[:3000])
        parts.append(f"Resposta: {json.dumps((route.get('response') or {}).get('example'), ensure_ascii=False)[:3000]} status={route.get('statuses')}")
        return '\n'.join(parts)
    if route.get('issues'):
        parts.append('Problemas detectados pela análise estática:\n' + '\n'.join(
            f"- [{i['severity']}] {i['title']} em {i['where']} linha {i['line']}: {i['snippet']}" for i in route['issues'][:15]))
    budget = 14000
    parts.append('Código do fluxo (em ordem de execução):')
    for s in route.get('flow', []):
        chunk = f"\n// {s['layer']} {s['class']}.{s['method']} ({s['file']}:{s['line']})\n{s['signature']}\n{{\n{s['code']}\n}}"
        if len(chunk) > budget:
            chunk = chunk[:budget] + '\n// …(truncado)'
        parts.append(chunk)
        budget -= len(chunk)
        if budget <= 0:
            break
    return '\n'.join(parts)


def cache_key(route, cfg, lang='pt'):
    h = hashlib.sha1()
    if lang != 'pt':
        h.update(lang.encode())
    h.update((cfg['provider'] + cfg['model']).encode())
    h.update(build_prompt(route).encode('utf-8', errors='replace'))
    return h.hexdigest()


def summarize(route, force=False, lang='pt'):
    cfg = load_cfg()
    key = cache_key(route, cfg, lang)
    path = os.path.join(CACHE_DIR, key + '.json')
    if not force and os.path.exists(path):
        with open(path, encoding='utf-8') as f:
            return {**json.load(f), 'cached': True}
    prompt = build_prompt(route)
    msgs = [{'role': 'system', 'content': system_for(route, lang)}, {'role': 'user', 'content': prompt}]
    if cfg['provider'] == 'ollama':
        url = cfg['base_url'].rstrip('/') + '/api/chat'
        payload = {'model': cfg['model'], 'messages': msgs, 'stream': False, 'options': {'temperature': 0.2, 'num_ctx': 16384}}
        headers = {'Content-Type': 'application/json'}
    else:
        url = cfg['base_url'].rstrip('/') + '/chat/completions'
        payload = {'model': cfg['model'], 'messages': msgs, 'temperature': 0.2}
        headers = {'Content-Type': 'application/json', 'Authorization': f"Bearer {cfg.get('api_key', '')}"}
    req = urllib.request.Request(url, data=json.dumps(payload).encode('utf-8'), headers=headers, method='POST')
    try:
        with urllib.request.urlopen(req, timeout=300) as r:
            data = json.loads(r.read().decode('utf-8'))
    except Exception as e:  # noqa: BLE001
        raise RuntimeError(friendly(e, cfg.get('preset'), cfg['base_url'], cfg['model'])) from None
    text = data['message']['content'] if cfg['provider'] == 'ollama' else data['choices'][0]['message']['content']
    out = {'text': text, 'model': cfg['model'], 'provider': cfg.get('preset') or cfg['provider']}
    os.makedirs(CACHE_DIR, exist_ok=True)
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(out, f, ensure_ascii=False)
    return {**out, 'cached': False}
