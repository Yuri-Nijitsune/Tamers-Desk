"""Read-only boundary between the GUI and game/Tamers Desk services."""
from __future__ import annotations
from copy import deepcopy
from typing import Protocol, Mapping, Any

class Backend(Protocol):
    def snapshot(self) -> Mapping[str, Any]:
        """Return a fast, thread-safe, JSON-compatible cached snapshot. No scanning/I/O here."""
        ...
    def request(self, action: str, payload: Mapping[str, Any]) -> Mapping[str, Any]:
        """Queue action, return {'state': 'queued'|'ok'|'error', 'message': str}. Never block."""
        ...

class OfflineBackend:
    def snapshot(self):
        return {'mode':'offline','connection':{'connected':False,'area':None},'status':{'application':'Offline','database':'Unknown'},'team':[]}
    def request(self, action, payload):
        return {'state':'error','message':'No live backend connected.'}

class DemoBackend:
    """Synthetic examples only; not verified PranexWorld data."""
    def __init__(self):
        self.data = {
            'mode':'demo', 'connection':{'connected':True,'area':'Central City'},
            'status':{'application':'Operational','database':'Update available','version':'UI 0.1','cpu':'2.4%','ram':'184 MB'},
            'team':[
                {'id':'a','name':'Agumon','level':24,'hp':680,'max_hp':800,'mp':120,'max_mp':150,'exp_pct':64,'type':'Vaccine','stage':'Rookie','status':'Normal','stats':{'STR':82,'DEF':65,'SPD':36},'equipment':['Example weapon'],'asset':'agumon'},
                {'id':'b','name':'Gabumon','level':22,'hp':620,'max_hp':720,'mp':100,'max_mp':130,'exp_pct':42,'type':'Data','stage':'Rookie','status':'Normal','stats':{'STR':73},'equipment':[],'asset':'gabumon'},
                {'id':'c','name':'Renamon','level':23,'hp':540,'max_hp':690,'mp':145,'max_mp':170,'exp_pct':78,'type':'Data','stage':'Rookie','status':'Normal','stats':{'SPD':80},'equipment':[],'asset':'renamon'}],
            'battle':{'state':'active','enemy':{'name':'Numemon','level':18,'hp':326,'max_hp':480,'mp':84,'max_mp':120,'type':'Virus','stage':'Champion','status':'Normal','stats':{'STR':82,'DEF':65,'SPR':48,'WIS':52,'SPD':36},'resistances':{'Fire':'Weak','Water':'Normal','Ice':'Resist','Thunder':'Normal','Wind':'Weak','Earth':'Normal','Machine':'Resist','Dark':'Normal'}}},
            'rankings':[{'category':c,'period':p,'rank':i,'name':n,'score':str(1200-i*78)} for c in ['Digimon Level','Story','Bosses & Leaders','Duels','Collection','Hours Played','Clans'] for p in ['All Time','Weekly'] for i,n in enumerate(['Example Tamer','Digital Wanderer','Blue Knight','Tamer Four','Tamer Five'],1)],
            'news':[{'id':'n1','category':'Events','title':'Example community event','date':'2026-12-07','body':'Illustrative event announcement.','url':''},{'id':'n2','category':'News','title':'Community news','date':'2026-12-06','body':'Example news article.','url':''},{'id':'n3','category':'Updates','title':'Game update','date':'2026-12-05','body':'Example game patch notes.','url':''},{'id':'n4','category':'Tamers Desk Updates','title':'UI prototype 0.1','date':'2026-12-07','body':'Standalone interface with demo data.','url':''}],
            'activities':[{'id':'act1','name':'Example daily NPC','type':'Daily NPC','date':'2026-12-07','participated':True,'victory':True,'reward':False,'reset':'Unknown'},{'id':'act2','name':'Example raid','type':'Raid','date':'2026-12-07','participated':False,'victory':False,'reward':False,'reset':'Unknown'},{'id':'act3','name':'Community event','type':'Event','date':'2026-12-07','participated':False,'victory':False,'reward':False,'reset':'Unknown'}],
            'digimon':[{'id':'d1','name':'Agumon','type':'Vaccine','stage':'Rookie','asset':'agumon','stats':{'STR':82},'resistances':{'Fire':'Normal'},'locations':[{'area':'Central City','method':'Walking','min_level':3,'max_level':6}],'drops':['Example item'],'digivolution':[{'name':'Greymon','requirements':'Example requirement','progress':'Unknown'}],'techniques':['Example technique']},{'id':'d2','name':'Gabumon','type':'Data','stage':'Rookie','asset':'gabumon','stats':{},'resistances':{},'locations':[],'drops':[],'digivolution':[],'techniques':[]},{'id':'d3','name':'Renamon','type':'Data','stage':'Rookie','asset':'renamon','stats':{},'resistances':{},'locations':[],'drops':[],'digivolution':[],'techniques':[]},{'id':'d4','name':'Numemon','type':'Virus','stage':'Champion','stats':{},'resistances':{},'locations':[{'area':'Eastern Forest','method':'Walking','min_level':12,'max_level':18},{'area':'Southern Coast','method':'Fishing','min_level':5,'max_level':8},{'area':'Western Plains','method':'Kicking','min_level':5,'max_level':5}],'drops':[],'digivolution':[],'techniques':[]}],
            'inventory':{'bits':128450,'items':[{'id':'i1','name':'Power Charge','category':'Items','subcategory':'Consumables','quantity':24,'description':'Example healing item.'},{'id':'i2','name':'MP Restore','category':'Items','subcategory':'Consumables','quantity':12},{'id':'i3','name':'Revive','category':'Items','subcategory':'Consumables','quantity':5},{'id':'p1','name':'Booster Pack A','category':'Items','subcategory':'Booster Packs','quantity':8},{'id':'p2','name':'Booster Pack B','category':'Items','subcategory':'Booster Packs','quantity':3},{'id':'i6','name':'Iron Sword','category':'Equip','subcategory':'Weapons','quantity':1},{'id':'i7','name':'Iron Armor','category':'Equip','subcategory':'Armor','quantity':2},{'id':'i8','name':'Power Ring','category':'Equip','subcategory':'Accessories','quantity':1},{'id':'i9','name':'Fishing Rod','category':'Special Items','subcategory':'','quantity':1}]},
            'quests':[{'id':'q1','name':'Current Story Chapter','kind':'Main','state':'Active','visible':True,'objective_visible':True,'objective':'Current objective as shown in the game.'},{'id':'q2','name':'Side Quest A','kind':'Side','state':'Active','visible':True,'objective_visible':True,'objective':'Collect the requested items.','progress':4,'total':10,'progress_visible':True},{'id':'q3','name':'Repeatable Quest A','kind':'Repeatable','state':'Active','visible':True,'objective_visible':True,'objective':'Complete the assigned task.'},{'id':'q4','name':'Side Quest B','kind':'Side','state':'Completed','visible':True,'objective_visible':True,'objective':'Quest completed.'}],
            'map':{'placeholder':True,'current_id':'r1','areas':[{'id':'r1','name':'Central City','x':.50,'y':.51,'type':'City','visible':True,'connections':['Northern Mountains','Eastern Forest'],'encounters':['Agumon']},{'id':'r2','name':'Northern Mountains','x':.42,'y':.19,'type':'Mountain','visible':True},{'id':'r3','name':'Eastern Forest','x':.78,'y':.36,'type':'Forest','visible':True,'encounters':['Numemon']},{'id':'r4','name':'Southern Coast','x':.55,'y':.82,'type':'Coast','visible':True},{'id':'r5','name':'Western Plains','x':.19,'y':.51,'type':'Plains','visible':True},{'id':'r6','name':'Desert Region','x':.80,'y':.72,'type':'Desert','visible':True}]},
            'cards':[{'id':'c1','name':'Agumon','type':'Digimon','owned':4,'attack':120,'defense':80},{'id':'c2','name':'Gabumon','type':'Digimon','owned':3,'attack':100,'defense':100},{'id':'c3','name':'Greymon','type':'Digimon','owned':1,'attack':240,'defense':180},{'id':'c4','name':'MetalGreymon','type':'Digimon','owned':0,'attack':360,'defense':250},{'id':'c5','name':'Guilmon','type':'Digimon','owned':0,'attack':130,'defense':80},{'id':'c6','name':'Renamon','type':'Digimon','owned':5,'attack':140,'defense':70},{'id':'c7','name':'Power Boost','type':'Support','owned':6,'effect':'Example effect'}],
            'boosters':[{'id':'p1','name':'Booster Pack A','card_ids':['c1','c3','c4','c5']},{'id':'p2','name':'Booster Pack B','card_ids':['c2','c4','c6']},{'id':'p3','name':'Booster Pack C','card_ids':['c3','c5','c6']}],
            'deck_rules':None,
            'modules':{'Live Battle':'Standby','Inventory':'Demo','Quest Journal':'Demo','Deckbox':'Demo','Digipedia':'Demo','World Map':'Placeholder','Activity Calendar':'Demo'},
            'databases':{'Digimon':'Demo','Encounters':'Demo','Sprites':'Placeholder','Items':'Demo','Cards':'Demo','Quests':'Demo'},
            'logs':['INFO Demo interface initialized','INFO No game process accessed','WARN World Map uses placeholder artwork'],
            'reader':{'state':'Demo','map_id':'—','cache':'Not connected'}
        }
    def snapshot(self): return deepcopy(self.data)
    def request(self, action, payload):
        if action=='update_database': self.data['status']['database']='Up to date (demo)'
        self.data['logs'].append('DEMO '+action+' requested; no real operation performed')
        return {'state':'ok','message':f'Demo: {action.replace("_"," ")} simulated. No live operation or upload.'}


def visible_quests(rows):
    """Fail closed: only explicit player-visible fields; never pass raw quest definitions."""
    out=[]
    for q in rows:
        if q.get('visible') is not True or q.get('state') not in ('Active','Completed'): continue
        row={k:q[k] for k in ('id','name','kind','state') if k in q}
        if q.get('objective_visible') is True: row['objective']=q.get('objective','')
        if q.get('progress_visible') is True:
            row['progress']=q.get('progress'); row['total']=q.get('total')
        if q.get('reward_visible') is True: row['reward']=q.get('reward')
        if q.get('requirements_visible') is True and q.get('state')=='Active':
            row['requirements']=[{k:r[k] for k in ('id','name','required','owned','missing') if k in r} for r in q.get('requirements',[]) if isinstance(r,dict)]
        out.append(row)
    return out

def booster_matches(cards, boosters, wishlist, inventory):
    owned={x['id']:x.get('quantity') for x in inventory}
    # Unknown ownership is not zero; match wishlist target only in that case.
    missing={c['id']:max(0,int(wishlist.get(c['id'],0))-(c['owned'] if type(c.get('owned')) is int else 0)) for c in cards}
    result=[]
    for p in boosters:
        matched=[(c['id'],c['name'],missing[c['id']]) for c in cards if c['id'] in p.get('card_ids',[]) and missing[c['id']]>0]
        result.append(dict(p,owned=owned.get(p['id']),matches=matched))
    return sorted(result,key=lambda p:(-len(p['matches']),p.get('name','')))
