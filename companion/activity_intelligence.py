"""Read-only activity evidence, isolated from the battle display and rotating logs.
No server requests, no writes to game memory. Candidate data is not proof of reward.
"""
from datetime import datetime, timezone, timedelta
from pathlib import Path
import json, os, re, time, uuid
from .activity import capture, changes, stamp

def namekey(s):
    return re.sub(r'[^a-z0-9]', '', str(s).casefold())

def classify(rows, stage, enemies):
    names={namekey(e.get('name')) for e in enemies if e.get('name')}
    matches=[]
    for r in rows:
        if not r.get('active') or str(r.get('stage')).lower()!=str(stage).lower() or r.get('type') not in ('Leader','Raid','NPC Boss'):continue
        expected={namekey(n) for n in r.get('enemy_names',[]) if n}
        if r['type']!='Leader':expected.add(namekey(r['name']))
        if names & expected:
            matches.append(dict(id=r['id'],name=r['name'],type=r['type'],group=r.get('group'),full_group_match=bool(expected and expected<=names)))
    return matches

def exp_sample(s):
    if s.get('party_status')!='candidate':return {}
    return {str(x['index'])+':'+str(x['species']):x['exp'] for x in s.get('party',[]) if type(x.get('index')) is int and type(x.get('species')) is int and type(x.get('exp')) is int and x['exp']>=0}

def delta(a,b):
    return b-a if type(a) is int and type(b) is int else None

def atomic(path,obj):
    path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_suffix('.tmp')
    with tmp.open('w',encoding='utf-8') as f:
        json.dump(obj,f,ensure_ascii=False,indent=2);f.flush();os.fsync(f.fileno())
    os.replace(tmp,path)

class ActivityIntelligence:
    def __init__(self,home,clock=time.monotonic):
        self.home=Path(home)/'activity_history';self.clock=clock;self.session=None
        self.current=None;self.baseline=None;self.last=None;self.scope=None;self.records=[];self.last_sample=None
        self.status='Waiting for live reader';self.error=None;self.dirty=False;self.online={};self.closed_token=None
    def _save(self):
        if self.current:
            self.dirty=True;atomic(self.home/(self.current['id']+'.json'),self.current);self.dirty=False
    def _load(self,scope):
        self.records=[]
        if not scope:return
        for p in self.home.glob('*.json'):
            try:
                if p.stat().st_size>2_000_000:continue
                r=json.loads(p.read_text(encoding='utf-8'))
                if r.get('scope')!=scope:continue
                if r.get('status') in ('battle','settling'):
                    r['status']='interrupted';r['end_reason']='previous session ended';atomic(p,r)
                self.records.append(r)
            except (OSError,ValueError,TypeError):continue
        self.records.sort(key=lambda r:r.get('started',''))
    def _switch(self,session):
        if self.current:self._finish('interrupted','reader binding changed')
        if self.scope!=session[1]:self.scope=session[1];self._load(self.scope)
        self.session=session;self.baseline=None;self.last=None;self.last_sample=None;self.closed_token=None
    def _finish(self,status,reason):
        if not self.current:return
        self.current.update(status=status,finished=stamp(),end_reason=reason,observed_seconds=round(max(0,self.clock()-self.start_at),2))
        self._save();self.closed_token=self.current.get('token');self.records.append(self.current)
        self.current=None;self.status='Last battle saved'
    def observe(self,s,session,rows,enabled=True,sample_id=None):
        if self.dirty:self._save()
        if self.session!=session:self._switch(session)
        if not enabled or not self.scope:
            if self.current:self._finish('interrupted','reader disabled or unavailable')
            self.baseline=None;self.online={};self.status='Reader unavailable';return
        if sample_id is not None and sample_id==self.last_sample:return
        self.last_sample=sample_id
        if s.get('state')!='live_candidate' or s.get('validation')!='campo_root_crosscheck':return
        n=self.clock();stage=s.get('map_id');enemy=s.get('battle_enemy')
        ev=s.get('activity_evidence_live') or {};self.online=s.get('activity_online') or {}
        cap=capture(s);bits=s.get('personal_bits') if s.get('personal_probe',{}).get('bits_status')=='stable_candidate' else None
        ex=exp_sample(s)
        snapshot=dict(bits=bits,exp=ex,cap=cap,stage=stage)
        active=s.get('battle_state')=='candidate' and s.get('battle_reason')=='structural_candidate' and isinstance(enemy,dict)
        token=ev.get('token')
        if active and token and token==self.closed_token:return
        if self.current and active and ((token and self.current.get('token') and token!=self.current['token']) or (not token and self.current['status']=='settling')):
            self._finish('interrupted','new battle before reward window finished')
            self.baseline=None
        if self.current and self.current['stage']!=stage:
            self._finish('interrupted','map changed during observation');self.baseline=None
        if active and not self.current:
            b=self.baseline if self.baseline and self.baseline['stage']==stage and n-self.base_at<=10 else None
            self.start_at=n;self.idle_at=None;self.base=b
            self.current=dict(schema=1,id=uuid.uuid4().hex,scope=self.scope,started=stamp(),stage=stage,build=s.get('build'),
              status='battle',token=token,enemies=[],candidates=[],outcome='unknown',outcome_candidate=None,reward='unknown',bits_delta=None,exp_delta={},reward_item_deltas=[],observed_enemy_hp_drop=0,damage_attribution='unknown',events=[],baseline_available=bool(b))
            self.last_enemy=None;self._save();self.status='Recording battle'
        r=self.current
        if r:
            changed=False
            if token and not r['token']:r['token']=token;changed=True
            if active:
                self.idle_at=None
                if r['status']!='battle':r['status']='battle';changed=True
                e={k:enemy[k] for k in ('name','species','slot','level') if type(enemy.get(k)) in (int,str)}
                if e and e not in r['enemies'] and len(r['enemies'])<64:
                    r['enemies'].append(e);changed=True
                candidates=classify(rows,r['stage'],r['enemies'])
                if candidates!=r['candidates']:r['candidates']=candidates;changed=True
                hp=enemy.get('hp');key=(enemy.get('slot'),enemy.get('species'))
                if type(hp) is int and hp>=0:
                    if self.last_enemy and self.last_enemy[0]==key and self.last_enemy[1]>hp:
                        r['observed_enemy_hp_drop']+=self.last_enemy[1]-hp;changed=True
                    self.last_enemy=(key,hp)
            else:
                self.last_enemy=None
                if token and token==r.get('token') and ev.get('completion'):
                    candidate=ev.get('outcome_candidate')
                    if candidate and candidate!=r['outcome_candidate']:r['outcome_candidate']=candidate;changed=True
                    if not r.get('completion_evidence'):r['completion_evidence']=True;changed=True
                if s.get('battle_state')=='idle':
                    if self.idle_at is None:self.idle_at=n;r['status']='settling';changed=True
                else:self.idle_at=None
            if self.base:
                b=self.base
                d=delta(b['bits'],bits)
                ed={k:ex[k]-v for k,v in b['exp'].items() if k in ex}
                items=changes(b['cap'],cap).get('items',[]) if b['cap'] and cap else None
                for k,v in [('bits_delta',d),('exp_delta',ed),('reward_item_deltas',items)]:
                    if v is not None and (k!='exp_delta' or ed) and r[k]!=v:
                        r[k]=v;changed=True
                        if k=='bits_delta' and v!=0:r['last_bits_change_at']=stamp()
                        if k=='exp_delta' and any(v.values()):r['last_exp_change_at']=stamp()
                        if k=='reward_item_deltas' and v:r['last_item_change_at']=stamp()
            if changed:
                if len(r['events'])<300:r['events'].append(dict(time=stamp(),status=r['status'],bits_delta=r['bits_delta'],exp_delta=r['exp_delta'],outcome_candidate=r['outcome_candidate'],enemies=len(r['enemies']),hp_drop=r['observed_enemy_hp_drop']))
                else:r['event_limit_reached']=True
                self._save()
            if self.idle_at is not None and n-self.idle_at>=30:self._finish('observed','30s post-battle observation')
            elif n-self.start_at>=3600:self._finish('interrupted','observation time limit')
        elif not active and s.get('battle_state')=='idle':
            self.baseline=snapshot;self.base_at=n
    def confirm(self,record_id,activity_id,outcome,reward,rows):
        if outcome not in ('victory','defeat','unknown') or reward not in (True,False,None) or (reward is True and outcome!='victory'):
            raise ValueError('Invalid confirmation.')
        r=next((x for x in self.records if x['id']==record_id),None)
        if not r or r.get('scope')!=self.scope or r.get('status')!='observed':raise ValueError('Select a completed observation.')
        if activity_id not in {x['id'] for x in r.get('candidates',[])} or not any(x['id']==activity_id for x in rows):raise ValueError('Select a matching activity candidate.')
        r=dict(r,confirmation=dict(activity_id=activity_id,outcome=outcome,reward=reward,source='user confirmation'),outcome=outcome,reward='user_confirmed' if reward is True else 'user_reported_none' if reward is False else 'unknown')
        atomic(self.home/(r['id']+'.json'),r)
        self.records=[r if x['id']==record_id else x for x in self.records]
    def public(self,rows,manual_reports=()):
        # Confirmed *local* reward reports only. Not a server eligibility check.
        rules={r['id']:r for r in rows};cooldowns={}
        confirmed=[dict(status='completed',finished=r.get('finished'),activity={'id':r['confirmation']['activity_id']},result={'victory_user_reported':r['confirmation']['outcome']=='victory','reward_user_reported':r['confirmation']['reward']}) for r in self.records if r.get('confirmation')]
        for report in list(manual_reports)+confirmed:
            result=report.get('result') or {};key=report.get('activity',{}).get('id');hours=rules.get(key,{}).get('cooldown_hours')
            if report.get('status')!='completed' or result.get('victory_user_reported') is not True or result.get('reward_user_reported') is not True or type(hours) is not int or hours<=0:continue
            try:
                t=datetime.fromisoformat(report['finished']);end=t+timedelta(hours=hours)
                if end.tzinfo is None:continue
                old=cooldowns.get(key)
                if old and datetime.fromisoformat(old['until'])>=end:continue
                cooldowns[key]=dict(until=end.isoformat(),remaining_seconds=max(0,int((end-datetime.now(timezone.utc)).total_seconds())),source='local user-confirmed reward; finish timestamp estimate')
            except (ValueError,KeyError,TypeError):continue
        latest=[{k:v for k,v in r.items() if k not in ('scope','events','token')} for r in self.records[-20:]]
        current={k:v for k,v in (self.current or {}).items() if k not in ('scope','events','token')}
        leader_local={k:{'estimated_reward_window_end':v['until'],'cooldown':v} for k,v in cooldowns.items() if rules.get(k,{}).get('type')=='Leader'}
        observed=[r for r in self.records if r.get('status')=='observed']
        stats=dict(observed=len(observed),interrupted=sum(r.get('status')=='interrupted' for r in self.records),
                   confirmed_victories=sum(r.get('outcome')=='victory' for r in observed),
                   confirmed_defeats=sum(r.get('outcome')=='defeat' for r in observed),
                   bits_net=sum(r['bits_delta'] for r in observed if type(r.get('bits_delta')) is int),
                   bits_samples=sum(type(r.get('bits_delta')) is int for r in observed),
                   exp_net=sum(sum(r.get('exp_delta',{}).values()) for r in observed),
                   exp_samples=sum(bool(r.get('exp_delta')) for r in observed))
        return dict(status=self.status,error=self.error,current=current,history=latest,total=len(self.records),cooldowns=cooldowns,online=self.online,leader_status='server value not verified',leader_local=leader_local,statistics=stats)
    def export(self,scope):
        if not scope or scope!=self.scope:return dict(schema=1,reports=[])
        return dict(schema=1,reports=[{k:v for k,v in r.items() if k not in ('scope','token')} for r in (self.records+([self.current] if self.current else []))[-50:]],online=self.online)
