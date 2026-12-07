"""Experimental fluorescence-based tissue outline suggestion; not anatomy recognition."""
import cv2
import numpy as np


def suggest_tissue_polygon(rgb):
    """Return (polygon in original image coordinates, explanation). Bounded thumbnail work."""
    h,w=rgb.shape[:2]
    factor=min(1.,768/max(h,w))
    tw,th=max(1,round(w*factor)),max(1,round(h*factor))
    if min(tw,th)<16: return [], 'Image is too small for automatic outline.'
    thumb=cv2.resize(rgb,(tw,th),interpolation=cv2.INTER_AREA)
    signal=thumb.max(axis=2).astype(np.float32)
    smooth=cv2.GaussianBlur(signal,(0,0),max(1.,min(tw,th)*.012))
    low,high=np.percentile(smooth,[10,99])
    if high-low<2: return [], 'Insufficient intensity contrast; draw the tissue ROI manually.'
    normalized=np.clip((smooth-low)*255/(high-low),0,255).astype(np.uint8)
    t,_=cv2.threshold(normalized,0,255,cv2.THRESH_BINARY+cv2.THRESH_OTSU)
    mask=(normalized>max(8,t*.45)).astype(np.uint8)
    k=max(3,int(round(min(tw,th)*.025))|1)
    kernel=cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(k,k))
    mask=cv2.morphologyEx(mask,cv2.MORPH_OPEN,cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(3,3)))
    mask=cv2.morphologyEx(mask,cv2.MORPH_CLOSE,kernel)
    contours,_=cv2.findContours(mask,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)
    if not contours: return [], 'No contiguous tissue candidate found; draw manually.'
    contours=sorted(contours,key=cv2.contourArea,reverse=True)
    c=contours[0]; area=cv2.contourArea(c); fraction=area/(tw*th)
    if fraction<.02 or fraction>.97: return [], 'Candidate is very small or nearly fills the image; draw manually or disable tissue ROI.'
    if len(contours)>1 and cv2.contourArea(contours[1])>area*.35: return [], 'Several substantial regions were detected; draw the intended tissue manually.'
    xy=c.reshape(-1,2)
    edges=sum([bool((xy[:,0]<=1).any()),bool((xy[:,0]>=tw-2).any()),bool((xy[:,1]<=1).any()),bool((xy[:,1]>=th-2).any())])
    if edges>=3: return [], 'Candidate reaches at least three image edges; this may be a zoomed-in field. Disable ROI or draw the tissue boundary manually.'
    epsilon=max(1.,.0015*cv2.arcLength(c,True))
    p=cv2.approxPolyDP(c,epsilon,True).reshape(-1,2).astype(float)
    if len(p)<3: return [], 'Could not create a valid outline; draw manually.'
    p[:,0]=np.clip((p[:,0]+.5)*w/tw-.5,0,w-1);p[:,1]=np.clip((p[:,1]+.5)*h/th-.5,0,h-1)
    return np.round(p,2).tolist(), f'Experimental suggestion covers approximately {fraction:.0%} of the image. Verify the entire anatomical boundary, including dim tissue.'
