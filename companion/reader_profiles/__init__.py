"""Production build registry. Experimental fixtures never enter selection."""
from .historical import HISTORICAL
from .pranexworld_027 import PRANEXWORLD_027
from .schema import BuildProfile, Capability, COMPONENTS, Status

PROFILES = (HISTORICAL, PRANEXWORLD_027)
UNKNOWN = BuildProfile('unrecognized', None, 'No matching build evidence',
                       tuple(Capability(c, Status.UNSUPPORTED, 'Unknown layout', 'Establish build identity')
                             for c in COMPONENTS))


def select(build, assembly, metadata, metadata_version=None):
    for profile in PROFILES:
        identity = profile.identity
        if profile.experimental or identity is None or (profile.legacy_native and profile not in (HISTORICAL, PRANEXWORLD_027)):
            continue
        if (build, assembly, metadata) != (identity.build, identity.assembly, identity.metadata):
            continue
        if identity.metadata_version is None or metadata_version == identity.metadata_version:
            return profile
    return UNKNOWN


def for_memory(mem):
    return getattr(mem, 'reader_profile', HISTORICAL)
