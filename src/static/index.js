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
const gridSelect = document.getElementById('input-grid');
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
        const res = await fetch(`https://nominatim.openstreetmap.org/search?format=json&q=${encodeURIComponent(query)}`);
        const data = await res.json();
        if (data && data.length > 0) {
            const result = data[0];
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

    const ambientLight = new THREE.AmbientLight(0xffffff, 0.7);
    threeScene.add(ambientLight);

    const dirLight = new THREE.DirectionalLight(0xffffff, 1.2);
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
    
    loader.load(url, (gltf) => {
        // Clear previous model
        if (glbModel) {
            threeScene.remove(glbModel);
        }
        
        glbModel = gltf.scene;
        
        // Compute bounding box to center camera
        const box = new THREE.Box3().setFromObject(glbModel);
        const center = box.getCenter(new THREE.Vector3());
        const size = box.getSize(new THREE.Vector3());
        
        // Translate model to align center to (0, 0, 0)
        glbModel.position.x += (glbModel.position.x - center.x);
        glbModel.position.z += (glbModel.position.z - center.z);
        glbModel.position.y += (glbModel.position.y - box.min.y); // Floor on grid
        
        threeScene.add(glbModel);
        
        // Set camera controls lookAt
        threeControls.target.copy(new THREE.Vector3(0, size.y / 2, 0));
        
        // Hide overlay
        document.getElementById('viewport-overlay').classList.add('hidden');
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
        console.error(error);
    });
}

// Pipeline Execution
btnRun.addEventListener('click', startPipelineRun);
btnCancel.addEventListener('click', cancelPipelineRun);
btnLoadLatest.addEventListener('click', () => {
    loadGLBModel('/api/outputs/scene.glb');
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
        tile_grid: parseInt(gridSelect.value),
        download_tiles: chkDownload.checked,
        use_osm: chkOsm.checked
    };

    if (tabAddress.classList.contains('active') && addressInput.value.trim()) {
        requestData.location = addressInput.value.trim();
        requestData.lat = null;
        requestData.lon = null;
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
            
            if (isScrolledToBottom || state.status === "running") {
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
            if (data.outputs.glb && !glbModel) {
                loadGLBModel('/api/outputs/scene.glb');
                loadDetections();
            }
            updateAssets(data.outputs);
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
        imgPano.src = `/api/outputs/panorama_enhanced.png?t=${ts}`;
        imgPano.nextElementSibling.classList.add('hidden');
    }
    if (outputs.depth_map) {
        imgDepth.src = `/api/outputs/depth_map.png?t=${ts}`;
        imgDepth.nextElementSibling.classList.add('hidden');
    }
    if (outputs.heat_map) {
        imgHeat.src = `/api/outputs/heat_map.png?t=${ts}`;
        imgHeat.nextElementSibling.classList.add('hidden');
    }
}

// Load detected objects
async function loadDetections() {
    try {
        const res = await fetch('/api/outputs/dimensions.json');
        if (!res.ok) return;
        const dims = await res.json();
        
        detectionsList.innerHTML = "";
        
        let count = 0;
        let maxHeight = 0;
        
        dims.forEach(item => {
            count++;
            const h = parseFloat(item.height_m) || 0;
            if (h > maxHeight) maxHeight = h;
            
            const li = document.createElement('li');
            li.className = "detection-list-item";
            li.dataset.id = item.object_id || `object_${count}`;
            li.dataset.dims = `${item.width_m}m x ${item.length_m}m x ${item.height_m}m`;
            li.dataset.levels = item.building_levels || 'N/A';
            
            li.innerHTML = `
                <div class="det-left">
                    <span class="det-title">${item.label || 'Building'} (${item.object_id})</span>
                    <span class="det-meta">W:${item.width_m}m | L:${item.length_m}m | H:${item.height_m}m</span>
                </div>
                <span class="det-badge">${item.method || 'OSM'}</span>
            `;
            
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
