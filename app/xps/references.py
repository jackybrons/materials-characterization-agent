"""Searchable offline index of the declared development references.

No entries are presented as newly downloaded or independently reviewed.
"""
from ..xps_fitting import MODELS, REGIONS
from .selection import digest


def reference_index(region=None, query=''):
    entries = []
    for identifier, model in MODELS.items():
        key = identifier.replace('-overlap','')
        if region and region != key:
            continue
        record = {'id':identifier,'region':key,'material_labels':[s['label'] for s in model['states']],
                  'source':model.get('source'), 'review_status':'development_reference',
                  'energy_reference':{'status':'unknown','value':None},
                  'limitations':'开发参考包络；使用前核对来源与样品适用性，不作为通用硬约束',
                  'content_digest':digest(model),'model_snapshot':model}
        if query.casefold() in str(record).casefold():
            entries.append(record)
    return entries
