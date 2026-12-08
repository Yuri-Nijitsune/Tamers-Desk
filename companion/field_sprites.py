"""Local field sprite animation. No process access, network or game writes."""
from collections import OrderedDict
from pathlib import Path
import json, math, re
from PIL import Image, ImageOps

DIRECTIONS=('S','SW','W','NW','N','NE','E','SE')
ACTIONS=('Idle','Walk','Run')
PREFIX=('abajo','abajo-diag','costado','arriba-diag','arriba')
FOLDERS={'Idle':'quieto','Walk':'caminar','Run':'correr'}


def contained(root, relative):
    p=(root / relative).resolve()
    if not p.is_relative_to(root):raise ValueError('outside_installation')
    return p


def read_json(root, relative):
    p=contained(root,relative)
    if p.stat().st_size>8*1024*1024:raise ValueError('large_metadata')
    return json.loads(p.read_text(encoding='utf-8-sig'))


def png(root, relative):
    p=contained(root,relative)
    if p.suffix.lower()!='.png' or p.stat().st_size>32*1024*1024:raise ValueError('invalid_png')
    with Image.open(p) as im:
        if im.format!='PNG' or im.width*im.height>24_000_000:raise ValueError('invalid_png')
        return im.convert('RGBA')


def integer(v):
    return type(v) is int


def profile_index(root, world=None):
    """Resolve identity by species; do not treat a party slot as a profile ID."""
    def load(path):
        try:return read_json(root,path)
        except (OSError,ValueError,TypeError):return {}
    original=load('datos/pelea/datos/digimon.json')
    pack=load('datos/pack-inicio/pack_inicio.json')
    custom=load('contenido/pelea/perfiles-custom.json')
    orig={r['indice']:r for r in original.get('perfiles',[]) if isinstance(r,dict) and integer(r.get('indice'))}
    mod={r['indice']:r for r in custom.get('perfiles',[]) if isinstance(r,dict) and integer(r.get('indice'))}
    canonical={r['profile_id']:r for r in (world or {}).get('summaries',[]) if r.get('type')=='Partner / form' and integer(r.get('profile_id'))}
    out={}
    for i,r in {**orig,**mod}.items():
        # A server-provided species identity overrides the default custom assignment.
        species=canonical.get(i,{}).get('species_id',r.get('especie',1000+i if i in mod else None))
        if not integer(species) or species<0:continue
        sources=[]
        if i in mod:
            folder=r.get('carpeta');face=r.get('carita')
            if isinstance(folder,str) and isinstance(face,str):
                f=Path(face.replace('\\','/'));base=f.parent
                if any(x.casefold().replace('_','-')=='npc-remake' for x in base.parts) and f.suffix.lower()=='.png':
                    sources.append(('custom',str(Path('contenido/digimons')/folder/base),None))
        # Only the same species may fall back to an original profile, never a borrowed base model.
        if i in orig and orig[i].get('especie')==species:
            record=pack.get('sprites_campo',{}).get('por_perfil',{}).get(str(i),{})
            folder=record.get('carpeta');idle=record.get('animacion')
            if isinstance(folder,str) and integer(idle):
                sources.append(('atlas',str(Path('datos/sprites')/Path(folder.replace('\\','/')).name),idle))
        out.setdefault(species,[]).append((i,sources))
    return out


def aligned(frames, size):
    """Frames are (RGBA, left, top, seconds), offsets relative to the feet."""
    if not frames:raise ValueError('empty_animation')
    left=min([0]+[x for _,x,y,t in frames]);right=max([0]+[x+im.width for im,x,y,t in frames]);top=min([0]+[y for _,x,y,t in frames]);bottom=max([0]+[y+im.height for im,x,y,t in frames])
    # Keep anchor horizontally centered and vertically constant across frames.
    half=max(-left,right,1); width=2*half;height=max(1,bottom-top)
    if width*height>8_000_000:raise ValueError('large_frame_canvas')
    ratio=min((size-4)/width,(size-4)/height); w=max(1,round(width*ratio));h=max(1,round(height*ratio))
    out=[]
    for im,x,y,t in frames:
        canvas=Image.new('RGBA',(width,height));canvas.paste(im,(x+half,y-top))
        canvas=canvas.resize((w,h),Image.Resampling.LANCZOS)
        final=Image.new('RGBA',(size,size));final.paste(canvas,((size-w)//2,size-h-2))
        out.append((final,t))
    return out


def atlas_frames(root, folder, idle, action, direction, size):
    d=read_json(root,Path(folder)/'sprite.json');flip=direction>4;di=8-direction if flip else direction
    ident=idle if action=='Idle' else 4 if action=='Walk' else 5
    # Run falls back to Walk if the original does not declare animation 5.
    available={a.get('id'):a for a in d.get('animaciones',[]) if isinstance(a,dict)}
    if ident not in available and action=='Run':ident=4
    a=available[ident]['direcciones_0a4'][di];steps=a['pasos']
    if not 1<=len(steps)<=96:raise ValueError('step_count')
    # Historical atlas_x4 key can actually refer to a 2x HD image.
    choices=[(d.get('atlas_x4'),d.get('escala_x4')),(d.get('atlas'),1)]
    for file,scale in choices:
        if not isinstance(file,str) or not integer(scale) or not 1<=scale<=6:continue
        try:
            atlas=png(root,Path(folder)/file);frames=[]
            for s in steps:
                c=d['cuadros'][str(s['cuadro'])]; x,y,w,h=[c[k]*scale for k in ('x','y','w','h')];dx=s['dx']*scale;dy=s['dy']*scale;t=s['duracion']
                if not all(integer(k) for k in (x,y,w,h,dx,dy)) or min(x,y)<0 or min(w,h)<1 or x+w>atlas.width or y+h>atlas.height or not isinstance(t,(float,int)) or not math.isfinite(t) or not 0<t<=10:raise ValueError('invalid_frame')
                im=atlas.crop((x,y,x+w,y+h))
                if flip:im=ImageOps.mirror(im);dx=-(dx+w)
                frames.append((im,dx,dy,t))
            return aligned(frames,size),'original_hd' if scale>1 else 'original_png',bool(a.get('bucle',True))
        except (OSError,ValueError,KeyError,TypeError,IndexError):continue
    raise ValueError('atlas_unavailable')


def custom_frames(root,folder,action,direction,size):
    di=8-direction if direction>4 else direction;flip=direction>4
    base=Path(folder);prefix=PREFIX[di];pattern=re.compile(re.escape(prefix)+r'_(\d+)\.png$',re.I)
    # Prefer HD. Flat NPC folders have no explicit idle/walk separation; use
    # their first frame for Idle and the declared ordered frames for Walk/Run.
    bases=[base] + ([base.parent] if base.name.casefold()=='hd' else [])
    for b in bases:
        candidates=[(b/FOLDERS[action],False),(b,True)]
        if action=='Run':candidates.insert(1,(b/'caminar',False))
        for path,flat in candidates:
            try:
                files=sorted(((int(m.group(1)),p) for p in contained(root,path).iterdir() if (m:=pattern.fullmatch(p.name)) and p.is_file()),key=lambda x:x[0])
                if not 1<=len(files)<=64 or len({n for n,p in files})!=len(files):continue
                if flat and action=='Idle':files=files[:1]
                frames=[]
                for _,p in files:
                    im=png(root,p);bbox=im.getbbox()
                    if not bbox:raise ValueError('empty_frame')
                    # No verified custom foot offsets: alpha bounds aligned at bottom center.
                    im=im.crop(bbox)
                    if flip:im=ImageOps.mirror(im)
                    frames.append((im,-im.width//2,-im.height,{'Idle':.25,'Walk':.12,'Run':.09}[action]))
                return aligned(frames,size),'pranex_hd' if b.name.casefold()=='hd' else 'pranex_png',True
            except (OSError,ValueError,TypeError):continue
    raise ValueError('custom_frames_unavailable')


class FieldSprites:
    def __init__(self):self.context=None;self.index={};self.cache=OrderedDict();self.photos=OrderedDict();self.results={}
    def reset(self,context,world=None):
        if context==self.context:return
        self.context=context;self.cache.clear();self.photos.clear();self.results.clear();self.index={}
        if context:
            try:self.index=profile_index(Path(context[0]).resolve(),world)
            except (OSError,ValueError,TypeError,AttributeError,KeyError):pass
    def sequence(self,species,action,direction,size):
        if not self.context or action not in ACTIONS or not integer(direction) or not 0<=direction<8 or not integer(size) or not 24<=size<=160:return None
        try:species=int(species)
        except (ValueError,TypeError):return None
        key=(species,action,direction,size)
        if key in self.cache:self.cache.move_to_end(key);return self.cache[key]
        entries=self.index.get(species,[]);result=None
        if len(entries)==1:
            root=Path(self.context[0]).resolve()
            for kind,folder,idle in entries[0][1]:
                try:
                    result=custom_frames(root,folder,action,direction,size) if kind=='custom' else atlas_frames(root,folder,idle,action,direction,size)
                    break
                except (OSError,ValueError,KeyError,TypeError,IndexError,OverflowError):continue
        self.cache[key]=result;self.results[species]=result[1] if result else 'unavailable'
        while len(self.cache)>24:
            old,_=self.cache.popitem(last=False)
            for k in list(self.photos):
                if k[0]==old:self.photos.pop(k)
        return result
    def photo(self,species,action,direction,size,elapsed):
        seq=self.sequence(species,action,direction,size)
        if not seq:return None
        frames,_,loop=seq;total=sum(t for _,t in frames);elapsed=max(0,elapsed);offset=elapsed%total if loop else min(elapsed,max(0,total-1e-8));i=0
        for i,(_,duration) in enumerate(frames):
            if offset<duration:break
            offset-=duration
        key=((int(species),action,direction,size),i)
        if key not in self.photos:
            from PIL import ImageTk
            self.photos[key]=ImageTk.PhotoImage(frames[i][0])
            while len(self.photos)>128:self.photos.popitem(last=False)
        self.photos.move_to_end(key);return self.photos[key]
