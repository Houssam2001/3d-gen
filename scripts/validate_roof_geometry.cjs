const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright');const fs=require('fs');
(async()=>{
 const browser=await chromium.launch({channel:'chrome',headless:true,args:['--enable-unsafe-swiftshader']});const page=await browser.newPage({viewport:{width:1800,height:1100}});const errors=[];page.on('pageerror',e=>errors.push(e.message));
 const base='http://127.0.0.1:8010/static/scene-review.html?run=20261110_ditchley_roof_geometry&before=20261109_ditchley_overhead&geometry=1';
 const report={};
 for(const top of [true,false]){
  await page.goto(base+(top?'&view=top':''),{waitUntil:'domcontentloaded'});await page.waitForFunction(()=>window.reviewReady,{},{timeout:120000});await page.locator('#satellite').evaluate(img=>img.decode());
  const checked=await page.evaluate(()=>{const v=window.reviewViews[1];const materials=[];v.scene.traverse(o=>{if(o.isMesh&&/_(architecture|generic|lidar)_roof$/.test(o.name))materials.push(o.material.map===null)});return materials.length===5&&materials.every(Boolean)});if(!checked)throw Error('Geometry view still has roof textures');
  await page.evaluate(top=>{const v=window.reviewViews[1];v.controls.target.set(17,top?0:30,18);if(top){v.camera.position.set(17,5000,18);v.camera.zoom=4;v.camera.updateProjectionMatrix()}else v.camera.position.set(100,125,145);v.controls.update()},top);
  await page.waitForTimeout(600);await page.locator('.grid').screenshot({path:`outputs/roof_geometry_upgrade/ditchley_${top?'above':'angle'}_geometry.png`});
  if(!top){await page.evaluate(()=>{const v=window.reviewViews[1];let c;v.scene.traverse(o=>{if(o.name==='building_002_architecture_roof'){o.geometry.computeBoundingBox();c=o.geometry.boundingBox.getCenter(v.controls.target.clone()).applyMatrix4(o.matrixWorld)}});if(c){v.controls.target.copy(c);v.camera.position.copy(c).add(v.controls.target.clone().set(34,24,36));v.controls.update()}});await page.waitForTimeout(400);await page.locator('.grid').screenshot({path:'outputs/roof_geometry_upgrade/pavilion_geometry.png'})}
  const synchronized=await page.evaluate(()=>{const[a,b]=window.reviewViews;return a.camera.position.distanceTo(b.camera.position)<.001&&Math.abs(a.camera.zoom-b.camera.zoom)<.001});if(!synchronized)throw Error('Cameras diverged');
  await page.locator('#roof-geometry').click();const restored=await page.evaluate(()=>{let count=0;window.reviewViews[1].scene.traverse(o=>{if(o.isMesh&&/_(architecture|generic|lidar)_roof$/.test(o.name)&&o.material.map)count++});return count===5});if(!restored)throw Error('Roof imagery failed to restore');
  if(!top){await page.evaluate(()=>{const v=window.reviewViews[1];v.controls.target.set(17,30,18);v.camera.position.set(100,125,145);v.controls.update()});await page.waitForTimeout(400);await page.locator('.grid').screenshot({path:'outputs/roof_geometry_upgrade/ditchley_angle_textured.png'})}
  report[top?'above':'angle']={synchronized,geometry_only_verified:checked,texture_restore_verified:restored};
 }
 if(errors.length)throw Error(JSON.stringify(errors));
 fs.writeFileSync('outputs/roof_geometry_upgrade/browser_validation.json',JSON.stringify({status:'passed',url:base,errors,...report,...await page.evaluate(()=>window.reviewEvidence)},null,2));console.log('Overhead and oblique actual-geometry comparison and texture toggle passed.');await browser.close();
})().catch(e=>{console.error(e);process.exitCode=1});
