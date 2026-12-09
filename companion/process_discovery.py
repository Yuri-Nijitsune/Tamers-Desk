"""Windows process discovery using executable metadata and limited query access."""
import ctypes as C
from ctypes import wintypes as W
import os
from pathlib import Path


CLIENTS = frozenset(('pranexworld-dw3.exe', 'pranexworld dw3.exe'))
LAUNCHERS = frozenset(('pranexworld dw3 launcher.exe', 'pranexworld-dw3 launcher.exe'))
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
ERROR_NO_MORE_FILES = 18


class ProcessEntry(C.Structure):
    _fields_ = [
        ('dwSize', W.DWORD), ('cntUsage', W.DWORD), ('th32ProcessID', W.DWORD),
        ('th32DefaultHeapID', C.c_size_t), ('th32ModuleID', W.DWORD), ('cntThreads', W.DWORD),
        ('th32ParentProcessID', W.DWORD), ('pcPriClassBase', W.LONG), ('dwFlags', W.DWORD),
        ('szExeFile', W.WCHAR * 260),
    ]


def kernel():
    return C.WinDLL('kernel32', use_last_error=True)


def bind(dll, name, args, result):
    function = getattr(dll, name)
    function.argtypes, function.restype = args, result
    return function


def enumerate_images():
    dll = kernel()
    snapshot = bind(dll, 'CreateToolhelp32Snapshot', [W.DWORD, W.DWORD], W.HANDLE)(2, 0)
    if snapshot == C.c_void_p(-1).value:
        raise C.WinError(C.get_last_error())
    try:
        entry = ProcessEntry()
        entry.dwSize = C.sizeof(entry)
        first = bind(dll, 'Process32FirstW', [W.HANDLE, C.POINTER(ProcessEntry)], W.BOOL)
        next_entry = bind(dll, 'Process32NextW', [W.HANDLE, C.POINTER(ProcessEntry)], W.BOOL)
        found = first(snapshot, C.byref(entry))
        rows = []
        while found:
            rows.append((int(entry.th32ProcessID), entry.szExeFile))
            found = next_entry(snapshot, C.byref(entry))
        error = C.get_last_error()
        if error != ERROR_NO_MORE_FILES:
            raise C.WinError(error)
        return rows
    finally:
        bind(dll, 'CloseHandle', [W.HANDLE], W.BOOL)(snapshot)


def session_id(dll, pid):
    result = W.DWORD()
    identify = bind(dll, 'ProcessIdToSessionId', [W.DWORD, C.POINTER(W.DWORD)], W.BOOL)
    return int(result.value) if identify(pid, C.byref(result)) else None


def creation_time(dll, handle):
    times = bind(dll, 'GetProcessTimes', [W.HANDLE] + [C.POINTER(W.FILETIME)] * 4, W.BOOL)
    created, exited, kernel_time, user_time = (W.FILETIME() for _ in range(4))
    if not times(handle, C.byref(created), C.byref(exited), C.byref(kernel_time), C.byref(user_time)):
        return None
    return (int(created.dwHighDateTime) << 32) | int(created.dwLowDateTime)


def inspect_image(pid):
    dll = kernel()
    handle = bind(dll, 'OpenProcess', [W.DWORD, W.BOOL, W.DWORD], W.HANDLE)(
        PROCESS_QUERY_LIMITED_INFORMATION, False, pid
    )
    if not handle:
        error = C.get_last_error()
        reason = {5: 'access_denied', 87: 'stale_pid', 1168: 'stale_pid'}.get(error, 'identity_unavailable')
        return {'reason': reason, 'winerror': error, 'session_id': session_id(dll, pid)}
    try:
        buf = C.create_unicode_buffer(32768)
        length = W.DWORD(len(buf))
        path_for = bind(dll, 'QueryFullProcessImageNameW', [W.HANDLE, W.DWORD, W.LPWSTR, C.POINTER(W.DWORD)], W.BOOL)
        if not path_for(handle, 0, buf, C.byref(length)):
            error = C.get_last_error()
            return {'reason': 'access_denied' if error == 5 else 'identity_unavailable',
                    'winerror': error, 'session_id': session_id(dll, pid)}
        code = W.DWORD()
        exit_code = bind(dll, 'GetExitCodeProcess', [W.HANDLE, C.POINTER(W.DWORD)], W.BOOL)
        if not exit_code(handle, C.byref(code)):
            return dict(path=buf.value, reason='identity_unavailable', winerror=C.get_last_error())
        if code.value != 259:
            return dict(path=buf.value, reason='stale_pid')
        created = creation_time(dll, handle)
        return dict(path=buf.value, created=created, session_id=session_id(dll, pid),
                    reason=None if created else 'identity_unavailable')
    finally:
        bind(dll, 'CloseHandle', [W.HANDLE], W.BOOL)(handle)


def installation_match(path, game):
    p = Path(path)
    return p.name.casefold() in CLIENTS and p.parent.resolve() == Path(game).resolve()


def detect_game(game, *, enumerate_processes=enumerate_images, inspect=inspect_image, inspect_launchers=False):
    report = dict(state='installation_missing', pid=None, candidates=[], launchers=[])
    try:
        installed = game and Path(game).is_dir() and any(
            p.is_file() and p.name.casefold() in CLIENTS for p in Path(game).iterdir()
        )
    except OSError as error:
        return dict(report, state='error', reason='installation_access_unavailable',
                    winerror=getattr(error, 'winerror', None))
    if not installed:
        return report
    report['state'] = 'error'
    if os.name != 'nt' and enumerate_processes is enumerate_images:
        return dict(report, reason='windows_required')
    try:
        rows = enumerate_processes()
        report['observer_session'] = session_id(kernel(), os.getpid()) if os.name == 'nt' else None
        report['visible_processes'] = len(rows)
        for pid, name in sorted(rows):
            image = name.casefold()
            if image in LAUNCHERS:
                identity = inspect(pid) if inspect_launchers else {}
                report['launchers'].append(dict(identity, pid=pid, name=name))
            if image not in CLIENTS:
                continue
            candidate = dict(inspect(pid), pid=pid, name=name)
            if candidate.get('reason') is None:
                path = candidate.get('path')
                if not path or Path(path).name.casefold() != image:
                    candidate['reason'] = 'stale_pid'
                elif not installation_match(path, game):
                    candidate['reason'] = 'path_mismatch'
            report['candidates'].append(candidate)
    except OSError as error:
        return dict(report, reason='enumeration_failed', winerror=getattr(error, 'winerror', None))
    candidates = report['candidates']
    matched = [c for c in candidates if c['reason'] is None]
    unresolved = [c for c in candidates if c['reason'] not in (None, 'path_mismatch', 'stale_pid')]
    if not matched and unresolved and all(c['reason'] == 'access_denied' for c in unresolved):
        return dict(report, state='access_denied', reason='client_path_access_denied')
    if len(matched) > 1 or (matched and unresolved):
        return dict(report, state='multiple', reason='ambiguous_client_identity')
    if unresolved:
        return dict(report, reason='client_identity_unavailable')
    if matched:
        return dict(report, **matched[0], state='detected')
    reason = 'no_visible_client' if not candidates else 'path_mismatch' if any(
        c['reason'] == 'path_mismatch' for c in candidates
    ) else 'stale_pid'
    return dict(report, state='waiting', reason=reason)


def selected_identity(report):
    if report and report.get('state') == 'detected':
        return tuple(report.get(k) for k in ('pid', 'created', 'path'))
    return None
