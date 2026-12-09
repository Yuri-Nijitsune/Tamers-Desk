"""Compatibility evidence for the configured installation's static catalogs."""
import re

MANIFESTS = ('kit.json', 'datos/preparacion.json')
CATALOG = re.compile(r'datos/contenido-servidor/contenido-v([1-9][0-9]*)\.json')
FINGERPRINT = re.compile(r'[0-9a-f]{16}', re.I)


def relevant(path):
    return path in MANIFESTS or bool(CATALOG.fullmatch(path))


def fingerprints(values):
    if not values:
        return 'missing', None
    valid = {v.lower() for v in values if isinstance(v, str) and FINGERPRINT.fullmatch(v)}
    if len(valid) > 1:
        return 'conflicting', None
    if any(not isinstance(v, str) or not FINGERPRINT.fullmatch(v) for v in values):
        return 'unknown', None
    return 'verified', next(iter(valid))


def select(sources):
    kit = sources.get(MANIFESTS[0])
    prep = sources.get(MANIFESTS[1])
    values = []
    for manifest, fields in ((kit, ('datos_version',)),
                             (prep, ('datos_version', 'datos_version_esencial'))):
        if isinstance(manifest, dict):
            values.extend(manifest[k] for k in fields if k in manifest)
    if any(p in sources and not isinstance(sources[p], dict) for p in MANIFESTS):
        values.append(None)
    state, fingerprint = fingerprints(values)
    candidates = []
    selected = None
    modules = {}
    for path in sorted(sources):
        match = CATALOG.fullmatch(path)
        if not match:
            continue
        version = int(match[1])
        doc = sources[path]
        content = doc.get('contenido') if isinstance(doc, dict) else None
        tables = content.get('modulos') if isinstance(content, dict) else None
        supported = (
            type(doc.get('contenido_version')) is int and doc['contenido_version'] == version
            and type(content.get('esquema')) is int and content['esquema'] == 1
            and isinstance(tables, dict) and all(isinstance(t, dict)
                and isinstance(t.get('registros'), list)
                and all(isinstance(r, dict) for r in t['registros']) for t in tables.values())
        ) if isinstance(doc, dict) and isinstance(content, dict) else False
        status, resource_fp = 'unknown', None
        if supported:
            resources = tables.get('recursos', {}).get('registros', [])
            status, resource_fp = fingerprints([r.get('datos_version') for r in resources])
        compatibility = 'unknown'
        if fingerprint is not None and resource_fp is not None:
            compatibility = 'verified' if fingerprint == resource_fp else 'incompatible'
        candidate = dict(path=path, version=version, fingerprint=resource_fp,
                         fingerprint_status=status, compatibility=compatibility, supported=supported)
        candidates.append(candidate)
        if compatibility == 'verified' and (selected is None or version > selected['version']):
            selected, modules = candidate, tables
    compatibility = ('verified' if selected else 'missing' if not candidates else
                     'incompatible' if all(c['compatibility'] == 'incompatible' for c in candidates)
                     else 'unknown')
    version = kit.get('version') if isinstance(kit, dict) else None
    if not isinstance(version, str) or not re.fullmatch(r'[0-9][0-9A-Za-z.+-]{0,47}', version):
        version = None
    return dict(installation_version=version, installation_fingerprint=fingerprint,
                fingerprint_status=state, catalog_version=selected['version'] if selected else None,
                catalog_path=selected['path'] if selected else None, compatibility=compatibility,
                fallback='missing_catalog_tables' if selected else 'local_and_original_only',
                signature_verified=False, server_authority_verified=False,
                candidates=sorted(candidates, key=lambda c: c['version'])), modules
