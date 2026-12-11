"""Offline declaration audit for the observed IL2CPP v39 encoding.

No game execution, live process access, native offsets or capability activation.
Only the first Reader group's selected declaration names are exported.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import struct
import zipfile

MAGIC = 0xFAB11BAF
VERSION = 39
SECTION_COUNT = 31
HEADER_SIZE = 8 + SECTION_COUNT * 12
TYPE_SIZE = 76
FIELD_SIZE = 10
FILES = ('PranexWorld-DW3.exe', 'GameAssembly.dll', 'global-metadata.dat')
TARGETS = {
    ('Dw3.Nucleo', 'EstadoPartida'): ('Mapa', 'Equipo'),
    ('', 'PosicionMapa'): ('Id', 'X', 'Z', 'Dir'),
    ('Dw3.Campo', 'CampoRaiz'): ('MapaId', '<Partida>k__BackingField', '<Mapa>k__BackingField', '_mapa', '_jugador'),
    ('Dw3.Campo', 'MapaCampo'): ('Ancho', 'Alto'),
    ('Dw3.Campo', 'ActorCampo'): ('Id', 'ActorId', 'X', 'Z', 'Dir'),
    ('Dw3.Pelea', 'DigimonPartida'): ('Indice', 'Especie', 'Nombre', 'Nivel', 'Exp', 'Hp', 'HpMax', 'Mp', 'MpMax'),
}


def audit_metadata(data: bytes) -> dict:
    if len(data) < HEADER_SIZE or struct.unpack_from('<II', data) != (MAGIC, VERSION):
        raise ValueError('unsupported_metadata_header')
    sections = [struct.unpack_from('<III', data, 8 + 12*i) for i in range(SECTION_COUNT)]
    if sections[0][0] != HEADER_SIZE:
        raise ValueError('unsupported_header_variant')
    end = HEADER_SIZE
    for offset, size, count in sections:
        if offset < end or offset + size > len(data) or (size == 0) != (count == 0):
            raise ValueError('invalid_section_range')
        end = offset + size
    if end != len(data):
        raise ValueError('unexpected_metadata_tail')
    string_offset, string_size, _ = sections[2]
    field_offset, field_size, field_count = sections[11]
    type_offset, type_size, type_count = sections[19]
    if (not string_size or not field_count or not type_count or
        field_size != field_count*FIELD_SIZE or type_size != type_count*TYPE_SIZE or
        sections[18][1] != sections[18][2]*6):
        raise ValueError('unsupported_record_encoding')

    def name(index: int) -> str:
        if not 0 <= index < string_size or (index and data[string_offset+index-1] != 0):
            raise ValueError('invalid_name_reference')
        start = string_offset + index
        stop = data.find(b'\0', start, string_offset+string_size)
        if stop < 0:
            raise ValueError('unterminated_name')
        return data[start:stop].decode('utf-8')

    field_names = []
    for i in range(field_count):
        p = field_offset + FIELD_SIZE*i
        idx, _, token = struct.unpack_from('<IHI', data, p)
        if token >> 24 != 4:
            raise ValueError('invalid_field_token')
        field_names.append(name(idx))

    matches = {key: [] for key in TARGETS}
    ranges = []
    for i in range(type_count):
        p = type_offset + TYPE_SIZE*i
        name_idx, namespace_idx = struct.unpack_from('<II', data, p)
        key = (name(namespace_idx), name(name_idx))
        first = struct.unpack_from('<i', data, p+20)[0]
        count = struct.unpack_from('<H', data, p+56)[0]
        if struct.unpack_from('<I', data, p+72)[0] >> 24 != 2:
            raise ValueError('invalid_type_token')
        if count:
            if first < 0 or first + count > field_count:
                raise ValueError('invalid_field_range')
            ranges.append((first, first+count))
        if key in matches:
            names = field_names[first:first+count] if count else []
            matches[key].append({
                'namespace': key[0], 'name': key[1], 'declared_field_count': count,
                'selected_fields_present': [v for v in TARGETS[key] if v in names],
                'selected_fields_missing': [v for v in TARGETS[key] if v not in names],
            })
    cursor = 0
    for first, last in sorted(ranges):
        if first != cursor:
            raise ValueError('field_ownership_not_partitioned')
        cursor = last
    if cursor != field_count:
        raise ValueError('field_ownership_incomplete')
    targets = []
    for key, rows in matches.items():
        targets.append({'namespace': key[0], 'name': key[1], 'declaration_matches': len(rows),
                        'declaration': rows[0] if len(rows) == 1 else None})
    return {
        'metadata_version': VERSION, 'section_count': SECTION_COUNT,
        'type_definition_count': type_count, 'field_definition_count': field_count,
        'type_field_ownership_partition_verified': True,
        'target_declarations': targets,
        'scope': 'offline declarations only; no field types, native offsets, active object links or live values verified',
        'live_components_enabled': [],
    }


def audit_files(files: dict[str, bytes]) -> dict:
    composite = hashlib.sha256()
    hashes = {}
    for name in FILES:
        data = files[name]
        composite.update(name.encode())
        composite.update(data)
        hashes[name] = {'sha256': hashlib.sha256(data).hexdigest(), 'bytes': len(data)}
    return {'schema': 1, 'build_fingerprint': composite.hexdigest(), 'files': hashes,
            'metadata': audit_metadata(files['global-metadata.dat'])}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument('--archive', type=Path)
    source.add_argument('--client-dir', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if args.archive:
        with zipfile.ZipFile(args.archive) as z:
            files = {}
            for name in FILES:
                info = [x for x in z.infolist() if x.filename == name]
                if len(info) != 1 or info[0].file_size > 128*1024*1024:
                    raise ValueError('missing_ambiguous_or_oversized_file: '+name)
                files[name] = z.read(info[0])
    else:
        paths = {name: args.client_dir / name for name in FILES}
        paths['global-metadata.dat'] = args.client_dir / 'PranexWorld-DW3_Data/il2cpp_data/Metadata/global-metadata.dat'
        files = {}
        for name, path in paths.items():
            if path.stat().st_size > 128*1024*1024:
                raise ValueError('oversized_file: '+name)
            files[name] = path.read_bytes()
    report = audit_files(files)
    args.output.write_text(json.dumps(report, indent=2, ensure_ascii=False)+'\n', encoding='utf-8')
    print(args.output)


if __name__ == '__main__':
    main()
