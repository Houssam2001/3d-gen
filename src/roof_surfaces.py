"""Connected roof-plane fitting with a coherent, spike-resistant completion."""
import numpy as np
from scipy.ndimage import label,median_filter,gaussian_filter,distance_transform_edt


def regularize_roof(values,trusted,x,y,*,seed=7,tolerance=.35,max_planes=24):
    """Fit connected facets and complete gaps from supported planes.

    Isolated unmatched DSM returns are not treated as roof vertices. Supported
    lower planes are kept, so coherent lower wings survive. Diagnostics measure
    consistency with the source used for fitting, not independent accuracy.
    """
    rng=np.random.default_rng(seed)
    indices=np.flatnonzero(trusted)
    if len(indices)<12:raise ValueError('Insufficient trusted roof samples')
    X=np.column_stack([np.asarray(x).ravel()[indices],np.asarray(y).ravel()[indices],np.ones(len(indices))])
    z=values.ravel()[indices]
    remaining=np.ones(len(indices),bool);accepted=np.zeros(len(indices),bool)
    assignments=np.full(len(indices),-1,int);facets=[];planes=[]
    for _ in range(max_planes):
        pool=np.flatnonzero(remaining)
        if len(pool)<16:break
        best=None;best_count=0
        for trial in range(260):
            anchor=rng.choice(pool)
            local=pool[np.linalg.norm(X[pool,:2]-X[anchor,:2],axis=1)<14]
            if len(local)<3:continue
            chosen=rng.choice(local,3,replace=False)
            if abs(np.linalg.det(X[chosen]))<2:continue
            plane=np.linalg.solve(X[chosen],z[chosen])
            if np.linalg.norm(plane[:2])>1.4:continue
            mask=remaining&(np.abs(X@plane-z)<=tolerance)
            if mask.sum()>best_count:best,best_count=mask,int(mask.sum())
        if best is None or best_count<16:break
        image=np.zeros(values.shape,bool);image.ravel()[indices[best]]=True
        components,_=label(image,np.ones((3,3),int));sizes=np.bincount(components.ravel());sizes[0]=0
        # Keep every substantial connected component, including detached wings.
        for group in np.flatnonzero(sizes>=12):
            use=(components.ravel()[indices]==group)&best
            points=X[use,:2]
            if np.linalg.eigvalsh(np.cov(points.T))[0]<.2:continue
            plane=np.linalg.lstsq(X[use],z[use],rcond=None)[0]
            if np.linalg.norm(plane[:2])>1.4:continue
            final=use&(np.abs(X@plane-z)<tolerance*1.3)
            if final.sum()<12:continue
            assignments[final]=len(planes);planes.append(plane);accepted[final]=True
            facets.append({'samples':int(final.sum()),'slope':float(np.linalg.norm(plane[:2])),
                           'coefficients':[float(v) for v in plane]})
        remaining[best]=False
    _,nearest_source=distance_transform_edt(~trusted,return_indices=True)
    coverage=float(accepted.mean());smoothing_passes=0
    if len(indices)<30 and not planes:
        # A dozen raster returns cannot resolve a detailed roof. Use an
        # explicitly approximate robust plane instead of a spiky heightfield.
        plane=np.array([0.,0.,float(np.median(z))])
        for iteration in range(8):
            error=X@plane-z;weights=np.minimum(1.,.6/np.maximum(np.abs(error),1e-6))
            plane=np.linalg.lstsq(X*np.sqrt(weights[:,None]),z*np.sqrt(weights),rcond=None)[0]
        slope=np.linalg.norm(plane[:2])
        if slope>1.2:plane[:2]*=1.2/slope
        plane[2]=np.median(z-X[:,:2]@plane[:2])
        output=plane[0]*x+plane[1]*y+plane[2]
        method='low_support_robust_plane_approximation'
    elif planes and accepted.sum()>=20 and coverage>=.25:
        support=np.zeros(values.shape,bool);support.ravel()[indices[accepted]]=True
        plane_labels=np.full(values.shape,-1,int);plane_labels.ravel()[indices[accepted]]=assignments[accepted]
        _,nearest=distance_transform_edt(~support,return_indices=True)
        labels=plane_labels[tuple(nearest)]
        coefficients=np.asarray(planes)[labels]
        output=coefficients[:,:,0]*x+coefficients[:,:,1]*y+coefficients[:,:,2]
        # Blend only at facet transitions; broad planes stay planar and genuine
        # roof level changes stay local instead of spreading a DSM edge outlier.
        smooth=gaussian_filter(output,.8)
        boundary=np.zeros(values.shape,bool)
        boundary[1:]|=labels[1:]!=labels[:-1];boundary[:-1]|=labels[1:]!=labels[:-1]
        boundary[:,1:]|=labels[:,1:]!=labels[:,:-1];boundary[:,:-1]|=labels[:,1:]!=labels[:,:-1]
        blend=np.clip(gaussian_filter(boundary.astype(float),.8)*1.5,0,1)
        output=output*(1-blend)+smooth*blend
        method='connected_roof_planes_with_supported_completion'
    else:
        # For small/curved roofs lacking enough plane support, use a robust
        # surface fallback, never the old mostly-raw unmatched-return fallback.
        extended=values[tuple(nearest_source)]
        output=gaussian_filter(median_filter(extended,size=3),.9)
        dx=max(float(np.median(np.hypot(np.diff(x,axis=1),np.diff(y,axis=1)))),.01)
        dy=max(float(np.median(np.hypot(np.diff(x,axis=0),np.diff(y,axis=0)))),.01)
        vicinity=gaussian_filter(trusted.astype(float),1)>.1
        for smoothing_passes in range(16):
            gy,gx=np.gradient(output,dy,dx)
            if np.percentile(np.hypot(gx,gy)[vicinity],99.5)<=1.4:break
            output=gaussian_filter(output,.8)
        method='robust_surface_fallback_insufficient_plane_support'
    if len(indices)>=60 and .25<=coverage<.65:
        # Complex multi-bay surfaces need local support, not a nearest-plane
        # extrapolation that erases narrow ridges and internal roof valleys.
        source=values[tuple(nearest_source)].copy()
        raised=trusted&((values-output)>3)
        regions,count=label(raised,np.ones((3,3),int))
        for group in range(1,count+1):
            selected=regions==group;points=np.column_stack([x[selected],y[selected]])
            if 2<=len(points)<=30:
                extents=np.ptp(points,axis=0)
                if max(extents)/max(min(extents),1.)<3:source[selected]=output[selected]
        robust=median_filter(source,size=3)
        # Reject isolated returns while retaining coherent slopes on both sides
        # of narrow ridges; source heights are not changed in the input array.
        source=np.where(np.abs(source-robust)>1.2,robust,source)
        output=gaussian_filter(source,.6)
        dx=max(float(np.median(np.hypot(np.diff(x,axis=1),np.diff(y,axis=1)))),.01)
        dy=max(float(np.median(np.hypot(np.diff(x,axis=0),np.diff(y,axis=0)))),.01)
        for smoothing_passes in range(8):
            gy,gx=np.gradient(output,dy,dx)
            if np.percentile(np.hypot(gx,gy)[trusted],99)<=1.4:break
            output=gaussian_filter(output,.5)
        method='supported_local_surface_for_complex_roof'
    residual=np.abs(output[trusted]-values[trusted])
    diagnostics={'method':method,'facets':facets,'plane_coverage_fraction':coverage,
                 'completed_sample_fraction':float(1-coverage),'fit_tolerance_m':tolerance,'surface_fallback_smoothing_passes':smoothing_passes,
                 'source_residual_median_m':float(np.median(residual)),
                 'source_residual_p95_m':float(np.percentile(residual,95)),
                 'independent_accuracy_test':False,
                 'limitation':'Unmatched returns are completed from supported facets; small unsupported roof details can be omitted.'}
    return output,diagnostics
