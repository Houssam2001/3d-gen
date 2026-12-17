"""Append traceable research evidence without inventing benchmark results."""
from pathlib import Path
import json,hashlib
from docx.shared import Inches,Pt
from docx.enum.text import WD_ALIGN_PARAGRAPH


def append_research_evidence(c):
    root,out,D=c['ROOT'],c['OUT'],c['D']
    h,p,table,link,bookmark=c['heading'],c['paragraph'],c['table'],c['hyperlink'],c['bookmark']
    figures=c['fig_titles']
    recorded=json.loads((root/'outputs/famous_place_test_2026-11-09/coverage_assessment.json').read_text())
    earlier=json.loads((root/'outputs/workflow_review/maps_search_2026-11-06/classified_observations.json').read_text())
    sites=[next(r for r in earlier if r['id']=='althorp'),next(r for r in recorded if r['id']=='ditchley'),next(r for r in recorded if r['id']=='jam'),next(r for r in recorded if r['id']=='london_control')]
    inventory=[]
    def evidence(identifier,path,claim):
        source=root/path
        record={'id':identifier,'path':str(path),'claim':claim,'bytes':source.stat().st_size,'sha256':hashlib.sha256(source.read_bytes()).hexdigest()}
        inventory.append(record);return record
    claims=[
      ('T1','outputs/roof_geometry_upgrade/tests.log','Recorded final regression run reports 62 tests and OK.'),
      ('T2','outputs/roof_geometry_upgrade/browser_validation.json','Actual overhead and angled GLBs, camera synchronization and roof imagery switch passed.'),
      ('T3','outputs/roof_geometry_upgrade/artifact_validation.json','Recorded finite geometry, changed roof elevations, exported normals and GLB hash.'),
      ('M1','outputs/runs/20261110_ditchley_roof_geometry/scene.glb','Actual exported Ditchley model underlying the final comparisons.'),
      ('M2','outputs/runs/20261107_althorp_lidar/scene.glb','Historical Althorp model with supplied elevation evidence.'),
      ('M3','outputs/runs/20261109_jam_general/scene.glb','Jam export; the retained 65 m tag does not establish accurate minaret shape.'),
      ('V1','assets/trees/polyhaven_tree_small_02.glb','Locally adapted realistic reference tree used by the renderer.'),
      ('V2','assets/trees/manifest.json','Creator, CC0 notice, asset checksum and preparation status.'),
      ('V3','outputs/tree_realism/artifact_validation.json','Recorded tree proposal, grounding and display-size artifact checks.'),
      ('V4','assets/trees/LICENSE.txt','Bundled tree asset licences and attribution.'),
      ('C0','outputs/famous_place_test_2026-11-09/coverage_assessment.json','Dated Ditchley, Jam and covered London control observations.'),
      ('C1','outputs/workflow_review/maps_search_2026-11-06/classified_observations.json','Dated Althorp observation and other accepted/rejected candidates.')]
    records={identifier:evidence(identifier,Path(path),claim) for identifier,path,claim in claims}
    expected=json.loads((root/'outputs/roof_geometry_upgrade/artifact_validation.json').read_text())['glb_sha256'];assert records['M1']['sha256']==expected
    manifest=json.loads((root/'assets/trees/manifest.json').read_text());tree=next(a for a in manifest['assets'] if a.get('style')=='realistic');assert records['V1']['sha256']==tree['sha256']
    log=(root/claims[0][1]).read_text();assert 'Ran 62 tests' in log and '\nOK\n' in log

    h('Appendix G Research evidence for the selected tests',1,True)
    p('This appendix separates published sources, official site descriptions, dated coverage observations and executable artefact records. A paper can justify a research question; a site listing can identify a landmark; saved outputs can demonstrate what the software produced. None of these automatically constitutes institutional approval or independent proof of geometric accuracy.')
    table(['Evidence class','What it supports','What it does not establish'],[
      ('Research literature','Biljecki and Ito (2021) and Fan, Feng and Biljecki (2025) motivate attention to imagery gaps and facade visibility.','Current Street View absence at every project site.'),
      ('Official site sources','Althorp Estate, Historic England and UNESCO establish place identity or architectural context.','Missing Street View, permission to enter, or accuracy of this program.'),
      ('Dated coverage observations','Saved active-layer views show what was visible at stated coordinates, zoom and time.','Permanent absence of all panoramas, or a completed metadata API audit.'),
      ('Tests and exported models','Archived logs, GLBs and manifests support specific functional and geometric checks.','Survey accuracy, validated species or a verified individual-tree inventory.')],[1.35,2.55,2.53])
    p('The sources used to describe a landmark are deliberately not cited as evidence that it lacks Street View. That narrower claim comes from the dated map observations on the following pages. Google (n.d.a) provides the metadata-query terminology; no successful authenticated metadata field audit is claimed here.')

    h('Model and tree evidence',2)
    p('The final Ditchley model and the adapted tree asset were re-hashed while preparing this appendix. Their full SHA-256 values agree with the retained validation record and asset manifest respectively. Hash agreement identifies a file; it does not certify that the represented building or tree matches reality. The research evidence index stores the full hashes, relative paths, file sizes and scoped claims.')
    table(['ID','Record','Supported finding'],[(r['id'],r['path'],r['claim']) for r in [records['T1'],records['T2'],records['T3'],records['M1'],records['M2'],records['M3'],records['V1'],records['V2']]],[.38,3.1,2.95])
    p('The test log records “Ran 62 tests” and “OK”. These are retained execution results, not a claim that an external examiner approved the test design. The browser record confirms actual model loading in both camera modes and removal/restoration of roof image maps. The geometry record compares roof elevations between model versions and separately states that independent accuracy was not measured.')
    p('For tree appearance, the creator page identifies Tree Small 02 by Rico Cilliers and Poly Haven publishes its CC0 asset licence (Poly Haven, n.d.a; n.d.b). The bundled asset is an adapted browser model, not an unmodified download or a scan of a tree at Ditchley. Its 58,884 triangles and the 541 canopy proposals are separate facts: the former concerns the reference mesh, the latter an unverified scene segmentation result.')
    p('Full machine-readable record: research_evidence_index.json in the report output folder. The companion evidence table can be reproduced from the source files listed above. Sources and test cases must not be represented as independent validation merely because they are accessible online.')

    identities={
      'althorp':('Althorp house and internal grounds','Althorp Estate (n.d.), official estate website','https://althorp.com/','The official estate page establishes the place being studied. It does not report Google Street View coverage. The observation concerns the house, stables and internal grounds, not every surrounding public road.'),
      'ditchley':('Ditchley house and internal grounds','Historic England (n.d.), List Entry 1251422','https://historicengland.org.uk/listing/the-list/list-entry/1251422','The listing identifies the house and flanking pavilions and supplies architectural context. It does not establish the map coverage result or provide independently measured roof dimensions for this model.'),
      'jam':('Minaret of Jam','UNESCO World Heritage Centre (n.d.), Minaret and Archaeological Remains of Jam','https://whc.unesco.org/en/list/211/','UNESCO describes a 65 m minaret, corroborating the nominal height used in the mapped example. This agreement does not validate taper, balconies, brickwork or the exported three dimensional shape.'),
      'london_control':('Westminster positive control','Google Maps active Street View overlay','https://www.google.com/maps/@51.5007,-0.1246,17z','Visible connected routes and panorama markers confirm that the layer was displaying coverage in this control view. This is a methodological control, not a no-coverage study site.')}
    exported=[]
    for i,site in enumerate(sites,1):
        identifier=site['id'];title,source_label,source_url,scope=identities[identifier]
        source_image=Path(site['screenshot']);assert source_image.exists()
        relative=source_image.relative_to(root);record=evidence('S'+str(i),relative,'Dated coverage screenshot for '+identifier)
        D.add_page_break();p(title,'Heading 2')
        timestamp=site['checked_at_utc'];finding='Visible Street View coverage in the control' if identifier=='london_control' else 'No route lines or panorama markers visible in the inspected view'
        p(f"Recorded coordinate: {site['lat']}, {site['lon']}. Zoom: {site['z']}. Observation time: {timestamp} (UTC).")
        p('Recorded finding: '+finding+'. '+scope)
        q=p('');q.paragraph_format.keep_with_next=True;q.alignment=WD_ALIGN_PARAGRAPH.CENTER
        run=q.add_run();run.add_picture(str(source_image),width=Inches(6.43));run._r.xpath('.//wp:docPr')[0].set('descr','Historical Google Maps Street View overlay screenshot for '+title)
        caption_title=f'Figure G{i} '+title
        q=p('','Caption');q.add_run(caption_title+'. ').bold=True;q.add_run('Unmodified archived view with the imagery layer enabled. Map data © 2026 Google. Retained UI and map attribution are visible.');bookmark(q,'evidence_figure_'+identifier);figures.append((caption_title,'evidence_figure_'+identifier))
        q=p('Identity or control source: ');link(q,source_label,source_url)
        q=p('Map coordinate link: ');link(q,f"https://www.google.com/maps/@{site['lat']},{site['lon']},{site['z']}z",f"https://www.google.com/maps/@{site['lat']},{site['lon']},{site['z']}z")
        p(f"Saved screenshot: {relative}. SHA-256 prefix: {record['sha256'][:16]}. Full digest in the evidence index.").runs[0].font.size=Pt(9.5)
        exported.append({k:site[k] for k in ['id','lat','lon','z','checked_at_utc','streetview_layer_open']})
    p('Interpretation rule: these are historical visual observations at the recorded extent and zoom. Ordinary place photographs are not equivalent to interactive panoramas. Results may change with new uploads or different searches. Where coverage is essential to a later claim, repeat a declared-radius metadata query and inspect the target facade, preserving raw status and date.')

    h('Appendix H External benchmarks for future evaluation',1,True)
    p('The following are official research datasets that could strengthen a future evaluation. They were checked as sources for this report; they were not downloaded, executed or used to calculate any reported score. Dataset availability and published results by other researchers are not evidence that this program has passed those benchmarks.')
    table(['Source','Possible evaluation','Limits'],[
      ('ISPRS Vaihingen','Held-out building/tree class masks and surface context.','Semantic labels do not identify individual trees or verify detailed roof architecture.'),
      ('WHU Building Dataset','Building extraction against declared reference masks or outlines.','Footprint performance does not establish roof height, facade or tree accuracy.')],[1.55,2.55,2.33])
    p('ISPRS (n.d.) provides Vaihingen orthophoto patches, aligned DSMs and labelled data for part of the benchmark. The input imagery uses near-infrared, red and green bands, so it must not be silently treated as ordinary RGB. Its reference labels can support declared building or vegetation segmentation evaluation; a DSM used for construction cannot simultaneously be called an independent height test. Georeferencing and band handling need adapters before use with this project’s current UK raster loader.')
    q=p('Official source: ');link(q,'ISPRS 2D Semantic Labeling Vaihingen','https://www.isprs.org/resources/datasets/benchmarks/UrbanSemLab/2d-sem-label-vaihingen.aspx')
    p('Wuhan University GPCV (n.d.) publishes building annotations with aerial and satellite imagery and declared training, validation and test partitions. It is suitable for a separately specified footprint-extraction experiment. Its aerial imagery is a different acquisition domain from the project’s satellite examples. No WHU result, dataset licence approval or compatibility of the current pipeline is implied by this source listing.')
    q=p('Official source: ');link(q,'WHU Building Dataset','https://gpcv.whu.edu.cn/data/building_dataset.html')
    p('A defensible future protocol should select test areas before tuning, keep test labels out of fitting and parameter selection, declare resampling and registration, and report footprint intersection-over-union and tree-class precision/recall with failure cases. If assessing individual trees, obtain appropriate instance labels. If assessing metric roof geometry, use independent survey or reserved observations. Confirm the applicable dataset access and reuse conditions when obtaining the files.')
    p('Suggested dissertation statement: “The implemented workflow was tested with archived software, model and browser checks. Official ISPRS and WHU datasets were identified for subsequent independent evaluation; no benchmark accuracy results are claimed in this study.”')
    result={'compiled_on':'2026-11-10','purpose':'Claim-scoped research evidence; not institutional approval or an independent accuracy certificate','records':inventory,'coverage_observations':exported,'integrity_checks':{'ditchley_glb_matches_record':True,'tree_asset_matches_manifest':True,'recorded_log_has_62_tests_and_OK':True},'benchmarks_executed':False,'benchmarks':[{'name':'ISPRS Vaihingen','url':'https://www.isprs.org/resources/datasets/benchmarks/UrbanSemLab/2d-sem-label-vaihingen.aspx'},{'name':'WHU Building Dataset','url':'https://gpcv.whu.edu.cn/data/building_dataset.html'}]}
    (out/'research_evidence_index.json').write_text(json.dumps(result,indent=2))
