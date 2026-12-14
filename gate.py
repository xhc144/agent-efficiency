"""Local Codex plan register, stdio MCP and hook entry point."""
import json, os, re, sys, sqlite3, hashlib, math
from pathlib import Path

ROOT = Path(__file__).resolve().parent
VERSION = (ROOT/'VERSION').read_text().strip()
MODELS = ['gpt-6.3-astra','gpt-6.2-astra','gpt-6.2-sol']
PROJECT = re.compile(r'大(?:型)?项目|跨模块|多模块|全栈|重构|从零(?:开始)?开发|批量(?:生成|修改|处理)|(?:开发|搭建|制作|做|实现).{0,16}(?:系统|网站|平台|应用|软件|小程序|项目|app)|(?:子\s*agent|多\s*agent|并行分工|并行开发|agent-efficiency)|build (?:an? )?(?:app|website|platform)|refactor',re.I)
os.umask(0o077)
folder=Path.home()/'.codex'/'agent-plans'
folder.mkdir(exist_ok=True)
db=sqlite3.connect(folder/'plans.sqlite',isolation_level=None)
db.execute('CREATE TABLE IF NOT EXISTS plans(id TEXT PRIMARY KEY, data TEXT, updated INTEGER)')
def require(ok,msg):
    if not ok: raise ValueError(msg)
def string(s): return isinstance(s,str) and bool(s.strip())
def load(k):
    row=db.execute('SELECT data FROM plans WHERE id=?',(k,)).fetchone()
    return json.loads(row[0]) if row else {}
def save(k,p):
    db.execute('REPLACE INTO plans VALUES(?,?,unixepoch())',(k,json.dumps(p,ensure_ascii=False)))
def transaction(fn,*args):
    db.execute('BEGIN IMMEDIATE')
    try:
        result=fn(*args)
        db.commit()
        return result
    except Exception:
        db.rollback()
        raise

S={'type':'string','minLength':1}
def obj(**props):
    return dict(type='object',properties=props,required=list(props),additionalProperties=False)
T=obj(task_id=S,owner={'enum':['main','agent'],'type':'string'},objective=S,scope=S,deliverable=S,acceptance=S,
      model={'enum':MODELS,'type':'string'},reason=S,depends_on=dict(type='array',items=S))
schemas={'register_plan':obj(plan_id=S,goal=S,strategy=S,tasks=dict(type='array',items=T,minItems=1)),
         'plan_status':obj(plan_id=S),'complete_task':obj(plan_id=S,task_id=S,artifact=S,evidence=S)}
def validate(v,s):
    if s['type']=='object':
        require(isinstance(v,dict) and set(s['required'])<=v.keys()<=s['properties'].keys(),'必填字段 '+','.join(s['properties']))
        for f in v:validate(v[f],s['properties'][f])
    elif s['type']=='array':
        require(isinstance(v,list) and len(v)>=s.get('minItems',0),'任务或依赖列表错误')
        for a in v: validate(a,s['items'])
    elif s['type']=='integer':require(type(v)==int and v>=s.get('minimum',1),'预算或数量低于允许下限')
    elif s['type']=='number':require(type(v) in (int,float) and math.isfinite(v) and v>=s['minimum'],'费用须为正数，最小 0.01 美元')
    else: require(string(v) and v in s.get('enum',[v]),'必填文本为空或选项无效 '+str(s.get('enum','')))
def ready(p,t):
    require(all(i in p['done'] for i in t['depends_on']),'前置任务尚未验收')
import time,shlex,unicodedata
BATCH=re.compile(r'批量|逐[一份个条页]|每[一份个条页].{0,10}(?:文件|文档|原文|记录|图像|数据|视频)|海量|成千|(?:[百千万]|\d{2,})\s*(?:个|份|条|行|页|张|篇|万|封|段|GB|文件)|\bbatch\b',re.I)
CONTINUE=re.compile(r'接着|恢复上次|继续|上次|接力|接续|续做|\bresume\b',re.I)
STANDARD=re.compile(r'修复|排查|调试|排障|单模块|实现.{0,10}功能|修改.{0,8}(?:代码|脚本)|\b(?:debug|fix bug)\b',re.I)
def chat_only(s):
    if re.search(r'生成文件|导出|保存为|逐[一条份页]|批量(?:处理|修改|生成)|重构|运行测试|改代码|派[发工]|启动.{0,8}agent',s,re.I):return False
    return bool(re.search(r'(?:个|条|组|种)\s*(?:标题|文案|例子|建议|名字|选项|点子|笑话|问题|方案名)|每个词|直接(?:发|写|回).{0,5}聊天',s))
def classify(s):
    s=re.sub(r'(?:不要|不用|无需|禁止|别|不)(?:再|额外)?\s*(?:开|启动|调用|使用|派|用)?\s*(?:子|多)?\s*agent\b','',s.strip(),flags=re.I)
    if len(s)<160 and not re.search(r'然后|顺便|再帮|并且|并(?:修复|实现|交付|生成)|帮我(?:做|写|改|修|用)|请(?:执行|修复|启动)',s):
        if re.search(r'^(?:什么是|解释一下|请问什么是|如何理解|what is )|(?:是什么意思|是什么|有什么区别|怎么用|版本号|有什么用|为什么)[？?。！! ]*$',s,re.I):return False,False
    if chat_only(s) and not PROJECT.search(s):return False,False
    batch=bool(BATCH.search(s))
    return bool(batch or PROJECT.search(s) or re.search('完整交付|全套|端到端|全部修复|全部实现|从头到尾|赶紧修复掉这些|多个独立交付',s)),batch

def digest(s): return hashlib.sha256(s.encode()).hexdigest()[:20]
def norm(s): return re.sub(r'\s+','',unicodedata.normalize('NFKC',s).casefold()).rstrip('/')
def option(schema,**kw): schema['properties'].update(kw)
def enum(*values): return dict(type='string',enum=list(values))
N=dict(type='integer',minimum=1)
T['properties']['owner']=enum('main','agent','terminal')
option(T,effort=enum('low','medium','high','xhigh'),units=N)
count_limit=dict(N,description='仅用户明确指定此上限时填写，同时在 strategy 中单独写 user_limits=true。估算时省略。')
option(schemas['register_plan'],requests=count_limit,tokens=count_limit,launches=dict(type='integer',minimum=0),
       budget_usd=dict(type='number',minimum=.01,description='按模型 API 价格折算的项目美元上限。默认按规模估算，非付款授权。'))
schemas['checkpoint']=obj(plan_id=S,progress=S,next_step=S,proof=S)
schemas['resume_plan']=obj(plan_id=S,previous=S)
EFF=dict(zip(MODELS,['xhigh','medium','low']))
def effort(t):return t.get('effort',EFF[t['model']])
def useful(s):return string(s) and len(norm(s))>=8 and not re.fullmatch(r'(完成|已完成|通过|ok|done|测试成功|已验证|没有问题|执行成功|[.。!！])+',norm(s))
def structural_check(path):
    import zipfile
    ext=path.suffix.lower()
    try:
        if ext=='.pdf':
            import pymupdf as fitz
            with fitz.open(str(path),filetype='pdf') as doc:
                require(doc.is_pdf and not doc.needs_pass and len(doc)>0 and not doc.is_repaired,'PDF 损坏或加密')
                require(any(page.get_contents() for page in doc),'PDF 页面均无内容流')
        elif ext in ('.png','.jpg','.jpeg','.webp','.gif'):
            from PIL import Image
            with Image.open(path) as im:
                require(im.format=={'.jpg':'JPEG'}.get(ext,ext[1:].upper()),'图像格式不符')
                im.verify()
            with Image.open(path) as im:im.load()
        elif ext in ('.docx','.pptx','.xlsx','.zip'):
            from xml.etree import ElementTree
            with zipfile.ZipFile(path) as z:
                require(z.namelist() and sum(x.file_size for x in z.infolist())<512*1024**2,'压缩包为空或超出自动检查范围，改为提交验收记录')
                require(z.testzip() is None,'压缩文件 CRC 校验失败')
                if ext!='.zip':
                    for item in ['[Content_Types].xml',{'.docx':'word/document.xml','.pptx':'ppt/presentation.xml','.xlsx':'xl/workbook.xml'}[ext]]:
                        ElementTree.fromstring(z.read(item))
        elif ext=='.json':json.loads(path.read_bytes())
        elif ext=='.py':compile(path.read_bytes(),str(path),'exec')
        elif ext in ('.txt','.csv','.md','.html','.htm'):
            with path.open('rb') as f:require(f.read(65536).strip(),'文件只有空白')
        elif ext in ('.mp4','.mov','.mp3','.wav','.m4a'):
            import subprocess
            data=subprocess.check_output(['/opt/homebrew/bin/ffprobe','-v','error','-protocol_whitelist','file','-show_entries','format=duration:stream=codec_type','-of','json',str(path.resolve())],timeout=3,stderr=subprocess.DEVNULL)
            probe=json.loads(data)
            require(float(probe['format']['duration'])>0 and any(v['codec_type']==('video' if ext in ('.mp4','.mov') else 'audio') for v in probe['streams']),'媒体流不可用')
    except Exception as exc:raise ValueError('无法验证文件 '+path.name+' '+str(exc)[:100]) from exc
def artifact(p,s):
    if s.startswith('text:'):
        require(len(norm(s[5:]))>=25,'文字交付应包含实际结论，不能只写完成')
        return digest(s)
    path=Path(p['cwd'])/Path(s).expanduser()
    require(path.is_file() and path.stat().st_size>0,'需要真实非空文件路径，文字交付用 text:实际内容')
    def identity(st):
        return [st.st_dev,st.st_ino,st.st_size,st.st_mtime_ns,st.st_ctime_ns]
    cache=p.setdefault('_cache',{})
    key=str(path.absolute()); stamp=identity(path.stat())
    hit=cache.get(key)
    if hit and hit[0]==stamp:return hit[1]
    structural_check(path)
    with path.open('rb') as f:
        require(identity(os.fstat(f.fileno()))==stamp,'验收期间文件已替换')
        sig=hashlib.file_digest(f,'sha256').hexdigest()
    require(identity(path.stat())==stamp,'验收期间文件已改变，请重试')
    cache[key]=[stamp,sig]
    return sig
def metrics(p):
    return p.setdefault('meter',dict(requests=0,tokens=0,launches=0,steps=0,mark=0))
def status(p):
    result={k:v for k,v in p.items() if not k.startswith('_')}
    audit=cost_audit(p)
    result.update(version=VERSION,cost_audit=audit,cost_strategy=audit['strategy'],**summary(p))
    if p.get('budget'):
        result.update(spent_tokens=spent(p),phase=phase(p))
    return result
def spent(p):
    # Existing plans include outstanding holds in meter.tokens.
    return max(0,metrics(p)['tokens']-p.get('estimated_tokens',0))
def limits(p):
    b=p.get('budget')
    if not b:return
    if b.get('tokens'):yield 'tokens',spent(p),b['tokens']
    if b.get('requests'):yield 'requests',metrics(p)['requests'],b['requests']
    if p.get('budget_usd'):yield 'USD',total(p)+unpriced(p),money(p['budget_usd'])
def rate(p):
    return max((used/cap for _,used,cap in limits(p)),default=0)
def budget_detail(p):
    return '，'.join(f'{key} {used}/{cap}' if key!='USD' else f'费用估算 ${used/UNIT}/${cap/UNIT}'
                    for key,used,cap in limits(p))
def meter(p):
    r=rate(p)
    return next((x for x in (100,85,80,70,50) if r>=x/100),0)
def phase(p):
    r=rate(p)
    return '超限' if r>=1 else '交付' if r>=.85 else '修复复测' if r>=.70 else '执行'
# Retain the old ceilings only when explicitly opting into legacy count limits.
CAP=dict(requests=120,tokens=240000,launches=15)
def scopes(s):
    return {os.path.normpath(norm(x)) for x in re.split(r'[,，、;；\n]|和(?=文件)|与(?=文件)',s) if x.strip()}
def minimum_units(t):
    values=re.findall(r'(\d[\d,]*)(万?)\s*(?:条|行|个|份|张|段|篇|封|页)',unicodedata.normalize('NFKC',t['objective']+' '+t['scope']))
    return max([1]+[int(n.replace(',',''))*(10000 if w else 1) for n,w in values])
def pending_goals(cwd,limit):
    return db.execute("""SELECT id,json_extract(data,'$.goal') FROM plans
        WHERE json_extract(data,'$.cwd')=? AND json_extract(data,'$.goal') IS NOT NULL
        AND json_extract(data,'$.successor') IS NULL
        AND id NOT IN (SELECT json_extract(data,'$.resumed_from') FROM plans WHERE json_extract(data,'$.resumed_from') IS NOT NULL)
        AND (SELECT count(*) FROM json_each(data,'$.tasks'))>(SELECT count(*) FROM json_each(data,'$.done'))
        ORDER BY updated DESC LIMIT ?""",(cwd,limit))
def previous_goal(p,goal):
    from difflib import SequenceMatcher
    clean=lambda s:CONTINUE.sub('',norm(s)).strip('，。！,：:')
    target=clean(goal)[:600]
    rows=pending_goals(p['cwd'],30)
    for ident,old in rows:
        before=clean(old)[:600]
        if not before:continue
        if target==before and (len(before)>=8 or p.get('_continue')):return ident
        if min(len(before),len(target))>=10 and SequenceMatcher(None,before,target).ratio()>=.87:return ident
def validate_plan(p,a):
    # Older connected tool schemas expose strategy but not budget_usd.
    fallback=re.search(r'(?:^|\s)budget_usd=(\d+(?:\.\d+)?)(?=\s|$)',a['strategy'])
    if fallback and 'budget_usd' not in a:
        a=dict(a,budget_usd=float(fallback[1]))
        validate(a,schemas['register_plan'])
    if 'requests' in a or 'tokens' in a:
        require('user_limits=true' in a['strategy'].split(),
                '请去掉 requests 和 tokens，用本轮编号重试。仅用户明确指定计数上限时在 strategy 中单独写 user_limits=true')
    if not p.get('goal') and not p.get('_fresh'):
        old=previous_goal(p,a['goal'])
        require(not old,f'同目录有相同未完成目标，请核对并 resume_plan(previous={old})；独立任务需区分目标和范围')
    for field,limit in CAP.items():
        require(a.get(field,1)<=limit,f'{field} 超过本机上限 {limit}')

    tasks={}; workers=[]
    for t in a['tasks']:
        i=t['task_id']
        require(re.fullmatch('[a-z][a-z0-9_]{0,63}',i) and i not in tasks and set(t['depends_on'])<=tasks.keys(),'ID 必须唯一、英文小写开头，依赖需排在前面')
        require(useful(t['reason']),'写明模型选择依据和工作量')
        if t['owner']=='main':
            require(t['model']==p.get('main_model',MODELS[0]),'主任务需使用当前模型')
        else:
            require(effort(t) in {MODELS[0]:('high','xhigh'),MODELS[1]:('medium','high'),MODELS[2]:('low','medium')}[t['model']],'推理强度与模型分级不符')
            if re.search('仅查版本|只读核对版本|逐行复制|机械替换|批量重命名|统计行数',t['objective']):
                raise ValueError('机械工作直接本地执行，不派工')
            for other in workers:
                def overlaps(f):
                    a1,b1=norm(t[f]),norm(other[f])
                    if f!='scope':return os.path.normpath(a1)==os.path.normpath(b1)
                    return any(x==y or x.startswith(y+'/') or y.startswith(x+'/') for x in scopes(t[f]) for y in scopes(other[f]))
                require(not overlaps('deliverable') and (not overlaps('scope') or other['task_id'] in t['depends_on']),'重复产物或并行范围重叠，请合并或排序')
            workers.append(t)
        tasks[i]=t
    require(t['owner']=='main' and set(tasks)-{i}==set(t['depends_on']),'最后由 main 依赖此前全部任务并验收')
    require(p['tasks'].keys()<=tasks.keys(),'不能删除既有任务，请保留需求并改派')
    for j,old in p['tasks'].items():
        require(all(old[f]==tasks[j][f] for f in ('objective','deliverable','acceptance')),'不得替换原目标、交付物或验收要求')
        if j in p['done'] or j in p['started'] or j in p.get('_pending',{}):
            require(tasks[j]==old,'已启动或完成项不能覆盖')
    if p.get('goal'):require(a['goal']==p['goal'],'原始目标不可改写')
    if not p.get('budget'):
        n=len(tasks)-len(workers)
        p['budget']={f:a[f] for f in ('requests','tokens') if f in a}
        p['budget']['launches']=a.get('launches',len(workers))
        p['budget_usd']=a.get('budget_usd') or project_budget(p,n,workers)
    elif 'budget_usd' in a:
        require(a['budget_usd']==p.get('budget_usd'),'修订计划不能更换原费用预算')
    require(len(workers)<=min(CAP['launches'],p['budget']['launches']),'派工数超过启动预算，请合并小任务')
    p['batch']=p.get('batch',False) or classify(a['goal'])[1] or any(t.get('units',1)>=20 or (not chat_only(t['objective']) and (minimum_units(t)>=20 or BATCH.search(t['objective']))) for t in tasks.values())
    p['mode']='完整' if workers or len(tasks)>1 or p.get('batch') or p.get('mode')=='完整' else '标准'
    p.update(goal=a['goal'],strategy=a['strategy'],tasks=tasks)

def verify(p,i,a):
    t=p['tasks'][i]
    require(i not in p['done'],'已经验收')
    ready(p,t)
    if t['owner']!='main':
        require(i in p.get('finished',{}),'仅启动不算完成，需成功结束回执')
    if p.get('batch') and len(t['depends_on'])==len(p['tasks'])-1:
        if any(v['owner']!='main' for v in p['tasks'].values()) or p.get('cloud_units'):
            require(p.get('local_trial'),'批量外派需先登记本地试验')
        elif not p.get('local_trial'):
            require(not a['artifact'].startswith('text:') and re.search(r'本地|离线|local',a['evidence'],re.I) and re.search(r'\d',a['evidence']),'纯本地批处理用实际产物和带数量的本地验收结果即可')
    if re.search(r'\.(?:pdf|xlsx?|docx?|pptx?|csv|html?|zip|png|jpe?g|mp4|py|js|md|json|txt)$',t['deliverable'],re.I):
        require(not a['artifact'].startswith('text:'),'文件交付不可改成文字声明')
    target=t['deliverable'].strip()
    if re.fullmatch(r'[^\n]+\.(?:pdf|xlsx|pptx|docx|png|jpe?g|json|csv|py|mp4|zip|txt|md|html?)',target,re.I):
        want=(Path(p['cwd'])/Path(target).expanduser()).resolve()
        got=(Path(p['cwd'])/Path(a['artifact']).expanduser()).resolve()
        require(want==got,'实际路径与计划交付文件不符')
    require(not re.search(r'未进行任何检查|不能正常打开|无法打开|未验收|尚未完成|未通过验收|文件不存在|未测试|未验证|not tested|not verified',a['evidence'],re.I),'证据仍含未验项')
    require(useful(a['evidence']),'提供可核对的测试结果或证据，不能只写已完成')
    sig=artifact(p,a['artifact'])
    if t['owner']=='terminal':
        require(a['artifact']==t['deliverable'],'必须验证终端实际输出文件')
    if not t['depends_on'] and t['owner']!='main':
        require(not any(d.get('sha256')==sig for d in p['done'].values()),'重复产物')
    if len(t['depends_on'])==len(p['tasks'])-1:
        for d in p['done'].values():
            if 'sha256' in d: require(artifact(p,d['artifact'])==d['sha256'],'前序产物已变化，重新检查后用 checkpoint 更新')
    p['done'][i]=dict(artifact=a['artifact'],evidence=a['evidence'],sha256=sig)
    if i in p.get('costs',{}):p['costs'][i]['accepted']=True
    metrics(p)['mark']=metrics(p)['steps']

def recheck(p):
    for i,t in p['tasks'].items():
        d=p['done'].get(i)
        if not d:continue
        try:valid=d.get('sha256')==artifact(p,d['artifact']) and set(t['depends_on'])<=p['done'].keys()
        except (OSError,ValueError,KeyError):valid=False
        if not valid:
            p['done'].pop(i)
            if i in p.get('costs',{}):p['costs'][i]['accepted']=False
            p.setdefault('recheck',[]).append(i)
def admin(p,name,a):
    # Read limits are independent of completion receipts. Never lock out final acceptance.
    if name in ('complete_task','resume_plan') or not p.get('tasks'):return
    progress=a.get('progress','')
    if name=='checkpoint' and progress.startswith(('追加预算','重新验收','接管 ')):return
    x=p.setdefault('_admin',{})
    if name=='checkpoint' and meter(p)<100 and (metrics(p)['steps']-metrics(p)['mark']>=12 or cost_audit(p)['strategy']=='verify'):return
    if name=='plan_status':
        if p.pop('_resume_view',False):return
        stamp=[metrics(p)['steps'],len(p.get('done',{})),len(p.get('notes',[])),len(p.get('finished',{}))]
        if x.get('stamp')!=stamp:x.update(stamp=stamp,repeat=0)
        require(x.get('repeat',0)<2,'状态未变，复用已有回执')
        x['repeat']=x.get('repeat',0)+1
        if p['tasks'].keys()==p['done'].keys():return
    if meter(p)>=100:
        flag={'plan_status':'last_read','checkpoint':'last_note'}.get(name)
        require(flag and not x.get(flag),'超限后仅保留一次查询及进度登记、验收和主动续额')
        x[flag]=True
        return
    maximum=min(32,max(8,4+2*len(p['tasks'])+metrics(p)['steps']//8))
    require(x.get('count',0)<maximum,'管理调用达到上限，请直接推进、验收或汇报')
    x['count']=x.get('count',0)+1
def call(name,a):
    validate(a,schemas[name])
    k=a['plan_id']; p=load(k)
    require(p,'缺少本轮计划编号')
    p.setdefault('cwd',str(Path.cwd()))
    p.pop('_bridge',None)
    p.pop('_preview_fee',None)
    if p.pop('_checked',None)!=name:admin(p,name,a)
    if name=='plan_status':
        save(k,p)
        return status(p)
    require(not p.get('successor'),'此计划已迁移，请使用接续轮次')
    if name=='register_plan':validate_plan(p,a);p['_version']=4
    elif name=='resume_plan':
        old=load(a['previous'])
        require(old.get('cwd')==p['cwd'] and old.get('tasks') and not p['tasks'],'仅可接续同目录计划到空白轮次')
        later=db.execute("SELECT id FROM plans WHERE json_extract(data,'$.resumed_from')=? ORDER BY updated DESC LIMIT 1",(a['previous'],)).fetchone()
        require(not old.get('successor') and not later,'旧计划已被接续，请使用最新编号 '+str(old.get('successor') or (later and later[0])))
        require(old['tasks'].keys()-old['done'].keys(),'旧计划已全部验收。新增工作用本轮 plan_id 登记，单步任务直接执行')
        require(not (set(old.get('_pending',{}))-set(old['started'])),'旧轮次有未确认的派工请求，请先核实')
        require(not (set(old['started'])-set(old.get('finished',{}))-set(old.get('failed',{}))-set(old['done'])),'仍有未结束派工，请先核实状态')
        entering=metrics(p).copy()
        for f in ('started','finished','failed'):
            if f in old:p[f]=old[f]
        p['_prior_workers']=list(p['started'])
        p['_main_reviews']=old.get('_main_reviews',0)
        p['_strategy']=old.get('_strategy')
        if '_notice' in old:p['_notice']=old['_notice']
        p['_cost_progress']=old.get('_cost_progress',[0,0])
        for f in ['tasks','goal','strategy','batch','notes','budget','budget_usd','local_trial','sample_limit','cloud_units','last_failure','_fail','extended','_warn','_roots','_seen_out','_reserves','_children','_family','external_tokens','estimated_tokens','costs','_followups','_admin','_cache','clean_reviews','_repair','mode']:
            if f in old:p[f]=old[f]
        p['meter']=metrics(old).copy()
        for field in ('steps','requests','tokens','launches'):p['meter'][field]+=entering.get(field,0)
        merge_billing(p,old)
        p['_version']=4
        if 'budget' in p:
            p['budget']={f:min(p['budget'][f],v) for f,v in CAP.items() if f in p['budget']}
        old['successor']=k;save(a['previous'],old)
        for i in p['tasks']:
            if i not in old['done']:continue
            d=old['done'][i]
            try:
                if d.get('sha256')==artifact(p,d['artifact']) and set(p['tasks'][i]['depends_on'])<=p['done'].keys():p['done'][i]=d
            except (ValueError,OSError):pass
        for i,c in p.get('costs',{}).items():c['accepted']=i in p['done']
        p['resumed_from']=a['previous']
        p['_resume_view']=True
    elif name=='checkpoint':
        require(p['tasks'] and useful(a['progress']) and useful(a['next_step']),'记录实际进展、失败原因及变更后的下一步')
        require(not a['proof'].startswith('text:'),'进度或追加预算须有实际证据文件，纯文字任务可直接验收')
        sig=artifact(p,a['proof'])
        require(sig not in {v.get('sha256') for v in p['done'].values()},'不能重复使用已核销产物')
        notes=p.setdefault('notes',[])
        require(not any(n['hash']==sig for n in notes),'不能重复使用相同证据增加预算')
        parts=a['progress'].split(maxsplit=2)
        if parts[0]=='派工复核':
            require(len(parts)==3 and useful(parts[2]),'写明派工复核 任务ID 复核依据和增派理由')
            i=parts[1]
            require(i in p['tasks'] and p['tasks'][i]['owner']!='main' and i not in p.get('costs',{}),'只复核尚未启动的外派任务')
            require(metrics(p)['launches']>=2 and reviewed_jobs(p)>=metrics(p)['launches']-1,'先验收已有派工并核对实际费用')
        notes.append(dict(progress=a['progress'],next_step=a['next_step'],proof=a['proof'],hash=sig))
        if a['progress'].startswith('本地试验') and not a['proof'].startswith('text:'):
            sample=json.loads((Path(p['cwd'])/Path(a['proof']).expanduser()).read_text())
            require(isinstance(sample,dict) and all(f in sample for f in ['method','quality','seconds','reason','cloud_limit']) and type(sample.get('count'))==int and sample['count']>0 and type(sample['cloud_limit'])==int and sample['cloud_limit']>=0,'缺少本地试验数据')
            require(isinstance(sample['seconds'],(int,float)) and sample['seconds']>0 and all(string(sample[x]) for x in ['method','quality','reason']),'试验指标不完整')
            n=sample['cloud_limit']
            require(n<=p.get('sample_limit',n),'不可自行提高已登记的转云额度')
            if n:
                require(sample['count']>=5 and n<=min(sample['count'],100),'试验至少 5 条，转云量不可超过试验数量和 100 条')
                require(not re.search(r'^(?:0(?:\.0+)?(?:%|/|$)|未测|未知|失败)',sample['quality'].strip()) and '未测' not in sample['method'],'没有有效小样结果')
            p['local_trial']=sample['method']
            p['sample_limit']=sample['cloud_limit']
        for d in p['done'].values():
            if a['progress'].startswith('重新验收') and d['artifact']==a['proof']:d.update(sha256=sig,evidence=a['progress'])
        u=metrics(p);u['mark']=u['steps']
        if a['progress'].startswith('修复根因'):
            p['_roots']={};p['_fail']={};p['clean_reviews']=0
        if a['progress'].startswith(('修复根因','修复复测')):p['_repair']=True
        if a['progress'].startswith('审查无新增'):
            require(p.get('clean_reviews',0)<2,'连续两轮无新增，停止重复审查，直接验收')
            p['clean_reviews']=p.get('clean_reviews',0)+1
        if a['progress'].startswith('接管 '):
            i=a['progress'].split()[1]
            require(i in p['tasks'] and i not in p['done'] and p['tasks'][i]['owner']!='main','仅接管未完成的外派项')
            if i in p['started'] and i not in p.get('finished',{}) and i not in p.get('failed',{}):
                require(p['tasks'][i]['owner']=='terminal' and time.time()-p.get('_pending',{}).get(i,time.time())>=300,'仍在执行或缺回执，先核实进程已结束')
                proof=json.loads((Path(p['cwd'])/Path(a['proof']).expanduser()).read_text())
                require(proof.get('command_hash')==p['started'][i] and proof.get('status')=='stopped' and type(proof.get('pid'))==int and proof['pid']>1,'需对应 command_hash、已结束的 pid 和 status=stopped')
                try:os.kill(proof['pid'],0)
                except ProcessLookupError:pass
                else:raise ValueError('终端进程仍在运行')
                p.setdefault('failed',{})[i]='lost receipt'
            if i in p.get('costs',{}):
                p['costs'][i]['takeover']=True
                settle(p,i)
            p['tasks'][i].update(owner='main',model=p.get('main_model',MODELS[0]),reason=a['progress'])
            p['tasks'][i].pop('effort',None)
            p.get('_pending',{}).pop(i,None)
        if a['progress'].startswith('追加预算'):
            require(meter(p)>=100 and not p.get('extended'),'仅在预算耗尽时可主动追加一次')
            before=dict(p['budget'])
            for f,used in [('requests',metrics(p)['requests']),('tokens',spent(p))]:
                if f in before and used>=before[f]:p['budget'][f]=min(CAP[f],before[f]+before[f]//4)
            if p.get('budget_usd') and total(p)+unpriced(p)>=money(p['budget_usd']):
                p['budget_usd']=(money(p['budget_usd'])*5//4)/UNIT
            else:require(before!=p['budget'],'已达上限，不能续额')
            p['extended']=True
            p.get('_admin',{}).pop('last_read',None)
            p.get('_admin',{}).pop('last_note',None)
    else:verify(p,a['task_id'],a)
    if name in ('complete_task','checkpoint'):record_progress(p)
    save(k,p)
    return {'remaining':[i for i in p['tasks'] if i not in p['done']],'budget':p.get('budget'),'meter':metrics(p),**summary(p)}

def mcp():
    for line in sys.stdin:
        q=json.loads(line)
        if 'id' not in q: continue
        r=dict(jsonrpc='2.0',id=q['id'])
        m=q['method']; a=q.get('params',{})
        if m=='initialize':
            r['result']=dict(protocolVersion=a['protocolVersion'],capabilities={'tools':{}},serverInfo=dict(name='efficiency-context',version=VERSION))
        elif m=='ping': r['result']={}
        elif m=='tools/list':
            r['result']={'tools':[dict(name=n,description=d,inputSchema=schemas[n]) for n,d in zip(schemas,[
                '按依赖登记计划。默认只估算项目费用，省略 requests 和 tokens。无外派省略 launches。','核对当前计划、用量和验收记录；避免重复查询','核实产物与检查证据后逐项核销','提交进度或试验。仅“追加预算”开头主动续额','仅接续同目录未完成的计划并合并用量'])]}
        elif m=='tools/call':
            try: msg=json.dumps(transaction(call,a['name'],a['arguments']),ensure_ascii=False); err=False
            except Exception as e: msg=str(e); err=True
            r['result']=dict(content=[dict(type='text',text=msg)],isError=err)
        else: r['error']=dict(code=-32601,message='Method not found')
        print(json.dumps(r,ensure_ascii=False),flush=True)

# API equivalent, 2026-12-13. Units of 10^-8 USD, no per-response rounding.
# https://developers.openai.com/api/docs/models/{gpt-6.3-astra,gpt-6.2-astra,gpt-6.2-sol}
UNIT=100_000_000
def money(x):return round(x*UNIT)
def counts(v):
    details=v.get('input_tokens_details') or {}
    n=v.get('input_tokens',0); o=v.get('output_tokens',0)
    c=v.get('cached_input_tokens',details.get('cached_tokens',0))
    w=v.get('cache_write_input_tokens',details.get('cache_write_tokens',0))
    require(all(type(x)==int and x>=0 for x in (n,c,w,o)) and c+w<=n,'用量字段不一致')
    return n,c,w,o
def price(v,model,tier='default',retention='30m'):
    n,c,w,o=counts(v)
    # Rates in cents per million, including cached reads and cache writes.
    base=200 if model==MODELS[2] else 800
    scale=base*(2 if n>272000 else 1)
    mult={'batch':.5,'flex':.5,'priority':2,'fast':2,'ultrafast':3}.get(tier,1)
    amounts=dict(input=(n-c-w)*scale,cached=c*(scale//20),
                 writes=w*scale*(10 if retention=='12h' else 5)//4,
                 output=o*base*(15 if n>272000 else 10)//2)
    return {k:int(x*mult) for k,x in amounts.items()}
def total(p):return sum(p.get('_money',{}).values())
def reserved(p):return sum(c.get('hold',0) for c in p.get('costs',{}).values())
def unpriced(p):return sum(c.get('hold',0) for c in p.get('costs',{}).values() if c.get('unpriced'))
def summary(p):
    return dict(budget_usd=p.get('budget_usd'),spent_usd=total(p)/UNIT,reserved_usd=reserved(p)/UNIT,unpriced_hold_usd=unpriced(p)/UNIT,
                breakdown_usd={k:v/UNIT for k,v in p.get('_money',{}).items()})
def merge_billing(p,old):
    for field in ('_money','model_requests'):
        target=p.setdefault(field,{})
        for k,v in old.get(field,{}).items():target[k]=target.get(k,0)+v
    p.setdefault('_usage_ids',{}).update(old.get('_usage_ids',{}))
    p['peak_input']=max(old.get('peak_input',0),p.get('peak_input',0))
    p['long_requests']=old.get('long_requests',0)+p.get('long_requests',0)
    if old.get('billing_warning'):p['billing_warning']=old['billing_warning']
    if not old.get('_money') and metrics(old)['requests']:
        p['billing_warning']='旧计划仅有 Token 记录，保留原限制，费用从可见用量开始'
def charge(p,r,i=None):
    v=r['usage']
    if r.get('response_id'):
        seen=p.setdefault('_usage_ids',{})
        key=digest(r['response_id'])
        if key in seen:return
        seen[key]=1
    c=p.get('costs',{}).get(i) if i else None
    origin=p['tasks'].get(i,{}).get('model') if i else p.get('main_model')
    model=r.get('model') or origin or MODELS[0]
    model=next((m for m in MODELS if model==m or model.startswith(m+'-20')),model)
    tier=r.get('service_tier') or (c or p).get('_tier') or 'default'
    retention=r.get('prompt_cache_retention') or v.get('prompt_cache_retention')
    try:
        parts=price(v,model,tier,retention)
        n,cached,w,o=counts(v)
    except (ValueError,TypeError,AttributeError):
        p['billing_warning']='存在不可解析的用量，估算不完整，请核对记录'
        metrics(p)['requests']+=1
        return
    if model not in MODELS or tier not in ('default','standard','auto','fast','priority','batch','flex','ultrafast') or (w and retention not in ('12h','30m')):
        p['billing_warning']='未明模型按 Astra、未明服务档按标准、未明写缓存按 30 分钟估算'
    fees=p.setdefault('_money',{})
    for k,x in parts.items():fees[k]=fees.get(k,0)+x
    models=p.setdefault('model_requests',{})
    models[model]=models.get(model,0)+1
    p['peak_input']=max(p.get('peak_input',0),n)
    if n>272000:p['long_requests']=p.get('long_requests',0)+1
    u=metrics(p);u['requests']+=1
    amount=n-cached+o
    u['tokens']+=amount
    if not i:
        p['last_input']=n
        return
    p['external_tokens']=p.get('external_tokens',0)+amount
    hold(p,i,max(0,p.get('_reserves',{}).get(i,0)-amount))
    if c:
        c.setdefault('first',amount)
        c.setdefault('first_usd',sum(parts.values())/UNIT)
        c['used']+=amount;c['requests']+=1
        c['used_usd']=(money(c.get('used_usd',0))+sum(parts.values()))/UNIT
        c['hold']=max(0,c.get('hold',0)-sum(parts.values()))
        c['peak_input']=max(n,c.get('peak_input',0))
def main_unit(p,context=60000):
    return sum(price(dict(input_tokens=context,cached_input_tokens=context-2000,output_tokens=1000),
                     p.get('main_model'),p.get('_tier')).values())
def project_budget(p,n,workers):
    # Worker forecasts already include their own execution. Count only main tasks here.
    base=(24+12*n)*main_unit(p,max(60000,p.get('last_input',0)))+sum(estimate(t,True) for t in workers)
    return math.ceil((total(p)+base)*100/(UNIT*.70))/100
def worker_spend(p):
    return sum(money(c.get('used_usd',0)) for c in p.get('costs',{}).values())
def record_progress(p):
    # Count committed receipts only. Re-registration and status reads earn no progress.
    count=len(p.get('done',{}))+len(p.get('notes',[]))
    if count>p.get('_cost_progress',[0])[0]:
        p['_cost_progress']=[count,max(0,total(p)-worker_spend(p))]
def cost_audit(p):
    jobs=p.get('costs',{}).values()
    workers=worker_spend(p)
    own=max(0,total(p)-workers)
    calls=max(0,metrics(p)['requests']-sum(c.get('requests',0) for c in jobs))
    # One normal main task's execution estimate, independent of declared budget and task splitting.
    review=36*main_unit(p)
    anchor=max(review,p.get('_cost_progress',[0,0])[1])
    strategy='normal'
    if own>=review and not p.get('_worker'):
        strategy='economy'
        if p.get('tasks',{}).keys()-p.get('done',{}).keys() and own-anchor>=review//2:
            strategy='verify'
    return dict(main_usd=own/UNIT,main_requests=calls,worker_usd=workers/UNIT,
                main_review_usd=review/UNIT,intervals=own//review,strategy=strategy,
                verify_at_usd=(anchor+review//2)/UNIT,
                rework=sum(c.get('rework',0) for c in jobs))
def review_text(p,a):
    fees=p.get('_money',{})
    if not total(p):
        return f"费用复核显示，尚无可核算费用，外派 {metrics(p)['launches']} 次，预留 ${reserved(p)/UNIT:.6g}。先核对回执。"
    key=max(fees,key=fees.get)
    label,action={'cached':('缓存读取','合并调用，缩短上下文，避免反复回读'),
                  'input':('新输入','缩小读取范围，先在本地筛选'),
                  'output':('输出','只回传结论和产物位置'),
                  'writes':('缓存写入','复用已有上下文')}[key]
    if unpriced(p):action='先核实未结算的派工费用'
    elif a['worker_usd']>a['main_usd']:action='核对外派交付和返工，复用已有成果'
    elif any(n>=2 for n in p.get('_fail',{}).values()):action='核查重复失败，换方法后再试'
    return (f"费用复核显示，主会话 {a['main_requests']} 次 ${a['main_usd']:.6g}，最近输入 {p.get('last_input',0)}，"
            f"外派 {metrics(p)['launches']} 次 ${a['worker_usd']:.6g}，返工 {a['rework']} 次，"
            f"预留 ${reserved(p)/UNIT:.6g}。项目最大费用项为{label} ${fees.get(key,0)/UNIT:.6g}。{action}。")
class DispatchLimit(ValueError):pass

def notice(p,out,event,dispatch=False):
    if p.get('_worker') or p.get('successor') or not (p.get('tasks',{}).keys()-p.get('done',{}).keys()):return
    default=['normal',0,False]
    if '_notice' not in p and p.get('resumed_from'):
        p['_notice']=load(p['resumed_from']).get('_notice',default)
    last,previous,sent=p.get('_notice',default)
    a=cost_audit(p)
    mode=a['strategy']
    if mode=='normal' and a['main_usd']>=.8*a['main_review_usd']:mode='near'
    level=meter(p)
    band=next((n for n in (100,85,70) if level>=n),0)
    parts=[]
    if band>previous:
        action={70:'已进入修复复测阶段',85:'已转为保存与核验',100:'已达计划上限，暂停新增操作'}[band]
        parts.append(f'{action}（{budget_detail(p)}）')
    if mode!=last and band<100:
        if mode=='near' and not band:
            parts.append(f"主会话估算 ${a['main_usd']:.2f}，接近 ${a['main_review_usd']:.2f} 复核线，届时自动减少回读和派工")
        elif mode=='economy':
            action='已有新成果，已恢复精简执行' if last=='verify' else f"达到 ${a['main_review_usd']:.2f} 复核线，已切换到精简执行，减少大文件回读，新增外派并发降至一项"
            parts.append(f"主会话估算 ${a['main_usd']:.2f}，{action}")
        elif mode=='verify':
            parts.append(f"主会话估算 ${a['main_usd']:.2f}，费用继续增长但暂无新成果，已暂停外部探索和增派，先做本地核验")
    if dispatch and not sent:
        parts.append(f"已拦下额外派工，先核对已有成果。外派累计 {metrics(p)['launches']} 次，估算 ${a['worker_usd']:.2f}")
    p['_notice']=[mode,band,sent or dispatch]
    if not parts:return
    msg='。'.join(parts)+'。'
    out['systemMessage']=msg
    if event=='PreToolUse':
        info=out.setdefault('hookSpecificOutput',dict(hookEventName=event))
        field='permissionDecisionReason' if info.get('permissionDecision')=='deny' else 'additionalContext'
        info[field]=(info.get(field,'')+'\n请立即在当前对话中用一句话主动提醒用户，同一变化只说一次。'+msg).strip()

def kind(t):
    for name,pattern in [('review','审查|审计|复核|review'),('code','代码|修复|实现|开发|重构|调试'),('research','调研|查证|检索|研究')]:
        if re.search(pattern,t['objective'],re.I):return name
    return 'other'
def estimate(t,dollars=False):
    """Whole jobs, including rework, by execution route, model and task type."""
    route=t['owner'],t['model'],kind(t)
    cold=50000 if route[0]=='agent' else 24000
    if dollars:
        # Cold start includes outputs, expected repeated cache reads and first input.
        cold=sum(price(dict(input_tokens=100000,cached_input_tokens=100000-cold+5000,output_tokens=5000),route[1]).values())
    samples=[]
    rows=db.execute("""SELECT json_extract(data,'$.costs') FROM plans
        WHERE json_type(data,'$.costs')='object' AND json_extract(data,'$.successor') IS NULL
        ORDER BY updated DESC LIMIT 100""")
    for row, in rows:
        for c in json.loads(row).values():
            if (c['owner'],c['model'],c['kind'])==route and c.get('settled') and c['used']:
                if not dollars:samples.append(c['used'])
                elif c.get('used_usd'):samples.append(money(c['used_usd']))
    if len(samples)<5:return cold
    return max(cold//2,sorted(samples)[math.ceil(len(samples)*.8)-1])
def hold(p,i,amount):
    r=p.setdefault('_reserves',{})
    delta=amount-r.get(i,0)
    if amount:r[i]=amount
    else:r.pop(i,None)
    p['estimated_tokens']=p.get('estimated_tokens',0)+delta
    metrics(p)['tokens']+=delta
def reviewed_jobs(p):
    return sum(1 for j,c in p.get('costs',{}).items() if j in p['done'] and c.get('settled') and c.get('used_usd'))
def reserve_cost(p,i,rework=False):
    t=p['tasks'][i]; u=metrics(p); b=p['budget']
    strategy=cost_audit(p)['strategy']
    require(strategy!='verify','先核对现有成果，以新文件提交进度或验收后再派工')
    jobs=p.get('costs',{})
    slots=1 if strategy=='economy' else 2
    if sum(not c.get('settled') for j,c in jobs.items() if j!=i)>=slots:
        raise DispatchLimit(f'已有 {slots} 项外派在途或未结清，先收取结果。'+review_text(p,cost_audit(p)))
    amount=estimate(t);fee=estimate(t,True)
    if rework:amount=math.ceil(amount/2);fee=math.ceil(fee/2)
    if not rework and u['launches']>=2:
        checked=any(n.get('progress','').split(maxsplit=2)[:2]==['派工复核',i] for n in p.get('notes',[]))
        if not checked or reviewed_jobs(p)<u['launches']-1:
            raise DispatchLimit(review_text(p,cost_audit(p))+f'新增外派预计 ${fee/UNIT:.6g}。先验收已有成果，确有必要再 checkpoint 派工复核 {i} 增派理由')
    other=sum(1 for j in p.get('_reserves',{}) if j!=i)
    require(('tokens' not in b or u['tokens']+amount<=b['tokens']*.70)
            and ('requests' not in b or u['requests']+6*(1+other)<=b['requests']*.70)
            and (not p.get('budget_usd') or total(p)+reserved(p)+fee<=money(p['budget_usd'])*.70),
            f'外派预估需 ${fee/UNIT:.4f}，执行段不足，请合并到主会话，保留修复和交付各 15%')
    c=p.setdefault('costs',{}).setdefault(i,dict(owner=t['owner'],model=t['model'],kind=kind(t),
            estimate=0,used=0,requests=0,rework=0,accepted=False,takeover=False))
    require(not c.get('unpriced'),'缺失费用回执，不再启动返工，主会话接管')
    c.update(estimate=c['estimate']+amount,settled=False,rework=c['rework']+int(rework),before=c['requests'])
    c['hold']=c.get('hold',0)+fee
    c['estimate_usd']=(money(c.get('estimate_usd',0))+fee)/UNIT
    hold(p,i,p.get('_reserves',{}).get(i,0)+amount)
def settle(p,i):
    c=p.get('costs',{}).get(i)
    # Missing receipts must not make an unobserved job look free.
    if c and c['requests']>c['before']:
        c['settled']=True;c['hold']=0;c.pop('unpriced',None)
        hold(p,i,0)
    elif c:
        c['unpriced']=True
def external(p,i,v):
    charge(p,dict(usage=v),i)
def child_usage(p):
    state=folder.parent/'state_5.sqlite'
    if not state.is_file():return
    for i,ident in p['started'].items():
        if p['tasks'].get(i,{}).get('owner')!='agent' or not ident:continue
        if i in p.get('_prior_workers',[]) or i in p.get('done',{}):continue
        with sqlite3.connect(state.as_uri()+'?mode=ro',uri=True,timeout=.15) as c:
            row=c.execute('SELECT rollout_path FROM threads WHERE id=?',(ident,)).fetchone()
        if not row or not Path(row[0]).is_file():continue
        offsets=p.setdefault('_children',{})
        with open(row[0],'rb') as f:
            f.seek(offsets.get(ident,0))
            while line:=f.readline():
                if not line.endswith(b'\n'):break
                offsets[ident]=f.tell()
                if b'"usage"' not in line and b'thread_settings_applied' not in line:continue
                try:r=json.loads(line)['payload']
                except (ValueError,KeyError):continue
                if r.get('type')=='thread_settings_applied' and i in p.get('costs',{}):
                    p['costs'][i]['_tier']=r['thread_settings'].get('service_tier')
                if r.get('usage'):charge(p,r,i)

def tokens_of(cmd):
    try:return shlex.split(cmd)
    except ValueError:return []
def family(cmd):
    parts=tokens_of(cmd)
    if not parts:return ''
    base=Path(parts[0]).name
    if base in ('python','python3','node','bash','sh','zsh') and len(parts)>1:
        if parts[1] in ('-c','-e','-','-lc'):return digest(cmd)
        base+=' '+parts[1]
        if parts[1]=='-m' and len(parts)>2:base+=' '+parts[2]
    return digest(base)
def fingerprint(cmd,p):
    info=[]
    for a in tokens_of(cmd)[1:33]:
        if a.startswith('-') or len(a)>500:continue
        try:
            st=(Path(p['cwd'])/Path(a).expanduser()).stat()
            info.append((st.st_ino,st.st_size,st.st_mtime_ns))
        except (OSError,ValueError,RuntimeError):pass
    return digest(str(info))
def record_error(p,cmd,item):
    fam=family(cmd)
    if not fam:return
    errors=p.setdefault('_roots',{})
    if not item['exit_code']:
        errors.pop(fam,None)
        return
    msg=(item.get('aggregated_output') or '').strip().lower()
    if not msg:return
    last=msg.splitlines()[-1][:500]
    if not re.search(r'error|fail|missing|permission denied|not found|no such|unauthorized|forbidden|quota|timeout|拒绝|错误|失败|缺少|找不到|超时',last):return
    signature=digest(re.sub(r'\d+|(?:/[^ ]+)+','?',last))
    old=errors.get(fam,{})
    errors[fam]=dict(sig=signature,n=old.get('n',0)+1 if old.get('sig')==signature else 1,mark=metrics(p)['mark'])
def sync(h,p):
    path=h.get('transcript_path')
    if not path or not Path(path).is_file():return
    u=metrics(p)
    with open(path,'rb') as f:
        # At an in-place upgrade, price the visible prefix without adding its counts twice.
        if u['requests'] and '_money' not in p and not p.get('_backfilled'):
            p['_backfilled']=True
            prefix=dict(main_model=p.get('main_model'))
            end=p.get('_offset',0)
            if 0<end<=min(32*1024**2,os.fstat(f.fileno()).st_size):
                while f.tell()<end and (line:=f.readline()):
                    if b'"usage"' not in line and b'thread_settings_applied' not in line:continue
                    try:r=json.loads(line)['payload']
                    except (ValueError,KeyError):continue
                    if r.get('type')=='thread_settings_applied':
                        prefix['_tier']=r['thread_settings'].get('service_tier')
                    if r.get('turn_id')==h['turn_id'] and r.get('usage'):charge(prefix,r)
            merge_billing(p,prefix)
            for x in ('last_input','_tier'):
                if x in prefix:p[x]=prefix[x]
            if metrics(prefix)['requests']!=u['requests']:p['billing_warning']='旧用量仅部分可复算，保留原有计数和限制'
            f.seek(0)
        if p.get('_offset',0)<=os.fstat(f.fileno()).st_size:f.seek(p.get('_offset',0))
        while line:=f.readline():
            if not line.endswith(b'\n'):break
            p['_offset']=f.tell()
            if not any(x in line for x in (b'"usage"',b'"CommandExecution"',b'"SubAgentActivity"',b'"spawn_agent"',b'thread_settings_applied')):continue
            try:r=json.loads(line)['payload']
            except (ValueError,KeyError):continue
            if r.get('name')=='spawn_agent' and r.get('type')=='function_call':
                if r.get('internal_chat_message_metadata_passthrough',{}).get('turn_id',h['turn_id'])!=h['turn_id']:continue
                try:a=json.loads(r['arguments'])
                except ValueError:continue
                p.setdefault('_calls',{})[r['call_id']]=[a.get(x) for x in ('task_name','model','fork_turns','reasoning_effort')]
            if r.get('type')=='thread_settings_applied':
                p['_tier']=r['thread_settings'].get('service_tier')
            if r.get('turn_id')!=h['turn_id']:continue
            if r.get('usage'):charge(p,r)
            item=r.get('item') or {}
            if item.get('type')=='CommandExecution' and item.get('exit_code') is not None:
                cmd=item.get('command') or ['']
                key=digest(cmd[-1] if isinstance(cmd,list) else cmd)
                record_error(p,cmd[-1] if isinstance(cmd,list) else cmd,item)
                count=p.setdefault('_fail',{})
                ok=item['exit_code']==0
                count[key]=0 if ok else count.get(key,0)+1
                if key in p.get('_cli',{}) and item.get('id') not in p.get('_seen_out',[]):
                    p.setdefault('_seen_out',[]).append(item.get('id'))
                    for line_out in (item.get('aggregated_output') or '').splitlines():
                        try:ev=json.loads(line_out)
                        except ValueError:continue
                        if isinstance(ev,dict) and isinstance(ev.get('usage'),dict):charge(p,ev,p['_cli'][key])
                    settle(p,p['_cli'][key])
                if not ok:p['last_failure']=[key,item['exit_code'],count[key]]
                if not ok and key in p.get('_cli',{}):
                    p.setdefault('failed',{})[p['_cli'][key]]=item['exit_code']
                if ok and key in p.get('_cli',{}):
                    j=p['_cli'][key]
                    p.setdefault('finished',{})[j]=item['id']
            if item.get('type')!='SubAgentActivity':continue
            ident=item.get('agent_thread_id')
            if item.get('kind')=='started':
                i,model,fork,e=p.get('_calls',{}).get(item['id'],[None]*4)
                t=p['tasks'].get(i,{})
                if (t.get('owner')=='agent' and model==item.get('model')==t['model'] and fork=='none'
                    and item['agent_path'].split('/')[-1]==i and e==effort(t) and item.get('reasoning_effort',e)==e):
                    if i not in p.get('_pending',{}) and i not in p['started']:
                        try:reserve(p,i)
                        except ValueError:
                            p.setdefault('invalid_launches',[]).append(ident);continue
                    p['started'][i]=ident
                    p.get('_pending',{}).pop(i,None)
                else:p.setdefault('invalid_launches',[]).append(ident)
            elif item.get('kind') in ('failed','interrupted','cancelled','errored'):
                for j,v in p['started'].items():
                    if ident and ident==v:p.setdefault('failed',{})[j]=item['kind']
            elif item.get('kind')=='completed':
                for j,v in p['started'].items():
                    if ident and ident==v:p.setdefault('finished',{})[j]=ident

    if p.get('started'):
        try:child_usage(p)
        except (OSError,sqlite3.Error):p['usage_warning']='子任务记录不可用，尚未结清预留'
        for i in set(p.get('finished',{}))|set(p.get('failed',{})):settle(p,i)
def check_worker(h,worker):
    path=h.get('transcript_path')
    if not path or not Path(path).is_file():return
    with open(path,'rb') as f:first=f.readline()
    if b'parent_thread_id' not in first:return
    meta=json.loads(first)['payload']
    parent=meta.get('parent_thread_id')
    if not parent or not isinstance(meta.get('source'),dict) or 'subagent' not in meta['source']:return
    state=folder.parent/'state_5.sqlite'
    with sqlite3.connect(state.as_uri()+'?mode=ro',uri=True) as catalog:
        row=catalog.execute('SELECT rollout_path FROM threads WHERE id=?',(parent,)).fetchone()
    require(row,'找不到父会话')
    with open(row[0],'rb') as f:
        # Seek directly to this child's validated launch on subsequent calls.
        pos=worker.get('_launch_offset',0)
        if pos>=os.fstat(f.fileno()).st_size:pos=0
        f.seek(pos)
        for line in f:
            start=pos;pos+=len(line)
            if b'"SubAgentActivity"' not in line or meta['id'].encode() not in line:continue
            rec=json.loads(line)['payload'];item=rec.get('item',{})
            if item.get('kind')!='started' or item.get('agent_thread_id')!=meta['id']:continue
            k=key(parent,rec['turn_id']);p=load(k)
            require(p.get('tasks'),'父会话没有计划')
            sync(dict(transcript_path=row[0],turn_id=rec['turn_id']),p)
            i=item['agent_path'].split('/')[-1]
            require(p['started'].get(i)==meta['id'] and h.get('model',item['model'])==item['model'],'派工与计划不一致')
            require(not p.get('successor'),'父计划已接续，向主会话返回现状')
            stage_guard(h,p)
            worker['_launch_offset']=start
            worker['_parent_level']=meter(p)
            require(p['tasks'][i]['owner']=='agent' and i not in p['done'],'父任务已接管或验收')
            ready(p,p['tasks'][i])
            args=h.get('tool_input') or {}
            require(h['tool_name']!='Agent' and not h['tool_name'].endswith(('spawn_agent','followup_task')) and not is_cli(args.get('command',args.get('cmd',''))),'子任务禁止再派工')
            save(k,p)
            return True
    raise ValueError('未找到已登记的派工回执')

def key(session,turn):return hashlib.sha256((session+'|'+turn).encode()).hexdigest()[:24]
def is_cli(cmd):
    cmd=re.sub(r'(?ms)<<-?\s*[\"\x27]?(\w+)[\"\x27]?[^\n]*\n.*?^\1\s*$', '',cmd) if not re.search(r'(^|[;&|])\s*(bash|sh|zsh)\s*<<',cmd) else cmd
    return bool(re.search(r'(?im)(?:^|[\s;&|(\x60/])(?:codex(?:\.exe)?(?:\s+[^\n;&|]*)?\s+(?:exec|e|resume|fork|review)\b|claude\s+.*?-p\b)',cmd))
def cli(cmd,p):
    require(not re.search(r'[;&|\n\x60]|\$\(',cmd),'终端派工只允许单次直接调用，禁止循环和串联')
    args=shlex.split(cmd)
    require(len(args)==12 and Path(args[0]).name=='codex' and args[1:5]==['exec','-p','lean-worker','-m'] and args[6]=='-c' and args[8:10]==['--json','-o'],'使用 codex exec -p lean-worker -m 模型 -c model_reasoning_effort=low --json -o 输出文件 "任务"')
    matches=[i for i,t in p['tasks'].items() if t['owner']=='terminal' and t['deliverable']==args[10]]
    require(len(matches)==1,'终端任务需要独立登记及输出路径')
    i=matches[0];t=p['tasks'][i]
    require(args[5]==t['model'] and args[7]=='model_reasoning_effort='+effort(t),'终端模型或强度不符')
    require(not (Path(p['cwd'])/args[10]).exists(),'请使用新输出路径')
    require(t['objective'] in args[11],'终端指令须含任务目标')
    reserve(p,i)
    p.setdefault('_cli',{})[digest(cmd)]=i
    p['started'][i]=digest(cmd)
def reserve(p,i):
    t=p['tasks'][i];ready(p,t)
    require(p.get('clean_reviews',0)<2 or kind(t)!='review','连续两轮无新增，停止重复派审')
    u=metrics(p)
    require(i not in p['done'] and i not in p['started'],'请复用原任务，不重复派工')
    pending=p.setdefault('_pending',{})
    require(i not in pending,'派工回执尚未返回，不要重复启动')
    require(u['launches']<p['budget']['launches'],'已达到启动预算，剩余未派工作转主会话')
    if p.get('batch'):
        require('units' in t and t['units']>=minimum_units(t),'批量外派须声明真实 units，不能低于任务中可识别数量')
        units=p.get('cloud_units',0)+t['units']
        require(units<=p.get('sample_limit',0),'批量任务先提交本地试验，且不得超过转云上限')
        p['cloud_units']=units
    reserve_cost(p,i)
    pending[i]=time.time();u['launches']+=1

def extra(h):
    # Native hooks may include tool aliases. Never charge the same call twice.
    return not re.fullmatch(r'Bash|apply_patch|Edit|Write|exec_command|shell_command|Agent|spawn_agent|collaboration[.]spawn_agent|mcp__efficiency[-_]context__.*',h.get('tool_name',''))
def stage_guard(h,p):
    level=meter(p)
    if level<70:return
    tool=h['tool_name'];args=h.get('tool_input') or {}
    if tool=='write_stdin' and args.get('chars') in ('','\x03','\x04'):return
    if level>=100:
        action='交还已有进度' if p.get('_worker') or p.get('extended') else '仅可验收或凭新证据主动申请追加预算'
        raise ValueError(f'计划预算用尽（{budget_detail(p)}），{action}。'+review_text(p,cost_audit(p)))
    if tool in ('apply_patch','Edit','Write','view_image','send_message','collaboration.send_message'):return
    cmd=args.get('command',args.get('cmd',''))
    if tool in ('Bash','exec_command','shell_command') and not is_cli(cmd):
        # Routing heuristic only. The host remains responsible for permissions.
        if not re.search(r'\b(curl|wget|ssh|scp|rsync|git\s+clone|npm\s+install|pip\w*\s+install)\b',cmd):
            if level<85 or re.search(r'(?:^|[/\s])(?:cat|stat|ls|wc|test|head|tail|shasum|file|diff|cp|mv|mkdir|printf|echo|tee|zip|tar|ffmpeg|ffprobe|sips|python[0-9.]*|node|pytest|make|swift|latexmk|xattr|plutil)\b',cmd):return
    if level<85 and p.get('_repair') and not (tool.endswith(('spawn_agent','followup_task')) or tool=='Agent' or is_cli(cmd)):return
    action='已进入交付段，只保存和核验已有成果' if level>=85 else '已进入修复复测段，优先本地检查，其他复测凭修复证据登记'
    raise ValueError(f'{action}（{budget_detail(p)}）。'+review_text(p,cost_audit(p)))
def inspection(h,cmd):
    # Only a standalone literal inspection. Leave explicit full reads, shell syntax and data flows intact.
    if h['tool_name'] not in ('Bash','exec_command','shell_command'):return
    m=re.fullmatch(r"""[ \t]*(?:/bin/)?cat[ \t]+([\w./+-]+|'[\w./ +\-]+'|"[\w./ +\-]+")[ \t]*""",cmd)
    if not m:return
    arg=m[1].strip("'\"")
    if arg.startswith('-') or h['tool_input'].get('tty'):return
    a=h['tool_input']
    src=Path(h.get('cwd') or os.getcwd())/(a.get('workdir') or a.get('cwd') or '.')/arg
    try:
        if src.is_symlink() or not src.is_file():return
        return arg,src.resolve(),src.stat()
    except (OSError,RuntimeError):return

def preview_read(a,arg,src,st):
    if st.st_size<=16384 or src.name.upper() in ('AGENTS.MD','SKILL.MD') or src.suffix.lower() not in (
            '.log','.txt','.md','.py','.ts','.js','.rs','.go','.java','.swift','.css','.html'):return
    code="""import os,sys
with open(sys.argv[1],'rb') as f:
    size=os.fstat(f.fileno()).st_size
    if size<=16384:sys.stdout.buffer.write(f.read(16384))
    else:
        print(f'[首尾预览，原文件 {size} 字节。按行定位或用 cat -- 文件名 读取全文]')
        print(f.read(4096).decode('utf-8','ignore'))
        print('[中间省略]')
        f.seek(-2048,2)
        print(f.read(2048).decode('utf-8','ignore'))"""
    key='command' if 'command' in a else 'cmd'
    return dict(a,**{key:shlex.join([sys.executable,'-I','-S','-c',code,arg])})

def guard(h,p):
    a=h.get('tool_input') or {};tool=h['tool_name']
    cmd=a.get('command',a.get('cmd','')) if isinstance(a,dict) else ''
    spawn=tool.endswith('spawn_agent') or tool=='Agent'
    terminal=tool in ('Bash','exec_command','shell_command') and is_cli(cmd)
    u=metrics(p)
    require(not p.get('successor'),'请在已接续的会话继续')
    if tool=='write_stdin' and a.get('chars') in ('','\x03','\x04'):return {}
    if h['hook_event_name']=='PreToolUse':stage_guard(h,p)
    audit=cost_audit(p)
    economy=audit['strategy']!='normal'
    if audit['strategy']=='verify' and h['hook_event_name']=='PreToolUse':
        local=tool in ('Bash','exec_command','shell_command') and not terminal and not re.search(
            r'\b(curl|wget|ssh|scp|rsync|git\s+(clone|fetch|pull)|npm\s+install|pip\w*\s+install)\b',cmd)
        require(local or tool in ('apply_patch','Edit','Write','view_image','send_message','collaboration.send_message'),
                '复核后主会话费用继续增长，尚无新证据。已暂停外部探索和增派。先本地保存、测试，再用新文件 checkpoint 或 complete_task 验收，自动恢复。')
    if tool.endswith('followup_task') or tool in ('send_message','collaboration.send_message'):
        target=a.get('target','').split('/')[-1]
        target=next((k for k,v in p['started'].items() if v==target),target)
        require(target in p['started'] and target not in p['done'],'仅允许已登记且未核销的原子任务')
        require(target not in p.get('_prior_workers',[]),'跨轮复用原交付物或由主会话接管，不再启动旧子会话')
        require(p['tasks'][target]['owner']=='agent','已接管的任务不能再外派')
    if tool.endswith('followup_task'):
            count=p.setdefault('_followups',{})
            require(count.get(target,0)<2,'连续返工两轮，主会话接管')
            require(target in p.get('finished',{}) or target in p.get('failed',{}),'任务仍在运行，请用 send_message 补充信息')
            require(p.get('clean_reviews',0)<2 or kind(p['tasks'][target])!='review','两轮无新增，停止返审')
            reserve_cost(p,target,True)
            count[target]=count.get(target,0)+1
            p.get('finished',{}).pop(target,None)
            p.get('failed',{}).pop(target,None)
    if not p['tasks'] and not p.get('_worker'):
        require(not (p.get('required') or spawn or terminal or u['steps']>=12),'先调用 register_plan 登记任务、预算与模型')
    elif h['hook_event_name']=='PreToolUse':
        if p.get('_worker'):
            require(u['steps']-u['mark']<24,'子任务达到 24 步，立即停止工具调用并把现有产物、缺口交还主会话')
        else:require(u['steps']-u['mark']<16,'连续 16 次未验收，提交 checkpoint 或报告阻塞')
    if spawn:
        brief=json.loads(a['message']); i=brief['task_id'];t=p['tasks'][i]
        require(a.get('task_name')==i and t['owner']=='agent','task_name、负责人必须匹配')
        require(a.get('model')==t['model'] and a.get('reasoning_effort')==effort(t) and a.get('fork_turns')=='none','显式指定计划中的模型、推理强度及独立上下文')
        for f in ['objective','scope','deliverable','acceptance']:require(brief.get(f)==t[f],'派工不一致 '+f)
        if h['hook_event_name']=='PostToolUse':
            response=h.get('tool_response')
            if isinstance(response,str):response=json.loads(response)
            if isinstance(response,dict) and response.get('agent_id'):p['started'][i]=response['agent_id']
            return {}
        reserve(p,i)
    if terminal:cli(cmd,p)
    messages=[];updated=None
    if cmd:
        k=digest(cmd)
        root=p.get('_roots',{}).get(family(cmd),{})
        if root.get('mark')==u['mark']:
            require(root['n']<3,'同类工具连续三次相同错误，先处理根因并提交修复证据')
            if root['n']==2:messages.append('连续两次同根因，请先修复依赖')
        failures=p.get('_fail',{}).get(k,0)
        require(failures<(2 if economy else 3),'相同命令已连续失败，请改变方法或先修复根因')
        if failures==2:messages.append('同一错误两次，请分析原因并调整方法')
        if re.match(r'^\s*(?:/[\w./-]+/)?(cat|head|tail|sed -n|rg|grep|find|ls|wc|du)\s',cmd):
            reads=p.setdefault('_reads',{})
            plain=inspection(h,cmd)
            if plain:
                arg,src,st=plain
                tag=digest(str((u['mark'],str(src),st.st_ino,st.st_size,st.st_mtime_ns,st.st_ctime_ns)))
                if economy:
                    require(not reads.get(tag),'文件未改变，复用上次结果，或改用 sed / rg 定位所需片段')
                    updated=preview_read(a,arg,src,st)
            else:tag=str(u['mark'])+k+fingerprint(cmd,p)
            require(reads.get(tag,0)<3,'相同读取已达三次，复用已有结果或缩小读取范围')
            reads[tag]=reads.get(tag,0)+1
    u['steps']+=1
    level=max(meter(p),p.get('_parent_level',0))
    if not p.get('_worker'):
        if audit['intervals']>p.get('_main_reviews',0) or (level>=70 and level>p.get('_warn',0)):
            p['_main_reviews']=audit['intervals']
            messages.append(review_text(p,audit))
        if economy and p.get('_strategy')!=audit['strategy']:
            messages.append('已转本地核验，提交新证据后恢复精简执行' if audit['strategy']=='verify' else
                            '已转精简执行。大文件只预览首尾，合并工具调用，最多一项外派在途')
        p['_strategy']=audit['strategy']
    if level>p.get('_warn',0):
        p['_warn']=level
        tip='立即保存并核验、汇报，停止探索' if level>=85 else '先落盘，再修复复测，不再派工' if level>=70 else '核对进度，逐步保存已有成果'
        detail=budget_detail(p)
        messages.append(f'已达到预算 {level}%'+(f'（{detail}）' if detail else '')+'，'+tip)
    if p.get('_worker') and u['steps']==20:messages.append('仅余4步，先保存结果交还主会话，不要调用 checkpoint')
    if u['steps']-u['mark']==12:messages.append('请核对进展，及时提交阶段证据')
    if messages or updated:
        result=dict(hookEventName='PreToolUse')
        if messages:result['additionalContext']='。'.join(m.rstrip('。') for m in messages)
        if updated:result.update(permissionDecision='allow',updatedInput=updated)
        return dict(hookSpecificOutput=result)
    return {}

def hook(h):
    event=h['hook_event_name']; k=key(h['session_id'],h['turn_id']);p=load(k)
    cwd=str(Path(h.get('cwd') or os.getcwd()).resolve())
    if event=='UserPromptSubmit':
        if not p:
            db.execute('DELETE FROM plans WHERE updated < unixepoch()-2592000')
            prompt=h['prompt']
            required,batch=classify(prompt)
            mode='完整' if required else '标准' if STANDARD.search(prompt) and not re.search(r'是什么意思|是什么|如何|怎么|[?？]$',prompt) else '轻量'
            p=dict(_version=4,mode=mode,required=mode!='轻量',batch=batch,tasks={},started={},done={},cwd=cwd,main_model=h.get('model') or MODELS[0],
                   _continue=bool(CONTINUE.search(prompt)),_fresh=bool(re.search('独立新任务|另开新项目|重新立项',prompt)))
            save(k,p)
        msg='agent-efficiency 本轮 plan_id='+k+'。'
        if p['tasks']:msg+='沿用已登记计划。'
        elif p.get('mode')=='标准':msg+='标准任务只登记一个 main，写明目标、工作范围、验收与模型理由，结束时 complete_task 验收一次。'
        elif p['required']:msg+='完整任务，先登记计划。'+(ROOT/'SKILL.md').read_text().split('---',2)[-1]
        else:msg+='复杂任务先登记，简单任务直接做。'
        if not p['tasks']:msg+='默认用项目费用预算，除非用户明确要求，否则不另设 requests 和 tokens 上限。'
        if not p['tasks'] and not p.get('_fresh') and (p.get('_continue') or (p.get('required') and previous_goal(p,h['prompt']))):
            rows=pending_goals(cwd,3)
            candidates=[(x,y[:60]) for x,y in rows]
            if candidates:msg+='先核对同目录目标，相同则 resume_plan 接续 '+str(candidates)
        return dict(hookSpecificOutput=dict(hookEventName=event,additionalContext=msg))
    # v4.1 servers discard _bridge, but preserve unrelated fields. Restore only a matching receipt.
    preview_fee=p.pop('_preview_fee',None)
    if preview_fee and p.get('goal')==preview_fee[0]:p['budget_usd']=preview_fee[1]
    if p.get('resumed_from') and '_cost_progress' not in p:
        prev=load(p['resumed_from'])
        p.setdefault('_main_reviews',prev.get('_main_reviews',0))
        p['_cost_progress']=prev.get('_cost_progress',[0,0])
        p['_strategy']=prev.get('_strategy')
    # Reconcile only a committed receipt from a still-running legacy stdio server.
    bridge=p.pop('_bridge',None)
    p.pop('_checked',None)
    if bridge:
        prior=bridge.get('previous')
        if prior and p.get('resumed_from')==prior:
            old=load(prior)
            require(old and old.get('successor',k)==k,'接续冲突，请核对最新计划')
            if not old.get('successor'):
                old['successor']=k
                save(prior,old)
        if (prior and load(prior).get('successor')==k
            or bridge.get('goal') and p.get('goal')==bridge['goal']
            or bridge.get('hash') and any(n.get('hash')==bridge['hash'] for n in p.get('notes',[]))):
            p.update(bridge['fields'])
    # Older stdio servers retain only artifact and evidence. Restore only matched preflight hashes.
    for i,d in p.get('done',{}).items():
        pre=p.get('_preview',{}).get(i,{})
        if 'sha256' not in d and pre.get('sha256') and all(pre.get(f)==d.get(f) for f in ('artifact','evidence')):
            d['sha256']=pre['sha256']
            metrics(p)['mark']=metrics(p)['steps']
        if i in p.get('costs',{}):p['costs'][i]['accepted']=True
    record_progress(p)  # Handle receipts from an already connected older MCP before new usage.
    if event=='Stop' and (p.get('_worker') or p.get('successor')):return {}
    if event=='Stop':
        out={}
        if p and p.get('tasks'):
            sync(h,p)
            if p.get('_version')==4:recheck(p)
            else:
                for i,d in list(p['done'].items()):
                    if d.get('sha256'):
                        try:valid=artifact(p,d['artifact'])==d['sha256']
                        except (OSError,ValueError):valid=False
                        if not valid:p['done'].pop(i)
            notice(p,out,event)
            save(k,p)
        if p and (p.get('required') or p['tasks']) and (not p['tasks'] or p['done'].keys()!=p['tasks'].keys()):
            p['incomplete']=True;save(k,p)
            if not h.get('stop_hook_active') and not re.search('【受阻】|【待确认】',h.get('last_assistant_message') or ''):
                out.update(decision='block',reason='任务未验收，检查 plan_status，完成余项或明确【受阻】和已保存进度。')
        return out
    if event=='PreToolUse' and check_worker(h,p):
        p.setdefault('tasks',{})
        p.setdefault('required',False)
        p.setdefault('budget',dict(launches=0))
        p.setdefault('main_model',h.get('model') or MODELS[0])
        p['_worker']=True;p.setdefault('started',{});p.setdefault('done',{})
    if p.get('_worker') and re.search('efficiency[-_]context__',h['tool_name']):
        raise ValueError('由主会话统一登记和验收')
    if not p:
        p=dict(required=False,tasks={},started={},done={},cwd=cwd)
    p.setdefault('cwd',cwd)
    if p.get('tasks') and not p.get('budget'):
        p['budget']=p.get('_preview_budget',dict(CAP))
    sync(h,p)
    if re.search('efficiency[-_]context__',h['tool_name']):
        a=h['tool_input']
        require(a.get('plan_id')==k,'仅允许当前轮次 plan_id='+k)
        # Keep older, already connected MCP processes from accepting invalid inputs.
        name=h['tool_name'].split('__')[-1]
        admin(p,name,a)
        if name=='plan_status':
            p.update(summary(p))
            p['cost_audit']=cost_audit(p)
            p['cost_strategy']=p['cost_audit']['strategy']  # v4.2 servers recalculate cost_audit without the strategy
            p['phase']=phase(p)
            p['hook_version']=VERSION
        p['_checked']=name
        if name in ('register_plan','complete_task','resume_plan','checkpoint'):
            save(k,p)
            db.execute('SAVEPOINT preview')
            try:
                call(name,a)
                preview=load(k)
                if '_cache' in preview:p['_cache']=preview['_cache']
                if name=='complete_task':
                    i=a['task_id']
                    p.setdefault('_preview',{})[i]=preview['done'][i]
                elif name=='register_plan':
                    p['_preview_budget']=preview['budget']
                    if not p['tasks'] and any(t['owner']!='main' for t in a['tasks']) and 'budget_usd' not in a:
                        p['_preview_fee']=[a['goal'],preview['budget_usd']]
                    p['_bridge']=dict(goal=a['goal'],fields={f:preview[f] for f in ('budget','mode','batch','budget_usd') if f in preview})
                elif name=='resume_plan':
                    p['_bridge']=dict(previous=a['previous'],fields=preview)
                else:
                    b={f:preview[f] for f in ('budget','budget_usd','_repair','clean_reviews','costs') if f in preview}
                    b['extended']=preview.get('extended',False)
                    p['_bridge']=dict(hash=preview['notes'][-1]['hash'],fields=b)
            finally:
                db.execute('ROLLBACK TO preview')
                db.execute('RELEASE preview')
        out={}
    else:out=guard(h,p)
    if event=='PreToolUse':
        n=p.get('last_input',0)
        alarm=272001 if n>272000 else 250000 if n>=250000 else 200000 if n>=200000 else 0
        if alarm>p.get('_context_level',0):
            tip='整笔已切长上下文价，优先压缩或交接' if alarm>272000 else '接近 272000，先保存进度，评估压缩或交接' if alarm>=250000 else '减少大段回读，保存摘要和产物路径'
            note=out.setdefault('hookSpecificOutput',dict(hookEventName='PreToolUse'))
            note['additionalContext']=(note.get('additionalContext','')+f' 最近输入 {n}，{tip}。').strip()
        p['_context_level']=alarm
        notice(p,out,event)
    save(k,p)
    return out

def denied_notice(h,out,dispatch):
    # The rejected tool transaction rolled back. Persist only alert state.
    k=key(h['session_id'],h['turn_id'])
    p=load(k)
    if not p.get('tasks') or p.get('_worker'):return
    record_progress(p)
    sync(h,p)
    notice(p,out,'PreToolUse',dispatch)
    if 'systemMessage' in out:
        saved=load(k)
        saved['_notice']=p['_notice']
        save(k,saved)

if __name__=='__main__':
    if sys.argv[1]=='mcp': mcp()
    else:
        h=json.load(sys.stdin)
        if sys.argv[1]=='extra' and not extra(h):
            print('{}');sys.exit(0)
        try: out=transaction(hook,h)
        except Exception as e:
            if h.get('hook_event_name')!='PreToolUse': raise
            out={'hookSpecificOutput':dict(hookEventName='PreToolUse',permissionDecision='deny',permissionDecisionReason='agent-efficiency 拒绝：'+str(e))}
            if isinstance(e,ValueError) and h.get('session_id') and h.get('turn_id'):
                try:transaction(denied_notice,h,out,isinstance(e,DispatchLimit))
                except (ValueError,OSError,sqlite3.Error):pass  # Never replace the original denial.
        print(json.dumps(out,ensure_ascii=False))
