"""Bounded, read-only log follower shared by CLI and Desk. No game-process reads.
A bootstrap snapshot is historical only. Never replay it as new activity.
"""
from pathlib import Path
from threading import Event, Lock, Thread
from copy import deepcopy
import os
import time
from .log_reader import LogReader
from .log_menu import roster

MAX_HISTORY=4*1024*1024
CHUNK=65536
MAX_LINE=32768

def default_path():
    return Path.home()/'AppData'/'LocalLow'/'PranexWorld'/'PranexWorld DW3 Online'/'Player.log'

class FileFollower:
    def __init__(self,path,reader=None,*,min_mtime=None):
        self.path=Path(path);self.reader=reader or LogReader();self.stream=None;self.min_mtime=min_mtime
        self.identity=None;self.tail=b'';self.dropping=False;self.anchor=b'';self.baseline=None
        self.status='waiting';self.events=0

    def close(self):
        if self.stream:self.stream.close()
        self.stream=None;self.identity=None;self.tail=b'';self.anchor=b'';self.dropping=False

    def reset(self):
        self.close();self.reader.reset();self.baseline=None;self.events=0

    def _anchor(self):
        at=self.stream.tell();self.stream.seek(max(0,at-64));self.anchor=self.stream.read(min(at,64));self.stream.seek(at)

    def _changed(self,stat):
        at=self.stream.tell()
        if (stat.st_dev,stat.st_ino)!=self.identity or stat.st_size<at:return True
        if self.anchor:
            self.stream.seek(at-len(self.anchor));data=self.stream.read(len(self.anchor));self.stream.seek(at)
            if data!=self.anchor:return True
        return False

    def _attach(self):
        self.reset();self.stream=self.path.open('rb',buffering=0);st=os.fstat(self.stream.fileno());self.identity=(st.st_dev,st.st_ino)
        end=st.st_size;start=max(0,end-MAX_HISTORY);self.stream.seek(start)
        data=self.stream.read(end-start)
        if start:data=data.split(b'\n',1)[1] if b'\n' in data else b''
        complete=data.split(b'\n');partial=complete.pop()
        history=LogReader(historical=True)
        for raw in complete:
            if len(raw)<=MAX_LINE:history.feed(raw.decode('utf-8-sig',errors='replace'))
        self.baseline=history.snapshot()
        # Only version context is copied; no historical map, fight, or team is live.
        self.reader.state['version']=self.baseline.get('version')
        if self.baseline.get('version')=='0.2.7' and self.baseline.get('map_status') in ('reported_arrival','reported_save'):
            self.reader.historical_stage=self.baseline.get('map_id')
            self.reader.historical_team_names=roster(self.baseline.get('team'))
            if len(set(self.reader.historical_team_names))==len(self.reader.historical_team_names):
                self.reader.state['equipment_reports']=deepcopy(self.baseline.get('equipment_reports',[]))
                self.reader.state['last_item_use']=deepcopy(self.baseline.get('last_item_use'))
        self.stream.seek(end);self.dropping=bool(partial) or (end>0 and not data)
        self._anchor();self.status='following'

    def poll(self):
        """Return changed snapshots; no fabricated heartbeat or observation time."""
        updates=[]
        try:
            stat=self.path.stat()
            if self.min_mtime is not None and stat.st_mtime<self.min_mtime:
                changed=self.status!='waiting_for_session';self.reset();self.status='waiting_for_session'
                return [self.reader.snapshot()] if changed else []
            if self.stream is None or self._changed(stat):
                self._attach();updates.append(self.reader.snapshot())
            chunk=self.stream.read(CHUNK)
            if not chunk:return updates
            self._anchor()
            if self.dropping:
                if b'\n' not in chunk:return updates
                chunk=chunk.split(b'\n',1)[1];self.dropping=False
            lines=(self.tail+chunk).split(b'\n');self.tail=lines.pop()
            if len(self.tail)>MAX_LINE:self.tail=b'';self.dropping=True
            for raw in lines:
                previous_version=self.reader.state.get('version')
                if len(raw)<=MAX_LINE and self.reader.feed(raw.decode('utf-8-sig',errors='replace')):
                    self.events+=1
                    if raw.startswith((b'CodeReloadManager ',b'[titulo] pantalla de ',b'[online] jugando con ',b'Input System module state changed to: Shutdown.')) or previous_version not in (None,self.reader.state.get('version')):
                        self.baseline=None
                    updates.append(self.reader.snapshot())
            return updates
        except OSError:
            changed=self.stream is not None or self.status!='waiting';self.reset();self.status='waiting'
            return [self.reader.snapshot()] if changed else []

    def snapshot(self):
        return {'status':self.status,'events':self.events,'baseline':deepcopy(self.baseline),'current':self.reader.snapshot()}

class LogMonitor:
    def __init__(self,path=None,*,min_mtime=None):
        self.follower=FileFollower(path or default_path(),min_mtime=min_mtime);self.stop=Event();self.lock=Lock();self.data=self.follower.snapshot()
        self.failures=0;self.poll_ms=None;self.last_health_key=None
        self.thread=Thread(target=self.run,daemon=True,name='TamersDeskLogReader');self.thread.start()
    def run(self):
        try:
            while not self.stop.is_set():
                start=time.monotonic()
                try:
                    self.follower.poll()
                    report=self.follower.snapshot()
                except Exception as exc:
                    # Fail closed, retry next poll. No raw lines or exception messages.
                    self.failures+=1
                    self.follower.reset();self.follower.status='error'
                    report=self.follower.snapshot();report['error_type']=type(exc).__name__
                key=(report.get('status'),report.get('events'),self.failures)
                if key!=self.last_health_key:
                    self.poll_ms=round((time.monotonic()-start)*1000,3);self.last_health_key=key
                report['monitor_health']={'last_change_poll_ms':self.poll_ms,'failures':self.failures}
                with self.lock:self.data=report
                self.stop.wait(.1)
        finally:self.follower.close()
    def snapshot(self):
        with self.lock:return deepcopy(self.data)
    def close(self):self.stop.set()
