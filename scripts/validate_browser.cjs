const {chromium}=require(process.env.PLAYWRIGHT_MODULE || 'playwright');const fs=require('fs');
const out=require('path').resolve(__dirname,'../outputs/location_upgrade');fs.mkdirSync(out,{recursive:true});
const dashboardURL=process.env.DASHBOARD_URL || 'http://127.0.0.1:8010';
(async()=>{const browser=await chromium.launch({channel:'chrome',headless:true,args:['--enable-unsafe-swiftshader']});const page=await browser.newPage({viewport:{width:1640,height:1100}});const errors=[];const downloads=[];
page.on('pageerror',e=>errors.push(e.message));page.on('response',r=>{if(r.url().includes('scene.glb'))downloads.push({url:r.url(),status:r.status()});});
await page.goto(dashboardURL+'/',{waitUntil:'domcontentloaded'});
await page.locator('#three-container canvas').waitFor({timeout:45000});
const results=[];
for(const test of [{id:'sydney',location:'-33.8568,151.2153'},{id:'althorp',location:'https://www.google.com/maps/@52.2800647,-1.0018243,148m/data=!3m1!1e3'}]){
 await page.locator('#tab-address').click();await page.locator('#input-address').fill(test.location);
 const geocode=page.waitForResponse(r=>r.url().includes('/api/geocode'));await page.locator('#btn-geocode').click();if((await geocode).status()!==200)throw Error('Failed geocoding');await page.waitForFunction(()=>!document.getElementById('btn-geocode').disabled);
 const promise=page.waitForResponse(r=>r.url().endsWith('/api/run')&&r.request().method()==='POST');await page.locator('#btn-run').click();const response=await promise;const job=await response.json();if(response.status()!==200)throw Error(JSON.stringify(job));
 await page.waitForFunction(()=>document.getElementById('status-text').textContent==='SUCCESS'||document.getElementById('status-text').textContent==='FAILED',{},{timeout:150000});
 const status=await (await page.request.get(dashboardURL+'/api/status')).json();if(status.status!=='success')throw Error(status.error_message);
 await page.waitForFunction(id=>document.getElementById('log-output').textContent.includes('3D GLB Model rendered successfully.')&&document.getElementById('download-glb').getAttribute('href').includes(id),job.run_id,{timeout:45000});
 // The download link can update before the asynchronous GLB loader completes.
 await page.waitForTimeout(1800);
 if(!downloads.some(d=>d.url.includes(job.run_id)&&d.status===200))throw Error('New run GLB did not load');
 await page.locator('#rtab-objects').click();const count=Number(await page.locator('#stat-count').innerText());if(count!==status.quality.objects)throw Error('Detection count not updated');
 await page.screenshot({path:out+'/'+test.id+'_browser_final.png',fullPage:true});results.push({site:test.id,run_id:job.run_id,objects:count,asset_base:status.asset_base,quality:status.quality});console.log('Verified',test.id,job.run_id,count);
}
if(errors.length)throw Error(JSON.stringify(errors));fs.writeFileSync(out+'/browser_multirun_validation.json',JSON.stringify({status:'passed',results,errors,glb_responses:downloads,checks:['coordinate and Google Maps inputs','two successive runs','new GLB loaded for each run','detection list updated','downloads point to the correct run']},null,2));await browser.close();})();
