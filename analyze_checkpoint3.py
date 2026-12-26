"""Recalculate checkpoint 3 metrics from the saved API log and reviewed outcomes.
No API requests, no additional dependencies. Run from the repository root.
"""
import csv
import json
from collections import Counter
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parent / 'results' / 'checkpoint3'
FIELDS = ('duration_s', 'input_tokens', 'output_tokens', 'total_tokens')


def quantile(values, p):
    """Linear interpolation at zero-based index (n-1)*p (type 7)."""
    vals = sorted(Decimal(str(v)) for v in values if v is not None)
    if not vals:
        return None
    idx = Decimal(len(vals)-1) * Decimal(str(p))
    low = int(idx)
    high = min(low+1, len(vals)-1)
    return vals[low] + (idx-low)*(vals[high]-vals[low])


def write_csv(name, rows):
    with (ROOT/name).open('w', encoding='utf-8-sig', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), delimiter=';')
        w.writeheader()
        w.writerows(rows)


def main():
    runs = [json.loads(line) for line in (ROOT/'runs.jsonl').read_text(encoding='utf-8').splitlines() if line.strip()]
    with (ROOT/'review.csv').open(encoding='utf-8-sig', newline='') as f:
        review = list(csv.DictReader(f, delimiter=';'))
    key = lambda x: (x['case_id'],x['model'])
    decisions = {key(x): x['solved'] for x in review}
    if len(decisions)!=len(review) or len({key(x) for x in runs})!=len(runs) or set(decisions)!={key(x) for x in runs}:
        raise ValueError('Run/review keys do not match or are duplicated')
    if any(v not in ('0','1') for v in decisions.values()):
        raise ValueError('Complete the binary review before computing costs per solved task')
    meta = json.loads((ROOT/'experiment.json').read_text(encoding='utf-8'))
    expected_keys = {(case, model) for case in meta['expected_status'] for model in meta['models']}
    if set(decisions) != expected_keys:
        raise ValueError('Incomplete experiment')
    quantiles, economics, providers = [], [], []
    for model in meta['models']:
        group = [r for r in runs if r['model']==model]
        if any(r['input_tokens'] is not None and r['output_tokens'] is not None and r['total_tokens'] != r['input_tokens']+r['output_tokens'] for r in group):
            raise ValueError('Token totals do not match')
        for field in FIELDS:
            vals = [(r['input_tokens']+r['output_tokens'] if r['input_tokens'] is not None and r['output_tokens'] is not None else None) if field=='total_tokens' else r[field] for r in group]
            quantiles.append(dict(model=model, metric=field, runs=len(group), measured=sum(v is not None for v in vals), missing=sum(v is None for v in vals), **{f'p{int(p*100)}':quantile(vals,p) for p in (0.50,0.90,0.95)}))
        solved = sum(decisions[key(r)]=='1' for r in group)
        missing_cost = sum(r['cost_usd'] is None for r in group)
        known_cost = sum((Decimal(str(r['cost_usd'])) for r in group if r['cost_usd'] is not None), Decimal(0))
        economics.append(dict(model=model,runs=len(group),calls=sum(r['calls'] for r in group),responses=sum(r['status']=='response_received' for r in group),technical_errors=sum(r['status']!='response_received' for r in group),solved=solved,unsolved=len(group)-solved,missing_cost=missing_cost,known_cost_usd=known_cost,total_cost_usd=known_cost if not missing_cost else None,variable_cost_per_solved_usd=round(known_cost/solved,12) if solved and not missing_cost else None))
        for provider,n in Counter(r.get('provider') or 'unknown' for r in group).items():
            providers.append(dict(model=model,provider=provider,runs=n))
    write_csv('quantiles.csv',quantiles)
    write_csv('economics.csv',economics)
    write_csv('providers.csv',providers)
    for row in economics:
        print(row['model'],f"solved {row['solved']}/{row['runs']}",f"cost ${row['total_cost_usd']}")


if __name__ == '__main__':
    main()
