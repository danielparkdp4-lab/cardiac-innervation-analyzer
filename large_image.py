"""Preview and crop planning. Coordinates are pixel-edge coordinates, x/y."""
import math
from io import BytesIO
from PIL import Image
import numpy as np
from resource_guard import ResourceLimitError, check_budget


def preview_size(w,h,max_side=1800):
    s=min(1.,max_side/max(w,h))
    return max(1,round(w*s)),max(1,round(h*s))


def make_preview(data,w,h,channel,preserve_16bit):
    # Large stacks must be projected locally. Pillow may decode the full frame.
    check_budget(w*h*16+64*1024**2,'Large-image preview decode')
    from analysis import load_image
    return load_image(data,channel,True,preserve_16bit,resize=preview_size(w,h))


def map_points(points,sx,sy):
    return [[float(x)*sx,float(y)*sy] for x,y in points]


def crop_bounds(w,h,polygon,radius,sigma):
    if not polygon:return (0,0,w,h)
    p=np.asarray(polygon,dtype=float)
    if p.ndim!=2 or p.shape[1]!=2 or len(p)<3 or not np.isfinite(p).all():
        raise ValueError('Invalid tissue polygon')
    if (p<0).any() or (p[:,0]>w).any() or (p[:,1]>h).any():raise ValueError('Tissue polygon outside original image')
    # Align to ImageJ rolling-ball block grid. Generous halo, not guaranteed exact.
    f=1 if radius<=10 else 2 if radius<=30 else 4 if radius<=100 else 8
    pad=math.ceil(2*radius+4*sigma+2*f+4)
    x0=max(0,math.floor((p[:,0].min()-pad)/f)*f);y0=max(0,math.floor((p[:,1].min()-pad)/f)*f)
    x1=min(w,math.ceil((p[:,0].max()+pad+1)/f)*f);y1=min(h,math.ceil((p[:,1].max()+pad+1)/f)*f)
    return x0,y0,x1,y1


def map_region(bounds,polygon,rect,exclude,w,h,factor=1):
    x0,y0,x1,y1=bounds
    # exact isotropic integer downsampling; include right/bottom partial blocks via padding in loader
    aw=math.ceil((x1-x0)/factor);ah=math.ceil((y1-y0)/factor)
    p=[[(x-x0)/factor,(y-y0)/factor] for x,y in polygon] if polygon else None
    # Exclusions use conservative outward rounding after downsampling.
    r=None
    if rect:
        a,b,c,d=rect
        a=max(0,math.floor((a-x0)/factor));b=max(0,math.floor((b-y0)/factor))
        c=min(aw,math.ceil((c-x0)/factor));d=min(ah,math.ceil((d-y0)/factor))
        if a<c and b<d:r=(a,b,c,d)
    bottom=max(0,ah-max(0,math.floor((h-exclude-y0)/factor))) if exclude else 0
    return p,r,bottom,aw,ah
