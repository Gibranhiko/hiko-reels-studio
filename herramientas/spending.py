"""Reservas compartidas. Las tarifas son topes declarados, no una factura."""
import math
from reel import read


def amount(value):
    value=float(value)
    if not math.isfinite(value) or value<0:
        raise ValueError('Presupuesto o tarifa inválida')
    return value


def ledger(root,cfg):
    files=list((root/'registros/generacion').glob('*.json'))
    tts=root/'audio/tts-solicitud.json'
    if tts.exists():
        files.append(tts)
    entries=[read(path) for path in files]
    total=amount(cfg.get('historical_reserved_usd',0))
    total+=sum(amount(item.get('reserved_usd',0)) for item in entries)
    return total,entries


def limit(root,cfg,cost):
    used,_=ledger(root,cfg)
    if amount(cost)<=0 or used+cost>amount(cfg.get('budget_usd',0))+1e-9:
        raise ValueError('Project budget cap exceeded. Revisa tarifas, saldo y reservas.')
