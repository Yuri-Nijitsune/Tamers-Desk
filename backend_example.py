"""Integration starting point. Replace publish calls with your existing Tamers Desk services.
Run: python main.py --backend backend_example:create_backend
No scanning or networking implemented here.
"""
from copy import deepcopy
from threading import Lock
from queue import Queue, Full

class DeskBridge:
    def __init__(self):
        self._lock=Lock()
        self._cache={'mode':'offline','connection':{'connected':False},'status':{'application':'Waiting for Handbook','database':'Unknown'},'team':[]}
        self.actions=Queue(maxsize=64)
    def publish(self, snapshot):
        # Called by your reader/data service thread after it has normalized the data.
        with self._lock: self._cache=deepcopy(snapshot)
    def snapshot(self):
        with self._lock:return deepcopy(self._cache)
    def request(self,action,payload):
        try:self.actions.put_nowait((action,dict(payload)))
        except Full:return {'state':'error','message':'Action queue full.'}
        return {'state':'queued','message':f'{action}: queued for Handbook worker. Not executed yet.'}

# IMPORTANT: a real integration must start its own worker, consume actions and publish results.
def create_backend():return DeskBridge()
