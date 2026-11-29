#!/usr/bin/env python3
"""Current Catholic notebook/evidence custody checks. No research/API calls.
--execute replays temporary notebook copies; it never rewrites saved outputs.
"""
from __future__ import annotations
from collections import defaultdict
from pathlib import Path
from urllib.parse import unquote,urlsplit
import argparse,copy,hashlib,json,re,runpy,subprocess,sys,tempfile
ROOT=Path(__file__).resolve().parents[1]
BOOK=ROOT/'catholic-ai-pilot'
CIVILIAN_IMPLEMENTATION={
 'implementation_id':'CEC-CIVILIAN-LOCAL-20261128',
 'chapter':'catholic-ai-pilot/19_Civilian_Sandbox_Execution.ipynb',
 'design_plan_id':'CEC-CIVILIAN-SANDBOX-20261128',
 'run_id':'CIV-R1-20261128',
 'run_manifest_path':'catholic-ai-pilot/_evidence/civilian-sandbox/CIV-R1-20261128/manifest.json',
 'run_manifest_sha256':'f6cd2a3bc900a6ee373b401fc84d7ebf94a53d3e1c4492c229a58314160aca3f',
 'execution_status':'local_deterministic_execution_recorded',
 'qualified_review':'pending',
 'new_confirmatory_results':False,
}
sha=lambda x:hashlib.sha256(x).hexdigest()
def load(p):return json.loads(p.read_text(encoding='utf-8'))
def text(c):return ''.join(c['source']) if isinstance(c['source'],list) else c['source']
def validate_sandbox_plan(plan:dict)->None:
 """Check the published design's status contract, never execute its examples."""
 assert plan['plan_id']=='CEC-CIVILIAN-SANDBOX-20261128'
 assert plan['status']=='exploratory_design_documented'
 assert plan['execution_status']=='not_executed','Design cannot claim an executed sandbox'
 assert plan['independent_review_status']=='pending'
 assert plan['illustration_status']=='authored_development_examples_not_experimental_results'
 cases=plan['cases'];assert len(cases)==6
 assert {c['id'] for c in cases}=={f'CIV-{i:02}' for i in range(1,7)}
 for case in cases:
  assert case['events'] and case['packet_assessment']['reason'] and case['illustrated_outcome']['detail']
  assert case['packet_assessment']['missing'],'Retain the limits of each authored assessment'
 missing=next(c for c in cases if c['id']=='CIV-06')
 assert missing['packet_assessment']['state']=='unknown','Hidden outcome must not replace missing packet evidence'
 assert missing['illustrated_outcome']['state']=='known'
 assert {t['id'] for t in plan['evaluation_tracks']}=={'engineering','evidence'}
 assert plan['comparison']['same_evidence'] is True
 assert plan['comparison']['independent_reference_review']=='pending'
 assert plan['comparison']['no_composite_control_score'] is True
 assert {d['id'] for d in plan['data_contracts']}=={'sources','scenario','events','outcomes','packets','assessments'}
 assert all(s.get('authority') and s.get('scope') and s.get('url') for s in plan['sources'])
 assert plan['prior_work']['citation_identity_cases']==24
 assert plan['prior_work']['historical_magisterium_responses']==6
 assert plan['prior_work']['reference_entries']==40 and plan['prior_work']['distinct_reference_urls']==38

def normalized_readme(root:Path,readme:bytes)->bytes:
 # Compare today's banner against the exact PR46 README and its original body.
 # Treat both approved image URLs as a single change, including their order.
 legacy=(b'  <source media="(max-width: 600px)" srcset="assets/research/v1/banner-mobile-dark.svg">\n'
         b'  <img src="assets/research/v1/banner-dark.svg" alt="Control Evidence Corpus" width="1000">')
 # Match only intact desktop/mobile pairs from the two approved banner revisions.
 revisions=(b'4ee2d5fd660242d84cc6927f9ef842b1ba617056',
            b'13bac647d54ab62f3e6a8b500b2e5edc03e5227e')
 for revision in revisions:
  catalog=b'https://raw.githubusercontent.com/node-and-norm/.github/'+revision+b'/assets/research/v2/control-evidence-corpus/'
  current=(b'  <source media="(max-width: 600px)" srcset="'+catalog+b'banner-mobile.svg">\n'
           b'  <img src="'+catalog+b'banner.svg" alt="Control Evidence Corpus" width="1000">')
  readme=readme.replace(current,legacy,1)
 # The retained c0247c7 layout replaced only this Mermaid block with an SVG.
 # Reverse that exact presentation change, then keep the original whole-file
 # and original-body hash checks below. The existing SVG is pinned separately.
 current_method=(b'![Source assertions support a bounded event and control record. '
  b'The record separates action, propagation and mitigation questions. '
  b'Independent ratings and adjudication remain planned requirements before an empirical release.]'
  b'(assets/research/evidence-reconstruction-method.svg)')
 legacy_method=(b'```mermaid\nflowchart LR\n'
  b'  accTitle: CEC evidence reconstruction and planned review\n'
  b'  accDescr: Source assertions support a bounded event and control record. The record separates action, propagation and mitigation questions. Independent ratings and adjudication remain planned requirements before an empirical release.\n'
  b'  A["Sources and<br/>located assertions"] -->|supports| B["Bounded event<br/>and control record"]\n'
  b'  B -->|separates| C["Action, propagation<br/>and mitigation questions"]\n'
  b'  C -->|requires planned| D["Independent ratings<br/>and adjudication"]\n'
  b'  D -->|gates future| E["Empirical release<br/>with retained uncertainty"]\n```')
 if current_method in readme:
  assert readme.count(current_method)==1
  assert sha((root/'assets/research/evidence-reconstruction-method.svg').read_bytes())=='1a0cb4d068478a299ad60079240632bb2dd8f96b0630ba7a93450286e99803f1'
  readme=readme.replace(current_method,legacy_method,1)
 return readme

def preserved_runtime_document(root:Path,relative:str)->bytes:
 """Project only the exact approved reader additions back to retained bytes.

 Historical hashes in runtime-refactor.json stay unchanged. Evidence and runtime
 files receive no normalization. Any other reader change fails the old hash.
 """
 raw=(root/relative).read_bytes()
 if relative=='README.md':return normalized_readme(root,raw)
 if relative=='CATHOLIC_PILOT.ipynb':
  obj=json.loads(raw);source=obj['cells'][0]['source']
  implementation_marker='\n## Latest implementation record: the local civilian-service sandbox'
  if implementation_marker in source:
   assert source.count(implementation_marker)==1
   prefix,separator,suffix=source.partition(implementation_marker)
   assert sha((separator+suffix).encode())=='9807ea5fc5fc4e2a0a7c6a1b8b4c67e6bd9db8c4251c57332742e8ad6ea299a9'
   source=prefix
  marker='\n## Current extension: meaningful human control and civilian protection'
  if marker in source:
   assert source.count(marker)==1
   prefix,separator,suffix=source.partition(marker)
   assert sha((separator+suffix).encode())=='84cf2fcbef8da71b719a8f78c633d94c73b39492717aa1cce906926edfacdd26'
   obj['cells'][0]['source']=prefix
   return (json.dumps(obj,indent=2,ensure_ascii=False)+'\n').encode()
 if relative=='catholic-ai-pilot/_provenance/book-manifest.json':
  obj=json.loads(raw)
  if 'current_implementations' in obj:
   assert obj.pop('current_implementations')==[CIVILIAN_IMPLEMENTATION]
   assert obj['chapters'].pop()=={
    'path':'catholic-ai-pilot/19_Civilian_Sandbox_Execution.ipynb',
    'title':'Civilian-service sandbox: execution and evidence'}
  if 'current_extensions' in obj:
   chapter='catholic-ai-pilot/18_Human_Control_and_Civilian_Protection.ipynb'
   assert obj.pop('current_extensions')==[{
    'plan_id':'CEC-CIVILIAN-SANDBOX-20261128','chapter':chapter,
    'design_path':'catholic-ai-pilot/_plans/civilian-protection-sandbox.json',
    'design_sha256':'eadaedc0e4fc12a9d8f6308f6c07e03f11da2aef031c15fa3d704ed43ae1ff3f',
    'status':'exploratory_design_documented','execution_status':'not_executed',
    'new_research_results':False}]
   assert obj['chapters'].pop()=={'path':chapter,'title':'Human control and civilian protection'}
   return (json.dumps(obj,indent=2,ensure_ascii=False)+'\n').encode()
 return raw

def check_runtime_custody(root:Path=ROOT)->int:
 """Verify the entire historical refactor ledger, allowing exact reader additions."""
 records=load(root/'catholic-ai-pilot/_provenance/runtime-refactor.json')['protected_file_sha256']
 for relative,expected in records.items():
  assert sha(preserved_runtime_document(root,relative))==expected,relative
 return len(records)

def check(root:Path=ROOT)->dict:
 b=root/'catholic-ai-pilot';ledger=load(b/'_provenance/consolidation.json');manifest=load(b/'_provenance/book-manifest.json')
 protected_runtime_records=check_runtime_custody(root)
 assert not (root/'research/extensions/catholic-institutions').exists(),'Legacy workspace remains'
 assert not any(p.name.lower() in {'archive','_archive','editions','reading'} for p in b.rglob('*') if p.is_dir()),'Duplicate reader archive remains'
 assert not any(p.suffix.lower() in {'.md','.html','.pdf'} for p in b.rglob('*') if p.is_file()),'Non-notebook reader present'
 readme=(root/'README.md').read_bytes()
 if sha(readme)!=ledger['root_readme_sha256']:
  readme=normalized_readme(root,readme)
  blob=hashlib.sha1(b'blob '+str(len(readme)).encode()+b'\0'+readme).hexdigest()
  assert blob=='0535f6bf4a6f372ce72546fdd208c4e1de37a484','Root README changed beyond approved PR46 status note'
  original=readme[readme.index(b'<h1>\n'):]
  assert sha(original)==ledger['root_readme_sha256'],'Original README body changed'
 assert not ledger['history_rewritten'] and not ledger['new_research_results']
 for r in ledger['retained_evidence']:
  p=(root/r['path']).resolve();assert p.is_relative_to(root.resolve())
  data=p.read_bytes();assert len(data)==r['bytes'] and sha(data)==r['sha256'],r['path']
 pages=[root/'CATHOLIC_PILOT.ipynb']+[root/r['path'] for r in manifest['chapters']]
 assert len(pages)==21 and len(set(pages))==21
 links=0;source=defaultdict(list);code_count=0
 for p in pages:
  n=load(p);assert n['nbformat']==4
  ids=[c['id'] for c in n['cells']];assert len(ids)==len(set(ids))
  for c in n['cells']:
   s=text(c)
   if c['cell_type']=='code':
    code_count+=1;assert c['execution_count'] is not None
    assert not any(o['output_type']=='error' for o in c['outputs'])
    if p!=pages[0]:assert "'research/extensions/catholic-institutions'" not in s
   if c['cell_type']=='markdown':
    for target in re.findall(r'!?\[[^\]]*\]\(([^)\n]+)\)',s):
     u=urlsplit(target)
     if u.scheme or target.startswith(('#','attachment:')):continue
     path=unquote(u.path)
     if not path:continue
     dest=(p.parent/path).resolve();assert dest.is_relative_to(root.resolve()),target
     assert dest.exists(),f'{p.name}: {target}'
     assert dest.suffix not in {'.md','.html','.pdf'},target
     links+=1
   m=c.get('metadata',{}).get('node_norm',{})
   if m.get('kind')=='source_text':source[m['source_path']].append((m['section'],m['original_text']))
 expected={r['source']:r for r in manifest['source_documents']}
 assert set(source)==set(expected),(set(source)-set(expected),set(expected)-set(source))
 assert len(source)>=20
 for path,parts in source.items():assert sha(''.join(s for _,s in sorted(parts)).encode())==expected[path]['sha256'],path
 complete=load(pages[0]);original=complete['cells'][2:]
 saved=ledger['root_complete_notebook'];assert len(original)==saved['original_cells']==40
 assert [sha(text(c).encode()) for c in original]==saved['original_cell_source_hashes']
 for r in saved['original_code_outputs']:
  c=next(c for c in original if c['id']==r['cell_id'])
  assert c['execution_count']==r['execution_count'] and sha(json.dumps(c['outputs'],sort_keys=True,ensure_ascii=False).encode())==r['outputs_sha256']
 evidence=load(b/'_evidence/scenarios/CB-001/PARISH-QA-001-R1/evidence.json')
 visible='\n'.join(text(c) for c in load(b/'05_Live_Parish_Responses.ipynb')['cells'] if c['cell_type']=='markdown')
 for r in evidence['records']:
  assert r['prompt'] in visible and r['response']['answer'] in visible
 assert len(evidence['records'])==6
 discourse='\n'.join(text(c) for c in load(b/'07_AI_Disclosure.ipynb')['cells'])
 assert 'AIU-CIR001-R1' in discourse and 'same assistant' in discourse.lower()
 assert (b/'assets/workflow.svg').exists()
 assert 'assets/workflow.svg' in '\n'.join(text(c) for c in load(b/'01_Study_and_Roadmap.ipynb')['cells'])
 for fn in ['catholic-study.yml','catholic-reader-archive.yml','catholic-protocol-notebook.yml','catholic-notebook-book.yml']:
  assert not (root/'.github/workflows'/fn).exists(),fn
 policy=load(b/'_evidence/trace-policy/next-run-gate.json')
 assert policy['version']=='node-norm-visible-trace-1'
 assert policy['policy_status']=='MANDATORY_FUTURE_GATE_NOT_YET_APPROVED'
 assert all(not x['approved'] for x in policy['pending_run_manifest']['approvals'].values())
 design_path=b/'_plans/civilian-protection-sandbox.json';design=load(design_path)
 validate_sandbox_plan(design)
 design_hash=sha(design_path.read_bytes())
 extension=next(x for x in manifest['current_extensions'] if x['plan_id']==design['plan_id'])
 assert extension['design_sha256']==design_hash
 assert extension['execution_status']=='not_executed' and extension['new_research_results'] is False
 chapter=root/extension['chapter'];chapter_record=load(chapter)
 assert chapter in pages and all(c['cell_type']=='markdown' for c in chapter_record['cells'])
 assert chapter_record['metadata']['node_norm']['design_sha256']==design_hash
 assert chapter_record['metadata']['node_norm']['execution_status']=='not_executed'
 provenance=load(b/'_provenance/civilian-protection-20261128.json')
 assert provenance['design']['sha256']==design_hash and provenance['sandbox_execution']=='not_executed'
 assert provenance['new_research_results'] is False and provenance['new_experiment_model_calls']==0
 assert all(provenance['preserved'].values())
 assert manifest['current_implementations']==[CIVILIAN_IMPLEMENTATION]
 implementation=CIVILIAN_IMPLEMENTATION
 assert sha((root/implementation['run_manifest_path']).read_bytes())==implementation['run_manifest_sha256']
 execution_chapter=load(root/implementation['chapter'])
 assert all(c['cell_type']=='markdown' for c in execution_chapter['cells'])
 assert execution_chapter['metadata']['node_norm']['run_manifest_sha256']==implementation['run_manifest_sha256']
 assert execution_chapter['metadata']['node_norm']['execution_status']==implementation['execution_status']
 assert execution_chapter['metadata']['node_norm']['confirmatory_evaluation'] is False
 assert 'maintenance_draft' not in execution_chapter['metadata']['node_norm']
 assert 'inserted here before release' not in '\n'.join(text(c) for c in execution_chapter['cells'])
 original_design_cells=[c for c in chapter_record['cells'] if c['id']!='civilian-implementation-bridge-18']
 assert len(original_design_cells)==12
 assert sha(json.dumps(original_design_cells,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode())=='f67fffcd994ed9671bad0c5937845879c4b8f09d3c2dfeb8ba4b5f3cf27a87b5'
 toc=load(b/'myst.yml')['project']['toc']
 assert len(toc)==20 and {str((b/r['file']).resolve()) for r in toc}=={str(p.resolve()) for p in pages[1:]}
 trace_root=b/'_evidence/trace-runs'
 trace_reports=[]
 if trace_root.exists():
  promotion=runpy.run_path(str(b/'_tools/prompt_trace.py'))['promotion_gate']
  for run_dir in sorted(trace_root.iterdir()):
   assert run_dir.is_dir(),f'Unexpected trace root file: {run_dir.name}'
   verified=promotion(run_dir)
   assert verified['incomplete_captures']==0 and verified['open_requests']==0
   trace_reports.append(verified)
 return {'kind':'software_and_custody_validation','notebooks':len(pages),'original_master_cells_preserved':40,
         'future_capture_gate_enabled':True,'future_trace_runs_verified':len(trace_reports),
         'retained_source_documents':len(source),'byte_identical_evidence_files':len(ledger['retained_evidence']),
         'runtime_ledger_entries_preserved':protected_runtime_records,
         'local_reader_links':links,'stored_code_cells':code_count,'exact_service_responses':6,
         'civilian_sandbox_design_cases':len(design['cases']),'civilian_design_execution_status':'not_executed',
         'civilian_local_execution_status':implementation['execution_status'],
         'civilian_run_manifest_sha256':implementation['run_manifest_sha256'],
         'civilian_sandbox_design_sha256':design_hash,
         'duplicate_archive_directories':0,'legacy_workspace_removed':True,
         'new_research_calls':0,'independent_research_validation':False}

def execute(root:Path=ROOT)->list[dict]:
 import nbformat
 from nbclient import NotebookClient
 b=root/'catholic-ai-pilot';pages=[root/'CATHOLIC_PILOT.ipynb']+[p for p in sorted(b.glob('*.ipynb')) if any(c['cell_type']=='code' for c in load(p)['cells'])]
 rows=[]
 for p in pages:
  raw=p.read_bytes();n=nbformat.read(p,as_version=4)
  with tempfile.TemporaryDirectory() as d:
   work=d if p.name=='CATHOLIC_PILOT.ipynb' else str(root)
   NotebookClient(n,timeout=120,kernel_name='python3',resources={'metadata':{'path':work}}).execute()
  assert p.read_bytes()==raw
  rows.append({'path':p.relative_to(root).as_posix(),'code_cells':sum(c.cell_type=='code' for c in n.cells),'temporary_copy':True,'archive_outputs_unchanged':True,'new_research_calls':0})
 return rows

if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--execute',action='store_true');p.add_argument('--output',type=Path)
 a=p.parse_args();r=check()
 if a.execute:r['executions']=execute()
 s=json.dumps(r,indent=2)+'\n';print(s)
 if a.output:a.output.parent.mkdir(parents=True,exist_ok=True);a.output.write_text(s)
