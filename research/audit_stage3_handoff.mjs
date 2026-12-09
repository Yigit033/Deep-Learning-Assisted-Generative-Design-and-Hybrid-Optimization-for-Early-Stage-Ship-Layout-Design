// Read-only Stage 3 handoff audit. Node 22+, standard library only.
import {readFileSync} from "node:fs";
const paths=["research/real_vessel_source_evidence.json","research/real_revision_acquisition_evidence.json","research/real_stage3_feature_evidence.json","research/real_operator_observation_evidence.json","research/real_engineering_observation_evidence.json"];
function audit([catalog,revision,features,operator,engineering]){
 const checks=[];
 function check(id,condition){if(!condition)throw Error("Evidence audit failed: "+id);checks.push(id)}
 const c=catalog.results, r=revision.results, s=revision.summary, f=features.summary, g=features.local_gunnerus_summary;
 const acquired=c.filter(x=>x.acquisition!=="failed"), newAcquired=r.filter(x=>x.acquisition!=="failed");
 const hashOK=x=>typeof x==="string"&&/^[0-9a-f]{64}$/.test(x);
 check("unique_catalog_ids",new Set(c.map(x=>x.id)).size===c.length);
 check("valid_acquired_hashes",[...acquired,...newAcquired].every(x=>hashOK(x.sha256)));
 const hashes=new Set(acquired.map(x=>x.sha256)), newHashes=new Set(newAcquired.map(x=>x.sha256));
 const byId=new Map(c.map(x=>[x.id,x]));
 check("catalog_counts",c.length===s.cumulative_links&&acquired.length===s.cumulative_successes&&hashes.size===s.cumulative_unique&&hashes.size===f.retained_source_contents);
 check("revision_counts",r.length===s.new_links&&newAcquired.length===s.successful_links&&newHashes.size===s.new_unique&&s.prior_unique+s.new_unique===s.cumulative_unique);
 check("new_source_identity",newAcquired.every(x=>byId.get(x.id)?.sha256===x.sha256));
 check("catalog_no_admission",c.every(x=>x.training_eligible===false&&x.optimization_eligible===false)&&r.every(x=>x.training_eligible===false&&x.optimization_eligible===false));
 check("observation_counts",f.source_area_observations===operator.summary.combined_area_records&&f.source_typed_relations===operator.summary.new_typed_relations+engineering.summary.source_system_relationships);
 const pdf=features.results, inventory=features.inventory;
 check("feature_source_identity",[...pdf,...inventory].every(x=>hashOK(x.source_sha256)&&byId.get(x.source_id)?.sha256===x.source_sha256));
 check("pdf_metric_and_semantic_gate",pdf.every(x=>x.scale_m_per_pt===null&&x.approved_rooms===0&&x.training_eligible===false&&x.labels.every(l=>!l.face||(l.face.metric_area_m2===null&&l.face.room_verified===false)))&&inventory.every(x=>x.admitted_rooms===0));
 const gould=pdf.find(x=>x.source_id==="laurence_gould"), explora=pdf.find(x=>x.source_id==="ogs_explora_brochure");
 check("gould_counts",gould.labels.filter(x=>x.face).length===f.gould_label_faces&&gould.labels.filter(x=>x.face?.stable===true).length===f.gould_stable_candidates);
 check("explora_counts",explora.labels.filter(x=>x.face).length===f.explora_geometry_matches&&features.explora_requirements.length===f.explora_requirement_records);
 const clauses=revision.clauses.filter(x=>x.text_verified===true), clauseById=new Map(clauses.map(x=>[x.id,x]));
 check("clause_count_and_unique_ids",clauses.length===s.clauses_text_verified&&clauseById.size===clauses.length&&new Set(features.explora_requirements.map(x=>x.id)).size===clauses.length);
 check("clause_source_identity",features.explora_requirements.every(x=>{const cl=clauseById.get(x.id),e=x.source_clause_evidence;return cl&&e&&x.source_id===cl.source_id&&e.source_id===cl.source_id&&e.source_sha256===byId.get(cl.source_id)?.sha256&&e.text_verified===true&&e.page_hits.length>0&&JSON.stringify(e.page_hits)===JSON.stringify(cl.page_hits)}));
 check("revision_geometry_not_invented",features.explora_requirements.every(x=>x.before_geometry===null&&x.after_geometry===null&&x.mobility===null&&x.training_eligible===false&&x.optimization_eligible===false));
 check("gunnerus_feature_counts",g.room_count===f.extracted_existing_gunnerus_room_features&&g.new_pair_proximity_records===f.gunnerus_pair_features&&g.new_pair_proximity_records===g.room_count*(g.room_count-1)/2);
 check("gunnerus_no_approval",g.scale_verified===false&&g.approved_rooms===0&&g.approved_portals===0&&g.approved_decks===0&&g.optimization_eligible===false&&g.training_admitted===0);
 check("gunnerus_unknown_area_retained",g.unclassified_m2_not_free>0&&g.unclassified_m2_not_free<g.envelope_m2_working&&g.corridor_protection_overlap_m2_working>=0);
 check("no_admissions_or_synthetic",f.approved_decks===0&&f.training_admissions===0&&f.optimization_ready_actual_revision_pairs===0&&s.complete_revision_pairs===0&&s.approved_geometry===0&&s.training_admissions===0&&[s.synthetic_generated,f.synthetic_generated,g.synthetic_generated,operator.synthetic_generated,engineering.synthetic_generated].every(n=>n===0));
 return {schema:"stage3-review-handoff-v1",status:"BLOCKED_ENGINEERING_ADMISSION",evidence_integrity_pass:true,checks,source_counts:{links:c.length,successful:acquired.length,unique_contents:hashes.size,revision_clauses:clauses.length},feature_counts:{gunnerus_rooms:g.room_count,gunnerus_pairs:g.new_pair_proximity_records,gunnerus_portal_hypotheses:g.portal_hypotheses,gould_faces:f.gould_label_faces,gould_stable:f.gould_stable_candidates,explora_geometry_matches:f.explora_geometry_matches},admissions:{approved_decks:0,complete_real_revision_pairs:0,training:0,optimization_ready:0},blockers:[{id:"GUNNERUS",missing:["independent metric and scope review","physical access and protection approval","actual authorized revision request"]},{id:"GOULD",missing:["metric scale","semantic room boundaries","access labels","revision and reuse basis"]},{id:"EXPLORA",missing:["matched original and revised GA","authorized movable scope","resolve contradictory door-side evidence","review and reuse basis"]}],policy:"Report only. Never authorizes real optimization or training. No geometry is fabricated or relabelled."}
}
function regress(input){
 const cases=[
 ["count drift",x=>x[2].summary.retained_source_contents++],
 ["source substitution",x=>x[2].results[0].source_sha256="0".repeat(64)],
 ["unsupported training promotion",x=>x[0].results[0].training_eligible=true],
 ["invented scale",x=>x[2].local_gunnerus_summary.scale_verified=true],
 ["invented portal",x=>x[2].local_gunnerus_summary.approved_portals=1],
 ["invented revision",x=>x[2].explora_requirements[0].before_geometry={}],
 ["fabricated clause match",x=>x[2].explora_requirements[0].source_clause_evidence.page_hits=[999]],
 ["invented training count",x=>x[2].summary.training_admissions=1],
 ["lost room pair",x=>x[2].local_gunnerus_summary.new_pair_proximity_records--]
 ];
 return cases.map(([name,mutate])=>{const copy=JSON.parse(JSON.stringify(input));mutate(copy);try{audit(copy)}catch(e){if(String(e).includes("Evidence audit failed:"))return name;throw e}throw Error("Mutation unexpectedly accepted: "+name)})
}
const input=paths.map(p=>JSON.parse(readFileSync(new URL("../"+p,import.meta.url),"utf8")));
const report=audit(input);
if(process.argv.includes("--self-test"))report.rejected_mutations=regress(input);
console.log(JSON.stringify(report,null,2));
