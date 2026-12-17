"""Project observed, north-up roof appearance onto the reconstructed surface.

This supplies colour evidence only. Shadows, glass and vegetation in a single
image do not establish roof heights or justify cutting holes in a building.
"""
from functools import lru_cache
from pathlib import Path
import numpy as np
from PIL import Image


@lru_cache(maxsize=2)
def _reference(path, modified, size):
    with Image.open(path) as image:
        return image.convert('RGB')


def observed_roof_texture(vertices, image_path, area_m):
    """Return a local image crop and continuous, bottom-origin texture UVs.

    Scene X points east and Y north. Source image rows point south. Crop-local
    UVs retain global registration across detached parts and triangulation.
    Tiny/unavailable source crops fall back to the procedural material.
    """
    if not image_path:return None
    width,height=map(float,area_m)
    if not np.isfinite([width,height]).all() or min(width,height)<=0:
        raise ValueError('Roof texturing requires a finite, positive scene extent')
    vertices=np.asarray(vertices,float)
    if vertices.ndim!=2 or vertices.shape[1]<2 or not len(vertices) or not np.isfinite(vertices).all():
        raise ValueError('Roof texture vertices must be finite scene coordinates')
    path=Path(image_path)
    try:
        info=path.stat();image=_reference(str(path.resolve()),info.st_mtime_ns,info.st_size)
    except (OSError,ValueError):return None
    pixels=np.column_stack([(vertices[:,0]/width+.5)*image.width,(.5-vertices[:,1]/height)*image.height])
    # Small numerical offsets at the clipped scene boundary must not wrap UVs.
    pixels=np.clip(pixels,[0,0],[image.width,image.height])
    left,top=np.maximum(0,np.floor(pixels.min(axis=0)).astype(int)-1)
    right,bottom=np.minimum([image.width,image.height],np.ceil(pixels.max(axis=0)).astype(int)+1)
    crop_width,crop_height=right-left,bottom-top
    if min(crop_width,crop_height)<3 or crop_width*crop_height<64:return None
    crop=image.crop((int(left),int(top),int(right),int(bottom)))
    uv=(pixels-[left,top])/[crop_width,crop_height];uv[:,1]=1-uv[:,1]
    return crop,uv,{'source':'registered input satellite image','source_image':str(path),
        'crop_pixels':[int(left),int(top),int(right),int(bottom)],
        'image_size_pixels':[image.width,image.height],'scene_extent_m':[width,height],
        'appearance_only':True,'height_inferred_from_texture':False,
        'limitations':'Capture lighting, shadows, vegetation and image displacement remain baked into the observed roof appearance.'}
