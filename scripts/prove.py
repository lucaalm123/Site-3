"""Run real A/B and edge cases; observed values are only written after execution."""
import json
import sys
import uuid
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from server import execute

sid = uuid.uuid4().hex
results = []
for scenario in ('A','B','different_id','message_only','conflict','ai_failure'):
    run = execute(sid,scenario)['run']
    results.append(run)
    print(run['scenario'],run['run_id'],run['state'],run['execution_mode'],run.get('ai_error'),flush=True)
duplicate = execute(sid,'B')
assert duplicate['duplicate'] and len(duplicate['runs']) == 6
assert [r['state'] for r in results[:5]] == ['aplicável','divergente','evidência insuficiente','evidência insuficiente','conflito']
assert all(r['observed'] == r['expected'] for r in results)
proof = {'synthetic':True,'runs':results,'duplicate_ignored':True,'model_requirement_met':all(r['execution_mode']=='real_model' and r['model_audit']['context_consumed'] for r in results[:2])}
root = Path(__file__).resolve().parents[1]
(root/'evidence').mkdir(exist_ok=True)
(root/'evidence/observed.json').write_text(json.dumps(proof,ensure_ascii=False,indent=2))
(root/'public/proof.json').write_text(json.dumps(proof,ensure_ascii=False,indent=2))
if not proof['model_requirement_met']:
    raise SystemExit('PENDÊNCIA: IA real não validada nas duas rodadas. Consulte evidence/observed.json')
