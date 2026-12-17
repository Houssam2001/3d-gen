"""Report revisions based on supplied supervisor feedback and retained evidence."""
import json,re
from PIL import Image,ImageDraw,ImageFont

def revise(root,out,figures,tables):
    results=json.loads((out/'evaluation_results.json').read_text())
    text=(root/'outputs/dissertation_2026-11-10_with_evidence/report_body.txt').read_text()
    def section(name,body):
        nonlocal text
        pattern=r'(?m)(^## '+re.escape(name)+r'\n)[\s\S]*?(?=^#|\Z)'
        text,n=re.subn(pattern,lambda m:m[1]+body.strip()+'\n\n',text);assert n==1,name
    def flow(filename,title,steps):
        image=Image.new('RGB',(1200,1180),'white');d=ImageDraw.Draw(image)
        f=ImageFont.truetype('/System/Library/Fonts/Supplemental/Arial.ttf',26)
        fb=ImageFont.truetype('/System/Library/Fonts/Supplemental/Arial Bold.ttf',30)
        d.text((50,25),title,font=fb,fill='black')
        for i,(label,description) in enumerate(steps):
            y=90+i*178
            d.rounded_rectangle((55,y,1145,y+130),radius=8,fill='#f1f4f6',outline='#425567',width=2)
            d.text((80,y+16),label,font=fb,fill='black')
            d.multiline_text((80,y+60),description,font=f,fill='black',spacing=7)
            if i<len(steps)-1:
                d.line((600,y+131,600,y+165),fill='#425567',width=3)
                d.polygon([(600,y+173),(590,y+158),(610,y+158)],fill='#425567')
        image.save(out/filename)
    flow('fig_roof_algorithm.png','Roof reconstruction and evidence checks',[
      ('1  Validate source grids','Aligned north-up DSM and DTM in EPSG 27700; reject invalid coverage'),
      ('2  Register roof sampling','Require at least three agreeing buildings; retain mapped XY and terrain'),
      ('3  Fit supported surfaces','Connected planes or local robust completion from trusted roof returns'),
      ('4  Test explicit roof families','Accept a gable or hip only when support and error gates pass; otherwise retain surface'),
      ('5  Construct mesh','Clip cells to footprint and holes; split triangles at accepted creases'),
      ('6  Export and inspect','Write GLB normals and provenance; compare geometry without roof imagery')])
    flow('fig_tree_algorithm.png','Vegetation proposals and tree asset placement',[
      ('1  Select evidence path','First-return DSM plus DTM when available; otherwise image-only proposals'),
      ('2  Exclude buildings','Buffer footprints; combine relative height and RGB vegetation support'),
      ('3  Separate canopy regions','Smooth height, detect peaks and apply watershed; reject weak or narrow regions'),
      ('4  Choose supported centres','Interior height and distance score; estimate crown radii and ground level'),
      ('5  Scale a licensed reference mesh','Preserve proportions; apply source-height, crown-size and 18 m display constraints'),
      ('6  Save uncertain proposals','Retain source and display heights separately; record inferred species and shape')])
    figures.update({
      'roof_algorithm':('fig_roof_algorithm.png','Figure 7 Roof reconstruction algorithm','Implemented source validation, surface selection and crease-aware triangulation. A rejected explicit roof retains the regularised source surface; sparse evidence uses labelled approximations.'),
      'tree_algorithm':('fig_tree_algorithm.png','Figure 8 Vegetation and tree placement algorithm','Elevation-based canopy proposals and the distinct display-scaling stage. The image-only branch estimates canopy positions and heights more weakly. Source: tree_canopies.py, general_enhancement.py and tree_assets.py.')})
    tables['approaches']=('Table 4 Comparison of reconstruction approaches',
       ['Approach','Method','Dataset or inputs','Advantage','Limitation','Evaluation metrics'],[
       ('COLMAP (n.d.)','SfM followed by multi-view stereo','Overlapping images with viewpoint diversity','Recovers geometry from image correspondence','Single overhead image lacks needed viewpoints','Reprojection error; independent point distances where reference exists'),
       ('Depth Pro (Bochkovskii et al., 2024)','Trained monocular depth model','Real and synthetic training; ETH3D, Middlebury and other tests','Metric depth and sharp boundaries','Satellite-domain transfer requires validation','Depth threshold accuracy; AbsRel; boundary measures'),
       ('Sat2City (Hua et al., 2025)','Sparse voxels and cascaded latent diffusion','Synthetic paired city and height-map dataset','Generates geometry and appearance','Learned priors can invent site-specific structure','COV and MMD with CD/EMD; participant ratings'),
       ('Mapped extrusion','Footprints with tagged or assumed heights','OSM outlines and roof attributes','Cheap, explicit geographic topology','Missing tags yield uniform roofs and heights','Footprint overlap; independent height error if available'),
       ('Proposed workflow','Mapped geometry, optional raster fitting and licensed assets','Site crops, OSM, optional EA DSM/DTM','Traceable surfaces and inspectable fallback decisions','Source dependence and limited roof families','Synthetic MAE/RMSE; source residuals; mesh constraints; sensitivity')])
    tables['contribution']=('Table 5 Contribution and dependency boundaries',['Origin','Component','Contribution boundary'],[
       ('Original prototype','Acquisition, panorama stages and optional named AI adapters','Starting integration; audited rather than claimed as newly invented'),
       ('Third-party resources','OSM, EA rasters, SciPy, Shapely, Trimesh and Poly Haven tree','Data, algorithms and asset authorship remain with their providers'),
       ('Project development','Run isolation, provenance and shared geographic processing','Repairs execution and preserves evidence across locations'),
       ('Project development','Roof selection, crease-aware clipping and canopy integration','Implements inspectable geometry and controlled asset placement'),
       ('Project evaluation','Retained comparisons and new component experiments','Measures bounded improvements and exposes remaining failure modes')])
    tables['parameters']=('Table 6 Parameters and their justification',['Setting','Reason for selection','Status and sensitivity'],[
       ('Roof tolerance 0.35 m','Accept near-planar support while suppressing isolated returns','Engineering setting; not a certified EA error bound'),
       ('At least 60 roof samples; rectangularity at least 0.90','Avoid fitting elaborate families to sparse or irregular footprints','Conservative model eligibility; excludes some valid complex roofs'),
       ('Rise at least 0.8 m; support at least 70% within 0.65 m','Prevent weak evidence creating unsupported pitched roofs','Model-selection heuristic; synthetic trials reveal family confusion'),
       ('Score at most 0.60 m; 25% and 0.15 m gain over plane','Require meaningful improvement over a simpler explanation','Fixed in this experiment; no global optimum claimed'),
       ('Canopy height 4–55 m; green component fraction above 0.22','Filter low vegetation and require some colour support despite shade','Plausibility and segmentation gates; crown labels still needed'),
       ('Peak separation about 4 m; region area at least 18 m²','Reduce duplicate peaks and tiny regions at metre raster resolution','Can merge close trees and omit young or small crowns'),
       ('Display cap 18 m, plus crown-size bound','Limit visually oversized repeated assets while retaining source values','Cap sweep 12/18/24 m and uncapped; a rendering choice, not biology')])
    tables['roof_numeric']=('Table 7 Historical Ditchley geometry comparison',['Building','Median change m','Initial source residual m','Proposed source residual m'],[(r['building'],f"{r['median_height_change_m']:.3f}",f"{r['before_source_residual_median_m']:.3f}",f"{r['after_source_residual_median_m']:.3f}") for r in results['historic_roof_changes']])
    tables['synthetic']=('Table 8 Synthetic roof comparison on new test coordinates',['Truth family','Model accepted / runs','Plane MAE m','Proposed MAE m','Plane RMSE m','Proposed RMSE m'],[(r['kind'].replace('_',' '),f"{r['accepted']}/{r['runs']}",f"{r['baseline_mae_m']:.4f}",f"{r['proposed_mae_m']:.4f}",f"{r['baseline_rmse_m']:.4f}",f"{r['proposed_rmse_m']:.4f}") for r in results['synthetic_summary']])
    tables['tree_sensitivity']=('Table 9 Tree display cap sensitivity',['Cap m','Additional placements capped','Median height m','95th percentile m','Maximum m'],[(str(r['cap_m']) if r['cap_m'] is not None else 'None',str(r['additional_cap_affected']),f"{r['median_display_m']:.2f}",f"{r['p95_display_m']:.2f}",f"{r['max_display_m']:.2f}") for r in results['tree_cap_sensitivity']])
    tables['locations']=('Table 10 Consolidated geographic results',['Location and input','Extent m','Objects','Tree proposals','GLB MB','Evidence boundary'],[
      ('Ditchley, elevation','500 × 500','5','541','16.87','Finite export; all five roofs changed'),
      ('Althorp, elevation','500 × 500','2','Not assessed in this run','3.35','Courtyard and source-derived height checks'),
      *[({'sydney':'Sydney','new_york':'New York','althorp_image_only':'Althorp'}[r['id']]+', image only',f"{r['extent_m'][0]} × {r['extent_m'][1]}",str(r['objects']),str(r['trees']),f"{r['glb_mb']:.2f}",'Functional artifact checks passed') for r in results['locations']],
      ('Jam, image only','500 × 500','2','Not assessed here','4.19','Valid export; taper and ornament remain inaccurate')])
    tables['verification']=('Table 2 Complementary evaluation components',['Component and reference','Metric or check','Claim boundary'],[
      ('Synthetic analytic roofs','MAE, RMSE and projected area error','Known ideal geometry; model-family bias remains'),
      ('Historical site roofs','Initial/proposed median source residual','Construction-source agreement, not external accuracy'),
      ('Tree placement sensitivity','Cap-affected count and height distribution','Display behaviour, not detection precision or recall'),
      ('Software and portability','62 tests; GLB constraints; selected site results','Functional reliability, not worldwide fidelity'),
      ('Independent survey and usability','Not completed','No site accuracy score or participant outcome')])
    section('Context and rationale', '''Satellite imagery supports inspection of buildings and landscapes where direct access or street level imagery is insufficient. Roofs and site layout are visible, while walls and sheltered spaces remain ambiguous. Converting these observations into a three dimensional scene can help a reviewer inspect spatial relationships, but visual detail can also make inferred structures appear measured. This project investigates reconstruction that remains useful without concealing that uncertainty.

Biljecki and Ito (2021) review street imagery applications, while Fan, Feng and Biljecki (2025) examine coverage and facade visibility in London. Their findings motivate attention to missing observations rather than establish absence at the project sites. The local coverage evidence instead consists of dated active-overlay inspections, including a covered control. A nearby panorama and a visible target facade are different kinds of evidence.

The research gap addressed here is an integration and evaluation gap in the inherited prototype: an overhead-to-scene workflow lacked a defensible connection between source geometry, plausible detail and testable reconstruction claims. Existing learned systems study generation or depth under their own data assumptions; conventional multi-view reconstruction requires additional views. Neither automatically supplies a locally repeatable, source-traceable workflow for these sparse-view heritage cases. This project does not claim that procedural reconstruction or provenance is new in the wider literature. Its contribution is their concrete integration and critical evaluation within the available artefact and data constraints.''')
    section('Problem and scope', '''The research question is: how can mapped footprints and optional elevation observations improve an approximate satellite-based scene while keeping inferred content and evaluation limits inspectable? The central problem is not recovering every hidden surface from arbitrary pixels. It is deciding what geometry the available evidence supports and showing where a simpler approximation remains necessary.

The scope covers geographic cropping, building topology, terrain, roof surfaces, inferred facade appearance, canopy proposals, licensed tree instances and GLB inspection. It excludes interiors, structural analysis, survey certification and training a new neural network. The report title is Satellite Image to 3D Scene Reconstruction. Satellite AI Fusion 3D remains the historical software name. The evaluated methodology primarily uses computational geometry, robust optimisation and procedural rendering; optional AI adapters do not justify describing these results as trained AI reconstruction.''')
    section('Street imagery and evidence gaps', '''Street imagery and building visibility have unequal spatial coverage. Biljecki and Ito (2021) provide the application context; Fan, Feng and Biljecki (2025) show why road coverage does not establish facade observation. Their London study supports the research motivation, not a global claim that famous places lack imagery.

Google's metadata documentation distinguishes successful panorama queries from ZERO_RESULTS and request errors (Google, n.d.a). Permission or quota failures therefore remain unknown coverage outcomes. The project records coordinates, zoom, time and the active overlay for visual checks. These observations identify the inspected extent and date rather than permanent absence. Appendix G retains the screenshots and control.''')
    section('Image translation segmentation and depth', '''Image translation and segmentation address useful intermediate tasks. Pix2pix learns paired image mappings (Isola et al., 2017), while Segment Anything provides promptable masks (Kirillov et al., 2023). Neither a texture nor a mask independently supplies metric roof height. No trained pix2pix model or SAM checkpoint executed in the evaluated default path.

Monocular depth methods offer another alternative. Ranftl et al. (2019) examine cross-domain generalisation, and Depth Pro estimates metric depth from a single image (Bochkovskii et al., 2024). Its evaluations include perspective-image datasets rather than these estate crops. Transfer to overhead viewing geometry requires a separate experiment; the prototype's heuristic depth image cannot inherit a paper's metrics merely by using its name.''')
    section('Generative reconstruction and the implemented alternative', '''Sat2City learns geometry and appearance from synthetic paired city data using sparse voxels and cascaded diffusion (Hua et al., 2025). It demonstrates a generative alternative, but its training domain and evaluation differ from geographically faithful reconstruction at these sites. The local procedural adapter does not reproduce that research model. Hunyuan3D similarly informs asset-generation possibilities rather than validate the reported workflow (Zhao et al., 2025).

Table 4 compares alternatives by their actual input requirements and evaluation targets. COLMAP's multi-view correspondence route needs overlapping views (COLMAP, n.d.). Mapped extrusion can operate with fewer observations but loses roof structure. The proposed method extends that explicit route with optional observed surfaces, conservative model selection and inspectable geometry. The comparison concerns suitability, not a head-to-head performance ranking.

[[TABLE approaches]]

This choice follows the gap: mapped topology preserves a geographic constraint, elevation rasters constrain height, and conditional fallback avoids inventing a detailed roof when evidence is weak. Learned alternatives require validated checkpoints and a relevant transfer dataset; multi-view reconstruction requires views not supplied by a single crop. The selected workflow is therefore feasible and auditable with the available inputs. Its cost is dependence on mapping completeness and raster resolution. It cannot claim superiority in reconstruction accuracy because the competing systems were not executed on a common benchmark.''')
    section('User needs and derived requirements', '''User needs come from project requests and iterative scene inspection rather than a representative participant study. The recurring tasks are choosing a location, generating a scene without depending on Street View, comparing satellite and exported geometry, and improving future runs through shared code. Requests about jagged roofs exposed the difference between surface geometry and texture appearance.

[[TABLE requirements]]

A researcher needs source records and repeatable parameters. A reviewer needs linked camera views and a way to hide roof textures. A developer needs bounded failures and changes in the shared pipeline. These needs produce separate acceptance criteria: an exported file, a correctly clipped roof and an accurate real building are not interchangeable outcomes. Missing buildings or absent elevation evidence should remain visible limitations rather than trigger fabricated completeness.''')
    section('Relationship to the project aims', '''O1 concerns repeatable inputs and records; O2 concerns topology and supported roof construction; O3 concerns plausible vegetation proposals and controlled assets. Linked inspection addresses O4. Portability checks and critical experiments address O5, while source attribution and uncertainty address O6. Table 5 distinguishes the inherited starting point from dependencies and the implementation evaluated here.

[[TABLE contribution]]

The original work is a system-level engineering contribution, not a new optimisation primitive. It connects source selection, conditional roof modelling, crease-aware clipping and vegetation scaling with retained evidence. SciPy fitting, watershed segmentation and mesh export remain established techniques. The shared path handles future inputs, while an optional Althorp reference profile contains site-specific authored detail. Those additions remain excluded from claims of automatic generalisation. The development history demonstrates project changes, but does not independently establish sole authorship of every pre-existing line.''')
    section('Iterative development and evidence control', '''Development followed iterative engineering: execute the prototype, preserve a failure, implement a bounded change and retain comparable outputs. The initial audit found panorama filename collisions, inconsistent point limits, unlabelled fallbacks and procedural adapters described using AI research names. These findings justified both implementation repairs and narrower scientific claims (Project records, 2026).

Each run retains inputs, parameters, package information and artifact hashes. Historical comparisons remain tied to their original outputs. The new evaluation adds analytic component experiments and a cap sweep without changing the reconstruction code. It records its own date and source hashes. This separates evidence collected during development from an experiment performed later for evaluation, and prevents a current test pass from retrospectively proving an earlier version correct.''')
    section('Tools and geographic processing', '''Python supports inspectable numerical and geometric processing. NumPy and SciPy handle arrays, robust fitting and filtering; Shapely preserves polygon boundaries and holes; pyproj handles coordinate transforms. Pillow reads images and raster metadata, and Trimesh packages meshes as GLB. FastAPI and Three.js connect generated files to an interactive viewer. These tools support intermediate inspection without requiring an unverified neural checkpoint.

Fractional tile cropping preserves the requested centre and physical extent. Mapped coordinates transform into the local scene rather than using pixels as metres. The supplied LiDAR branch requires matching north-up EPSG:27700 DSM and DTM grids and metre elevations. It rejects incompatible coverage. This restriction makes the UK experiment reproducible but limits worldwide raster portability. Acquisition dates remain unresolved for some composite sources, so geographic agreement cannot prove temporal consistency.''')
    section('Buildings facades and roof appearance', '''Mapped footprints, courtyards and building parts define the scene topology. Explicit heights take priority over fallback assumptions. Roof attributes supply procedural forms where appropriate, and supplied elevation surfaces refine geometry when available. Walls meet reconstructed roof elevations instead of remaining disconnected flat extrusions.

The shared appearance code adds facade materials and generic window patterns. It improves visual readability but does not observe hidden windows. Roof textures likewise depict overhead pixels on an approximate surface. Comparing neutral materials and textured views exposes that distinction. Authored Althorp details remain separately identified; they cannot demonstrate that the shared method recovered heritage architecture at an unseen location.''')
    section('Roof elevations and explicit geometry', '''The roof algorithm first validates compatible elevation grids. A relative sampling adjustment requires agreement across at least three buildings, while mapped XY and terrain remain fixed. Trusted roof returns feed connected-plane fitting or a supported local surface. Sparse evidence triggers a robust approximation rather than preserving unmatched spikes. Figure 7 summarises the implemented choices.

[[FIG roof_algorithm]]

For sufficiently rectangular and supported footprints, explicit gabled and hipped candidates compete with a robust tilted plane. Their fitting score is median absolute residual plus 0.35 times the 80th-percentile absolute residual. A small repeated-bay penalty favours simpler explanations. Acceptance requires sufficient rise, supported samples and a meaningful improvement over the plane. Rejection retains the regularised source surface in the complete pipeline; the isolated experiment uses an explicitly declared plane fallback.

The accepted surface supplies mesh elevations. Clipped grid cells preserve footprint concavities and courtyard holes, while explicit ridge and valley breaklines split triangles at creases. Exported normals support neutral-material inspection. This combination addresses visible jaggedness without claiming recovery of every chimney or dormer. Roof-family eligibility and selection remain heuristic, which the synthetic experiment tests directly.''')
    section('Tree detection and reusable assets', '''The elevation path forms canopy height from first-return DSM minus DTM. RGB support helps exclude non-vegetation, while buffered building polygons reduce roof detections. Connected elevated regions pass support gates, smoothed height peaks seed watershed segmentation, and interior scores select positions within supported crowns. Shape and clearance checks filter proposals. Figure 8 separates detection from display scaling.

[[FIG tree_algorithm]]

The image-only branch uses colour and crown-size assumptions, so its evidence is weaker. Both branches save proposals rather than claim verified individual trees. Poly Haven's Tree Small 02 by Rico Cilliers supplies the adapted CC0 reference geometry (Poly Haven, n.d.a; n.d.b). Uniform scaling preserves its proportions. Display height uses the minimum of source height, a crown-size constraint and the 18 m cap, with a 0.5 m floor. Stored source height remains unchanged.

[[FIG tree]]

Thresholds in Table 6 are engineering choices responding to noisy surfaces, weak support and visually oversized assets. They are not universal biological or survey constants. The original development did not conduct an exhaustive parameter search. The cap sweep therefore tests a specific rendering decision, while segmentation thresholds still require independent crown labels and broader sensitivity work.

[[TABLE parameters]]''')
    section('Participant information and institutional review', '''The supplied Student Ethical Review Record 14674 identifies Houssam Machmech, supervisor Ramya Anandan and the project Satellite Image to 3D Scene Reconstruction. It records no human participants and completion of Research Data Management Training. The supplied email acknowledges submission and provides the application copy; it does not state an approval decision. Appendix B therefore records submission evidence without inventing an approval date or conditions.

The supplied UWE participant-information guidance, version 2 issued April 2023, applies to a possible later participant study (UWE Bristol, 2023). It calls for voluntary participation, activities, risks, withdrawal arrangements, contacts and an accompanying privacy notice. Any changed protocol should go through the supervisor and appropriate institutional review before recruitment. No participant results appear in this evaluation. Fields left as Select one in the application copy remain unspecified, rather than being recoded as No.''')
    section('Evaluation strategy and recorded reliability', '''Evaluation uses four complementary components, each with its own reference and claim boundary (Table 2). Historical site residuals examine source consistency. New analytic roofs test geometric prediction at withheld coordinates. A tree-cap sweep measures display sensitivity. Regression and geographic artifact checks examine reliability and portability. No external survey or participant study supplies an overall accuracy score.

[[TABLE verification]]

The regression suite passed all 62 tests again on 11 December 2026; the retained November run also reports 62. These are repeated checks of an evolving suite, not 124 independent tests. Synthetic tests cover ridges, repeated bays, alignment and footprint clipping. Recorded browser checks load actual GLBs, synchronize views and remove or restore roof imagery. Offline checks exercise local execution. These strengthen software reliability but cannot certify real-world geometry.

For each synthetic family, five seeds generate 0.05 m Gaussian noise on a 0.7 m grid inside an eroded footprint. The robust-plane baseline and current roof selector use identical noisy samples. Evaluation then uses 2,000 new continuous coordinates per trial with heights from an independently written analytic formula. MAE averages absolute height errors; RMSE takes the square root of mean squared errors. Projected triangle area error measures mesh coverage, not detected-footprint accuracy. The 20 trials yield 40,000 evaluation points, but the independent experimental units remain the 20 trials.''')
    section('Althorp and cross-location results', '''Althorp's early scene assigned a 9 m fallback to both main buildings. Supplied LiDAR produced source 95th-percentile estimates of approximately 13.77 m for the house and 11.13 m for the stable block. Figure 2 compares the initial and refined representations. This is quantitative change from an initial assumption, not an error reduction against independent surveyed total height.

[[FIG althorp]]

Table 10 consolidates selected geographic outputs, with units and data paths distinguished. Object counts include mapped parts and do not measure completeness. Sydney's export success does not imply accurate Opera House shells. New York retains a 443.2 m mapped height, while some other buildings still use assumptions. Jam retains a nominal 65 m minaret height but poorly captures taper and ornament. Kailash previously exported valid terrain with no mapped buildings, illustrating an appropriate empty result in strict mode.

[[TABLE locations]]

The table compares functionality and scene scale rather than rank reconstruction quality. Different extents, source availability and tree methods make raw object counts incomparable as performance scores. Cached acquisition times were not repeated under controlled conditions, so they are omitted as speed benchmarks. Independent footprint labels and roof references are needed before comparing accuracy across locations.''')
    section('Ditchley geometry appearance and vegetation', '''The final Ditchley scene covers 500 by 500 m with five building objects and 541 estimated canopy proposals. Figures 4–6 compare retained GLBs in neutral roof materials. Their matching extent and synchronized cameras expose changed three dimensional geometry rather than a texture-only improvement.

[[FIG ditchley_above]]

[[FIG ditchley_angle]]

[[TABLE roof_numeric]]

Table 7 reports every building rather than selecting the most favourable pavilion. Median source residual decreases in all five records, while median geometric changes vary substantially. These are historical initial-versus-proposed diagnostics. Alignment and sampling also changed, and the source participates in reconstruction, so the residual decrease is neither a controlled ablation nor independently measured accuracy. The broad main-house roof remains shallow where evidence supports near-horizontal sections.

[[FIG pavilion]]

[[TABLE synthetic]]

Table 8 provides the controlled component comparison missing from the historical sequence. Across five replicates per family, fitting reduces mean height error relative to the same-sample robust plane on pitched roofs. The flat control retains the plane in all five trials. Maximum projected area relative error is below 9 × 10⁻¹⁶, supporting numerical coverage of the supplied footprint, not correctness of the footprint itself.

The result also reveals failure. Correct pitched family and bay count occur in only 10 of 15 trials: the selector misidentifies three gables and two double gables as hipped forms. Small affected end regions produce RMSE values much larger than MAE for those families. Low central error therefore does not establish architectural correctness. The test shapes belong to supported families and use light noise; they do not test irregular heritage roofs, vegetation contamination or missing observations. The baseline is a declared plane ablation, not a rerun of the complete original prototype.

[[TABLE tree_sensitivity]]

The tree sweep holds all 541 saved proposals and the adapted asset fixed. A 12 m cap additionally constrains 157 placements after crown-size scaling; 18 m constrains 19; 24 m constrains none. Median display height remains about 10 m. Without a cap, maximum display height is about 22.89 m. Thus the crown constraint already explains much of the size control, and 18 m mainly trims the upper tail. It is defensible as a conservative presentation choice, not an optimum inferred from tree biology. Neither this sweep nor asset realism measures detection precision, recall or species fidelity.''')
    section('Street View findings and validity threats', '''Historical active-overlay views found no visible routes or panorama markers within inspected Althorp and Ditchley grounds and the Jam crop. A covered Westminster view acts as a control. Table 3 declares the coordinate and zoom scope. Other candidates with visible panorama dots were excluded from strict no-imagery examples. No authenticated metadata field audit establishes exhaustive panorama absence.

[[TABLE coverage]]

External validity is limited by purposive sampling and repeated development on English estates. Synthetic fitting and evaluation coordinates are separate, but both follow the same analytic families. Historical residuals depend on construction sources and inferred registration. Roof selection can fit central samples while extrapolating the wrong ends. Trees can merge or produce false proposals. Source acquisition dates and the UK raster restriction add geographic and temporal uncertainty. These threats require separate reference data rather than more attractive renderings.''')
    section('Evaluation of the development approach', '''Iterative development successfully transformed visible defects into preserved and testable changes. However, repeated visual tuning risks favouring familiar sites. Neutral roof materials, complete per-building tables and failed family classifications reduce selective reporting. Complementary metrics are essential because low MAE, valid topology and plausible appearance answer different questions.

The strongest evidence supports reliable integration and bounded component improvements. A stronger follow-up should hold out entire unseen buildings and acquire independent roof and crown annotations. ISPRS and WHU remain candidate segmentation or footprint benchmarks, not completed experiments. They cannot supply survey truth for every roof detail. A user study could assess understanding of uncertainty after appropriate ethical review; no usability benefit is inferred merely from working camera controls.''')
    section('Summary and extent of achievement', '''The project contributes an inspectable reconstruction framework that combines mapped topology, optional elevation evidence and procedural appearance within a repeatable local workflow. Its original contribution lies in connecting conservative surface selection, crease-aware mesh construction and controlled tree placement to evidence records and linked geometry inspection. It advances the practice of this artefact beyond a visually persuasive prototype by making specific improvements measurable and unsupported detail identifiable.

O1 is substantially met through isolated runs and manifests. O2 is partially met: actual roof geometry improves, but synthetic family confusion and absent survey truth limit accuracy claims. O3 is met as canopy proposals and realistic asset placement, with explicit scale sensitivity; an individual-tree inventory remains unvalidated. O4 is met through satellite, overhead, oblique and neutral-material views. O5 combines successful functional portability with bounded quantitative experiments, while representative site accuracy and usability remain outstanding. O6 gains clearer attribution, ethical boundaries and separation of observations from inference.

The original problem is partly solved. The system can generate usable scenes without depending on Street View and can explain why its components differ in evidential strength. It does not universally recover hidden architecture from one satellite image. The new evaluation demonstrates that improved numerical fit can coexist with the wrong roof family, which supports retaining explicit rejection paths and multiple evaluation measures. No new trained AI method or superiority over published neural systems is claimed. The contribution is therefore an evaluated integration and diagnostic framework, with conclusions proportional to the available evidence.''')
    section('Future work', '''Future work should first test entire held-out locations with independent height and footprint references, including complex roofs beyond the current model families. Roof evaluation should distinguish eaves, ridges and end geometry rather than rely on average height error alone. Canopy labels would enable precision, recall and merged-crown analysis. A wider parameter study should address support thresholds, noise and raster resolution. Additional CRS and band adapters would improve data portability. Trained depth or generative models require separately documented inference and transfer evaluation. Any participant comparison should follow the supervisor's approved protocol and assess understanding of uncertainty as well as task completion.''')
    # Replace abstract with a concise account of the final evaluated methodology.
    abstract='''This project develops and evaluates an inspectable workflow for approximate three dimensional reconstruction from satellite imagery, mapped footprints and optional elevation rasters. Its research gap concerns the inherited prototype's weak connection between source evidence, plausible visual detail and defensible evaluation. Computational geometry and procedural reconstruction provide the evaluated methodology; optional AI adapters remain outside validated inference claims. Contributions connect conditional roof fitting and crease-aware meshing with canopy proposals, realistic licensed assets and reproducible evidence records. Historical Althorp and Ditchley experiments show changed geometry and improved construction-source agreement. A new 20-trial analytic experiment compares roof fitting with an identical-input plane baseline using 40,000 withheld-coordinate evaluations. Height errors decrease on pitched examples, but correct pitched roof family and bay count occur in only 10 of 15 trials. A cap sweep shows that the 18 m display limit additionally affects 19 of 541 tree proposals after crown-size scaling. The 62-test regression suite passes again. These complementary results support a reusable, auditable reconstruction framework while exposing limits in model selection and geographic fidelity. Independent site surveys, labelled tree crowns and participant evaluation remain necessary before broader accuracy or usability claims.'''
    text=re.sub(r'\A# Abstract\n[\s\S]*?(?=\n# Chapter 1)',lambda m:'# Abstract\n'+abstract+'\n',text)
    # Number exhibits in reading order and update prose references consistently.
    table_map={4:1,1:2,5:3,6:4,2:5,10:6,7:7,8:8,9:9,3:10}
    figure_map={1:1,7:2,8:3,3:4,2:5,4:6,5:7,6:8}
    text=re.sub(r'Table (\d+)',lambda m:'Table '+str(table_map[int(m[1])]),text)
    text=re.sub(r'Figure (\d+)',lambda m:'Figure '+str(figure_map[int(m[1])]),text)
    text=text.replace('Figures 4–6','Figures 6–8')
    for key,(title,headers,rows) in list(tables.items()):
        number=int(re.match(r'Table (\d+)',title)[1]);tables[key]=(re.sub(r'^Table \d+','Table '+str(table_map[number]),title),headers,rows)
    for key,(filename,title,caption) in list(figures.items()):
        number=int(re.match(r'Figure (\d+)',title)[1]);figures[key]=(filename,re.sub(r'^Figure \d+','Figure '+str(figure_map[number]),title),caption)
    (out/'report_body.txt').write_text(text)
    return text
