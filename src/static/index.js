import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';

// DOM Elements
const latInput = document.getElementById('input-lat');
const lonInput = document.getElementById('input-lon');
const widthInput = document.getElementById('input-width');
const heightInput = document.getElementById('input-height');
const addressInput = document.getElementById('input-address');
const zoomSelect = document.getElementById('input-zoom');
const buildingSource = document.getElementById('building-source');
let loadedRunId = null;
let loadingRunId = null;
let assetBase = '/api/outputs';
let resolvedLocationQuery = null;
const chkDownload = document.getElementById('chk-download');
const chkOsm = document.getElementById('chk-osm');

const btnGeocode = document.getElementById('btn-geocode');
const btnRun = document.getElementById('btn-run');
const btnCancel = document.getElementById('btn-cancel');
const btnLoadLatest = document.getElementById('btn-load-latest');
const btnFullscreen3d = document.getElementById('btn-fullscreen-3d');
const btnClearLogs = document.getElementById('btn-clear-logs');

const tabCoords = document.getElementById('tab-coords');
const tabAddress = document.getElementById('tab-address');
const contentCoords = document.getElementById('content-coords');
const contentAddress = document.getElementById('content-address');

const rtabOverview = document.getElementById('rtab-overview');
const rtabObjects = document.getElementById('rtab-objects');
const rcontentOverview = document.getElementById('rcontent-overview');
const rcontentObjects = document.getElementById('rcontent-objects');

const statusBadge = document.getElementById('status-badge');
const statusText = document.getElementById('status-text');
const logOutput = document.getElementById('log-output');
const consoleBody = document.getElementById('console-body');
const consoleHeader = document.getElementById('console-header');
const consolePanel = document.querySelector('.console-panel');

const imgPano = document.getElementById('img-panorama');
const imgDepth = document.getElementById('img-depth');
const imgHeat = document.getElementById('img-heat');

const detectionsList = document.getElementById('detections-list');
const statCount = document.getElementById('stat-count');
const statMaxH = document.getElementById('stat-max-h');

const detailsCard = document.getElementById('object-details-card');
const cardObjTitle = document.getElementById('card-obj-title');
const cardObjId = document.getElementById('card-obj-id');
const cardObjDims = document.getElementById('card-obj-dims');
const cardObjType = document.getElementById('card-obj-type');
const cardObjLevels = document.getElementById('card-obj-levels');
const closeCardBtn = document.querySelector('.close-card-btn');

// State
let map, boundsRectangle;
let threeScene, threeCamera, threeRenderer, threeControls, glbModel;
let isPolling = false;
let pollingInterval;
let selectedMesh = null;
let originalMaterials = new Map();

// Initialize application
document.addEventListener('DOMContentLoaded', () => {
    lucide.createIcons();
    initTabs();
    initMap();
    initThree();
    checkStatus();
    // Start periodic status polling
    startPolling();
});

// Tab navigation
function initTabs() {
    tabCoords.addEventListener('click', () => {
        tabCoords.classList.add('active');
        tabAddress.classList.remove('active');
        contentCoords.classList.remove('hidden');
        contentAddress.classList.add('hidden');
    });
    
    tabAddress.addEventListener('click', () => {
        tabAddress.classList.add('active');
        tabCoords.classList.remove('active');
        contentAddress.classList.remove('hidden');
        contentCoords.classList.add('hidden');
    });

    rtabOverview.addEventListener('click', () => {
        rtabOverview.classList.add('active');
        rtabObjects.classList.remove('active');
        rcontentOverview.classList.remove('hidden');
        rcontentObjects.classList.add('hidden');
    });

    rtabObjects.addEventListener('click', () => {
        rtabObjects.classList.add('active');
        rtabOverview.classList.remove('active');
        rcontentObjects.classList.remove('hidden');
        rcontentOverview.classList.add('hidden');
    });

    // Console collapse
    consoleHeader.addEventListener('click', (e) => {
        if (e.target.closest('#btn-clear-logs') || e.target.closest('#btn-clear-logs') === btnClearLogs) return;
        consolePanel.classList.toggle('collapsed');
    });

    btnClearLogs.addEventListener('click', () => {
        logOutput.textContent = "";
    });

    closeCardBtn.addEventListener('click', () => {
        detailsCard.classList.add('hidden');
        deselectMesh();
    });
}

// Leaflet Map Setup
function initMap() {
    const defaultLat = parseFloat(latInput.value);
    const defaultLon = parseFloat(lonInput.value);
    
    map = L.map('map').setView([defaultLat, defaultLon], 15);
    L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
        attribution: '&copy; OpenStreetMap contributors'
    }).addTo(map);

    map.on('click', event => { tabCoords.click(); map.panTo(event.latlng); });
    map.on('dragstart', () => tabCoords.click());

    // Initial bounding rectangle
    updateBoundsRectangle();

    // Sync input coordinates when map is panned/zoomed
    map.on('move', () => {
        const center = map.getCenter();
        latInput.value = center.lat.toFixed(6);
        lonInput.value = center.lng.toFixed(6);
        updateBoundsRectangle();
    });

    // Listen to manual input adjustments
    [latInput, lonInput, widthInput, heightInput].forEach(el => {
        el.addEventListener('input', () => {
            const lat = parseFloat(latInput.value) || 0;
            const lon = parseFloat(lonInput.value) || 0;
            if (el === latInput || el === lonInput) {
                map.panTo([lat, lon]);
            }
            updateBoundsRectangle();
        });
    });

    // Geocoding handler
    btnGeocode.addEventListener('click', performGeocode);
    addressInput.addEventListener('keydown', (e) => {
        if (e.key === 'Enter') performGeocode();
    });
}

function updateBoundsRectangle() {
    const lat = parseFloat(latInput.value) || 0;
    const lon = parseFloat(lonInput.value) || 0;
    const w = parseFloat(widthInput.value) || 200;
    const h = parseFloat(heightInput.value) || 200;

    const dlat = (h / 2.0) / 111320.0;
    const dlon = (w / 2.0) / (111320.0 * Math.cos(lat * Math.PI / 180.0));

    const southWest = L.latLng(lat - dlat, lon - dlon);
    const northEast = L.latLng(lat + dlat, lon + dlon);
    const bounds = L.latLngBounds(southWest, northEast);

    if (boundsRectangle) {
        boundsRectangle.setBounds(bounds);
    } else {
        boundsRectangle = L.rectangle(bounds, {
            color: '#e0a927',
            weight: 2,
            fillColor: '#e0a927',
            fillOpacity: 0.15
        }).addTo(map);
    }
}

async function performGeocode() {
    const query = addressInput.value.trim();
    if (!query) return;

    btnGeocode.disabled = true;
    try {
        const res = await fetch(`/api/geocode?query=${encodeURIComponent(query)}`);
        const data = await res.json();
        if (res.ok && data.lat !== undefined) {
            const result = data;
            resolvedLocationQuery = query;
            widthInput.value = Math.round(result.area_width_m);
            heightInput.value = Math.round(result.area_height_m);
            const lat = parseFloat(result.lat);
            const lon = parseFloat(result.lon);
            latInput.value = lat.toFixed(6);
            lonInput.value = lon.toFixed(6);
            
            map.setView([lat, lon], 16);
            updateBoundsRectangle();
        } else {
            alert(`Location "${query}" not found.`);
        }
    } catch (e) {
        console.error("Geocoding failed", e);
    } finally {
        btnGeocode.disabled = false;
    }
}

// Three.js 3D Viewport Setup
function initThree() {
    const container = document.getElementById('three-container');
    const w = container.clientWidth;
    const h = container.clientHeight;

    threeScene = new THREE.Scene();
    threeScene.background = new THREE.Color('#020408');
    
    // Grid Helper & Lights
    const gridHelper = new THREE.GridHelper(2000, 100, 0x334155, 0x1e293b);
    gridHelper.position.y = -0.1;
    threeScene.add(gridHelper);

    const ambientLight = new THREE.AmbientLight(0xffffff, 1.6);
    threeScene.add(ambientLight);

    const dirLight = new THREE.DirectionalLight(0xffffff, 2.2);
    dirLight.position.set(200, 400, 200);
    dirLight.castShadow = true;
    threeScene.add(dirLight);

    // Camera
    threeCamera = new THREE.PerspectiveCamera(50, w / h, 0.1, 8000);
    threeCamera.position.set(300, 250, 400);

    // Renderer
    threeRenderer = new THREE.WebGLRenderer({ antialias: true });
    threeRenderer.setSize(w, h);
    threeRenderer.setPixelRatio(window.devicePixelRatio);
    threeRenderer.shadowMap.enabled = true;
    container.appendChild(threeRenderer.domElement);

    // Orbit Controls
    threeControls = new OrbitControls(threeCamera, threeRenderer.domElement);
    threeControls.enableDamping = true;
    threeControls.dampingFactor = 0.05;
    threeControls.maxPolarAngle = Math.PI / 2.05; // Don't go below ground
    threeControls.minDistance = 2;
    threeControls.maxDistance = 3000;

    // Raycaster for object clicking
    const raycaster = new THREE.Raycaster();
    const mouse = new THREE.Vector2();

    container.addEventListener('click', (event) => {
        const rect = threeRenderer.domElement.getBoundingClientRect();
        mouse.x = ((event.clientX - rect.left) / rect.width) * 2 - 1;
        mouse.y = -((event.clientY - rect.top) / rect.height) * 2 + 1;

        raycaster.setFromCamera(mouse, threeCamera);
        const intersects = raycaster.intersectObjects(threeScene.children, true);

        if (intersects.length > 0) {
            // Find first ancestor node containing useful name
            let hitObject = intersects[0].object;
            let current = hitObject;
            let resolvedName = current.name;
            
            while (current && (!resolvedName || resolvedName === "")) {
                current = current.parent;
                if (current) resolvedName = current.name;
            }

            if (resolvedName) {
                // Focus mesh
                highlightMesh(hitObject);
                displayObjectDetails(resolvedName);
            }
        }
    });

    // Window Resize
    window.addEventListener('resize', onWindowResize);

    // Fullscreen action
    btnFullscreen3d.addEventListener('click', () => {
        if (!document.fullscreenElement) {
            container.requestFullscreen().catch(err => {
                alert(`Error enabling fullscreen: ${err.message}`);
            });
        } else {
            document.exitFullscreen();
        }
    });

    // Animation Loop
    function animate() {
        requestAnimationFrame(animate);
        threeControls.update();
        threeRenderer.render(threeScene, threeCamera);
    }
    animate();
}

function onWindowResize() {
    const container = document.getElementById('three-container');
    const w = container.clientWidth;
    const h = container.clientHeight;
    
    threeCamera.aspect = w / h;
    threeCamera.updateProjectionMatrix();
    threeRenderer.setSize(w, h);
}

// Visual highlighting
function highlightMesh(mesh) {
    deselectMesh();
    selectedMesh = mesh;
    
    // Save original material
    if (mesh.material && !originalMaterials.has(mesh)) {
        originalMaterials.set(mesh, mesh.material);
    }
    
    // Add glowing selection overlay (or overlay color)
    if (mesh.material) {
        mesh.material = new THREE.MeshStandardMaterial({
            color: 0x00a8ff,
            roughness: 0.2,
            metalness: 0.1,
            emissive: 0x005588
        });
    }
}

function deselectMesh() {
    if (selectedMesh && originalMaterials.has(selectedMesh)) {
        selectedMesh.material = originalMaterials.get(selectedMesh);
        selectedMesh = null;
    }
}

function displayObjectDetails(nodeName) {
    // Expected format: way/building ID (e.g. object_001_roof, object_001_walls)
    // Parse the ID
    const parts = nodeName.split('_');
    const id = parts[0] + '_' + parts[1]; // e.g. "object_001"
    
    detailsCard.classList.remove('hidden');
    cardObjTitle.textContent = nodeName.replace(/_/g, ' ').toUpperCase();
    cardObjId.textContent = id;
    cardObjType.textContent = nodeName.includes('roof') ? 'Roof Surface' : (nodeName.includes('walls') ? 'Side Walls' : 'Procedural Mesh');
    cardObjDims.textContent = 'Calculating...';
    cardObjLevels.textContent = 'N/A';

    // Fetch details from local list if exists
    const listItems = document.querySelectorAll('.detection-list-item');
    listItems.forEach(item => {
        if (item.dataset.id === id) {
            cardObjTitle.textContent = item.querySelector('.det-title').textContent;
            cardObjId.textContent = item.dataset.osmId || id;
            cardObjDims.textContent = item.dataset.dims;
            cardObjLevels.textContent = item.dataset.levels || 'N/A';
        }
    });
}

// Load GLB Scene
function loadGLBModel(url) {
    const loader = new GLTFLoader();
    
    // Show loading text in log
    appendLog("\nLoading 3D GLB Model into viewport...\n");
    
    const requestedRun = loadingRunId;
    loader.load(url, (gltf) => {
        if (requestedRun !== loadingRunId) return;
        // Clear previous model
        if (glbModel) {
            deselectMesh();
            glbModel.traverse(child => {
                if (!child.isMesh) return;
                child.geometry?.dispose();
                for (const material of (Array.isArray(child.material) ? child.material : [child.material])) {
                    if (!material) continue;
                    for (const value of Object.values(material)) if (value?.isTexture) value.dispose();
                    material.dispose();
                }
            });
            originalMaterials.clear();
            threeScene.remove(glbModel);
        }
        
        glbModel = gltf.scene;
        
        // Compute bounding box to center camera
        const box = new THREE.Box3().setFromObject(glbModel);
        const center = box.getCenter(new THREE.Vector3());
        const size = box.getSize(new THREE.Vector3());
        
        // Translate model to align center to (0, 0, 0)
        glbModel.position.set(-center.x, -box.min.y, -center.z);
        const radius = Math.max(size.x, size.y, size.z, 1);
        threeCamera.near = Math.max(0.05, radius / 10000);
        threeCamera.far = radius * 30;
        threeCamera.position.set(radius * 0.9, radius * 0.8, radius * 0.9);
        threeCamera.updateProjectionMatrix();
        threeControls.maxDistance = radius * 12;
        
        threeScene.add(glbModel);
        
        // Set camera controls lookAt
        threeControls.target.copy(new THREE.Vector3(0, size.y / 2, 0));
        
        // Hide overlay
        document.getElementById('viewport-overlay').classList.add('hidden');
        loadedRunId = requestedRun;
        loadingRunId = null;
        appendLog("3D GLB Model rendered successfully.");
    }, 
    (xhr) => {
        const percent = Math.round((xhr.loaded / xhr.total) * 100);
        if (percent > 0) {
            appendLog(`3D Model downloading: ${percent}%...`);
        }
    }, 
    (error) => {
        appendLog(`Error loading GLB model: ${error.message}`);
        loadingRunId = null;
        console.error(error);
    });
}

// Pipeline Execution
btnRun.addEventListener('click', startPipelineRun);
btnCancel.addEventListener('click', cancelPipelineRun);
btnLoadLatest.addEventListener('click', () => {
    loadingRunId = loadedRunId;
    loadGLBModel(`${assetBase}/scene.glb`);
});

async function startPipelineRun() {
    btnRun.disabled = true;
    btnCancel.disabled = false;
    
    const requestData = {
        lat: parseFloat(latInput.value),
        lon: parseFloat(lonInput.value),
        area_width_m: parseFloat(widthInput.value),
        area_height_m: parseFloat(heightInput.value),
        zoom: parseInt(zoomSelect.value),
        tile_grid: 3,
        building_source: buildingSource.value,
        scene_detail: document.getElementById('scene-detail').value,
        trees: document.getElementById('tree-mode').value,
        max_tree_height_m: Number(document.getElementById('tree-height').value),
        download_tiles: chkDownload.checked,
        use_osm: chkOsm.checked
    };

    if (tabAddress.classList.contains('active') && addressInput.value.trim()) {
        requestData.location = addressInput.value.trim();
        if (resolvedLocationQuery !== addressInput.value.trim()) {
            requestData.lat = null;
            requestData.lon = null;
        }
    }

    appendLog("\n=== Submitting Run Request to FastAPI server ===");
    try {
        const response = await fetch('/api/run', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(requestData)
        });
        const data = await response.json();
        if (response.ok) {
            appendLog(`Server: ${data.status}. command: ${data.command}`);
            statusBadge.className = "status-badge status-running";
            statusText.textContent = "RUNNING...";
            // Automatically open console log pane if collapsed
            consolePanel.classList.remove('collapsed');
        } else {
            appendLog(`Error: ${data.detail}`);
            btnRun.disabled = false;
            btnCancel.disabled = true;
        }
    } catch (err) {
        appendLog(`Connection Error: ${err.message}`);
        btnRun.disabled = false;
        btnCancel.disabled = true;
    }
}

async function cancelPipelineRun() {
    appendLog("\nSending cancellation request...");
    try {
        const response = await fetch('/api/cancel', { method: 'POST' });
        const data = await response.json();
        appendLog(`Server cancellation result: ${data.status}`);
    } catch (err) {
        appendLog(`Cancellation request failed: ${err.message}`);
    }
}

// Polling & Status
function startPolling() {
    if (isPolling) return;
    isPolling = true;
    pollingInterval = setInterval(checkStatus, 2000);
}

async function checkStatus() {
    try {
        const res = await fetch('/api/status');
        const data = await res.json();
        
        // Update Logs Console
        if (data.logs) {
            // Check if user is scrolled to bottom
            const isScrolledToBottom = consoleBody.scrollHeight - consoleBody.clientHeight <= consoleBody.scrollTop + 10;
            
            logOutput.textContent = data.logs;
            
            if (isScrolledToBottom || data.status === "running") {
                consoleBody.scrollTop = consoleBody.scrollHeight;
            }
        }

        // Update Badge Status
        if (data.status === "running") {
            statusBadge.className = "status-badge status-running";
            statusText.textContent = "RUNNING...";
            btnRun.disabled = true;
            btnCancel.disabled = false;
        } else if (data.status === "success") {
            statusBadge.className = "status-badge status-success";
            statusText.textContent = "SUCCESS";
            btnRun.disabled = false;
            btnCancel.disabled = true;
            
            // Check if glb exists and load it if not loaded
            assetBase = data.asset_base;
            if (loadedRunId === null && loadingRunId === null && data.quality) {
                const center = data.quality.source_status?.imagery?.center_wgs84;
                if (center) {
                    latInput.value = center[0]; lonInput.value = center[1];
                    const area = data.quality.source_status.imagery.area_m;
                    if (area) { widthInput.value = area[0]; heightInput.value = area[1]; }
                    map.setView(center, 16);
                }
            }
            if (data.outputs.glb && data.run_id !== loadedRunId && data.run_id !== loadingRunId) {
                loadingRunId = data.run_id;
                loadGLBModel(`${assetBase}/scene.glb`);
                loadDetections();
                updateAssets(data.outputs);
            }
            const notes = (data.quality?.warnings || []).join(' ');
            const sources = data.quality?.source_status || {};
            const credits = [sources.imagery?.provider === 'Esri World Imagery' ? 'Imagery: Esri and contributors' : 'Supplied imagery'];
            if (['available','cached'].includes(sources.osm?.status)) credits.push('Map data © OpenStreetMap contributors');
            if (sources.lidar?.status === 'available') credits.push('Terrain: Environment Agency LiDAR');
            else if (sources.terrain?.status === 'available') credits.push('Terrain: Copernicus DEM / Open-Meteo');
            if ((sources.trees?.count || 0) > 0) credits.push('Trees: Poly Haven / Rico Cilliers (CC0)');
            document.getElementById('data-credit').textContent = credits.join(' · ');
            document.getElementById('quality-note').textContent = notes || 'Approximate scene. Building heights and unseen surfaces are not independently validated.';
            document.getElementById('download-glb').href = `${assetBase}/scene.glb`;
            document.getElementById('download-glb').classList.remove('hidden');
        } else if (data.status === "failed") {
            statusBadge.className = "status-badge status-failed";
            statusText.textContent = "FAILED";
            btnRun.disabled = false;
            btnCancel.disabled = true;
            if (data.error_message) {
                appendLog(`Pipeline Error: ${data.error_message}`);
            }
        } else {
            statusBadge.className = "status-badge status-idle";
            statusText.textContent = "SYSTEM IDLE";
            btnRun.disabled = false;
            btnCancel.disabled = true;
        }

        // Handle load latest button visibility
        if (data.outputs.glb) {
            btnLoadLatest.classList.remove('hidden');
        } else {
            btnLoadLatest.classList.add('hidden');
        }

    } catch (err) {
        console.error("Failed to fetch status from FastAPI server", err);
    }
}

// Update 2D assets dashboard
function updateAssets(outputs) {
    const ts = new Date().getTime(); // cache buster
    
    if (outputs.panorama_enhanced) {
        imgPano.src = `${assetBase}/panorama_enhanced.png?t=${ts}`;
        imgPano.nextElementSibling.classList.add('hidden');
    }
    if (outputs.depth_map) {
        imgDepth.src = `${assetBase}/depth_map.png?t=${ts}`;
        imgDepth.nextElementSibling.classList.add('hidden');
    }
    if (outputs.heat_map) {
        imgHeat.src = `${assetBase}/heat_map.png?t=${ts}`;
        imgHeat.nextElementSibling.classList.add('hidden');
    }
}

// Load detected objects
async function loadDetections() {
    try {
        const res = await fetch(`${assetBase}/dimensions.json`);
        if (!res.ok) return;
        const dims = await res.json();
        
        detectionsList.innerHTML = "";
        
        let count = 0;
        let maxHeight = 0;
        
        const items = Array.isArray(dims) ? dims : (dims.objects || []);
        items.forEach(item => {
            count++;
            const h = parseFloat(item.height_m) || 0;
            if (h > maxHeight) maxHeight = h;
            
            const li = document.createElement('li');
            li.className = "detection-list-item";
            li.dataset.id = item.object_id || `object_${count}`;
            li.dataset.osmId = item.details?.osm_id || '';
            li.dataset.dims = `${item.width_m}m x ${item.length_m}m x ${item.height_m}m`;
            li.dataset.levels = item.details?.building_levels || item.details?.floors_estimate || 'N/A';
            
            const left = document.createElement('div'); left.className = 'det-left';
            const title = document.createElement('span'); title.className = 'det-title';
            title.textContent = `${item.details?.name || item.label || 'Building'} (${item.object_id})`;
            const meta = document.createElement('span'); meta.className = 'det-meta';
            meta.textContent = `W:${item.width_m}m | L:${item.length_m}m | H:${item.height_m}m`;
            const badge = document.createElement('span'); badge.className = 'det-badge';
            badge.textContent = item.method || 'Unknown';
            left.append(title, meta); li.append(left, badge);
            
            li.addEventListener('click', () => {
                // Focus in Three.js Scene
                if (glbModel) {
                    glbModel.traverse(child => {
                        if (child.name.startsWith(li.dataset.id)) {
                            highlightMesh(child);
                            displayObjectDetails(child.name);
                            
                            // Adjust camera lookat
                            const box = new THREE.Box3().setFromObject(child);
                            const center = box.getCenter(new THREE.Vector3());
                            threeControls.target.copy(center);
                        }
                    });
                }
            });
            
            detectionsList.appendChild(li);
        });

        statCount.textContent = count;
        statMaxH.textContent = `${maxHeight.toFixed(1)}m`;

    } catch (e) {
        console.error("Error loading detections list", e);
    }
}

// Logger helper
function appendLog(msg) {
    logOutput.textContent += "\n" + msg;
    consoleBody.scrollTop = consoleBody.scrollHeight;
}
