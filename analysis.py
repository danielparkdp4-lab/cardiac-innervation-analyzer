"""ImageJ-style projected nerve area fraction; ImageJ source-aligned rolling-ball background subtraction.
Not an exact ImageJ reproduction: ImageJ's smoothing/downsampling algorithm and its radius,
image channel, ROI, and data type must match to obtain identical values.
"""
from io import BytesIO
import cv2, numpy as np, pandas as pd
from rolling_ball_imagej import subtract_imagej, background_imagej
from PIL import Image, ImageSequence

def load_image(file_or_path, channel='red', return_metadata=False, preserve_16bit=False, crop=None, resize=None, downsample=1):
    """Load original 8-bit RGB lab exports or original 16-bit grayscale MIPs.

    A 16-bit grayscale TIFF is converted by fixed unsigned 16-to-8 bit scaling
    (pixel >> 8), matching the conversion used in the Test 4 MIP validation.
    This deliberately does NOT auto-contrast each image independently.
    """
    im = Image.open(BytesIO(file_or_path) if isinstance(file_or_path, bytes) else file_or_path)
    projected = preview = None
    kinds = []
    original_mode=im.mode
    original_dtype=None
    source_size=im.size
    for frame in ImageSequence.Iterator(im):
        if frame.size!=source_size: raise ValueError('All stack frames must have the same dimensions')
        if crop is not None: frame=frame.crop(crop)
        raw = np.asarray(frame)
        if original_dtype is None: original_dtype=str(raw.dtype)
        if raw.ndim == 2 and np.issubdtype(raw.dtype, np.unsignedinteger) and raw.dtype.itemsize == 2:
            # Pillow returns native or big-endian unsigned 16-bit arrays.
            plane = raw.astype(np.uint16).copy() if preserve_16bit else (raw.astype(np.uint16) >> 8).astype(np.uint8)
            rgb_frame = np.repeat((plane >> 8 if plane.dtype==np.uint16 else plane)[:, :, None], 3, axis=2)
            kinds.append('16-bit grayscale TIFF → native 16-bit' if preserve_16bit else '16-bit grayscale TIFF → fixed 8-bit (value // 256)')
        elif raw.ndim == 2:
            plane = np.asarray(frame.convert('L'), dtype=np.uint8)
            rgb_frame = np.repeat(plane[:, :, None], 3, axis=2)
            kinds.append('8-bit grayscale')
        else:
            rgb_frame = np.asarray(frame.convert('RGB'), dtype=np.uint8)
            if channel == 'red': plane = rgb_frame[:, :, 0]
            elif channel == 'green': plane = rgb_frame[:, :, 1]
            elif channel == 'blue': plane = rgb_frame[:, :, 2]
            else: plane = cv2.cvtColor(rgb_frame, cv2.COLOR_RGB2GRAY)
            kinds.append('RGB → ' + channel + ' channel')
        if resize is not None:
            plane=cv2.resize(plane,resize,interpolation=cv2.INTER_AREA)
            rgb_frame=cv2.resize(rgb_frame,resize,interpolation=cv2.INTER_AREA)
        if downsample>1:
            # Exact isotropic block geometry; edge replication only for partial last blocks.
            h,w=plane.shape; ph=(-h)%downsample;pw=(-w)%downsample
            size=((w+pw)//downsample,(h+ph)//downsample)
            plane=cv2.resize(cv2.copyMakeBorder(plane,0,ph,0,pw,cv2.BORDER_REPLICATE),size,interpolation=cv2.INTER_AREA)
            rgb_frame=cv2.resize(cv2.copyMakeBorder(rgb_frame,0,ph,0,pw,cv2.BORDER_REPLICATE),size,interpolation=cv2.INTER_AREA)
        if projected is None:
            projected=plane.copy();preview=rgb_frame.copy()
        else:
            if plane.shape!=projected.shape or plane.dtype!=projected.dtype:raise ValueError('Stack frames must have consistent dimensions and bit depth')
            np.maximum(projected,plane,out=projected);np.maximum(preview,rgb_frame,out=preview)
    if projected is None: raise ValueError('No image frames found')
    if kinds[0].startswith(('16-bit','8-bit')):
        preview=np.repeat((projected>>8 if projected.dtype==np.uint16 else projected).astype(np.uint8)[:,:,None],3,axis=2)
    meta={'input_processing':kinds[0],'frames':len(kinds),'original_mode':original_mode,
          'original_dtype':original_dtype,'projection':'maximum' if len(kinds)>1 else 'single frame'}
    im.close()
    return (preview, projected, meta) if return_metadata else (preview, projected)

def size_palette(t):
    """Original V3 violet → cyan → lime → yellow → red palette."""
    stops=np.array([[155,35,255],[0,215,255],[92,255,105],[255,220,35],[255,48,58]],dtype=float)
    x=np.clip(np.asarray(t,dtype=float),0,1)*4
    i=np.minimum(x.astype(int),3)
    f=(x-i)[...,None]
    return ((1-f)*stops[i]+f*stops[i+1]).astype(np.uint8)


def size_gradient_figure(result):
    """Full-resolution gradient with a calibrated, logarithmic area legend."""
    from PIL import ImageDraw, ImageFont
    im=Image.fromarray(result['size_gradient'])
    w,h=im.size
    width=max(w,720)
    font_size=max(16,round(width/65))
    try:
        font=ImageFont.truetype('DejaVuSans.ttf',font_size)
        title=ImageFont.truetype('DejaVuSans.ttf',round(font_size*1.15))
    except OSError:
        font=ImageFont.load_default(size=font_size)
        title=font
    pad=round(font_size*1.3)
    panel_h=round(font_size*6.8)
    out=Image.new('RGB',(width,h+panel_h),'black')
    out.paste(im,((width-w)//2,0))
    d=ImageDraw.Draw(out)
    lo,hi=result['gradient_area_range_px2']
    scale=result['gradient_um_per_px']**2
    d.text((pad,h+pad),'Bundle size gradient — projected area (µm²)',font=title,fill='white')
    x0,x1=pad*3,width-pad*3
    y=h+round(font_size*2.9); bh=round(font_size*.85)
    ramp=size_palette(np.linspace(0,1,x1-x0+1))
    out.paste(Image.fromarray(ramp[None,:,:]).resize((len(ramp),bh),Image.Resampling.NEAREST),(x0,y))
    for j,t in enumerate(np.linspace(0,1,5)):
        x=round(x0+t*(x1-x0)); value=scale*np.expm1(np.log1p(lo)+t*(np.log1p(hi)-np.log1p(lo)))
        d.line((x,y+bh,x,y+bh+round(font_size*.35)),fill='white',width=1)
        label=('≤ ' if j==0 else '≥ ' if j==4 else '')+f'{value:.3g}'
        d.text((x,y+bh+round(font_size*.5)),label,font=font,fill='white',anchor='mt')
    note='Log-scaled area | Red: ≥ 98th-percentile area (or upper limit) | Black: not segmented'
    if len(result['objects'])==0: note='No segmented objects; color scale shown for reference only.'
    d.text((pad,h+round(font_size*5.6)),note,font=font,fill='#cccccc')
    return out

def analyze(plane, rgb, um_per_px=200/242, radius=50, sigma=1.0, small_um=5.0, large_um=20.0,
            exclude_bottom=0, min_object_px=1, threshold_offset=0, exclude_rect=None, include_polygon=None, include_heatmap=True):
    if large_um<=small_um: raise ValueError('Large cutoff must exceed small cutoff')
    h,w=plane.shape
    # Native 16-bit experimental path: no irreversible >>8 intensity quantization.
    # OpenCV 16-bit Otsu is NOT guaranteed identical to ImageJ's histogram method.
    native16=plane.dtype==np.uint16
    if native16:
        bg=background_imagej(plane,radius=int(radius),presmooth=True)
        corrected=np.clip(plane.astype(np.float32)-bg,0,65535).astype(np.float32)
        blurred=cv2.GaussianBlur(corrected,(0,0),sigmaX=sigma,sigmaY=sigma)
    else:
        corrected=subtract_imagej(plane,radius=int(radius),presmooth=True)
        blurred=cv2.GaussianBlur(corrected,(0,0),sigmaX=sigma,sigmaY=sigma)
    roi=np.ones((h,w),dtype=bool)
    if include_polygon is not None:
        points=np.asarray(include_polygon,dtype=float)
        if points.ndim!=2 or points.shape[1]!=2 or not 3<=len(points)<=20000 or not np.isfinite(points).all():
            raise ValueError('Draw a valid freehand tissue outline.')
        if (points<0).any() or (points[:,0]>w).any() or (points[:,1]>h).any():
            raise ValueError('Tissue outline must be inside the image.')
        poly=np.zeros((h,w),dtype=np.uint8)
        cv2.fillPoly(poly,[np.rint(points).astype(np.int32)],1)
        roi &= poly.astype(bool)
        del poly
    if exclude_bottom: roi[-int(exclude_bottom):,:]=False
    if exclude_rect is not None:
        x0,y0,x1,y1=map(int,exclude_rect)
        if not (0<=x0<x1<=w and 0<=y0<y1<=h):
            raise ValueError("Scale-bar exclusion rectangle must be inside the image and have positive dimensions")
        roi[y0:y1,x0:x1]=False
    if not roi.any(): raise ValueError("No pixels remain after ROI exclusion")
    # Exclude annotation from threshold estimation too, not only final mask.
    valid=blurred[roi]
    otsu_input=np.clip(np.rint(valid),0,65535).astype(np.uint16) if native16 else valid.astype(np.uint8)
    threshold,unused_threshold_image=cv2.threshold(otsu_input.reshape(-1,1),0,65535 if native16 else 255,cv2.THRESH_BINARY+cv2.THRESH_OTSU)
    del valid,otsu_input,unused_threshold_image
    effective_threshold=float(threshold)+float(threshold_offset)
    binary=(blurred>effective_threshold)&roi
    n, labels, stats, centroids=cv2.connectedComponentsWithStats(binary.astype('uint8'),8)
    areas=stats[1:,cv2.CC_STAT_AREA]
    keep=np.zeros(n,dtype=bool);keep[1:]=areas>=min_object_px
    label_ids=np.flatnonzero(keep)
    diam=2*np.sqrt(stats[label_ids,cv2.CC_STAT_AREA]*(um_per_px**2)/np.pi)
    classes=np.where(diam<=small_um,'Small',np.where(diam<large_um,'Medium','Large'))
    # RGB visualization only: cyan / magenta / yellow. No effect on segmentation or densities.
    palette={'Small':(0,255,255),'Medium':(255,0,255),'Large':(255,255,0)}
    lut=np.zeros((n,3),dtype=np.uint8)
    for k in palette: lut[label_ids[classes==k]]=palette[k]
    class_img=lut[labels]
    class_img[~roi]=0
    selected=keep[labels]
    mask=(selected.astype(np.uint8)*255)
    valid_px=int(roi.sum())
    results={k:100*int(stats[label_ids[classes==k],cv2.CC_STAT_AREA].sum())/valid_px for k in palette}
    results['Total']=100*int(mask.sum()//255)/valid_px
    records=pd.DataFrame({'object_id':label_ids,'area_px':stats[label_ids,cv2.CC_STAT_AREA],
                          'area_um2':stats[label_ids,cv2.CC_STAT_AREA]*um_per_px**2,
                          'equivalent_diameter_um':diam,'category':classes,
                          'center_x_px':centroids[label_ids,0], 'center_y_px':centroids[label_ids,1]})
    # Restore V3's log-scaled projected-area gradient on the unchanged V7.8 mask.
    area_px=records['area_px'].to_numpy()
    # Fixed pixel-space lower bound; independent of physical calibration.
    lo=1.0
    hi=max(float(np.percentile(area_px,98)) if area_px.size else 0.0,lo+1.0)
    norm=np.clip((np.log1p(area_px)-np.log1p(lo))/(np.log1p(hi)-np.log1p(lo)),0,1)
    gradient_lut=np.zeros((n,3),dtype=np.uint8)
    gradient_lut[label_ids]=size_palette(norm)
    gradient=gradient_lut[labels]
    # Local density heatmap is a visualization; it does not change measured area fractions.
    del labels, stats, centroids, binary, lut, gradient_lut
    colored=None
    if include_heatmap:
        density=cv2.GaussianBlur(selected.astype('float32'),(0,0),sigmaX=24,sigmaY=24)
        t=np.clip((density-.02)/.28,0,1)
        colored=cv2.applyColorMap((t*255).astype('uint8'),cv2.COLORMAP_TURBO)
        colored=cv2.cvtColor(colored,cv2.COLOR_BGR2RGB)
        colored[t==0]=0;colored[~roi]=0
    return {'rgb':rgb,'corrected':corrected,'blurred':blurred,'mask':mask,'categories':class_img,
            'size_gradient':gradient,'gradient_area_range_px2':(lo,hi),'gradient_um_per_px':um_per_px,'gradient_area_range_um2':(lo*um_per_px**2,hi*um_per_px**2),'heatmap':colored,'threshold':threshold,'effective_threshold':effective_threshold,'threshold_offset':threshold_offset,'densities':results,'objects':records,
            'roi_mask':roi.astype(np.uint8)*255,'valid_pixels':valid_px,'segmented_pixels':int(np.count_nonzero(mask)),'precision_mode':'native_16bit_experimental' if native16 else 'legacy_8bit'}
