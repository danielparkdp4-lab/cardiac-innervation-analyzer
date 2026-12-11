"""Streamlit UI for ImageJ-style cardiac innervation quantification."""
from io import BytesIO
import json
from pathlib import Path
import zipfile
import numpy as np
import pandas as pd
import streamlit as st
from PIL import Image
from analysis import load_image, analyze, size_gradient_figure
from resource_guard import (preflight_image, inspect_image, preflight_region,
    PREVIEW_SWITCH_PIXELS, MAX_IMAGE_PIXELS, MAX_PREVIEW_PIXELS, MAX_UPLOAD_MB,
    MAX_STACK_FRAMES, LOCAL_MODE, system_resources, resource_advice, ResourceLimitError)
from large_image import make_preview, map_points, crop_bounds, map_region
import math
from roi_editor_component import roi_editor
from auto_roi import suggest_tissue_polygon
import hashlib

st.set_page_config(page_title='Cardiac innervation | ImageJ workflow',layout='wide')
st.title('Cardiac innervation quantification — V7.8 (pilot)')
if LOCAL_MODE:
    st.success('Local edition — image processing runs on this computer. No cloud analysis is used.')
    with st.expander('Local system resources', expanded=True):
        resources = system_resources()
        cols = st.columns(4)
        cols[0].metric('Installed RAM', f"{resources['installed_gib']:.1f} GiB")
        cols[1].metric('Available RAM', f"{resources['available_gib']:.1f} GiB")
        cols[2].metric('Additional RAM budget', f"{resources['budget_gib']:.1f} GiB")
        cols[3].metric('Logical CPU cores', str(resources['logical_cpus'] or 'Unknown'))
        st.caption(f'Local hard ceilings: {MAX_PREVIEW_PIXELS/1e6:g} MP preview, {MAX_IMAGE_PIXELS/1e6:g} MP analysis grid, {MAX_UPLOAD_MB} MiB upload, {MAX_STACK_FRAMES} frames. Actual capacity is checked again before decoding and analysis; it may be lower. Large stacks still need a precomputed MIP.')
        st.caption('The memory estimate reserves at least 1 GiB by default and allows at most 70% of currently available RAM. Estimates do not guarantee successful completion.')
else:
    with st.expander('Need to analyze larger images? Download the local edition', expanded=True):
        st.write('Use your own computer’s RAM and CPU with the same analysis engine, calibration, ROI editor and outputs. No cloud hosting subscription is required.')
        try:
            from local_package import build_local_zip, PACKAGE_NAME
            package_bytes = build_local_zip()
        except (ImportError, OSError):
            st.info('The maintainer has not uploaded all local-edition files yet. Ask the lab for the current release.')
        else:
            st.download_button('Download local edition (Windows / macOS / Linux)', package_bytes, file_name=PACKAGE_NAME, mime='application/zip', key='local_edition_download')
            st.caption('Install 64-bit Python 3.12 once, extract the ZIP, and use the launcher for your OS. See LOCAL_SETUP.md in the package. Internet is needed for the first dependency installation.')
        st.caption('The hosted app keeps its original safety limits. The local edition has separate, hardware-aware checks.')
st.caption('Max projection → ImageJ-aligned rolling-ball subtraction → Gaussian σ=1 px → Otsu (dark background) → area fractions')
st.info('RGB lab TIFFs: extracts the chosen fluorescence channel as a reproducible 8-bit grayscale analysis image. Original 16-bit MIPs: fixed value // 256 conversion. RGB exports cannot be converted back into the original 16-bit MIP; no artificial image shift or density correction is applied.')
with st.sidebar:
    precision_mode=st.selectbox('16-bit image processing', ['Validated legacy 8-bit conversion','Experimental native 16-bit'],help='RGB inputs always use the unchanged 8-bit pipeline. Native 16-bit processing is experimental and not yet validated against ImageJ end-to-end.')
    st.subheader('Fluorescence channel')
    channel=st.selectbox('Fluorescence channel to analyze', ['red','green','blue','grayscale'],help='Choose the channel containing the nerve stain. Earlier validation used red for Tests 1–5 and green for Tests 6–10. Confirm visually for every new TIFF.')
    st.caption('Channel selection is manual to prevent an automatic guess from silently changing the assay.')
    radius=st.number_input('Background subtraction radius (px)',min_value=1,max_value=500,value=50)
    sigma=st.number_input('Gaussian blur σ (px)',min_value=0.1,max_value=10.,value=1.,step=0.1)
    threshold_offset=st.slider('Otsu threshold offset (intensity levels)',min_value=-20,max_value=20,value=0,step=1,help='0 = standard Otsu (validated V7.8 default). Adjust for controlled comparisons only; any change is saved with the results.')
    small=st.number_input('Small diameter maximum (µm)',min_value=.1,value=5.)
    large=st.number_input('Large diameter minimum (µm)',min_value=.2,value=20.)
    bar_um=st.number_input('Scale-bar label (µm)',min_value=.01,value=200.)
    st.caption('Scale-bar width is measured by dragging the cyan line on the image below.')
    exclude=st.number_input('Bottom annotation strip to exclude (pixels)',min_value=0,value=0)
    exclude_scale=st.checkbox('Exclude scale bar / annotation rectangle',value=False,help='Enable to exclude only the scale-bar rectangle, including its label. Disabled by default to preserve V7.8 validation measurements.')
    min_area=st.number_input('Minimum segmented object area (pixels)',min_value=1,value=1)
    st.caption('For closest ImageJ area fraction, use min object area = 1. This counts all thresholded pixels. Verify the correct ROI.')
file=st.file_uploader('Upload TIFF stack or microscopy image',type=['tif','tiff','png','jpg','jpeg'])
if file:
    try:
        upload_bytes=file.getvalue()
        original_w,original_h,frames=inspect_image(upload_bytes)
        large_input=original_w*original_h>PREVIEW_SWITCH_PIXELS
        native=precision_mode=='Experimental native 16-bit'
        if large_input:
            if frames!=1: raise ResourceLimitError('Large stacks require a precomputed maximum-intensity projection. Upload the original-resolution MIP.')
            rgb,plane,metadata=make_preview(upload_bytes,original_w,original_h,channel,native)
            st.info(f'Large image: {original_w:,} × {original_h:,} pixels. Editing a reduced preview; original resolution is retained for cropping and analysis.')
        else:
            # Try regular full-resolution processing; if memory is tight, allow preview/crop instead.
            try:
                estimate=preflight_image(upload_bytes)
            except ResourceLimitError:
                if frames!=1: raise
                large_input=True
                rgb,plane,metadata=make_preview(upload_bytes,original_w,original_h,channel,native)
                st.info('Full-image analysis exceeds the memory budget. Preview and select a smaller tissue region instead.')
            else:
                rgb,plane,metadata=load_image(upload_bytes,channel,return_metadata=True,preserve_16bit=native)
        st.caption(f"Input: {metadata['input_processing']} | {metadata['frames']} frame(s) | {metadata['projection']} projection")
        if metadata['original_mode'] in ('RGB','RGBA','P'):
            st.subheader('Verify your staining channel')
            channel_previews=rgb
            preview_cols=st.columns(3)
            for preview_col, idx, label in zip(preview_cols, range(3), ('Red','Green','Blue')):
                preview_col.image(channel_previews[:,:,idx],caption=label+' channel',clamp=True,use_container_width=True)
            st.info(f'Analyzing the **{channel}** channel. Check the previews above: choose the channel with the nerve signal, not the background or scale bar.')
        if 'RGB' in metadata['input_processing']:
            st.warning('This is an RGB lab export, not an original 16-bit MIP. Analysis uses the selected 8-bit channel directly; the original 16-bit intensities cannot be recovered. For ImageJ comparisons, open the exported analysis_input_8bit.tif in ImageJ and apply the same settings.')
        st.image(plane if plane.dtype==np.uint8 else (plane>>8).astype(np.uint8), caption='Grayscale preview (native 16-bit values retained internally when selected)', use_container_width=True)
        if plane.dtype==np.uint16: st.warning('Experimental native 16-bit: results are not yet validated against ImageJ end-to-end. Legacy 8-bit mode remains the recommended baseline.')
        if exclude>=original_h: st.error('Annotation exclusion is too large.');st.stop()
        h,w=plane.shape
        sx,sy=original_w/w,original_h/h
        image_id=hashlib.sha256(upload_bytes).hexdigest()[:12]+f'_{w}x{h}'
        state_key='roi_editor_'+image_id
        if state_key not in st.session_state:
            st.session_state[state_key]={'line':[max(0,w-310/sx),max(0,h-80/sy),max(0,w-68/sx),max(0,h-80/sy)],
                                         'rect':[max(0,w-350/sx),max(0,h-110/sy),w,h]}
        st.subheader('Interactive scale calibration, annotation exclusion and tissue ROI')
        st.write('**Cyan line:** drag the endpoints to match the actual scale bar, or drag the middle to move it. **Orange rectangle:** drag it over the scale bar and its text; drag corners to resize. Choose the drawing mode above the image to redraw either shape.')
        st.caption('The cyan line measures pixel length; it does not remove any pixels. Only the orange rectangle is excluded, and only when the exclusion checkbox is enabled.')
        st.caption('Choose Draw polygon ROI and click points around tissue; click the first point to close (at least three points). Undo point or Cancel outline before closing. Draw freehand ROI is also available. Clear tissue ROI removes the outline; turn off the tissue inclusion checkbox for full-image analysis.')
        previous=st.session_state[state_key]
        use_roi=st.checkbox('Use tissue inclusion ROI (suggest automatically)',value=False,key='use_roi_'+image_id,help='Enable for whole tissue images; disable for zoomed-in fields. Suggestions are intensity-based, not anatomical recognition.')
        changed=previous.get('roi_enabled',False)!=use_roi
        regenerate=st.button('Regenerate automatic tissue outline',key='regen_'+image_id,disabled=not use_roi)
        if use_roi and (regenerate or (changed and not previous.get('polygon'))):
            suggested,message=suggest_tissue_polygon(rgb)
            previous['auto_message']=message
            if suggested:
                previous['polygon']=suggested
                previous['roi_source']='automatic suggestion'
            elif not previous.get('polygon'):
                previous['polygon']=[]
        if changed or regenerate:
            previous['editor_revision']=previous.get('editor_revision',0)+1
        previous['roi_enabled']=use_roi
        st.session_state[state_key]=previous
        if use_roi:
            st.warning('Automatic ROI is experimental. Inspect and adjust the green outline against the anatomical tissue boundary; fluorescence alone may miss unstained tissue or include artifacts.')
            if previous.get('auto_message'): st.caption(previous['auto_message'])
            st.caption('Choose Edit ROI points to drag hollow green vertices, click an edge to insert a vertex, or right-click a vertex to remove it. Polygon and freehand redraw remain available.')
        edited=roi_editor(rgb,previous['line'],previous['rect'],key='editor_'+image_id+'_'+str(previous.get('editor_revision',0)),polygon=previous.get('polygon',[]) if use_roi else [],roi_enabled=use_roi)
        if edited is not None and all(k in edited for k in ('line','rect')):
            previous.update(line=edited['line'],rect=edited['rect'])
            if use_roi:
                new_polygon=edited.get('polygon',[])
                if new_polygon!=previous.get('polygon',[]):
                    previous['roi_source']='user edited or drawn'
                previous['polygon']=new_polygon
            st.session_state[state_key]=previous
        line=[float(v)*(sy if i%2 else sx) for i,v in enumerate(previous['line'])]
        measured_px=float(np.hypot(line[2]-line[0],line[3]-line[1]))
        if measured_px<1:
            st.error('Scale calibration line must be at least 1 pixel long. Drag its endpoints to the two ends of the scale bar.')
            st.stop()
        bar_px=measured_px
        st.info(f'Scale line: **{bar_px:.2f} px** = **{bar_um:g} µm**; calibration: **{bar_um/bar_px:.5f} µm/px**.')
        raw_rect=[float(v)*(sy if i%2 else sx) for i,v in enumerate(previous['rect'])]
        x0,y0,x1,y1=[int(round(v)) for v in raw_rect]
        x0=max(0,min(x0,original_w-1));x1=max(x0+1,min(x1,original_w))
        y0=max(0,min(y0,original_h-1));y1=max(y0+1,min(y1,original_h))
        rect=(x0,y0,x1,y1) if exclude_scale else None
        if exclude_scale:
            st.info(f'Excluding rectangle x={x0}–{x1}, y={y0}–{y1} ({(x1-x0)*(y1-y0):,} pixels). These pixels are excluded from both the numerator and denominator.')
        else:
            st.caption('Orange rectangle is a preview only; exclusion is currently OFF.')

        polygon=(previous.get('polygon',[]) or None) if use_roi else None
        if use_roi and not polygon:
            st.warning('Tissue ROI is enabled but no closed outline exists. Draw a polygon or freehand ROI, regenerate the suggestion, or disable tissue ROI.')
            st.stop()
        if polygon:
            review_key='review_'+image_id+'_'+hashlib.sha256(json.dumps(polygon).encode()).hexdigest()[:16]
            if not st.checkbox('I have reviewed the tissue outline and confirm it for analysis',key=review_key):
                st.info('Confirm the tissue outline to calculate density within it.')
                st.stop()
        st.caption('Tissue ROI: '+('ACTIVE — only outlined tissue is included.' if polygon else 'OFF — full image included, subject to exclusions.'))
        original_polygon=map_points(polygon,sx,sy) if polygon else None
        original_rect=rect
        bounds=(0,0,original_w,original_h)
        factor=1
        include_heatmap=True
        if large_input:
            st.caption('Editor status reports preview pixels; the calibration above reports original-image pixels.')
            if polygon:
                bounds=crop_bounds(original_w,original_h,original_polygon,radius,sigma)
            x0,y0,x1,y1=bounds
            st.info(f'Original-resolution processing region: {x1-x0:,} × {y1-y0:,} pixels ({(x1-x0)*(y1-y0):,} total), including filter padding.')
            st.caption('Crop padding reduces filter-edge effects but cropped processing is not yet validated as identical to full-image processing.')
            mode=st.selectbox('Large-image analysis mode',['Original resolution (recommended)','Experimental downsampling (testing only)'],key='large_mode_'+image_id)
            if mode.startswith('Experimental'):
                factor=st.selectbox('Downsample factor',[2,3,4,5,6,8],key='factor_'+image_id)
                st.warning('Downsampling can erase small bundles and merge neighboring objects. Do not use for final research without validation. Filter radius, sigma and minimum area are converted approximately to analysis pixels; partial edge blocks are replicated.')
            include_heatmap=st.checkbox('Include optional local density heatmap in ZIP',value=False,key='heatmap_'+image_id)
        polygon,rect,analysis_exclude,aw,ah=map_region(bounds,original_polygon,original_rect,exclude,original_w,original_h,factor)
        analysis_cal=bar_um/bar_px*factor
        analysis_radius=max(1,round(radius/factor));analysis_sigma=sigma/factor
        analysis_min_area=max(1,math.ceil(min_area/factor**2))
        if large_input:
            try:
                estimate=preflight_region(aw,ah,1,len(upload_bytes),original_w*original_h)
            except ResourceLimitError as e:
                st.warning(str(e));st.stop()
            st.caption(f'Analysis grid: {aw:,} × {ah:,}; estimated additional RAM {estimate.estimated_mb:.0f} MB.')
            run_key=hashlib.sha256(repr((image_id,bounds,original_polygon,original_rect,line,bar_um,exclude,factor,channel,native,radius,sigma,small,large,min_area,threshold_offset,include_heatmap)).encode()).hexdigest()[:24]
            if not st.checkbox('Run analysis with these settings',key='run_'+run_key):st.stop()
            del plane,rgb
            if 'channel_previews' in locals(): del channel_previews
            rgb,plane,metadata=load_image(upload_bytes,channel,True,native,crop=bounds,downsample=factor)
        r=analyze(plane,rgb,um_per_px=analysis_cal,radius=analysis_radius,sigma=analysis_sigma,small_um=small,large_um=large,exclude_bottom=analysis_exclude,min_object_px=analysis_min_area,threshold_offset=threshold_offset,exclude_rect=rect,include_polygon=polygon,include_heatmap=include_heatmap)
        if large_input: st.caption('Output images and object centroids are in processing-region coordinates. Original crop origin and calibration are in the exported settings.')
        if factor>1: st.warning('EXPERIMENTAL DOWNSAMPLED RESULTS — not validated for final research quantification.')

        st.info(f'Otsu threshold: {r["threshold"]:.0f}; applied threshold: {r["effective_threshold"]:.0f}. Analyzed pixels: {r["valid_pixels"]:,}.')
        cols=st.columns(4)
        for col,name in zip(cols,['Small','Medium','Large','Total']): col.metric(name+' density',f'{r["densities"][name]:.3f}%')
        corrected_output=np.clip(np.rint(r['corrected']),0,65535).astype(np.uint16) if r['corrected'].dtype==np.float32 else r['corrected']
        ims=[('Original',rgb),('Background-subtracted',corrected_output),('Otsu segmentation',r['mask']),('Analyzed ROI (white included)',r['roi_mask']),('Size categories: cyan / magenta / yellow',r['categories']),('Local density heatmap',r['heatmap'])]
        ims=[(name,im) for name,im in ims if im is not None]
        st.subheader('Segmented image — nerve size classification')
        st.markdown('🔹 **Cyan: Small** | 🟣 **Magenta: Medium** | 🟡 **Yellow: Large**')
        st.caption(f'Small ≤ {small:g} µm; medium > {small:g} and < {large:g} µm; large ≥ {large:g} µm (equivalent circular diameter).')
        st.image(r['categories'], caption='Color-coded segmented nerves', use_container_width=True)
        segmented_buffer=BytesIO()
        Image.fromarray(r['categories']).save(segmented_buffer,format='PNG')
        st.download_button('Download segmented image (PNG)',segmented_buffer.getvalue(),file_name=Path(file.name).stem+'_segmented_CMY.png',mime='image/png',key='download_segmented_'+image_id)
        st.subheader('Bundle size gradient — calibrated projected area')
        st.caption('Violet → cyan → lime → yellow → red represents increasing connected-component projected area (µm²), not local density. Colors use logarithmic pixel-area normalization and remain unchanged when only calibration changes. The legend converts pixel areas to µm² using the current calibration. Red saturates at the 98th percentile (or 2 pixels², whichever is larger). Colors are relative to each image; consult the numeric legend when comparing images.')
        gradient_figure=size_gradient_figure(r)
        st.image(gradient_figure,use_container_width=True)
        gradient_buffer=BytesIO()
        gradient_figure.save(gradient_buffer,format='PNG')
        st.download_button('Download size gradient with legend (PNG)',gradient_buffer.getvalue(),file_name=Path(file.name).stem+'_size_gradient.png',mime='image/png',key='download_gradient_'+image_id)
        del gradient_figure
        st.subheader('Additional analysis images')
        # Display only the three supporting images; retain all six in the ZIP export.
        for col,(name,im) in zip(st.columns(3),ims[:3]):
            col.image((im>>8).astype(np.uint8) if im.dtype==np.uint16 else im,caption=name,use_container_width=True)
        st.caption('Class sizes are equivalent circular diameters derived from connected-component area, not directly measured nerve width.')
        summary=pd.DataFrame([{'pipeline_version':'V7.8-pilot','fluorescence_channel':channel,'image':file.name,'precision_mode':r['precision_mode'],'input_processing':metadata['input_processing'],'original_mode':metadata['original_mode'],'frames':metadata['frames'],'projection':metadata['projection'],'otsu_threshold':r['threshold'],'threshold_offset':threshold_offset,'effective_threshold':r['effective_threshold'],'background_radius_px':radius,'gaussian_sigma_px':sigma,'scale_bar_um':bar_um,'scale_bar_px':bar_px,'scale_line_xyxy':str(line),'scale_um_per_px':bar_um/bar_px,'small_max_equivalent_diameter_um':small,'large_min_equivalent_diameter_um':large,'min_object_area_px':min_area,'excluded_bottom_px':exclude,'scale_bar_rectangle_enabled':exclude_scale,'excluded_rectangle_xyxy':str(rect),'small_density_percent':r['densities']['Small'],'medium_density_percent':r['densities']['Medium'],'large_density_percent':r['densities']['Large'],'total_density_percent':r['densities']['Total'],'object_count':len(r['objects'])}])
        summary['execution_mode']='local' if LOCAL_MODE else 'hosted'
        summary['freehand_roi_enabled']=polygon is not None
        summary['analyzed_pixels']=r['valid_pixels']
        geometry={'original_width':original_w,'original_height':original_h,'crop_xyxy':list(bounds),'downsample_factor':factor,'analysis_width':aw,'analysis_height':ah,'analysis_um_per_px':analysis_cal,'original_roi_polygon_xy':original_polygon,'original_exclusion_rectangle_xyxy':original_rect,'analysis_radius_px':analysis_radius,'analysis_sigma_px':analysis_sigma,'analysis_min_object_px':analysis_min_area,'analysis_excluded_bottom_px':analysis_exclude,'heatmap_included':include_heatmap,'centroid_coordinate_note':'Original coordinates = crop origin + downsample factor × analysis coordinates (approximate for downsampled blocks).','processing_note':'Experimental downsampling' if factor>1 else 'Full-resolution crop; filter equivalence not yet validated' if bounds!=(0,0,original_w,original_h) else 'Full image, original resolution'}
        for k in ('original_width','original_height','downsample_factor','analysis_width','analysis_height','analysis_um_per_px','processing_note'):summary[k]=geometry[k]
        summary['crop_xyxy']=str(bounds)
        summary['excluded_rectangle_xyxy']=str(original_rect)
        summary['analysis_excluded_rectangle_xyxy']=str(rect)
        st.dataframe(summary,hide_index=True)
        settings={'pipeline_version':'V7.8-pilot','image':file.name,'channel':channel,'precision_mode':r['precision_mode'],'input_processing':metadata['input_processing'],'frames':metadata['frames'],'projection':metadata['projection'],'rolling_ball_radius_px':radius,'gaussian_sigma_px':sigma,'otsu_threshold':float(r['threshold']),'otsu_offset':int(threshold_offset),'applied_threshold':float(r['effective_threshold']),'scale_bar_um':bar_um,'scale_bar_px':bar_px,'scale_line_xyxy':str(line),'um_per_px':bar_um/bar_px,'small_max_equivalent_diameter_um':small,'large_min_equivalent_diameter_um':large,'min_object_area_px':min_area,'excluded_bottom_px':exclude,'scale_bar_rectangle_enabled':exclude_scale,'excluded_rectangle_xyxy':str(rect),'classification_note':'Connected-component equivalent circular diameter, not measured nerve fiber width','density_note':'Percentage of valid ROI pixels in segmented connected objects'}
        settings['execution_mode']='local' if LOCAL_MODE else 'hosted'
        settings['excluded_rectangle_xyxy']=str(original_rect)
        settings['analysis_excluded_rectangle_xyxy']=rect
        settings.update(geometry)
        settings['freehand_roi_polygon_xy']=polygon
        settings['tissue_roi_source']=previous.get('roi_source','manual') if polygon else 'disabled'
        settings['automatic_roi_method']='thumbnail intensity heuristic v1; user-reviewed' if polygon else None
        settings['analyzed_pixels']=r['valid_pixels']
        buffer=BytesIO()
        with zipfile.ZipFile(buffer,'w',zipfile.ZIP_DEFLATED) as z:
            tiff_bytes=BytesIO();Image.fromarray(plane).save(tiff_bytes,format='TIFF');z.writestr('analysis_input_16bit.tif' if plane.dtype==np.uint16 else 'analysis_input_8bit.tif',tiff_bytes.getvalue())
            z.writestr('size_gradient_with_legend.png',gradient_buffer.getvalue())
            settings['size_gradient']={'metric':'projected connected-component area (µm²)','normalization':'log1p_pixel_area','lower_px2':r['gradient_area_range_px2'][0],'upper_px2':r['gradient_area_range_px2'][1],'lower_um2':r['gradient_area_range_um2'][0],'upper_um2':r['gradient_area_range_um2'][1],'upper_percentile':98}
            z.writestr('summary.csv',summary.to_csv(index=False))
            z.writestr('analysis_settings.json',json.dumps(settings,indent=2))
            z.writestr('individual_objects.csv',r['objects'].to_csv(index=False))
            for name,im in ims:
                b=BytesIO();Image.fromarray(im).save(b,format='PNG');z.writestr(name.lower().replace(' ','_').replace('/','_')+'.png',b.getvalue())
        st.download_button('Download results ZIP',buffer.getvalue(),file_name='imagej_style_innervation_results.zip',mime='application/zip')
    except ResourceLimitError as e:
        st.error(f'Image cannot be processed safely in this edition: {e}')
        st.info('Your file was not analyzed. '+resource_advice()+' Large stacks must be projected first.')
    except MemoryError:
        st.error('The application ran out of memory while processing this image. '+resource_advice())
    except Exception as e:
        st.error('Analysis failed. Please verify the image and settings, or contact the app maintainer.')
        with st.expander('Technical error details'):
            st.exception(e)
