"""Read-only local sprite previews. Never infer identity from a similar filename."""
import json, struct, tkinter as tk, os, re
from pathlib import Path, PurePosixPath
from collections import OrderedDict, defaultdict, Counter
from .knowledge import model_key
from .sprite_database import SpriteDatabase
from . import native, digi_api

NATIVE_EXT=('.png','.gif','.ppm','.pgm')
OPTIONAL_EXT=('.jpg','.jpeg','.bmp','.webp','.tga','.dds','.tif','.tiff')
IMAGE_EXT=NATIVE_EXT+OPTIONAL_EXT


def contained(root, relative):
    p=PurePosixPath(str(relative).replace('\\','/'))
    if p.is_absolute() or '..' in p.parts or any(':' in v for v in p.parts):return None
    root=Path(root).resolve(); result=(root/Path(*p.parts)).resolve()
    return result if result.is_relative_to(root) else None


def image_dimensions(path):
    if not path.is_file() or path.stat().st_size>16*1024**2:return None
    with path.open('rb') as f:header=f.read(4096)
    ext=path.suffix.lower()
    if ext=='.png' and len(header)>=24 and header[:8]==b'\x89PNG\r\n\x1a\n' and header[12:16]==b'IHDR':
        w,h=struct.unpack('>II',header[16:24])
    elif ext=='.gif' and len(header)>=10 and header[:6] in (b'GIF87a',b'GIF89a'):
        w,h=struct.unpack('<HH',header[6:10])
    elif ext in ('.ppm','.pgm'):
        cleaned=re.sub(rb'#[^\r\n]*',b' ',header); parts=cleaned.split(None,4)
        if len(parts)<4 or parts[0] not in (b'P5',b'P6'):return None
        w,h=map(int,parts[1:3])
    elif ext in OPTIONAL_EXT:
        try:from PIL import Image
        except ImportError:return None
        with Image.open(path) as im:w,h=im.size
    else:return None
    return (w,h) if 0<w<=4096 and 0<h<=4096 and w*h<=8_000_000 else None


def frame_spec(root, ref, details=None):
    """Existing manifest schema, explicit sheet and frame coordinates."""
    def fail(reason):
        if details is not None:details['status']=reason
        return None
    if not isinstance(ref,dict):return fail('missing_manifest_reference')
    src=ref.get('source_file','')
    if not isinstance(src,str) or not src.startswith('root/'):return fail('invalid_manifest_path')
    manifest=contained(root,src[5:]); model=ref.get('model_key')
    if not manifest or not model or model_key(manifest.name)!=model or not manifest.is_file() or manifest.stat().st_size>2*1024**2:return fail('manifest_missing_or_invalid')
    obj=json.loads(manifest.read_text(encoding='utf-8-sig'))
    if not isinstance(obj,dict):return fail('unsupported_manifest')
    sheet=obj.get('sheet'); frames=obj.get('frames')
    if not isinstance(sheet,str) or model_key(sheet)!=model or sheet!=ref.get('sheet') or not isinstance(frames,list) or not frames:return fail('unsupported_manifest')
    path=contained(manifest.parent,sheet)
    if not path or not path.is_file():return fail('sheet_missing')
    if path.suffix.lower() not in IMAGE_EXT:return fail('unsupported_image_format')
    dims=image_dimensions(path)
    if not dims:return fail('image_invalid_or_decoder_missing')
    width,height=dims
    row=frames[0]
    if not isinstance(row,dict):return fail('unsupported_frame')
    x,y,w,h=(row.get(k) for k in ('x','y','w','h'))
    if not all(type(v) is int for v in (x,y,w,h)) or not (0<=x and 0<=y and 0<w<=512 and 0<h<=512 and x+w<=width and y+h<=height):return fail('invalid_frame_bounds')
    return path,(x,y,w,h)


def asset_id(value):
    if not isinstance(value,str):return None
    stem=PurePosixPath(value.replace('\\','/')).stem
    return stem.casefold() if re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{1,100}',stem) else None


def atlas_aliases(path, obj):
    """Only exact manifest directory and declared archivo codes, never abbreviated names."""
    folder=PurePosixPath(path).parent.name
    return {v for v in (asset_id(folder),asset_id(obj.get('archivo'))) if v}


def atlas_spec(root, relative, details=None):
    def fail(reason):
        if details is not None:details['status']=reason
        return None
    if not isinstance(relative,str) or not re.fullmatch(r'root/datos/sprites/[^/]+/sprite\.json',relative,re.I):return fail('invalid_atlas_path')
    manifest=contained(root,relative[5:])
    if not manifest or not manifest.is_file() or manifest.stat().st_size>2*1024**2:return fail('atlas_manifest_missing')
    obj=json.loads(manifest.read_text(encoding='utf-8-sig'))
    if not isinstance(obj,dict):return fail('unsupported_atlas')
    frames=obj.get('cuadros');sheet=obj.get('atlas')
    if not isinstance(sheet,str) or not isinstance(frames,dict) or not frames:return fail('unsupported_atlas')
    path=contained(manifest.parent,sheet)
    if not path or not path.is_file() or not path.is_relative_to(Path(root).resolve()):return fail('atlas_sheet_missing')
    if path.suffix.lower() not in IMAGE_EXT:return fail('unsupported_image_format')
    dims=image_dimensions(path)
    if not dims:return fail('image_invalid_or_decoder_missing')
    # First declared frame, static preview only. No HD multiplier or CLUT guessing.
    row=next(iter(frames.values()))
    if not isinstance(row,dict):return fail('unsupported_atlas_frame')
    x,y,w,h=(row.get(k) for k in ('x','y','w','h'))
    if not all(type(v) is int for v in (x,y,w,h)) or not (0<=x and 0<=y and 0<w<=512 and 0<h<=512 and x+w<=dims[0] and y+h<=dims[1]):return fail('invalid_atlas_bounds')
    return path,(x,y,w,h)


def atlas_reference(value):
    if not isinstance(value,str):return None
    path=PurePosixPath(value.replace('\\','/'))
    if path.name.casefold()=='sprite.json' or path.name.casefold()=='atlas.png':return asset_id(path.parent.name)
    return asset_id(value)


def standalone(root, model):
    """Explicitly user-supplied single image, exact model ID only."""
    if not root or not model:return None
    base=Path(root)
    if not base.is_dir():return None
    paths=[]
    for i,p in enumerate(base.iterdir()):
        if i>=10000:return None
        if p.stem.casefold()==model and p.suffix.lower() in IMAGE_EXT:
            q=contained(base,p.name)
            if q and q.is_file():paths.append(q)
    return paths[0] if len(paths)==1 else None


def portrait(root, folder, path):
    """Explicit custom portrait field; no basename search or fuzzy match."""
    if not isinstance(path,str) or Path(path).suffix.lower() not in IMAGE_EXT:return None
    bases=[Path(root),Path(root)/'contenido/digimons']
    if isinstance(folder,str) and folder:
        for b in list(bases):
            c=contained(b,folder)
            if c:bases.append(c)
    hits=set()
    for b in bases:
        c=contained(b,path)
        if c and c.is_file() and c.is_relative_to(Path(root).resolve()):hits.add(c)
    return next(iter(hits)) if len(hits)==1 else None


class Sprites:
    def __init__(self,master,db):
        self.master=master;self.db=db;self.context=None;self.index={};self.images=OrderedDict();self.last_status='no_sample';self.counts={};self.reasons=Counter();self.atlases={};self.missing_assets=Counter();self.registry=SpriteDatabase(db.path.parent);self.manual={};self.force_rebuild=False;self.external={};self.portrait_images=OrderedDict()
    def invalidate(self,rebuild=False):
        self.images.clear();self.portrait_images.clear();self.context=None;self.force_rebuild=self.force_rebuild or rebuild
    def sync(self,root, fingerprint, extra=''):
        ctx=(str(root),fingerprint,str(extra))
        if ctx==self.context:return
        self.context=None;self.images.clear();self.portrait_images.clear();self.index={};self.counts={};self.atlases={};self.missing_assets.clear()
        if not root or not fingerprint:self.context=ctx;return
        self.manual=self.registry.overrides();self.external=digi_api.manifest(self.registry.path.parent)
        disk_context=(*ctx,native.VERSION)
        cached=None if self.force_rebuild else self.registry.load(disk_context)
        self.force_rebuild=False
        if cached is not None:
            self.index,self.atlases,self.counts=cached;self.registry.sync_external(self.external);self.context=ctx;return
        names=defaultdict(set)
        with self.db.connect() as c:
            entries=c.execute("SELECT kind,id,payload FROM entities WHERE kind IN ('digimon','enemy')").fetchall()
            translations=c.execute("SELECT kind,id,value FROM translations WHERE field='name' AND kind IN ('digimon','enemy')").fetchall()
            atlas_rows=c.execute("SELECT path,payload FROM files WHERE path LIKE 'root/datos/sprites/%/sprite.json'").fetchall()
        atlas_keys=defaultdict(set)
        for path,payload in atlas_rows:
            if not re.fullmatch(r'root/datos/sprites/[^/]+/sprite\.json',path,re.I):continue
            obj=json.loads(payload)
            if not isinstance(obj,dict) or not isinstance(obj.get('cuadros'),dict):continue
            for alias in atlas_aliases(path,obj):atlas_keys[alias].add(path)
        self.atlases={k:next(iter(v)) if len(v)==1 else None for k,v in atlas_keys.items()}
        rows={}
        for kind,key,payload in entries:
            row=json.loads(payload)
            if row.get('superseded_by') or not isinstance(row.get('raw'),dict):continue
            rows[kind,key]=row
            raw=row['raw'];details=row.get('enemy_details',{})
            for name in (raw.get('nombre'),raw.get('name'),details.get('source_name')):
                if isinstance(name,str) and name.strip():names[kind,name.strip().casefold()].add(key)
        for kind,key,value in translations:
            if (kind,key) in rows and isinstance(value,str) and value.strip():names[kind,value.strip().casefold()].add(key)
        models={}
        for key,row in rows.items():
            raw=row['raw'];h=row.get('handbook',{});ref=h.get('sprite_reference');model=asset_id(raw.get('modelo_propio') or raw.get('modelo'))
            link=h.get('model_profile_reference',{})
            if key[0]=='enemy' and not model and link.get('status')=='unique_candidate':
                profile=rows.get(('digimon',link.get('definition')),{}).get('raw',{})
                model=asset_id(profile.get('modelo_propio') or profile.get('modelo'))
                if not raw.get('carita') and profile.get('carita'):raw={**raw,'carita':profile['carita'],'carpeta':profile.get('carpeta','')}
                if not raw.get('sprite_entrega') and profile.get('sprite_entrega'):raw={**raw,'sprite_entrega':profile['sprite_entrega']}
            if not model and isinstance(ref,str):model=model_key(PurePosixPath(ref).name)
            # Custom portrait references are explicit asset paths, not names guessed from species.
            carita=raw.get('carita');folder=raw.get('carpeta');delivery=raw.get('sprite_entrega');delivery=delivery if isinstance(delivery,str) else ''
            models[key]=(ref if isinstance(ref,str) else None,model,folder if isinstance(folder,str) else '',carita if isinstance(carita,str) else '',delivery)
        for k,ids in names.items():
            refs={models[k[0],key] for key in ids}
            if len(refs)==1:self.index[k]=next(iter(refs))
            else:self.index[k]=None
        self.counts={'named_identities':len(self.index),'ambiguous_names':sum(v is None for v in self.index.values()),'linked_manifests':sum(bool(v and v[0]) for v in self.index.values()),'explicit_models':sum(bool(v and v[1]) for v in self.index.values()),'explicit_portraits':sum(bool(v and v[3]) for v in self.index.values())}
        self.counts.update(atlas_manifests=len(atlas_rows),atlas_aliases=len(self.atlases),ambiguous_atlas_aliases=sum(v is None for v in self.atlases.values()),atlas_profile_links=sum(bool(v and (self.atlases.get(atlas_reference(v[4])) or self.atlases.get(v[1]))) for v in self.index.values()))
        self.registry.save(disk_context,self.index,self.atlases,self.counts)
        self.registry.sync_external(self.external)
        self.context=ctx
    def model_choices(self):
        names=defaultdict(set)
        for (kind,name),entry in self.index.items():
            if entry and entry[1]:names[entry[1]].add(name)
        return {model:', '.join(sorted(values)[:4]) for model,values in sorted(names.items())}
    def atlas_choices(self):
        return sorted({v for v in self.atlases.values() if v})
    def ordered_atlases(self,model):
        # Shared code fragments only sort the chooser; they never create a link.
        def tail(code):
            m=re.fullmatch(r'[a-z]+[0-9]+([a-z][a-z0-9]*)',code or '')
            return m[1] if m else None
        suffix=tail(model);suggested=set()
        if suffix:
            for alias,path in self.atlases.items():
                if path and tail(alias)==suffix:suggested.add(path)
        return sorted(self.atlas_choices(),key=lambda p:(p not in suggested,p))
    def assign(self,root,model,manifest):
        if model not in self.model_choices():raise ValueError('unknown model')
        if manifest is not None and (manifest not in self.atlas_choices() or not atlas_spec(root,manifest)):raise ValueError('invalid atlas')
        self.registry.set_override(model,manifest);self.manual=self.registry.overrides();self.images.clear()
    def preview(self,root,manifest,size=128):
        if manifest not in self.atlas_choices():return None
        try:
            spec=atlas_spec(root,manifest)
            return self.render_image(*spec,size) if spec else None
        except (OSError,ValueError,TypeError,AttributeError,ImportError,tk.TclError):return None
    def render_image(self,path,frame,size):
        x,y,w,h=frame
        if path.suffix.lower() in NATIVE_EXT:sheet=tk.PhotoImage(master=self.master,file=str(path))
        else:
            from PIL import Image,ImageTk
            with Image.open(path) as im:
                crop=im.crop((x,y,x+w,y+h)).convert('RGBA');crop.thumbnail((size,size),Image.Resampling.NEAREST);return ImageTk.PhotoImage(crop,master=self.master)
        crop=tk.PhotoImage(master=self.master,width=w,height=h)
        crop.tk.call(str(crop),'copy',str(sheet),'-from',x,y,x+w,y+h,'-to',0,0)
        factor=max(1,(max(w,h)+size-1)//size)
        if factor>1:crop=crop.subsample(factor,factor)
        elif max(w,h)*2<=size:
            factor=max(1,size//max(w,h));crop=crop.zoom(factor,factor)
        return crop
    def image(self,root, fingerprint, kind, name, size, extra='', *, expected_model=None):
        identity=None;model=None
        def fail(reason):
            self.last_status=reason;self.reasons[reason]+=1
            if identity:self.registry.record(identity,model,reason)
            return None
        try:
            self.sync(root,fingerprint,extra)
            identity=(kind,name.strip().casefold())
            entry=self.index.get(identity)
            if expected_model is not None:
                reported=asset_id(expected_model)
                if not reported:return fail('reported_model_invalid')
                if not entry or entry[1]!=reported:
                    # No fuzzy name or model fallback. A unique exact atlas alias is independent evidence.
                    model=reported;manifest=self.atlases.get(model)
                    if not manifest:return fail('reported_model_mismatch')
                    key=('reported_model',model,manifest,size)
                    if key not in self.images:
                        spec=atlas_spec(root,manifest)
                        if not spec:return fail('reported_model_atlas_invalid')
                        self.images[key]=self.render_image(*spec,size)
                        while len(self.images)>96:self.images.popitem(last=False)
                    self.images.move_to_end(key);self.last_status='loaded';return self.images[key]
            if identity not in self.index:return fail('identity_not_mapped')
            if entry is None:return fail('identity_ambiguous')
            ref,model,folder,carita,delivery=entry;manual=self.manual.get(model)
            key=(entry,manual,size)
            if key in self.images:
                self.images.move_to_end(key);self.last_status='loaded';return self.images[key]
            detail={};source=None;spec=None
            if manual:
                # Explicit user choice has priority. Invalid overrides are not silently replaced.
                if manual not in self.atlas_choices():return fail('manual_atlas_missing')
                spec=atlas_spec(root,manual,detail);source='manual_atlas'
                if not spec:return fail(detail.get('status','manual_atlas_invalid'))
            if not spec and ref:
                spec=frame_spec(root,self.db.entity('sprite_reference',ref),detail);source='manifest'
            if not spec:
                path=standalone(extra,model);source='extra_image' if path else 'portrait'
                if not path:path=portrait(root,folder,carita)
                if not path and delivery and Path(delivery).name.casefold()!='atlas.png':path=portrait(root,folder,delivery)
                if path:
                    dims=image_dimensions(path)
                    if not dims:return fail('image_invalid_or_decoder_missing')
                    spec=(path,(0,0,*dims))
                else:
                    alias=atlas_reference(delivery) if delivery else model
                    if alias in self.atlases:
                        if not self.atlases[alias]:return fail('atlas_identity_ambiguous')
                        spec=atlas_spec(root,self.atlases[alias],detail);source='atlas'
                    if not spec:
                        if alias and len(self.missing_assets)<128:self.missing_assets[alias]+=1
                        return fail(detail.get('status','model_without_manifest' if model else 'portrait_missing' if carita else 'no_sprite_reference'))
            path,frame=spec;img=self.render_image(path,frame,size)
            self.images[key]=img
            while len(self.images)>96:self.images.popitem(last=False)
            base=Path(extra if source=='extra_image' else root).resolve()
            self.registry.record(identity,model,'loaded',source,path.resolve().relative_to(base).as_posix(),frame)
            self.last_status='loaded';return img
        except (OSError,ValueError,TypeError,AttributeError,ImportError,tk.TclError):return fail('image_read_failed')

    def digipedia_image(self, root, fingerprint, name, size=128, extra=''):
        """External portraits are available ONLY to the encyclopedia, never image().
        A local manifest link must still match the current game catalog identity.
        No network I/O; no changes to live resolution status or live image cache.
        """
        if not root or not fingerprint or not isinstance(name,str):return None
        try:
            self.sync(root,fingerprint,extra)
            identity=('digimon',name.strip().casefold());entry=self.index.get(identity);row=self.external.get(identity)
            if entry is None or not row or row.get('entry')!=list(entry):return None
            path=digi_api.portrait_path(self.registry.path.parent,row)
            if not path:return None
            st=path.stat();key=(row['file'],st.st_size,st.st_mtime_ns,size)
            if key in self.portrait_images:
                self.portrait_images.move_to_end(key);return self.portrait_images[key]
            if not digi_api.valid_png(path):return None
            from PIL import Image,ImageTk
            with Image.open(path) as im:
                crop=im.convert('RGBA');crop.thumbnail((size,size),Image.Resampling.LANCZOS)
                img=ImageTk.PhotoImage(crop,master=self.master)
            self.portrait_images[key]=img
            while len(self.portrait_images)>64:self.portrait_images.popitem(last=False)
            return img
        except (OSError,ValueError,TypeError,AttributeError,ImportError,tk.TclError):return None


def asset_report(root, db, sprites, team_status, enemy_status, extra_configured):
    """Bounded metadata-only inventory. No absolute paths, images, or nicknames."""
    out=dict(missing_asset_codes=dict(getattr(sprites,"missing_assets",{})),team_status=team_status,enemy_status=enemy_status,extra_folder_configured=extra_configured,index=sprites.counts,reasons=dict(sprites.reasons),directories={},atlas_examples=[])
    registry=getattr(sprites,'registry',None)
    if registry:
        out['external_portraits']={'linked_names':len(sprites.external),'unique_images':len({r['file'] for r in sprites.external.values()}),'source':'Digi-API','usage':'digipedia_only'}
        try:
            report=registry.path.parent/'digi_api_import_report.json'
            if report.stat().st_size<=256*1024:
                data=json.loads(report.read_text(encoding='utf-8'))
                if isinstance(data,dict) and data.get('schema')==1:out['digi_api_last_import']=data
        except (OSError,ValueError,TypeError):pass
        valid_atlases=set(sprites.atlas_choices())
        links={k:v for k,v in sorted(sprites.manual.items()) if asset_id(k)==k and v in valid_atlases}
        out['sprite_database']={'status':registry.status,'manual_assignments':len(sprites.manual),'available_atlases':len(valid_atlases),'manual_links':dict(list(links.items())[:256]),'manual_links_truncated':len(links)>256}

    if not root:return out
    for rel in ('datos/sprites','datos/pelea','contenido/digimons'):
        base=contained(root,rel);counts=Counter();examples={};scanned=0;truncated=False
        if base and base.is_dir():
            for folder,dirs,files in os.walk(base,followlinks=False):
                dirs[:]=[d for d in dirs if d.casefold() not in {'logs','log','saves','save','profiles','userdata','user_data','cache','temp','tmp'} and not (Path(folder)/d).is_symlink() and (Path(folder)/d).resolve().parent==Path(folder).resolve()]
                for name in files:
                    scanned+=1
                    if scanned>12000:truncated=True;break
                    p=Path(folder)/name
                    if p.is_symlink() or not p.resolve().is_relative_to(base):continue
                    ext=p.suffix.lower() or '(none)';counts[ext]+=1
                    if ext in IMAGE_EXT+('.json','.tim','.bin','.dds','.ktx','.ktx2','.glb','.gltf','.fbx','.tmd') and len(examples.setdefault(ext,[]))<3:examples[ext].append(rel+'/'+p.relative_to(base).as_posix())
                if truncated:break
        out['directories'][rel]=dict(exists=bool(base and base.is_dir()),extensions=dict(counts),examples=examples,truncated=truncated)
    # Read a few existing static manifest rows, recording frame layout only, not full source contents.
    with db.connect() as c:
        for path,payload in c.execute("SELECT path,payload FROM files WHERE path LIKE 'root/datos/sprites/%/sprite.json' ORDER BY CASE WHEN path LIKE '%/P006%' THEN 0 WHEN path LIKE '%/P009%' THEN 1 WHEN path LIKE '%/P003%' THEN 2 WHEN path LIKE '%/P007%' THEN 3 ELSE 4 END,path LIMIT 12"):
            obj=json.loads(payload)
            if not isinstance(obj,dict):continue
            row={'file':path}
            for k in ('atlas','atlas_x4','archivo'):
                v=obj.get(k)
                if isinstance(v,str) and len(v)<=180 and contained(root,v):row[k]=v
                elif v is not None:row[k+'_type']=type(v).__name__
            v=obj.get('cuadros');first=next(iter(v.values()),None) if isinstance(v,dict) else v[0] if isinstance(v,list) and v else None
            row['cuadros_type']=type(v).__name__;row['frame_type']=type(first).__name__
            if isinstance(first,dict):row['frame_fields']={str(k)[:60]:val if type(val) is int else type(val).__name__ for k,val in list(first.items())[:25]}
            elif isinstance(first,list):row['frame_fields']=[x if type(x) is int else type(x).__name__ for x in first[:20]]
            out['atlas_examples'].append(row)
    return out
