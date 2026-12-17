import os
import shutil
import traceback
from pathlib import Path
from utils import ensure_dir

class Hunyuan3DClient:
    _disabled = False

    def __init__(self, cache_dir="cache/hunyuan3d_cache", space_name=None, hf_token=None, use_local=False, model_id=None):
        import os
        self.cache_dir = Path(cache_dir)
        ensure_dir(self.cache_dir)
        self.space_name = space_name or os.environ.get("HUNYUAN3D_SPACE_NAME", "tencent/Hunyuan3D-2")
        self.model_id = model_id or os.environ.get("HUNYUAN3D_MODEL_ID", "tencent/Hunyuan3D-2")
        self.hf_token = hf_token or os.environ.get("HF_TOKEN")
        self.use_local = use_local or (os.environ.get("USE_LOCAL_HUNYUAN3D", "").lower() == "true")
        self._client = None
        self._local_pipeline = None
        
    def get_client(self):
        if self._client is None:
            from gradio_client import Client
            print(f"Connecting to hosted Hunyuan3D Space '{self.space_name}'...")
            self._client = Client(self.space_name, token=self.hf_token)
        return self._client

    def _generate_3d_mesh_local(self, image_path, object_id):
        import torch
        import trimesh
        
        cache_file = self.cache_dir / f"hunyuan_{object_id}.glb"
        
        try:
            if self._local_pipeline is None:
                device = "mps" if torch.backends.mps.is_available() else "cpu"
                dtype = torch.float16
                print(f"  [Hunyuan3D-Local] Loading local pipeline on device '{device}' with dtype '{dtype}' from model '{self.model_id}'...")

                if "HY-World" in self.model_id or "HunyuanWorld" in self.model_id:
                    from hyworld2.worldrecon.pipeline import WorldMirrorPipeline
                    self._local_pipeline = WorldMirrorPipeline.from_pretrained(
                        self.model_id,
                        enable_bf16=(dtype == torch.bfloat16 or dtype == torch.float16)
                    )
                else:
                    from hy3dgen.shapegen import Hunyuan3DDiTFlowMatchingPipeline
                    self._local_pipeline = Hunyuan3DDiTFlowMatchingPipeline.from_pretrained(
                        self.model_id,
                        device=device,
                        dtype=dtype
                    )

            if "HY-World" in self.model_id or "HunyuanWorld" in self.model_id:
                # Running HY-World-2.0 locally
                output_sub_dir = self.cache_dir / f"hyworld_{object_id}"
                output_sub_dir.mkdir(parents=True, exist_ok=True)
                print(f"  [Hunyuan3D-Local] Running HY-World-2.0 pipeline on {image_path}...")
                result_dir = self._local_pipeline(
                    input_path=str(image_path),
                    output_path=str(output_sub_dir)
                )
                
                # Check for GLB/OBJ/PLY in output directory
                result_path = Path(result_dir or output_sub_dir)
                glb_files = list(result_path.glob("**/*.glb"))
                obj_files = list(result_path.glob("**/*.obj"))
                ply_files = list(result_path.glob("**/*.ply"))

                mesh_file = None
                if glb_files:
                    mesh_file = glb_files[0]
                elif obj_files:
                    mesh_file = obj_files[0]
                elif ply_files:
                    mesh_file = ply_files[0]

                if mesh_file:
                    loaded = trimesh.load(str(mesh_file))
                    if isinstance(loaded, trimesh.Scene):
                        geoms = list(loaded.geometry.values())
                        if geoms:
                            loaded = trimesh.util.concatenate(geoms)
                    loaded.export(str(cache_file))
                    print(f"  [Hunyuan3D-Local] Successfully generated, converted and cached 3D mesh: {cache_file}")
                    return str(cache_file)
                else:
                    raise ValueError(f"No mesh file (.glb, .obj, .ply) found in HY-World output directory: {result_path}")
            else:
                # Existing Hunyuan3D-2 generation
                local_steps = int(os.environ.get("HUNYUAN3D_LOCAL_STEPS", "15"))
                mesh_list = self._local_pipeline(
                    image=str(image_path),
                    num_inference_steps=local_steps,
                    octree_resolution=256,
                    output_type='trimesh'
                )[0]

                combined = trimesh.util.concatenate(mesh_list)
                combined.export(str(cache_file))
                print(f"  [Hunyuan3D-Local] Successfully generated and cached 3D mesh locally: {cache_file}")
                return str(cache_file)
        except Exception as e:
            print(f"  [Hunyuan3D-Local] Local generation failed: {e}")
            traceback.print_exc()
            return None

    def extract_clean_facade(self, image_path, gemini_api_key=None):
        """
        Isolate and crop the main building facade from a panorama or cluttered photo
        using Gemini object detection or a fallback center crop.
        Saves the cropped image under cache/facade_crops/ and returns its path.
        """
        from PIL import Image
        import hashlib
        import requests
        import json
        
        img_path = Path(image_path)
        if not img_path.exists():
            return str(img_path)
            
        crop_dir = self.cache_dir.parent / "facade_crops"
        ensure_dir(crop_dir)
        
        # Unique cache filename based on image path + file size + last modified time
        stat = img_path.stat()
        key_str = f"{img_path.absolute()}_{stat.st_size}_{stat.st_mtime}"
        img_hash = hashlib.md5(key_str.encode('utf-8')).hexdigest()
        cropped_path = crop_dir / f"facade_{img_hash}.png"
        
        if cropped_path.exists():
            print(f"  [FacadeCrop] Using cached cropped facade: {cropped_path}")
            return str(cropped_path)
            
        try:
            img = Image.open(img_path).convert("RGB")
            w, h = img.size
            
            ymin, xmin, ymax, xmax = None, None, None, None
            
            # 1. Attempt Gemini object detection
            if gemini_api_key:
                import time
                max_retries = 3
                backoff = 2
                for attempt in range(max_retries):
                    try:
                        import base64
                        print(f"  [FacadeCrop] Querying Gemini to locate building facade in {img_path.name} (attempt {attempt + 1}/{max_retries})...")
                        url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={gemini_api_key}"
                        with open(img_path, "rb") as f:
                            img_bytes = f.read()
                            
                        payload = {
                            "contents": [{
                                "parts": [
                                    {
                                        "text": (
                                            "Locate the main building structure or building facade in this image. "
                                            "Return the normalized bounding box as a JSON list of four integers: "
                                            "[ymin, xmin, ymax, xmax] on a scale of 0 to 1000. "
                                            "Do not include any other text or explanation. Only output the JSON list."
                                        )
                                    },
                                    {
                                        "inline_data": {
                                            "mime_type": "image/png" if img_path.suffix.lower() == ".png" else "image/jpeg",
                                            "data": base64.b64encode(img_bytes).decode("utf-8")
                                        }
                                    }
                                ]
                            }]
                        }
                        r = requests.post(url, json=payload, timeout=20)
                        if r.status_code == 200:
                            res_json = r.json()
                            text_out = res_json["candidates"][0]["content"]["parts"][0]["text"].strip()
                            text_out = text_out.replace("```json", "").replace("```", "").strip()
                            bbox = json.loads(text_out)
                            if isinstance(bbox, list) and len(bbox) == 4:
                                ymin, xmin, ymax, xmax = bbox
                                print(f"  [FacadeCrop] Gemini detected building facade bbox: {bbox}")
                                break
                        elif r.status_code in [429, 503] and attempt < max_retries - 1:
                            print(f"  [FacadeCrop] Gemini returned transient error {r.status_code}: {r.text}. Retrying in {backoff} seconds...")
                            time.sleep(backoff)
                            backoff *= 2
                        else:
                            print(f"  [FacadeCrop] Gemini API returned error status {r.status_code}: {r.text}")
                            break
                    except Exception as gem_err:
                        print(f"  [FacadeCrop] Gemini detection error on attempt {attempt + 1}: {gem_err}")
                        if attempt < max_retries - 1:
                            time.sleep(backoff)
                            backoff *= 2
                        else:
                            break
            
            # 2. Fallback smart center crop
            if ymin is None or xmin is None or ymax is None or xmax is None:
                aspect_ratio = w / float(h)
                if 1.8 <= aspect_ratio <= 2.2:
                    # Panorama: crop central horizontal band
                    print(f"  [FacadeCrop] Performing panorama center-crop on {img_path.name}...")
                    ymin, xmin, ymax, xmax = 200, 250, 800, 750
                else:
                    # Standard ground photo: crop central 70%
                    print(f"  [FacadeCrop] Performing standard photo center-crop on {img_path.name}...")
                    ymin, xmin, ymax, xmax = 150, 150, 850, 850
            
            # Crop image using coords
            left = int((xmin / 1000.0) * w)
            top = int((ymin / 1000.0) * h)
            right = int((xmax / 1000.0) * w)
            bottom = int((ymax / 1000.0) * h)
            
            left = max(0, min(left, w - 1))
            top = max(0, min(top, h - 1))
            right = max(left + 10, min(right, w))
            bottom = max(top + 10, min(bottom, h))
            
            cropped_img = img.crop((left, top, right, bottom))
            cropped_img.save(cropped_path)
            print(f"  [FacadeCrop] Cropped facade saved to {cropped_path} (size={cropped_img.size})")
            return str(cropped_path)
            
        except Exception as e:
            print(f"  [FacadeCrop] Warning: Failed to crop facade for {img_path.name}: {e}")
            traceback.print_exc()
            return str(img_path)

    def generate_3d_mesh(self, image_path, caption="A 3D building model", object_id="building", gemini_api_key=None):
        """
        Generate a 3D mesh from an input image using Tencent's Hunyuan3D-2 or HY-World-2.0 hosted Space.
        Caches the resulting .glb file locally to avoid redundant API queries.
        """
        if Hunyuan3DClient._disabled:
            return None

        cache_file = self.cache_dir / f"hunyuan_{object_id}.glb"
        if cache_file.exists():
            print(f"  [Hunyuan3D] Using cached 3D model for {object_id}: {cache_file}")
            return str(cache_file)
            
        # Extract clean facade image
        clean_image_path = self.extract_clean_facade(image_path, gemini_api_key=gemini_api_key)
        
        if self.use_local:
            return self._generate_3d_mesh_local(clean_image_path, object_id)
            
        img_path = Path(clean_image_path)
        if not img_path.exists():
            print(f"  [Hunyuan3D] Warning: Image path {clean_image_path} does not exist. Skipping.")
            return None
            
        try:
            from gradio_client import handle_file
            import trimesh
            client = self.get_client()
            
            print(f"  [Hunyuan3D] Submitting image {img_path.name} to space '{self.space_name}'...")
            input_image = handle_file(str(img_path))
            
            # Check space name to decide API payload format
            if self.space_name == "tencent/Hunyuan3D-2":
                # Call /shape_generation endpoint (legacy Hunyuan3D-2 API)
                result = client.predict(
                    caption=caption,
                    image=input_image,
                    mv_image_front=None,
                    mv_image_back=None,
                    mv_image_left=None,
                    mv_image_right=None,
                    steps=15,  # Moderate steps for faster response
                    guidance_scale=5.0,
                    seed=1234,
                    octree_resolution=256,
                    check_box_rembg=True,
                    num_chunks=8000,
                    randomize_seed=True,
                    api_name="/shape_generation"
                )
                file_data = result[0]
                glb_path = file_data.get("value") if isinstance(file_data, dict) else file_data
            else:
                # Dynamic Gradio client API explorer for other/newer spaces like tencent/HunyuanWorld-Mirror
                api_info = client.view_api(return_format="dict")
                target_endpoint = None

                # Check named endpoints first
                endpoints = api_info.get("named_endpoints", {})
                for name, ep in endpoints.items():
                    if any(x in name.lower() for x in ["predict", "reconstruct", "generate", "shape", "mirror", "run"]):
                        target_endpoint = (name, ep)
                        break

                # Check unnamed endpoints if named not found
                if not target_endpoint:
                    endpoints_unnamed = api_info.get("unnamed_endpoints", {})
                    for name, ep in endpoints_unnamed.items():
                        if any(x in str(name).lower() for x in ["predict", "reconstruct", "generate", "shape", "mirror", "run"]):
                            target_endpoint = (name, ep)
                            break

                # Fallback to first endpoint with parameters
                if not target_endpoint:
                    all_eps = {**endpoints, **api_info.get("unnamed_endpoints", {})}
                    for name, ep in all_eps.items():
                        if ep.get("parameters"):
                            target_endpoint = (name, ep)
                            break

                if not target_endpoint:
                    raise ValueError(f"No suitable API endpoint found in space '{self.space_name}'.")

                endpoint_name, endpoint_info = target_endpoint
                print(f"  [Hunyuan3D] Dynamic mode: Using endpoint '{endpoint_name}'")

                params = endpoint_info.get("parameters", [])
                kwargs = {}
                for param in params:
                    p_name = param.get("name")
                    p_type = param.get("type", "")
                    p_default = param.get("default")

                    if p_name in ["image", "input_image", "img", "input_path", "video", "media"]:
                        kwargs[p_name] = input_image
                    elif p_name in ["caption", "prompt", "text"]:
                        kwargs[p_name] = caption
                    elif p_name == "steps":
                        kwargs[p_name] = 15
                    elif p_name == "guidance_scale":
                        kwargs[p_name] = 5.0
                    elif p_name == "seed":
                        kwargs[p_name] = 1234
                    elif p_name == "octree_resolution":
                        kwargs[p_name] = 256
                    elif p_name == "check_box_rembg":
                        kwargs[p_name] = True
                    elif p_name == "num_chunks":
                        kwargs[p_name] = 8000
                    elif p_name == "randomize_seed":
                        kwargs[p_name] = True
                    else:
                        if p_default is not None:
                            kwargs[p_name] = p_default
                        elif "bool" in p_type.lower():
                            kwargs[p_name] = False
                        elif "num" in p_type.lower() or "int" in p_type.lower() or "float" in p_type.lower():
                            kwargs[p_name] = 0
                        else:
                            kwargs[p_name] = None

                if isinstance(endpoint_name, str) and endpoint_name.startswith("/"):
                    kwargs["api_name"] = endpoint_name
                result = client.predict(**kwargs)

                # Walk the returned data structure to find a GLB, OBJ, or PLY file
                glb_path = None
                def find_mesh_file(data):
                    if isinstance(data, str) and Path(data).exists():
                        p = Path(data)
                        if p.suffix.lower() in [".glb", ".obj", ".ply", ".gltf"]:
                            return data
                        elif p.is_dir():
                            for ext in [".glb", ".obj", ".ply", ".gltf"]:
                                files = list(p.glob(f"**/*{ext}"))
                                if files:
                                    return str(files[0])
                    elif isinstance(data, dict):
                        val = data.get("value") or data.get("name") or data.get("path")
                        if val:
                            res = find_mesh_file(val)
                            if res:
                                return res
                    elif isinstance(data, (list, tuple)):
                        for item in data:
                            res = find_mesh_file(item)
                            if res:
                                return res
                    return None
                glb_path = find_mesh_file(result)
            
            if glb_path and Path(glb_path).exists():
                try:
                    # Standardize format as GLB via trimesh load/export
                    loaded = trimesh.load(glb_path)
                    if isinstance(loaded, trimesh.Scene):
                        geoms = list(loaded.geometry.values())
                        if geoms:
                            loaded = trimesh.util.concatenate(geoms)
                    loaded.export(str(cache_file))
                    print(f"  [Hunyuan3D] Successfully generated, converted, and cached 3D mesh: {cache_file} ({cache_file.stat().st_size} bytes)")
                except Exception as tr_err:
                    print(f"  [Hunyuan3D] Warning: Failed to convert/export mesh via trimesh, copying directly: {tr_err}")
                    shutil.copy(glb_path, cache_file)
                return str(cache_file)
            else:
                print(f"  [Hunyuan3D] Error: API returned success but no mesh file found in: {result}")
                return None
                
        except Exception as e:
            print(f"  [Hunyuan3D] API Call failed for {object_id}: {e}")
            traceback.print_exc()
            print("  [Hunyuan3D] Disabling subsequent API calls for the rest of this run to avoid queue delays.")
            Hunyuan3DClient._disabled = True
            return None
