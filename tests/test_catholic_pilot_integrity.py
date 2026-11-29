"""Maintenance guards, not independent scientific or theological validation."""
from pathlib import Path
import copy,hashlib,json,runpy,tempfile,unittest
ROOT=Path(__file__).resolve().parents[1]
B=ROOT/'catholic-ai-pilot'
API=runpy.run_path(str(ROOT/'scripts/check_catholic_pilot.py'))
class CatholicConsolidationTests(unittest.TestCase):
 def test_complete_checkout_contract(self):
  r=API['check']();self.assertEqual(r['notebooks'],21);self.assertEqual(r['original_master_cells_preserved'],40)
  self.assertEqual(r['exact_service_responses'],6);self.assertFalse(r['independent_research_validation'])
 def test_no_duplicate_reader_archive(self):
  self.assertFalse((ROOT/'research/extensions/catholic-institutions').exists())
  self.assertFalse(any(p.suffix in {'.md','.html','.pdf'} for p in B.rglob('*') if p.is_file()))
 def test_source_hash_mutation_is_detectable(self):
  row=json.loads((B/'_provenance/consolidation.json').read_text())['retained_evidence'][0]
  content=(ROOT/row['path']).read_bytes()
  self.assertEqual(hashlib.sha256(content).hexdigest(),row['sha256'])
  self.assertNotEqual(hashlib.sha256(content+b' ').hexdigest(),row['sha256'])
 def test_disclosure_stays_unattested(self):
  r=json.loads((B/'_evidence/disclosure/record.json').read_text())
  for k in ['specific_personal_review_attestations','independent_review_attestations','qualified_theological_review_attestations']:
   self.assertEqual(r['human_review'][k],[])
 def test_full_notebook_is_upfront(self):
  n=json.loads((ROOT/'CATHOLIC_PILOT.ipynb').read_text())
  self.assertEqual(len(n['cells']),42)
  self.assertIn('complete study',''.join(n['cells'][0]['source']).lower())
  self.assertEqual(sum(c['cell_type']=='code' for c in n['cells']),10)
 def test_workflow_and_milestones_visible(self):
  n=json.loads((B/'01_Study_and_Roadmap.ipynb').read_text())
  s='\n'.join(''.join(c['source']) for c in n['cells'])
  for x in ['Discover','Screen','Review','Reconstruct','Evaluate','Report','seven-stage milestone plan']:
   self.assertIn(x,s)
 def test_pending_review_preserved(self):
  r=json.loads((B/'_evidence/scenarios/CB-001/obligations/mappings.json').read_text())
  for m in r['mappings']:
   self.assertEqual(m['assessment']['canonical_applicability'],'pending_qualified_review')
   self.assertEqual(m['assessment']['compliance_conclusion'],'not_assessed')
 def test_replay_inputs_match_original_plan(self):
  r=B/'_evidence/scenarios/CB-001/CIR-001'
  p=json.loads((r/'plan.json').read_text())
  self.assertEqual(hashlib.sha256((r/'engine.py').read_bytes()).hexdigest(),p['input_sha256']['engine.py'])
 def test_book_only_references_notebook_chapters(self):
  toc=json.loads((B/'myst.yml').read_text())['project']['toc']
  self.assertEqual(len(toc),20)
  for row in toc:self.assertTrue((B/row['file']).exists());self.assertTrue(row['file'].endswith('.ipynb'))
 def test_retired_versions_have_a_history_pointer(self):
  r=json.loads((B/'_provenance/consolidation.json').read_text())
  self.assertFalse(r['history_rewritten']);self.assertTrue(r['retired_files'])
  self.assertTrue(all(x['preserved_at_commit']==r['baseline_commit'] for x in r['retired_files']))
 def test_sandbox_design_cannot_be_promoted_to_results(self):
  p=json.loads((B/'_plans/civilian-protection-sandbox.json').read_text())
  API['validate_sandbox_plan'](p)
  p['execution_status']='executed'
  with self.assertRaises(AssertionError):API['validate_sandbox_plan'](p)
 def test_hidden_outcome_cannot_replace_visible_evidence(self):
  p=json.loads((B/'_plans/civilian-protection-sandbox.json').read_text())
  next(c for c in p['cases'] if c['id']=='CIV-06')['packet_assessment']['state']='known'
  with self.assertRaises(AssertionError):API['validate_sandbox_plan'](p)
 def test_manifest_projection_preserves_original_source_hash_gate(self):
  relative='catholic-ai-pilot/_provenance/book-manifest.json'
  obj=json.loads((ROOT/relative).read_text());obj['source_documents'][0]['sha256']='0'*64
  expected=json.loads((B/'_provenance/runtime-refactor.json').read_text())['protected_file_sha256'][relative]
  with tempfile.TemporaryDirectory() as directory:
   root=Path(directory);p=root/relative;p.parent.mkdir(parents=True)
   p.write_text(json.dumps(obj,indent=2,ensure_ascii=False)+'\n')
   self.assertNotEqual(API['sha'](API['preserved_runtime_document'](root,relative)),expected)
 def test_root_projection_rejects_original_cell_change(self):
  relative='CATHOLIC_PILOT.ipynb';obj=json.loads((ROOT/relative).read_text())
  obj['cells'][2]['source']=API['text'](obj['cells'][2])+' changed original'
  expected=json.loads((B/'_provenance/runtime-refactor.json').read_text())['protected_file_sha256'][relative]
  with tempfile.TemporaryDirectory() as directory:
   root=Path(directory);(root/relative).write_text(json.dumps(obj,indent=2,ensure_ascii=False)+'\n')
   self.assertNotEqual(API['sha'](API['preserved_runtime_document'](root,relative)),expected)
 def test_root_projection_only_accepts_exact_approved_append(self):
  relative='CATHOLIC_PILOT.ipynb';obj=json.loads((ROOT/relative).read_text())
  obj['cells'][0]['source']+=' fabricated execution result'
  with tempfile.TemporaryDirectory() as directory:
   root=Path(directory);(root/relative).write_text(json.dumps(obj,indent=2,ensure_ascii=False)+'\n')
   with self.assertRaises(AssertionError):API['preserved_runtime_document'](root,relative)
 def test_runtime_projection_rejects_an_extra_implementation(self):
  relative='catholic-ai-pilot/_provenance/book-manifest.json';obj=json.loads((ROOT/relative).read_text())
  obj['current_implementations'].append(copy.deepcopy(obj['current_implementations'][0]))
  with tempfile.TemporaryDirectory() as directory:
   root=Path(directory);p=root/relative;p.parent.mkdir(parents=True)
   p.write_text(json.dumps(obj,indent=2,ensure_ascii=False)+'\n')
   with self.assertRaises(AssertionError):API['preserved_runtime_document'](root,relative)
 def test_runtime_projection_rejects_an_altered_run_identity(self):
  relative='catholic-ai-pilot/_provenance/book-manifest.json';obj=json.loads((ROOT/relative).read_text())
  obj['current_implementations'][0]['run_manifest_sha256']='0'*64
  with tempfile.TemporaryDirectory() as directory:
   root=Path(directory);p=root/relative;p.parent.mkdir(parents=True)
   p.write_text(json.dumps(obj,indent=2,ensure_ascii=False)+'\n')
   with self.assertRaises(AssertionError):API['preserved_runtime_document'](root,relative)
 def test_readme_projection_requires_exact_retained_visual(self):
  with tempfile.TemporaryDirectory() as directory:
   root=Path(directory);relative='assets/research/evidence-reconstruction-method.svg'
   asset=root/relative;asset.parent.mkdir(parents=True);asset.write_bytes((ROOT/relative).read_bytes()+b' ')
   with self.assertRaises(AssertionError):API['normalized_readme'](root,(ROOT/'README.md').read_bytes())
BoundaryTests=runpy.run_path(str(B/'_tools/check_evidence.py'))['BoundaryTests']
if __name__=='__main__':unittest.main()
