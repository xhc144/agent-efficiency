"""Isolated checks. Never launches models or touches live plan records."""
import json,os,tempfile,runpy
from pathlib import Path
root=Path(__file__).resolve().parent
tmp=tempfile.TemporaryDirectory()
home=Path(tmp.name);os.environ['HOME']=tmp.name;(home/'.codex').mkdir()
g=runpy.run_path(str(root/'gate.py'))
log=home/'events';log.touch()
def run(fn,*args):return g['transaction'](g[fn],*args)
def deny(fn,*a,**kw):
    try:fn(*a,**kw)
    except ValueError:return
    raise AssertionError('should reject '+str(a)[:80])
def hook(event='PreToolUse',**kw):
    return run('hook',dict(session_id='qa',turn_id=turn,cwd=str(home),transcript_path=str(log),hook_event_name=event,**kw))
def start(s):
    global turn,k
    turn=s;k=g['key']('qa',s)
    return hook('UserPromptSubmit',prompt=s)
def rpc(n,**kw):return run('call',n,dict(plan_id=k,**kw))
def emit(**kw):
    with log.open('a') as f:f.write(json.dumps(dict(payload=dict(turn_id=turn,**kw)))+'\n')
def shell(cmd):return hook(tool_name='Bash',tool_input={'command':cmd})
def plan(*ts,**kw):
    strategy='按顺序验收'
    if 'requests' in kw or 'tokens' in kw:strategy+=' user_limits=true'
    return rpc('register_plan',goal=g['digest'](turn),strategy=strategy,tasks=list(ts),**kw)
def finish(i,artifact='data',evidence='逐项检查行数与原文一致'):return rpc('complete_task',task_id=i,artifact=artifact,evidence=evidence)
def note(proof,progress='阶段小样验证全部通过'):return rpc('checkpoint',progress=progress,next_step='检查输出总量再继续处理',proof=proof)
b=dict(task_id='a',scope='part',objective='分析日志',deliverable='data',acceptance='检查行数')
t=dict(b,units=1,owner='agent',model='gpt-6.2-sol',reason='边界明确的日志筛选与聚合',depends_on=[])
f=dict(t,task_id='final',owner='main',model='gpt-6.3-astra',depends_on=['a'],deliverable='报告')
one=dict(f,depends_on=[])
args=dict(task_name='a',fork_turns='none',reasoning_effort='low',model=t['model'],message=json.dumps(b))
def spawn(**kw):return hook(tool_name='spawn_agent',tool_input=dict(args,**kw))
start('什么是子 Agent？');assert not g['load'](k)['required']
shell('pwd');deny(shell,'codex exec hello')
start('逐一阅读五千份 PDF');deny(shell,'pwd')
plan(t,f);deny(spawn)
(home/'pilot').write_text(json.dumps(dict(count=10,method='regex',quality='9/10',seconds=0.2,reason='剩余歧义需要审阅',cloud_limit=1)))
note('pilot','本地试验小样已完成抽查');spawn();deny(spawn)
start('重构');deny(spawn);deny(plan,t,dict(t,task_id='b'),dict(f,depends_on=['a','b']))
plan(t,f);deny(plan,one);deny(spawn,model=f['model']);deny(spawn,reasoning_effort='high')
spawn();deny(spawn)
hook('PostToolUse',tool_name='spawn_agent',tool_input=args,tool_response={'agent_id':'worker'})
(home/'data').write_text('evidence')
deny(finish,'a');deny(finish,'final')
emit(item=dict(type='SubAgentActivity',kind='completed',agent_thread_id='worker'))
shell('pwd')
deny(finish,'a','missing');deny(finish,'a','data','已完成');finish('a')
old=k
assert hook('Stop')['decision']=='block'
start('继续处理');rpc('resume_plan',previous=old);assert 'a' in rpc('plan_status')['done']
(home/'data').write_text('changed');deny(finish,'final')
note('data','重新验收变更后行数依旧匹配');finish('final');assert not hook('Stop')
start('错误检查');plan(one)
for j in range(3):
    shell('bad');emit(item=dict(type='CommandExecution',command=['sh','-c','bad'],exit_code=1))
deny(shell,'bad');shell('better')
for j in range(3):shell('cat sample')
deny(shell,'cat sample')
start('预算');plan(one,requests=10,tokens=100)
for n in (50,30):
    emit(usage=dict(input_tokens=n,output_tokens=0));assert '%' in str(shell('ok'))
emit(usage=dict(input_tokens=20));deny(shell,'again')
hook(tool_name='mcp__efficiency_context__plan_status',tool_input={'plan_id':k})
note('data','追加预算用于完成剩余核对');shell('again');deny(note,'data')
start('无进展');plan(one)
for j in range(16):shell('test '+str(j))
deny(shell,'more')
start('终端');plan(dict(t,owner='terminal',deliverable='out'),f)
for j in range(100):deny(shell,'codex exec test')
cmd='codex exec -p lean-worker -m gpt-6.2-sol -c model_reasoning_effort=low --json -o out "分析日志"'
deny(shell,cmd+'; '+cmd);shell(cmd);deny(shell,cmd);deny(finish,'a')
emit(item=dict(type='CommandExecution',id='cli',command=['sh','-c',cmd],exit_code=0))
shell('pwd');(home/'out').write_text('results');finish('a','out')
print('PASS: routing, batch sample, overlap, reservation, model, evidence, resume, retry, budget, progress, terminal')
start('prohibit oversized budgets')
for field,value in [('tokens',10**9),('requests',10**7),('launches',16)]:deny(plan,one,**{field:value})
deny(plan,dict(t,scope='文件a和文件b'),dict(t,scope='文件b和文件c',task_id='b',deliverable='other'),dict(f,depends_on=['a','b']))
start('transfer check');plan(one,tokens=100);emit(usage=dict(input_tokens=130))
hook(tool_name='mcp__efficiency_context__plan_status',tool_input={'plan_id':k})
deny(note,'text:我现在正在整理已经做过的事情，目前没有任何实际成果，稍后继续考虑下一步的计划。')
note('data','追加预算完成最终检查');old=k
start('继续旧工作');rpc('resume_plan',previous=old)
report=rpc('plan_status');assert report['meter']['tokens']==130 and report['extended']
deny(shell,'run')
start('再次恢复');deny(rpc,'resume_plan',previous=old)
start('5000条记录');plan(dict(t,objective='判读5000条记录'),f);note('pilot','本地试验已完成五项核验')
deny(spawn,message=json.dumps(dict(b,objective='判读5000条记录')))
start('批量项目');plan(t,f)
def sample(n,q='9/10'):
    (home/'s').write_text(json.dumps(dict(count=10,method='regex',quality=q,seconds=.2,reason='歧义需人工复核',cloud_limit=n)))
    note('s','本地试验完成且可追溯')
deny(sample,1,'0%');sample(0);deny(sample,1);deny(spawn)
start('CLI billing');plan(dict(t,owner='terminal',deliverable='out2'),f,tokens=240000)
cmd=cmd.replace('out ','out2 ');shell(cmd);assert rpc('plan_status')['meter']['tokens']==24000
emit(item=dict(type='CommandExecution',id='second',command=['sh','-c',cmd],exit_code=0,aggregated_output=json.dumps(dict(usage={'input_tokens':500000}))))
hook(tool_name='mcp__efficiency_context__plan_status',tool_input={'plan_id':k})
assert rpc('plan_status')['meter']['tokens']==500000
deny(rpc,'plan_status')
assert g['load'](k)['meter']['tokens']==500000
deny(shell,'more')
print('PASS budget ceiling and continuity, overlap, sample limits, CLI deduplication')
start('Document quality');plan(dict(one,deliverable='broken.pdf'))
(home/'broken.pdf').write_bytes(b'x')
deny(finish,'final','broken.pdf');deny(finish,'final','data')
import pymupdf as fitz
with fitz.open() as doc:
    doc.new_page().insert_text((60,60),'test passed');doc.save(str(home/'broken.pdf'))
deny(finish,'final','broken.pdf','没有检查，无法打开文件内容')
finish('final','broken.pdf');assert not hook('Stop')
(home/'broken.pdf').unlink();assert hook('Stop')['decision']=='block'
start('repeated');plan(one)
for j in range(3):
    cmd='batcher input-'+str(j)
    shell(cmd);emit(item=dict(type='CommandExecution',command=['sh','-c',cmd],exit_code=1,aggregated_output='missing dependency'))
deny(shell,'batcher input-4');shell('diagnose')
note('data','修复根因并确认依赖已装好');shell('batcher input-4')
start('read after update');plan(one)
for j in range(3):shell('cat data')
deny(shell,'cat data')
(home/'data').write_text('changed content');shell('cat data')
start('本地批量');plan(one);finish('final','data','本地核对 10 行结果无缺项')
start('terminal lost');plan(dict(t,owner='terminal',deliverable='out3'),f)
cmd='codex exec -p lean-worker -m gpt-6.2-sol -c model_reasoning_effort=low --json -o out3 "分析日志"'
shell(cmd);(home/'proof').write_text(json.dumps(dict(pid=99999999,status='stopped',command_hash=g['digest'](cmd))))
deny(note,'proof','接管 a 已核对进程不存在')
pp=g['load'](k);pp['_pending']['a']-=310;g['save'](k,pp)
note('proof','接管 a 已核对进程不存在')
assert rpc('plan_status')['tasks']['a']['owner']=='main'
print('PASS invalid PDF, final deletion, error family, file update, local batch, terminal recovery')
start('extended');plan(one,tokens=100)
assert not g['extra'](dict(tool_name='Bash'))
assert not g['extra'](dict(tool_name='mcp__efficiency_context__plan_status'))
emit(usage=dict(input_tokens=101))
for n in ('mcp__example__read','web_search','followup_task'):
    assert g['extra'](dict(tool_name=n))
    deny(hook,tool_name=n,tool_input={})
print('PASS extended matcher and over-budget calls')
import subprocess,sys,sqlite3
from concurrent.futures import ThreadPoolExecutor
start('concurrent');plan(t,f)
def launch(_):
 h=dict(session_id='qa',turn_id=turn,cwd=str(home),transcript_path=str(log),hook_event_name='PreToolUse',tool_name='spawn_agent',tool_input=args)
 out=subprocess.check_output([sys.executable,root/'gate.py','hook'],input=json.dumps(h),text=True)
 return json.loads(out)=={}
with ThreadPoolExecutor(max_workers=4) as pool:assert sum(pool.map(launch,range(4)))==1
print('PASS four processes, one reservation')
start('stale');plan(one)
(home/'old').write_text('original')
receipt=dict(task_id='final',plan_id=k,artifact='old',evidence='核对行数和内容均符合计划要求')
hook(tool_name='mcp__efficiency_context__complete_task',tool_input=receipt)
pp=g['load'](k);pp['done']['final']={a:receipt[a] for a in ['artifact','evidence']};g['save'](k,pp)
assert not hook('Stop'), 'legacy hash lost'
(home/'old').write_text('replaced')
assert hook('Stop')['decision']=='block'
print('PASS legacy compatibility')
start('subagent usage');plan(t,f)
con=sqlite3.connect(home/'.codex/state_5.sqlite')
con.execute('CREATE TABLE threads(id TEXT,rollout_path TEXT)')
child=home/'sub'
child.write_text(json.dumps(dict(payload=dict(usage=dict(input_tokens=26000,cached_input_tokens=6000,output_tokens=32))))+'\n')
con.execute('INSERT INTO threads VALUES(?,?)',('kid',str(child)));con.commit()
spawn();hook('PostToolUse',tool_name='spawn_agent',tool_input=args,tool_response={'agent_id':'kid'})
for _ in range(2):
    shell('progress')
    report=rpc('plan_status');assert report['spent_tokens']==20032 and report['estimated_tokens']==29968
print('PASS child ledger')
start('real budget lock');plan(one,requests=50,tokens=200)
emit(usage=dict(input_tokens=202))
for n in ('mcp__browser__read','web_search','view_image'):
    deny(hook,tool_name=n,tool_input={})
hook(tool_name='write_stdin',tool_input=dict(chars='\x03'))
start('batch conflict');plan(t,f)
deny(note,'text:现在没有做任何处理，但这段文字足够长，试图作为真实验收文件换取免费的下一轮额度。')
start('regression of malformed records');plan(one)
for ext in ['json','docx','xlsx','pptx','zip','png','py']:
    (home/('broken.'+ext)).write_bytes(b'{')
    deny(finish,'final','broken.'+ext)
print('PASS interruption, text-only checkpoint, 7 malformed file types')

# Replay the onset of the two-worker incident using only synthetic events.
start('冷启动保护'); plan(t,dict(t,task_id='b',scope='independent',deliverable='other'),dict(f,depends_on=['a','b']),tokens=100000,launches=2)
emit(usage=dict(input_tokens=21178));deny(spawn)
assert not rpc('plan_status')['started']
start('在途预留');plan(t,f,tokens=120000)
spawn()
p=g['load'](k)
g['external'](p,'a',dict(input_tokens=26616,cached_input_tokens=12416,output_tokens=80))
assert p['_reserves']['a']==35720 and p['meter']['tokens']==50000 and g['spent'](p)==14280
g['external'](p,'a',dict(input_tokens=14558))
assert g['spent'](p)==28838 and p['_reserves']['a']==21162
g['settle'](p,'a')
assert p['estimated_tokens']==0 and p['meter']['tokens']==28838 and p['costs']['a']['first']==14280
for j,n in enumerate([24000,31000,45000,51000,90000]):
    g['save']('oldjob'+str(j),dict(costs={'a':dict(p['costs']['a'],kind='research',used=n)}))
assert g['estimate'](dict(t,objective='调研本地模型'))==51000
assert g['estimate'](t)==50000
start('分段预算');plan(one,tokens=1000)
emit(usage=dict(input_tokens=700));deny(hook,tool_name='web_search',tool_input={})
assert '70%' in str(shell('pytest'))
emit(usage=dict(input_tokens=150));deny(shell,'explore')
assert '85%' in str(hook(tool_name='apply_patch',tool_input={}))
shell('shasum data')
emit(usage=dict(input_tokens=150));deny(shell,'shasum data')
finish('final')
print('PASS full-job forecasting, hold settlement, P80 and protected delivery')

for s in ('子 Agent 是什么意思？','帮我想10个标题，直接发在聊天里','这段话里每个词是什么意思？','不要开子 Agent，告诉我版本号','什么是批量处理？'):
    msg=start(s)
    assert g['load'](k)['mode']=='轻量' and len(str(msg))<220
    shell('pwd')
start('修复单模块脚本错误');assert g['load'](k)['mode']=='标准'
plan(one,launches=0);deny(plan,t,f,launches=1)
start('请重构和批量处理100个文件');assert g['load'](k)['mode']=='完整'
deny(plan,t,f,launches=0)
start('继续原有脚本工程')
deny(rpc,'register_plan',goal=g['digest']('修复单模块脚本错误'),strategy='接着做',tasks=[one])
start('无自动增加');plan(one,tokens=100)
emit(usage=dict(input_tokens=101))
hook(tool_name='mcp__efficiency_context__plan_status',tool_input={'plan_id':k})
assert rpc('plan_status')['budget']['tokens']==100
deny(rpc,'plan_status')
(home/'note').write_text('first')
note('note','修复根因新的文件已经写好')
assert g['load'](k)['budget']['tokens']==100 and not g['load'](k).get('extended')
note('data','追加预算完成最后复测')
assert g['load'](k)['budget']['tokens']==125
start('两轮复测');plan(one)
for j in range(2):
    (home/'note').write_text(str(j))
    note('note','审查无新增并有独立样本')
deny(note,'data','审查无新增且第三次重复')
start('文件缓存');plan(dict(one,deliverable='check.txt'))
file=home/'check.txt';file.write_text('aaaa')
seen=[];fn=g['structural_check']
fn.__globals__['structural_check']=lambda path:(seen.append(path.name),fn(path))
args1=dict(task_id='final',plan_id=k,artifact='check.txt',evidence='已读入并逐项比对实际内容')
hook(tool_name='mcp__efficiency_context__complete_task',tool_input=args1)
run('call','complete_task',args1)
assert not hook('Stop') and seen==['check.txt']
ns=file.stat().st_mtime_ns
file.write_text('bbbb');os.utime(file,ns=(ns,ns))
assert hook('Stop')['decision']=='block' and len(seen)==2
fn.__globals__['structural_check']=fn
print('PASS light/standard/full, zero launches, carry, admin, opt-in extension and file cache')

def dollars(n,model='gpt-6.3-astra',tier='default'):
    return sum(g['price'](dict(input_tokens=n,cached_input_tokens=n-1000,output_tokens=100),model,tier).values())/g['UNIT']
for m in g['MODELS'][:2]:
    assert dollars(20000,m)==.0196 and dollars(500000,m)==.4212
    assert dollars(272000,m)==.1204 and dollars(272001,m)==.2388008
assert dollars(20000,t['model'])==.0049 and dollars(500000,t['model'])==.1053
assert dollars(500000,tier='fast')==.8424 and dollars(20000,tier='batch')==.0098
assert g['price'](dict(input_tokens=2000,cached_input_tokens=500,cache_write_input_tokens=500),f['model'],retention='12h')['writes']==1000000
start('费用控制');plan(one,budget_usd=.4)
v1=dict(input_tokens=20000,cached_input_tokens=19000,output_tokens=100)
v2=dict(input_tokens=500000,cached_input_tokens=499000,output_tokens=100)
for _ in range(2):emit(response_id='abc',usage=v1)
shell('pwd')
assert rpc('plan_status')['spent_usd']==.0196
emit(response_id='def',usage=v2)
deny(shell,'pwd')
def manage(n,**kw):
    hook(tool_name='mcp__efficiency_context__'+n,tool_input=dict(plan_id=k,**kw))
    return rpc(n,**kw)
s=manage('plan_status')
assert s['spent_usd']==.4408 and s['meter']['requests']==2 and s['long_requests']==1 and s['breakdown_usd']['cached']==.4068
old=k
start('接续费用控制')
emit(response_id='third',usage=v1)
res=manage('resume_plan',previous=old)
assert res['spent_usd']==.4604 and res['meter']['requests']==3 and res['budget_usd']==.4
deny(shell,'pwd')
manage('checkpoint',progress='追加预算用既有结果做最后交付',proof='data',next_step='停止扩展工作并立刻交付')
assert rpc('plan_status')['budget_usd']==.5
deny(note,'note','追加预算希望再多增加一次')
start('长输入预警');plan(one,budget_usd=1000)
for n,expected in [(199999,''),(200000,'减少大段'),(240000,''),(250000,'评估压缩'),(272000,''),(272001,'长上下文价'),(500000,'')]:
    emit(usage=dict(input_tokens=n,cached_input_tokens=n-1000,output_tokens=100))
    resp=shell('pwd')
    assert (expected in str(resp)) if expected else not resp
for j in range(121):emit(usage=dict(input_tokens=2050,output_tokens=1))
shell('pwd')
s=rpc('plan_status');assert s['meter']['tokens']>240000 and s['meter']['requests']>120 and s['phase']=='执行'
start('子任务费用');plan(t,f,budget_usd=1);spawn()
hook('PostToolUse',tool_name='spawn_agent',tool_input=args,tool_response={'agent_id':'kid'})
emit(item=dict(type='SubAgentActivity',kind='completed',agent_thread_id='kid'))
shell('pwd')
s=rpc('plan_status')
assert s['spent_usd']==.04092 and s['costs']['a']['settled'] and s['reserved_usd']==0
hook(tool_name='followup_task',tool_input={'target':'a'})
assert g['reserved'](g['load'](k))>0
with child.open('a') as fp:print(json.dumps(dict(payload=dict(response_id='more',usage=v2,model=t['model']))),file=fp)
emit(item=dict(type='SubAgentActivity',kind='completed',agent_thread_id='kid'))
shell('pwd')
s=rpc('plan_status')
assert s['costs']['a']['rework']==1 and s['spent_usd']==.14622 and s['reserved_usd']==0
assert s['cost_audit']['rework']==1 and s['cost_audit']['main_usd']==0
print('PASS USD pricing, cache, thresholds, cross-turn merging, no fixed default stop and child rework')

# A long-lived legacy service acknowledges a resume but forgets meter and successor.
start('旧连接接续前');plan(one,budget_usd=10)
emit(usage=v1);shell('pwd');prev=k
start('上次旧连接继续');emit(usage=v2)
hook(tool_name='mcp__efficiency_context__resume_plan',tool_input=dict(plan_id=k,previous=prev))
pp=g['load'](k);pp.update(resumed_from=prev,tasks=g['load'](prev)['tasks'])
g['save'](k,pp)
report=manage('plan_status')
assert report['spent_usd']==.4408 and report['meter']['requests']==2
assert g['load'](prev)['successor']==k
legacy=g['load'](prev);legacy.pop('successor');g['save'](prev,legacy)
start('不可重复接续');deny(rpc,'resume_plan',previous=prev)
print('PASS stale service reconciliation and missing legacy forward pointer')

# Real stdio transport, separate hook processes and a restarted server.
def gate_event(event='PreToolUse',**kw):
    h=dict(session_id='qa',turn_id=turn,cwd=str(home),transcript_path=str(log),hook_event_name=event,**kw)
    result=json.loads(subprocess.check_output([sys.executable,'-B',root/'gate.py','hook'],input=json.dumps(h),text=True))
    assert result.get('hookSpecificOutput',{}).get('permissionDecision')!='deny',result
    return result
def server(method,**params):
    q=dict(jsonrpc='2.0',id=7,method=method,params=params)
    childp.stdin.write(json.dumps(q)+'\n');childp.stdin.flush()
    return json.loads(childp.stdout.readline())['result']
def invoke(name,**kw):
    a=dict(plan_id=k,**kw)
    gate_event(tool_name='mcp__efficiency_context__'+name,tool_input=a)
    r=server('tools/call',name=name,arguments=a)
    assert not r['isError'],r
    return json.loads(r['content'][0]['text'])
for index in range(2):
    turn='stdio'+str(index);k=g['key']('qa',turn)
    gate_event('UserPromptSubmit',prompt='继续交付' if index else '重构组件')
    with subprocess.Popen([sys.executable,'-B',root/'gate.py','mcp'],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True) as childp:
        assert server('initialize',protocolVersion='2025-06-18')['serverInfo']['version']==(root/'VERSION').read_text().strip()
        assert len(server('tools/list')['tools'])==5
        if not index:
            emit(usage=v1,response_id='stdio-one')
            invoke('register_plan',goal='组件约束下的接口简化',strategy='先核对接口',tasks=[one],launches=0,budget_usd=2)
            assert invoke('plan_status')['spent_usd']==.0196
            prev=k
        else:
            emit(usage=v2,response_id='stdio-two')
            invoke('resume_plan',previous=prev)
            report=invoke('plan_status')
            assert report['spent_usd']==.4408 and report['meter']['requests']==2
            invoke('complete_task',task_id='final',artifact='data',evidence='已读取并核对实际接口内容及调用结果')
            assert 'final' in invoke('plan_status')['done'] and not gate_event('Stop')
        childp.stdin.close()
print('PASS real hook + MCP stdio, version, 5 tools, restart, two turns, budget, acceptance')

start('完成待验收');plan(t,f,budget_usd=1);spawn()
hook('PostToolUse',tool_name='spawn_agent',tool_input=args,tool_response={'agent_id':'kid'})
emit(item=dict(type='SubAgentActivity',kind='completed',agent_thread_id='kid'))
shell('pwd');prev=k
start('继续验收');manage('resume_plan',previous=prev)
deny(spawn);deny(hook,tool_name='followup_task',tool_input={'target':'kid'})
finish('a');finish('final')
assert not hook('Stop') and g['load'](k)['costs']['a']['accepted']
start('路径归一复读');plan(one)
for cmd in ('cat data','cat ./data','/bin/cat '+str(home/'data')):shell(cmd)
deny(shell,'cat "data"')
(home/'data').write_text('new test content')
shell('cat data')
start('新旧协议');rpc('register_plan',goal='用于旧工具协议单独预算测试',strategy='兼容旧协议 budget_usd=3.5',tasks=[one])
assert g['load'](k)['budget_usd']==3.5
start('未知用量');plan(t,f,budget_usd=1);spawn()
hook('PostToolUse',tool_name='spawn_agent',tool_input=args,tool_response={'agent_id':'missing-log'})
emit(item=dict(type='SubAgentActivity',kind='completed',agent_thread_id='missing-log'))
shell('pwd');s=rpc('plan_status')
assert s['reserved_usd']==s['unpriced_hold_usd']>0 and s['spent_usd']==0
deny(hook,tool_name='followup_task',tool_input={'target':'missing-log'})
print('PASS reuse unaccepted work, path aliases, older schema and unavailable usage')
start('原地升级可见用量')
plan(one,requests=20,tokens=50000)
emit(usage=v1,response_id='pre-upgrade')
pp=g['load'](k);pp.update(_offset=log.stat().st_size)
g['metrics'](pp).update(tokens=1100,requests=1)
g['save'](k,pp)
emit(usage=v2,response_id='post-upgrade')
shell('pwd')
report=manage('plan_status')
assert report['spent_usd']==.4408 and report['meter']['requests']==2 and report['meter']['tokens']==2200
print('PASS upgrade backfill, no double billing')
start('子会话守卫');plan(t,f,budget_usd=3)
spawn()
emit(type='function_call',name='spawn_agent',call_id='unit-call',arguments=json.dumps(args))
emit(item=dict(type='SubAgentActivity',kind='started',agent_thread_id='child1',id='unit-call',model=t['model'],agent_path='/root/a',reasoning_effort='low'))
child1=home/'child1'
child1.write_text(json.dumps(dict(payload=dict(id='child1',parent_thread_id='qa',source={'subagent':{}})))+'\n')
con.executemany('INSERT INTO threads VALUES(?,?)',[('qa',str(log)),('child1',str(child1))]);con.commit()
def use_child(tool='Bash',**inputs):
    return run('hook',dict(session_id='child1',turn_id='worker',cwd=str(home),model=t['model'],transcript_path=str(child1),hook_event_name='PreToolUse',tool_name=tool,tool_input=inputs))
use_child(command='pwd');use_child(command='pwd')
for tool in ('Agent','collaboration.spawn_agent','followup_task'):deny(use_child,tool)
deny(use_child,'exec_command',cmd='codex exec hello')
with child1.open('a') as fp:
    print(json.dumps(dict(payload=dict(usage=v2,model=t['model'],turn_id='worker',response_id='ghost'))),file=fp)
use_child(command='pwd');shell('pwd')
assert g['load'](k)['meter']['requests']==1 and g['total'](g['load'](k))==10530000
print('PASS independent child, parent sync, alias guard and no recursive dispatch')

# A completed legacy plan must never consume the next turn's budget.
home=home/'resume-regression';home.mkdir();(home/'data').write_text('setup verified')
start('已完成的核验');plan(one,requests=38,tokens=18000,budget_usd=5)
emit(usage=dict(input_tokens=19205));manage('plan_status');finish('final');closed=k
hint=start('继续执行新的测试')['hookSpecificOutput']['additionalContext']
assert closed not in hint and 'requests' in hint
deny(manage,'resume_plan',previous=closed)
deny(rpc,'resume_plan',previous=closed)
assert not g['load'](k)['tasks'] and 'successor' not in g['load'](closed)
detail=g['budget_detail'](g['load'](closed))
assert 'tokens 19205/18000' in detail and 'requests 1/38' in detail and '/$5.0' in detail
spec=dict(goal='本轮独立测试',strategy='顺序核实',tasks=[one],budget_usd=5)
for limits in (dict(requests=38),dict(tokens=18000),dict(requests=38,tokens=18000)):
    deny(manage,'register_plan',**spec,**limits)
    deny(rpc,'register_plan',**spec,**limits)
manage('register_plan',**spec);pending=k
for j in range(46):emit(usage=dict(input_tokens=510))
hook(tool_name='mcp__example__read',tool_input={})
s=manage('plan_status')
assert s['budget']=={'launches':0} and s['meter']['requests']==46 and s['spent_tokens']==23460
hint=start('继续未完成的测试')['hookSpecificOutput']['additionalContext']
assert pending in hint and closed not in hint
manage('resume_plan',previous=pending)
s=manage('plan_status')
assert s['spent_tokens']==23460 and s['budget_usd']==5 and s['phase']=='执行'
print('PASS closed plans isolated, legacy preflight, optional count limits and unfinished work')

# A high declared ceiling must not silence the independent main-cost review.
start('长会话费用复核');plan(one,budget_usd=160)
for j in range(152):emit(usage=dict(input_tokens=175000,cached_input_tokens=174000,output_tokens=800))
warning=shell('pwd')
assert '费用复核' in str(warning) and '缓存' in str(warning)
assert not shell('pwd')
r=manage('plan_status')
a=r['cost_audit']
assert a['main_usd']==r['spent_usd']==16.6592 and a['main_requests']==152
assert not a['worker_usd'] and r['budget_usd']==160 and a['main_review_usd']<a['main_usd']
prev=k;start('继续长会话复核');manage('resume_plan',previous=prev)
assert not shell('pwd')
start('费用超限审查');plan(one,budget_usd=.01)
emit(usage=v1)
try:shell('pwd')
except ValueError as e:assert '费用复核' in str(e) and '主会话' in str(e)
else:raise AssertionError('explicit project ceiling lost')
assert manage('plan_status')['budget_usd']==.01
print('PASS independent main spend review, cache attribution, no automatic budget increase and no repeated alerts')

home=home/'dispatch';home.mkdir();(home/'data').write_text('verified first deliverable')
parts=[dict(t,task_id=j,scope='part'+j,deliverable='file'+j) for j in 'abc']
def dispatch(v):
    return spawn(task_name=v['task_id'],message=json.dumps({key:v[key] for key in b}))
def split_plan():
    plan(*parts,dict(f,depends_on=list('abc')))
start('分工前复核');split_plan()
dispatch(parts[0]);dispatch(parts[1]);deny(dispatch,parts[2])
p=g['load'](k)
assert p['meter']['launches']==2 and set(p['costs'])=={'a','b'}
assert p['budget_usd']==g['project_budget'](p,1,parts)
(home/'review').write_text('prior work measured and accepted')
deny(note,'review','派工复核 c 有实际先前交付记录')
hook('PostToolUse',tool_name='spawn_agent',tool_input=dict(args,task_name='a',message=json.dumps({key:parts[0][key] for key in b})),tool_response={'agent_id':'first'})
p=g['load'](k);g['external'](p,'a',v1);g['save'](k,p)
emit(item=dict(type='SubAgentActivity',kind='completed',agent_thread_id='first'))
shell('pwd');finish('a')
deny(dispatch,parts[2])
note('review','派工复核 c 第一项已验收，第三项范围独立且复用已核验结果')
dispatch(parts[2])
r=manage('plan_status')
assert r['meter']['launches']==3 and r['cost_audit']['main_usd']==0
assert r['cost_audit']['worker_usd']==r['spent_usd'] and r['reserved_usd']>0
print('PASS two initial workers, receipts and evidence for expansion, cost split and reserved amounts')
start('终端与子任务共用名额')
terminal=dict(parts[0],owner='terminal',deliverable='result')
plan(terminal,*parts[1:],dict(f,depends_on=list('abc')))
shell('codex exec -p lean-worker -m gpt-6.2-sol -c model_reasoning_effort=low --json -o result "分析日志"')
dispatch(parts[1]);deny(dispatch,parts[2])
assert g['load'](k)['meter']['launches']==2
start('返工复用名额')
split_plan();dispatch(parts[0])
p=g['load'](k);p['started']['a']='past';p['finished']={'a':'past'}
g['external'](p,'a',v1);g['settle'](p,'a');g['save'](k,p)
dispatch(parts[1])
hook(tool_name='followup_task',tool_input={'target':'past'})
assert g['load'](k)['meter']['launches']==2
deny(dispatch,parts[2])
print('PASS shared terminal and agent slots, rework uses a slot without a new launch')

# Separate high main spend from worker charges. The first crossing changes the very next action.
home=home/'adapt';home.mkdir()
big=home/'large.log';big.write_text('BEGIN\n'+'工作记录\n'*12000+'END\n')
start('低成本读取');plan(one,budget_usd=160)
assert not shell('cat large.log') and not shell('cat large.log')
start('自动节省');plan(one,budget_usd=160)
def burst(n):
    for _ in range(n):emit(usage=dict(input_tokens=180000,cached_input_tokens=179000,output_tokens=500))
burst(30)
out=shell('cat large.log')['hookSpecificOutput']
assert out['permissionDecision']=='allow' and '费用复核' in out['additionalContext']
preview=subprocess.check_output(out['updatedInput']['command'],shell=True,cwd=home,text=True)
assert 'BEGIN' in preview and 'END' in preview and '预览' in preview and len(preview.encode())<7000
deny(shell,'/bin/cat ./large.log')
assert not shell('cat -- large.log')
other=home/'otherdir';other.mkdir();(other/'large.log').write_text('separate input')
assert not hook(tool_name='exec_command',tool_input=dict(cmd='cat large.log',workdir=str(other)))
(home/'AGENTS.md').write_text('instruction\n'*2000)
assert not shell('cat AGENTS.md')
(home/'large file.log').write_bytes(big.read_bytes())
assert 'updatedInput' in str(hook(tool_name='exec_command',tool_input=dict(cmd='cat "large file.log"')))
for cmd in ('cat large.log > out','cat large.log | wc -c','cat large.log; echo ok','cat "$HOME/large.log"','cat large.log other','cat large.log\ntrue'):
    assert 'updatedInput' not in str(shell(cmd))
big.write_text('shorter')
assert 'updatedInput' not in str(shell('cat large.log'))
for j in range(2):
    shell('build-bad');emit(item=dict(type='CommandExecution',command=['sh','-c','build-bad'],exit_code=1))
deny(shell,'build-bad');shell('build-fixed')
assert manage('plan_status')['cost_audit']['strategy']=='economy'
burst(16)
deny(hook,tool_name='web_search',tool_input={})
assert manage('plan_status')['cost_audit']['strategy']=='verify'
deny(hook,tool_name='mcp__example__explore',tool_input={})
deny(shell,'curl https://example.invalid')
assert 'permissionDecision' not in hook(tool_name='apply_patch',tool_input={}).get('hookSpecificOutput',{})
hook(tool_name='write_stdin',tool_input=dict(chars=''))
pending=k
start('继续高成本核验');manage('resume_plan',previous=pending)
deny(hook,tool_name='web_search',tool_input={})
deny(note,'missing','恢复之前需要新的证据文件')
deny(hook,tool_name='web_search',tool_input={})
note('large.log','已缩短输入，现有结果核对完成')
assert manage('plan_status')['cost_audit']['strategy']=='economy'
hook(tool_name='web_search',tool_input={})
assert g['load'](k)['budget_usd']==160
print('PASS automatic read reduction, changed inputs, retry limits and evidence-based recovery across turns')
start('高成本并行');split_plan();burst(30);dispatch(parts[0])
deny(dispatch,parts[1]);assert g['load'](k)['meter']['launches']==1
burst(16)
deny(dispatch,parts[1])
p=g['load'](k)
assert list(p['costs'])==['a'] and p['budget']['launches']==3
print('PASS main-spend control tightens dispatch without rewriting the project ceiling')

# Use a real hook process. Only the UI warning goes to the user, never plan text or file paths.
def notice_event(tool='Bash',**args):
    event=dict(session_id='qa',turn_id=turn,cwd=str(home),transcript_path=str(log),hook_event_name='PreToolUse',
               tool_name=tool,tool_input=args or dict(command='pwd'))
    return json.loads(subprocess.check_output([sys.executable,'-B',root/'gate.py','hook'],input=json.dumps(event),text=True))
start('主动费用提醒');plan(one,budget_usd=160)
burst(23)
near=notice_event()
assert '接近' in near['systemMessage'] and '用户' in near['hookSpecificOutput']['additionalContext']
assert 'systemMessage' not in notice_event()
burst(7)
big.write_text('content\n'*4000)
early=notice_event(command='cat large.log')
assert '精简执行' in early['systemMessage'] and 'updatedInput' in early['hookSpecificOutput']
assert str(home) not in early['systemMessage'] and 'large.log' not in early['systemMessage']
prev=k;start('继续主动费用提醒');manage('resume_plan',previous=prev)
assert 'systemMessage' not in notice_event()
burst(16)
blocked=notice_event('web_search',query='sensitive-query')
assert blocked['hookSpecificOutput']['permissionDecision']=='deny'
assert '暂停' in blocked['systemMessage'] and 'sensitive-query' not in blocked['systemMessage']
assert 'systemMessage' not in notice_event('web_search',query='other')
assert 'systemMessage' not in notice_event()
assert g['load'](k)['meter']['requests']==46
note('large.log','本地核对实际文件并确认变更')
assert '恢复' in notice_event()['systemMessage']
assert 'systemMessage' not in notice_event()
finish('final','large.log')
assert not hook('Stop')
print('PASS proactive UI warnings: early, economy, rejected call, dedup, recovery and resume')
start('预算直接耗尽');plan(one,budget_usd=.01)
emit(usage=v1)
blocked=notice_event()
assert '上限' in blocked['systemMessage'] and blocked['hookSpecificOutput']['permissionDecision']=='deny'
assert 'systemMessage' not in notice_event()
assert not g['metrics'](g['load'](k))['steps'] and not g['load'](k).get('extended')
print('PASS first denied call alerts once, no side effects or extra budget')
start('并发限制提醒');split_plan();dispatch(parts[0]);dispatch(parts[1])
third=parts[2]
def blocked_worker(_):
    return notice_event('spawn_agent',**dict(args,task_name=third['task_id'],message=json.dumps({key:third[key] for key in b})))
with ThreadPoolExecutor(max_workers=3) as pool:results=list(pool.map(blocked_worker,range(3)))
assert all(r['hookSpecificOutput']['permissionDecision']=='deny' for r in results)
assert sum('额外派工' in r.get('systemMessage','') for r in results)==1
assert g['load'](k)['meter']['launches']==2 and set(g['load'](k)['costs'])=={'a','b'}
start('费用提醒档位');plan(one,budget_usd=1)
for amount,step in [(87500,'修复复测'),(12500,''),(6250,'保存与核验'),(18750,'上限')]:
    emit(usage=dict(input_tokens=amount))
    r=notice_event(command='pytest')
    assert (step in r['systemMessage']) if step else 'systemMessage' not in r
p=g['load'](k);p['_worker']=True;p.pop('_notice',None)
out={};g['notice'](p,out,'PreToolUse',True);assert not out
print('PASS concurrent dispatch warning is emitted once, budget stages coalesce, child alerts suppressed')
