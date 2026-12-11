import struct
import unittest
from devtools.audit_reader_metadata import audit_metadata, audit_files, HEADER_SIZE, MAGIC, FILES


def fixture(*, duplicate=False):
    strings = b'\0Dw3.Nucleo\0EstadoPartida\0Mapa\0Equipo\0'
    fields = b''.join(struct.pack('<IHI', strings.index(n+b'\0'), 0, 0x04000001+i)
                      for i, n in enumerate((b'Mapa', b'Equipo')))
    record = bytearray(76)
    struct.pack_into('<II', record, 0, strings.index(b'EstadoPartida'), strings.index(b'Dw3.Nucleo'))
    struct.pack_into('<i', record, 20, 0)
    struct.pack_into('<H', record, 56, 2)
    struct.pack_into('<I', record, 72, 0x02000001)
    types = bytes(record)
    if duplicate:
        struct.pack_into('<H', record, 56, 0)
        types += bytes(record)
    blocks = {2: (strings, 5), 11: (fields, 2), 19: (types, 2 if duplicate else 1)}
    result = bytearray(struct.pack('<II', MAGIC, 39))
    pos = HEADER_SIZE
    payload = bytearray()
    for i in range(31):
        data, count = blocks.get(i, (b'', 0))
        result.extend(struct.pack('<III', pos, len(data), count))
        payload.extend(data)
        pos += len(data)
    return result + payload


class OfflineMetadataAuditTests(unittest.TestCase):
    def test_selected_declarations(self):
        result = audit_metadata(fixture())
        save = result['target_declarations'][0]
        self.assertEqual(save['declaration']['selected_fields_present'], ['Mapa', 'Equipo'])
        self.assertEqual(result['field_definition_count'], 2)
        self.assertEqual(result['live_components_enabled'], [])
        self.assertIsNone(result['target_declarations'][1]['declaration'])

    def test_ambiguous_type_not_accepted(self):
        save = audit_metadata(fixture(duplicate=True))['target_declarations'][0]
        self.assertEqual(save['declaration_matches'], 2)
        self.assertIsNone(save['declaration'])

    def test_version_rejected(self):
        data = fixture()
        struct.pack_into('<I', data, 4, 38)
        with self.assertRaisesRegex(ValueError, 'unsupported_metadata_header'):
            audit_metadata(data)

    def test_truncated_section(self):
        with self.assertRaisesRegex(ValueError, 'invalid_section_range'):
            audit_metadata(fixture()[:-1])

    def test_bad_field_token(self):
        data = fixture()
        offset = struct.unpack_from('<I', data, 8+11*12)[0]
        struct.pack_into('<I', data, offset+6, 0)
        with self.assertRaisesRegex(ValueError, 'invalid_field_token'):
            audit_metadata(data)

    def test_bad_field_ownership(self):
        data = fixture()
        offset = struct.unpack_from('<I', data, 8+19*12)[0]
        struct.pack_into('<H', data, offset+56, 1)
        with self.assertRaisesRegex(ValueError, 'field_ownership_incomplete'):
            audit_metadata(data)

    def test_bad_string_reference(self):
        data = fixture()
        offset = struct.unpack_from('<I', data, 8+11*12)[0]
        struct.pack_into('<I', data, offset, 2)
        with self.assertRaisesRegex(ValueError, 'invalid_name_reference'):
            audit_metadata(data)

    def test_digest_bound_to_all_three_files(self):
        files = dict(zip(FILES, (b'exe', b'dll', fixture())))
        first = audit_files(files)
        files[FILES[0]] = b'other exe'
        self.assertNotEqual(first['build_fingerprint'], audit_files(files)['build_fingerprint'])
