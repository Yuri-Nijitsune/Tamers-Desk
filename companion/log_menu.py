"""Allowlisted menu observations, never a complete inventory or HP snapshot."""
import re
from .log_battle import name_ok

ORDER = re.compile(r'^\[campo\] equipo cambiado en el menú \((.{1,244})\): se guarda$')
EQUIP = re.compile(r'^\[menu\] equipo (.{1,80}) hueco ([0-9]{1,2}): poner ([0-9]{1,7}) → OK$')
USE = re.compile(r'^\[menu\] usar \(online\) (.{1,80}) sobre (.{1,80}): efecto \(([^\r\n]{1,120})\)$')
HEAL = re.compile(r'([0-9]{1,8}) HP geheilt\.')


def fresh_menu():
    return dict(team_order=None, equipment_reports=[], last_item_use=None)


def roster(rows):
    return [p['name'] for p in (rows or [])]


def same_members(a,b):
    return bool(a and b and len(a)==len(b) and len(set(a))==len(a) and len(set(b))==len(b) and set(a)==set(b))


def ordered(rows, names):
    if not same_members(roster(rows),names):return rows
    by_name={r['name']:r for r in rows}
    return [dict(by_name[n],slot=i) for i,n in enumerate(names)]


def parse(line,s,stamp,bootstrap_names):
    if s['battle_state'] not in ('unknown','field_reported') or s['map_status'] not in ('unknown','reported_arrival','reported_save'):return None
    names=roster(s['team']) if s['team'] is not None else bootstrap_names if s['team_status']!='invalid' else []
    m=ORDER.fullmatch(line)
    if m:
        order=m[1].split(', ')
        if not all(name_ok(n) for n in order) or not same_members(names,order):return None
        s['team_order']=order
        if s['team'] is not None:s['team']=ordered(s['team'],order)
        return 'team_order'
    m=EQUIP.fullmatch(line)
    if m:
        name,slot,item=m.groups();slot,item=int(slot),int(item)
        if names.count(name)!=1 or not 1<=slot<=32 or not 1<=item<=1_000_000:return None
        row=dict(name=name,slot=slot,item_id=item,observed_at=stamp,source='historical' if stamp is None else 'event_report')
        s['equipment_reports']=sorted([r for r in s['equipment_reports'] if (r['name'],r['slot'])!=(name,slot)]+[row],key=lambda r:(r['name'],r['slot']))
        return 'equipment'
    m=USE.fullmatch(line)
    if m:
        item,name,effect=m.groups()
        if not name_ok(item) or names.count(name)!=1:return None
        # Only the observed localized numeric effect is interpreted. No raw text,
        # quantity, inferred HP, or confirmation of inventory ownership.
        heal=HEAL.fullmatch(effect)
        s['last_item_use']=dict(item_name=item,target=name,reported_heal_hp=int(heal[1]) if heal else None,observed_at=stamp,source='historical' if stamp is None else 'event_report')
        return 'item_use'
    return None
