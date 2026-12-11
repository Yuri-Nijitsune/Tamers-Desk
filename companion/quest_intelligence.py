"""Conservative quest projection; no game writes or future quest disclosure."""
from .item_state import payment_status

def project(quests, flags, inventory):
    rows=[]
    for q in quests.values():
        e=q.get('flag_evidence',{}); definition=q.get('definition',{})
        prefix=e.get('flag_prefix') or definition.get('flag_prefijo') or 'pw:m_'+q['id']
        done=flags.get(e.get('claimed_flag') or prefix+'_cobrada') is True
        if not done and flags.get(e.get('accepted_flag') or prefix+'_aceptada') is not True:continue
        row=dict(id=q['id'],name=q['name'],kind='Side',state='Completed' if done else 'Active',visible=True,objective_visible=True,quest_status='claimed' if done else 'accepted',objective='Reward claimed.' if done else 'Accepted; objective progress not fully verified.')
        if done:rows.append(row);continue
        goals=e.get('explicit_objective_flags',[])
        total=len(definition.get('objetivos',[])) or len(goals)
        explicit=[f for f in goals if isinstance(f,str) and f]
        complete=bool(total and len(set(explicit))==total and len(explicit)==total)
        confirmed=sum(flags.get(f) is True for f in set(explicit))
        row['confirmed_goals']=confirmed;row['unmapped_goals']=max(0,total-len(set(explicit)))
        if complete and all(type(flags.get(f)) is bool for f in explicit):
            row.update(progress_visible=True,progress=confirmed,total=total)
        if confirmed:
            row.update(quest_status='in_progress',objective=f'{confirmed} of {total} objectives confirmed; remaining progress may be unknown.')
        gate=e.get('profile_payment_gate_flags',[])
        explicit_ready=complete and confirmed==total
        profile_ready=bool(total and len(set(gate))==total and all(flags.get(f) is True for f in gate))
        if explicit_ready or profile_ready:
            requirements=q.get('payment_items',[])
            row['objective']='Objective flags satisfied; turn-in eligibility not independently verified.'
            row['quest_status']='objectives_satisfied'
            if requirements:
                stock=inventory.get('items',[]) if inventory.get('ownership_candidate') else []
                status=payment_status(requirements,stock)
                row.update(requirements_visible=True,requirements=status)
                if all(r['missing']==0 for r in status):
                    row.update(quest_status='turn_in_candidate',objective='Objective flags and required items satisfied; turn-in candidate.')
                elif any(r['missing'] is not None and r['missing']>0 for r in status):
                    row['objective']='Objective flags satisfied; required items missing.'
        rows.append(row)
    return rows
