"""Deliberately defective runner probes; always illegal as product adapters."""
import json,subprocess,sys,time
CONFORMANCE_TEST_DOUBLE=True

class Double:
    CONFORMANCE_TEST_DOUBLE=True
    def __init__(self,mode='echo'):self.mode=mode
    def execute(self,request,context):
        if self.mode=='unsupported':raise NotImplementedError(request['operation'])
        if self.mode=='hang':time.sleep(60)
        if self.mode=='exception':raise RuntimeError('controlled execution failure')
        if self.mode=='leak':subprocess.Popen([sys.executable,'-c','import time;time.sleep(60)'])
        if self.mode=='passflag':return {'passed':True}
        if self.mode=='nonfinite':return {'result':{'value':float('nan')}}
        if self.mode=='request':return {'result':{'request':request,'context_keys':sorted(context),'oracle_modules':sorted(x for x in sys.modules if x.startswith(('tests.task3.spec','tests.task3.oracles','tests.task3.suite')))}}
        return {'result':{'value':request['inputs']['value']}}
    def close(self):
        if self.mode=='cleanup':raise RuntimeError('controlled cleanup failure')

def echo():return Double()
def unsupported():return Double('unsupported')
def hang():return Double('hang')
def exception():return Double('exception')
def leak():return Double('leak')
def passflag():return Double('passflag')
def cleanup():return Double('cleanup')
def request():return Double('request')
def nonfinite():return Double('nonfinite')
def factory_error():raise RuntimeError('controlled factory failure')
