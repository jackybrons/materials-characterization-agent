import json
import os
from pathlib import Path
import httpx

ROOT = Path(__file__).resolve().parents[1]


def settings():
    # Only named DeepSeek settings are read. Values are never returned to the browser.
    values = {}
    path = ROOT / '.env'
    if path.exists():
        for line in path.read_text(encoding='utf-8-sig').splitlines():
            if '=' in line and not line.lstrip().startswith('#'):
                name, value = line.split('=', 1)
                if name.strip() in ['DEEPSEEK_API_KEY','DEEPSEEK_MODEL']:
                    values[name.strip()] = value.strip().strip('\"\'')
    return {name: os.getenv(name) or values.get(name, default) for name, default in [('DEEPSEEK_API_KEY',''),('DEEPSEEK_MODEL','deepseek-flash')]}


def advise(sample):
    config = settings()
    if not config['DEEPSEEK_API_KEY']:
        raise ValueError('请在环境变量或项目 .env 中配置 DEEPSEEK_API_KEY')
    context = {k:sample.get(k) for k in ['name','kind','notes','summary','cross_checks','provenance']}
    context['available_choices'] = {field:sorted({c['choices'][field] for c in sample['candidates']}) for field in sample['candidates'][0]['choices']}
    context['candidate_examples'] = [{k:c[k] for k in ['id','choices','value','quality','status','rules']} for c in sample['candidates'][:12]]
    system = '你是材料表征研究助手。只依据输入证据，用中文返回 json。数值结论不能从常识编造；不同表征探测深度不同；不能把XPS的氧化态铅等同含氧铅。所有建议需专家核验。输出格式：{"summary":"摘要","hypotheses":["待核验假设及依据"],"suggested_hints":[{"field":"已有解析步骤","value":"已有选项","reason":"证据或待确认理由"}],"measurements":["能区分假设的补测"]}。不输出其他字段，不将建议说成已验证事实。'
    try:
        response = httpx.post('https://api.deepseek.com/chat/completions', headers={'Authorization':'Bearer '+config['DEEPSEEK_API_KEY']}, json={'model':config['DEEPSEEK_MODEL'],'messages':[{'role':'system','content':system},{'role':'user','content':json.dumps(context, ensure_ascii=False)}],'response_format':{'type':'json_object'},'max_tokens':3000,'thinking':{'type':'disabled'},'stream':False}, timeout=90)
        response.raise_for_status()
        body = response.json()
        if body['choices'][0].get('finish_reason') == 'length':
            raise ValueError('DeepSeek 输出达到长度上限，未保存不完整建议')
        result = json.loads(body['choices'][0]['message']['content'])
        if not isinstance(result,dict):
            raise ValueError('模型返回结构不完整，请重试')
        if not isinstance(result.get('summary'), str) or not all(isinstance(result.get(k),list) and all(isinstance(v,str) for v in result[k]) for k in ['hypotheses','measurements']):
            raise ValueError('模型返回结构不完整，请重试')
        suggestions = []
        for hint in result.get('suggested_hints', []):
            if isinstance(hint,dict) and isinstance(hint.get('reason'),str) and hint.get('value') in context['available_choices'].get(hint.get('field'),[]):
                suggestions.append(hint)
        return {'summary':result['summary'],'hypotheses':result['hypotheses'],'measurements':result['measurements'],'suggested_hints':suggestions,'model':body.get('model',config['DEEPSEEK_MODEL']),'usage':body.get('usage',{}),'validated':False}
    except httpx.HTTPStatusError as exc:
        raise ValueError(f'DeepSeek 请求失败（HTTP {exc.response.status_code}），请检查密钥、余额与模型配置') from None
    except (httpx.RequestError, json.JSONDecodeError, KeyError, IndexError, TypeError):
        raise ValueError('DeepSeek 网络或响应格式错误，请重试') from None
