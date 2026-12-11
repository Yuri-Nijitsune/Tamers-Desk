"""Standalone snapshot of local process visibility and static/live compatibility."""
import argparse
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
import platform
import struct
import subprocess
from pathlib import Path

from . import DISPLAY_VERSION, catalog_source, live, process_discovery, reader_build


JSON_REPORT = 'runtime-report.json'
TEXT_REPORT = 'runtime-report.txt'
FILETIME_EPOCH = datetime(1601, 1, 1, tzinfo=timezone.utc)

POWERSHELL_DISCOVERY = r"""
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
$names = @('PranexWorld-DW3', 'PranexWorld DW3', 'PranexWorld DW3 Launcher', 'PranexWorld-DW3 Launcher')
$shell = @{
    status = 'available'
    session_id = (Get-Process -Id $PID).SessionId
    powershell_version = $PSVersionTable.PSVersion.ToString()
    processes = @()
    errors = @()
}
try {
    $processes = @(Get-Process -Name 'PranexWorld*' -ErrorAction Stop)
} catch {
    $processes = @()
    if ($_.FullyQualifiedErrorId -notlike 'NoProcessFoundForGivenName*') {
        $shell.status = 'unavailable'
        $shell.errors += $_.Exception.GetType().Name
    }
}
foreach ($p in $processes) {
    if ($p.ProcessName -notin $names) { continue }
    $item = @{ name = $p.ProcessName + '.exe'; pid = $p.Id; errors = @() }
    try { $item.path = $p.Path } catch { $item.errors += 'path_unavailable' }
    if (-not $item.path -and $item.errors -notcontains 'path_unavailable') { $item.errors += 'path_unavailable' }
    try { $item.session_id = $p.SessionId } catch { $item.errors += 'session_unavailable' }
    try { $item.created_filetime = $p.StartTime.ToUniversalTime().ToFileTimeUtc().ToString() } catch { $item.errors += 'creation_time_unavailable' }
    $shell.processes += $item
}
$shell | ConvertTo-Json -Compress -Depth 6
"""


def powershell_discovery():
    if os.name != 'nt':
        return {'status': 'unavailable', 'errors': ['windows_required']}
    try:
        result = subprocess.run(
            ['powershell.exe', '-NoProfile', '-NonInteractive', '-Command', POWERSHELL_DISCOVERY],
            capture_output=True, timeout=15, encoding='utf-8-sig', errors='replace',
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        if result.returncode:
            return {'status': 'unavailable', 'errors': ['powershell_exit_code_'+str(result.returncode)]}
        report = json.loads(result.stdout)
        if not isinstance(report, dict) or not isinstance(report.get('processes'), list):
            raise ValueError('invalid_discovery_report')
        return report
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        return {'status': 'unavailable', 'errors': [type(error).__name__]}


def process_record(row):
    """Keep only the named process's executable identity."""
    created = row.get('created_filetime', row.get('created'))
    try:
        ticks = int(created)
        stamp = (FILETIME_EPOCH + timedelta(microseconds=ticks // 10)).isoformat() if ticks > 0 else None
    except (TypeError, ValueError, OverflowError):
        stamp = None
    return dict(name=row.get('name'), pid=row.get('pid'), executable_path=row.get('path'),
                session_id=row.get('session_id'), creation_filetime=str(ticks) if stamp else None,
                creation_utc=stamp, reason=row.get('reason'), winerror=row.get('winerror'),
                errors=row.get('errors', []))


def compare_visibility(native, shell, *, launcher=False):
    if native['state'] in ('error', 'installation_missing') or shell['status'] != 'available':
        return {'result': 'comparison_unavailable'}
    native_clients = {p['pid']: p for p in native['launchers' if launcher else 'candidates']
                      if p['reason'] != 'stale_pid'}
    shell_clients = {p['pid']: p for p in shell['launchers' if launcher else 'clients']}
    kind = 'launcher' if launcher else 'client'
    if not native_clients and not shell_clients:
        return {'result': f'no_{kind}_visible_to_either'}
    common = native_clients.keys() & shell_clients.keys()
    changed = []
    incomplete = []
    for pid in sorted(common):
        a, b = native_clients[pid], shell_clients[pid]
        fields = ('executable_path', 'creation_filetime')
        if any(not a[k] or not b[k] for k in fields):
            incomplete.append(pid)
        elif any(a[k].casefold() != b[k].casefold() for k in fields):
            changed.append(pid)
    only_native = sorted(native_clients.keys() - common)
    only_shell = sorted(shell_clients.keys() - common)
    if only_native or only_shell or changed:
        result = f'{kind}_visibility_or_identity_differs'
    else:
        result = 'partial_identity_match' if incomplete else f'{kind}_identity_matches'
    return dict(result=result, only_native_pids=only_native, only_powershell_pids=only_shell,
                differing_identity_pids=changed, incomplete_identity_pids=incomplete)


def inspect_catalog(root, errors):
    sources = {}
    hashes = {}
    paths = [root / p for p in catalog_source.MANIFESTS]
    paths.extend((root / 'datos/contenido-servidor').glob('contenido-v*.json'))
    for path in paths:
        name = path.relative_to(root).as_posix()
        if not catalog_source.relevant(name) or not path.is_file():
            continue
        try:
            data = path.read_bytes()
            sources[name] = json.loads(data)
            hashes[name] = hashlib.sha256(data).hexdigest()
        except (OSError, ValueError) as error:
            sources[name] = None
            errors.append(dict(check='static_catalog', path=name, error=type(error).__name__))
    summary, _ = catalog_source.select(sources)
    summary['catalog_sha256'] = hashes.get(summary['catalog_path'])
    return summary


def collect(root, shell_input):
    root = root.resolve()
    game = root / 'cliente' if (root / 'cliente').is_dir() else root
    errors = []
    discovery = process_discovery.detect_game(game, inspect_launchers=True)
    native = dict(
        state=discovery['state'], reason=discovery.get('reason'), winerror=discovery.get('winerror'),
        observer_session=discovery.get('observer_session'),
        selected=process_record(discovery) if discovery['state'] == 'detected' else None,
        candidates=[process_record(p) for p in discovery['candidates']],
        launchers=[process_record(p) for p in discovery['launchers']],
    )
    shell = {k: shell_input.get(k) for k in ('status', 'session_id', 'powershell_version', 'errors')}
    for kind, names in (('clients', process_discovery.CLIENTS), ('launchers', process_discovery.LAUNCHERS)):
        shell[kind] = [process_record(p) for p in shell_input.get('processes', [])
                       if p.get('name', '').casefold() in names]
    if native['state'] == 'error':
        errors.append(dict(check='native_discovery', error=native['reason'], winerror=native['winerror']))
    if shell['status'] != 'available':
        errors.append(dict(check='powershell_discovery', error='enumeration_unavailable'))

    build = assembly = metadata = metadata_version = None
    profile = reader_build.UNKNOWN
    if live.build_files(game):
        try:
            build, _, hashes = live.inspect_build(game)
            assembly = hashes.get('GameAssembly.dll')
            metadata = hashes.get('global-metadata.dat')
            metadata_version = hashes.get('metadata_version')
            profile = reader_build.select(build, assembly, metadata, metadata_version)
        except (OSError, live.ReaderError) as error:
            errors.append(dict(check='build', error=type(error).__name__))
    compatibility = 'supported_profile' if profile.enabled else 'unsupported' if assembly else 'unestablished'
    if native['state'] != 'detected':
        availability = 'no_verified_client'
    elif compatibility == 'unsupported':
        availability = 'detected_build_unsupported'
    else:
        availability = 'detected_reader_connection_not_tested'
    return dict(schema=1, application_version=DISPLAY_VERSION,
                collected_utc=datetime.now(timezone.utc).isoformat(),
                environment=dict(os=platform.system(), os_release=platform.release(),
                                 os_version=platform.version(), architecture=platform.machine(),
                                 python=platform.python_version(), python_bits=struct.calcsize('P') * 8),
                installation=str(root), client_directory=str(game),
                native_discovery=native, powershell_discovery=shell,
                comparison=compare_visibility(native, shell),
                launcher_comparison=compare_visibility(native, shell, launcher=True),
                build=dict(fingerprint=build, assembly_sha256=assembly, metadata_sha256=metadata,
                           metadata_version=metadata_version, profile=profile.name, compatibility=compatibility),
                reader_availability=availability, reader_connection='not_tested',
                reader_components=profile.report(), reader_evidence=profile.evidence_report(),
                static_catalog=inspect_catalog(root, errors),
                errors=errors)


def compare_baseline(report, baseline):
    if baseline.get('schema') != 1 or baseline.get('installation', '').casefold() != report['installation'].casefold():
        return {'result': 'baseline_different_installation_or_schema'}
    before = baseline.get('native_discovery', {}).get('selected')
    after = report['native_discovery']['selected']
    if not before or not after or not before.get('creation_filetime') or not after.get('creation_filetime'):
        return {'result': 'client_identity_missing'}
    pid_changed = before.get('pid') != after.get('pid')
    creation_changed = before['creation_filetime'] != after['creation_filetime']
    return dict(result='different_process_instance' if pid_changed or creation_changed else 'same_process_instance',
                previous_pid=before.get('pid'), current_pid=after.get('pid'), pid_changed=pid_changed,
                creation_changed=creation_changed, previous_creation_utc=before.get('creation_utc'),
                current_creation_utc=after.get('creation_utc'),
                build_changed=baseline.get('build', {}).get('fingerprint') != report['build']['fingerprint'])


def human_report(report):
    lines = [f"Tamers Desk {report['application_version']} runtime validation",
             f"Collected {report['collected_utc']}",
             f"Installation: {report['installation']}", f"Client directory: {report['client_directory']}"]
    lines.extend(f'{key}: {value}' for key, value in report['environment'].items())
    for label, key, status_key, session_key, client_key in (
        ('Native discovery', 'native_discovery', 'state', 'observer_session', 'candidates'),
        ('PowerShell discovery', 'powershell_discovery', 'status', 'session_id', 'clients'),
    ):
        data = report[key]
        lines += ['', f"{label}: {data.get(status_key)} (observer session {data.get(session_key)})"]
        if data.get('reason'):
            lines.append(f"Reason: {data['reason']}")
        if data.get('errors'):
            lines.append(f"Errors: {', '.join(data['errors'])}")
        if data.get('selected'):
            lines.append(f"Selected client PID: {data['selected']['pid']}")
        for kind, rows in (('Client', data[client_key]), ('Launcher', data['launchers'])):
            for row in rows:
                lines.append(f"{kind}: {row['name']} PID {row['pid']}, session {row['session_id']}, "
                             f"created {row['creation_utc'] or 'unknown'}, path {row['executable_path'] or 'unknown'}")
                if row['reason'] or row['errors']:
                    lines.append(f"  Diagnostic: {row['reason'] or ', '.join(row['errors'])}")
    lines += ['', f"Client discovery comparison: {report['comparison']['result']}",
              f"Launcher discovery comparison: {report['launcher_comparison']['result']}"]
    if 'baseline_comparison' in report:
        lines.extend(f'Restart comparison {key}: {value}' for key,value in report['baseline_comparison'].items())
    lines += ['', 'Build']
    lines.extend(f'{key}: {value or "unknown"}' for key, value in report['build'].items())
    static = report['static_catalog']
    lines += ['', f"Static catalog: {static['catalog_version']} ({static['compatibility']})",
              f"Installation fingerprint: {static['installation_fingerprint'] or 'unknown'}",
              f"Catalog SHA-256: {static['catalog_sha256'] or 'unknown'}",
              f"Reader availability: {report['reader_availability']}",
              'Reader connection and live gameplay observations: not tested', '', 'Live component compatibility']
    lines.extend(f"{key.replace('_', ' ')}: {value}" for key, value in report['reader_components'].items())
    if report['errors']:
        lines += ['', 'Diagnostic errors']
        lines.extend(json.dumps(error, ensure_ascii=False) for error in report['errors'])
    return '\n'.join(lines) + '\n'


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--game-root', required=True, type=Path)
    parser.add_argument('--output-directory', required=True, type=Path)
    parser.add_argument('--baseline-report', type=Path)
    args = parser.parse_args(argv)
    output = args.output_directory.resolve()
    if output.is_relative_to(args.game_root.resolve()):
        parser.error('Choose an output directory outside the game installation.')
    names = (output / JSON_REPORT, output / TEXT_REPORT)
    if any(p.exists() for p in names):
        parser.error('Choose a new output directory to keep the previous reports.')
    report = collect(args.game_root, powershell_discovery())
    if args.baseline_report:
        try:
            report['baseline_comparison'] = compare_baseline(report, json.loads(args.baseline_report.read_bytes()))
        except (OSError, ValueError, AttributeError, TypeError) as error:
            report['errors'].append(dict(check='baseline_report', error=type(error).__name__))
    output.mkdir(parents=True, exist_ok=True)
    for file, contents in zip(names, (json.dumps(report, ensure_ascii=False, indent=2)+'\n', human_report(report))):
        with file.open('x', encoding='utf-8') as stream:
            stream.write(contents)
        print(file)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
