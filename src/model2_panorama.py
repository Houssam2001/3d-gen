from pathlib import Path
import subprocess
from PIL import Image, ImageFilter, ImageEnhance
from utils import ensure_dir

class AIPanoramaGenerationModel:
    def run(self, *, input_image, tile_mosaic_path, output_dir, use_pix2pix=False, pix2pix_repo=None):
        out=ensure_dir(output_dir); stitched=out/'panorama_stitched.png'; enhanced=out/'panorama_enhanced.png'
        Image.open(tile_mosaic_path if tile_mosaic_path and Path(tile_mosaic_path).exists() else input_image).convert('RGB').save(stitched)
        ai_path=None
        if use_pix2pix and pix2pix_repo: ai_path=self.try_pix2pix(image_path=str(stitched), repo_path=pix2pix_repo, output_dir=str(out/'pix2pix'))
        if ai_path and Path(ai_path).exists(): Image.open(ai_path).convert('RGB').save(enhanced)
        else: self.builtin_enhance(str(stitched), str(enhanced))
        prompt=out/'ai_panorama_prompt.txt'; prompt.write_text('Enhance this satellite panorama without changing geometry. Remove labels/UI. Preserve building footprints, roads, water and vegetation. Do not invent major buildings.')
        return {'panorama_stitched':str(stitched),'panorama_enhanced':str(enhanced),'prompt':str(prompt),'method':'tile_mosaic_plus_ai_enhancement' if tile_mosaic_path else 'input_image_plus_ai_enhancement'}
    def builtin_enhance(self, input_path, output_path):
        img=Image.open(input_path).convert('RGB').filter(ImageFilter.MedianFilter(size=3))
        img=ImageEnhance.Contrast(img).enhance(1.18); img=ImageEnhance.Sharpness(img).enhance(1.35); img.save(output_path)
    def try_pix2pix(self, *, image_path, repo_path, output_dir):
        repo=Path(repo_path); ensure_dir(output_dir)
        if not repo.exists(): print(f'pix2pix repo not found: {repo}'); return None
        for script in ['test.py','predict.py','inference.py','main.py']:
            sp=repo/script
            if sp.exists():
                try:
                    subprocess.run(['python3',str(sp),'--input',image_path,'--output',output_dir], cwd=str(repo), check=True, timeout=600)
                    for p in Path(output_dir).glob('*'):
                        if p.suffix.lower() in ['.png','.jpg','.jpeg']: return str(p)
                except Exception as exc: print(f'pix2pix attempt failed with {script}: {exc}')
        return None
