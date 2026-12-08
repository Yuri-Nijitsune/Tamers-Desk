"""One read-only inventory projection shared by all Desk modules.
Dictionary keys are identities, never slot indices. Missing/ambiguous data is
unknown, not zero. No game state is written or persisted here.
"""

import re

def project_inventory(items, counts, unmapped=0):
    if not isinstance(counts,dict) or any(not isinstance(k,str) or re.fullmatch(r'[1-9][0-9]{0,4}',k) is None or not 1<=int(k)<=0xffff or type(v) is not int or not 0<=v<=999999 for k,v in counts.items()):
        return None
    known={str(i['source_id']) for i in items}
    unknown=set(counts)-known
    # An unrecognised key/encoded ID can be an alias: do not infer missing stock.
    absent=None if unmapped or unknown else 0
    rows=[dict(i,quantity=counts.get(str(i['source_id']),absent)) for i in items]
    for key in sorted(unknown,key=int):
        rows.append(dict(id='item:'+key,source_id=int(key),name='Unmapped item ID '+key,category='Items',subcategory='Other',quantity=counts[key],source='Live key; definition not matched',art=None))
    return rows,len(unknown)+unmapped


def payment_definition(definition):
    """Only explicit payment (not reward/entrega), exact numeric item IDs."""
    pago=definition.get('pago') if isinstance(definition,dict) else None
    if not isinstance(pago,dict):return []
    rows=pago.get('objetos',[])
    if not isinstance(rows,list):return []
    seen={}
    for r in rows:
        if not isinstance(r,dict):return []
        i,q=r.get('id'),r.get('cantidad')
        if type(i) is not int or not 1<=i<=0xffff or type(q) is not int or not 1<=q<=999999 or i in seen:return []
        seen[i]=q
    return [{'id':'item:'+str(i),'required':q} for i,q in sorted(seen.items())]


def payment_status(requirements, items):
    lookup={i['id']:i for i in items};out=[]
    for r in requirements:
        i=lookup.get(r['id'],{});q=i.get('quantity');q=q if type(q) is int and q>=0 else None
        out.append(dict(id=r['id'],name=i.get('name',r['id']),required=r['required'],owned=q,missing=max(0,r['required']-q) if q is not None else None))
    return out
