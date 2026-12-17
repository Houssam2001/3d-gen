const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright');
const fs=require('fs');
(async()=>{
 const browser=await chromium.launch({channel:'chrome',headless:true,args:['--enable-unsafe-swiftshader']});
 const page=await browser.newPage({viewport:{width:1800,height:1150}});
 const errors=[],failures=[];
 page.on('pageerror',e=>errors.push(e.message));page.on('requestfailed',r=>failures.push(r.url()));
 const url='http://127.0.0.1:8010/static/scene-review.html?run=20261109_ditchley_overhead&before=20261109_ditchley_structure&view=top';
 await page.goto(url,{waitUntil:'domcontentloaded'});
 await page.waitForFunction(()=>window.reviewReady,{},{timeout:120000});
 await page.locator('#satellite').evaluate(img=>img.decode());
 await page.waitForTimeout(600);
 await page.locator('.grid').screenshot({path:'outputs/overhead_building_upgrade/ditchley_above_full.png'});
 await page.locator('#building-detail').click();await page.waitForTimeout(800);
 const cameras=await page.evaluate(()=>{const[a,b]=window.reviewViews;return {
  orthographic:a.camera.isOrthographicCamera&&b.camera.isOrthographicCamera,
  north_up:a.camera.up.z===-1&&b.camera.up.z===-1,
  synchronized:a.camera.position.distanceTo(b.camera.position)<.001&&Math.abs(a.camera.zoom-b.camera.zoom)<.0001,
  zoom:b.camera.zoom,reference_transform:document.getElementById('satellite').style.transform,
  observed_roof_maps:(()=>{let count=0;b.scene.traverse(o=>{if(o.name.endsWith('_architecture_roof')&&o.material?.map?.image?.width)count++});return count})()
 }});
 if(!cameras.orthographic||!cameras.north_up||!cameras.synchronized||cameras.zoom<=1||!cameras.reference_transform.includes('scale(')||cameras.observed_roof_maps!==5)throw Error(JSON.stringify(cameras));
 await page.locator('.grid').screenshot({path:'outputs/overhead_building_upgrade/ditchley_above_detail.png'});
 await page.screenshot({path:'outputs/overhead_building_upgrade/ditchley_above_page.png',fullPage:true});
 const metadata=await page.request.get('http://127.0.0.1:8010/api/runs/20261109_ditchley_overhead/scene_metadata.json');
 if(metadata.status()!==200)throw Error('Metadata unavailable');
 const meta=await metadata.json();
 if(!meta.objects.every(o=>o.details.roof_appearance.source==='registered input satellite image'&&o.details.roof_appearance.height_inferred_from_texture===false))throw Error('Roof provenance missing');
 const download=await page.request.get('http://127.0.0.1:8010/api/runs/20261109_ditchley_overhead/scene.glb');
 if(download.status()!==200||(await download.body()).subarray(0,4).toString()!=='glTF')throw Error('Invalid GLB download');
 await page.goto('http://127.0.0.1:8010/static/scene-review.html?run=20261109_ditchley_overhead&view=top',{waitUntil:'domcontentloaded'});
 await page.waitForFunction(()=>window.reviewReady,{},{timeout:120000});await page.locator('#building-detail').click();
 const singleTop=await page.evaluate(()=>{const[a,b]=window.reviewViews;return a.camera.isOrthographicCamera&&b.camera.zoom>1&&Math.abs(a.camera.zoom-b.camera.zoom)<.0001&&a.camera.position.distanceTo(b.camera.position)<.001});
 if(!singleTop)throw Error('Top-view controls diverged without a baseline');
 await page.goto('http://127.0.0.1:8010/static/scene-review.html?run=20261109_ditchley_overhead',{waitUntil:'domcontentloaded'});
 await page.waitForFunction(()=>window.reviewReady,{},{timeout:120000});await page.locator('#building-detail').click();await page.waitForTimeout(400);
 const perspective=await page.evaluate(()=>window.reviewViews[1].camera.isPerspectiveCamera);
 if(!perspective)throw Error('3D camera changed');
 await page.locator('.grid').screenshot({path:'outputs/overhead_building_upgrade/ditchley_oblique.png'});
 if(errors.length||failures.length)throw Error(JSON.stringify({errors,failures}));
 fs.writeFileSync('outputs/overhead_building_upgrade/browser_validation.json',JSON.stringify({status:'passed',url,errors,failures,cameras,roof_provenance_verified:true,download_verified:true,single_top_mode_verified:singleTop,perspective_mode_verified:perspective,...await page.evaluate(()=>window.reviewEvidence)},null,2));
 console.log('Overhead GLB rendering, five observed roof maps, synchronized cameras and satellite zoom, provenance and download passed.');
 await browser.close();
})().catch(e=>{console.error(e);process.exitCode=1});
