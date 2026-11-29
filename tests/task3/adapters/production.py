"""Dispatch real public production APIs, withholding all parent-side oracles."""
import importlib
from pathlib import Path
import os

class Adapter:
    def execute(self,request,context):
        os.environ['ZOMBIE_MARL_CATALOG']=str(Path(context['output_dir'])/'installed-models.json')
        namespace=request['operation'].split('.')[0]
        owner=({'config':'actor','encoder':'actor','candidates':'actor','model':'actor',
                'reward':'training','returns':'training','optimizer':'training','collector':'collection','training':'training','league':'training','artifact':'training',
                'tuning':'analysis','data':'analysis','evaluation':'analysis','emergence':'analysis','resources':'analysis','serving':'serving'}).get(namespace)
        if owner is None:raise NotImplementedError(request['operation'])
        module=importlib.import_module('tests.task3.adapters.'+owner)
        return module.execute(request,context)

def create_adapter():return Adapter()
