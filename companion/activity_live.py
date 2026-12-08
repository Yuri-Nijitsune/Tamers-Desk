"""Read-only evidence from already validated battle controller and known online TypeInfo."""
import uuid
from . import live
from .battle import named,activity_snapshot

RESULTS={'victory':'victory','win':'victory','victoria':'victory','ganado':'victory',
         'defeat':'defeat','loss':'defeat','derrota':'defeat','perdido':'defeat',
         'flee':'fled','huida':'fled'}

class LiveEvidence:
    def __init__(self):self.key=None;self.token=None;self.root=None;self.completed=False
    def read(self,mem,probe,root):
        try:
            if self.root!=root:self.key=None;self.token=None;self.completed=False;self.root=root
            if probe.phase=='candidate' and probe.pending:
                key=tuple(probe.pending[:2])
                if self.key!=key or self.completed:
                    self.key=key;self.token=uuid.uuid4().hex;self.completed=False
            if not self.key:return {}
            ctrl,state=self.key
            if not named(mem,ctrl,b'ControladorPelea',b'Dw3.PeleaVisual') or live.u64(mem,ctrl+0x58)!=state or not named(mem,state,b'EstadoPelea'):return {}
            phase,_=activity_snapshot(mem,ctrl)
            out={'token':self.token,'completion':phase=='completion_evidence'}
            if out['completion']:
                self.completed=True
                found=set()
                for obj,off in ((ctrl,0xe0),(state,0x80)):
                    p=live.u64(mem,obj+off)
                    if named(mem,p,b'String',b'System'):
                        value=live.managed_string(mem,p,32)
                        if isinstance(value,str) and value.strip().casefold() in RESULTS:found.add(RESULTS[value.strip().casefold()])
                if len(found)==1:out['outcome_candidate']=found.pop()
            return out
        except (OSError,ValueError,TypeError,OverflowError,AttributeError):return {}

def online_status(mem,roots):
    # No inspection of unknown fields that might contain credentials or tokens.
    try:
        from .static_roots import typed
        k,status=roots.klass(mem,'ClienteOnline')
        p=roots.get(mem,'ClienteOnline') if k else 0
        return {'client_class':status,'client_instance':'typed_candidate' if typed(mem,p,b'ClienteOnline',b'Dw3.Online') else 'unavailable','leader_status':'not_mapped','reward_eligibility':'unknown'}
    except (OSError,ValueError,TypeError,OverflowError):return {'client_instance':'unavailable','leader_status':'not_mapped'}
