"""Map-scoped discovery hints; never an ownership or activity decision.
Static enemy definition IDs are not Combatiente.Especie IDs. Only observations
supply live species IDs. All addresses remain session-local and read-only.
"""
from dataclasses import dataclass
from . import live, world_knowledge


def name_key(name):
    return ' '.join(name.casefold().split()) if isinstance(name,str) else ''


@dataclass(frozen=True)
class MapProfile:
    stage: str
    names: frozenset
    observed: tuple  # (live species, observed levels)

    def match(self, enemy):
        for species,levels in self.observed:
            if enemy.get('species')==species:
                return 'observed_species_level' if enemy.get('level') in levels else 'observed_species_new_level'
        return 'known_name' if name_key(enemy.get('name')) in self.names else 'unknown_enemy'


def profile_for(db,build,stage):
    stage=live.stage_id(stage)
    if not stage or db.info().get('game_build')!=build:return None
    row=db.entity('encounter_map',stage) or {}
    ids=row.get('candidate_enemy_definitions',[]) or db.enemies(stage)
    try:server=world_knowledge.stage_hints(db,stage)
    except (OSError,ValueError,TypeError,KeyError):server=None
    names={name_key(n) for n in server} if server is not None else {name_key(n) for ns in db.enemy_aliases(ids).values() for n in ns}
    levels={}
    for r in db.combined_observed(build,stage):
        names.add(name_key(r['name']))
        levels.setdefault(r['species_id'],set()).add(r['level'])
    names.discard('')
    return MapProfile(stage,frozenset(names),tuple(sorted((sp,tuple(sorted(lv))) for sp,lv in levels.items())))


class MapAnchors:
    """Recent, validated controller and typed link locations, bounded per process.

    Favor the current map and identities known on that map. The latest controller,
    field root and linked battle object supply alternate allocation neighborhoods.
    No absolute addresses are persisted or exposed in diagnostics.
    """
    def __init__(self):self.entries=[]
    def remember(self,stage,enemy,controller,links):
        entry=(stage,enemy.get('species'),name_key(enemy.get('name')),controller,tuple(links))
        self.entries=[e for e in self.entries if e[3]!=controller]
        self.entries.append(entry);self.entries=self.entries[-32:]
    def preferred(self,profile,field_root,base,known,attempt=0):
        if profile is None:return ()
        expected={sp for sp,_ in profile.observed}
        recent=list(reversed(self.entries))
        ranked=sorted(recent,key=lambda e:(e[0]==profile.stage,e[1] in expected or e[2] in profile.names),reverse=True)
        result=[]
        def add(a):
            if live.valid_pointer(a) and a not in result:result.append(a)
        # Reserve a different current-map allocation anchor instead of simply
        # expanding around the four numerically highest old controllers.
        if attempt==0:
            if ranked:add(ranked[0][3])
            add(field_root)
            if ranked:
                for a in ranked[0][4]:add(a)
        if recent:add(recent[0][3])
        for e in ranked:add(e[3])
        for a in sorted(known,reverse=True):add(a)
        if base:add(base[0])
        add(field_root)
        # Alternate to recent controllers and their links before repeating the
        # map-first window. A single attempt remains bounded to four anchors.
        if attempt:
            for e in recent:
                for a in e[4]:add(a)
            if len(result)>4:
                offset=((attempt-1)*4)%len(result)
                result=result[offset:]+result[:offset]
        return tuple(result[:4])
