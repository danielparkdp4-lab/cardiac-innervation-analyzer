# Cardiac innervation analysis V7.8 — pilot website

## Web and local editions (current release)

- **Local**: Install 64-bit Python 3.12, extract the full ZIP and use `Start_Analyzer_Windows.bat`, `Start_Analyzer_macOS.command`, or `Start_Analyzer_Linux.sh`. The launcher creates an isolated environment, installs requirements on first setup, and starts Streamlit bound to `127.0.0.1`. Read [LOCAL_SETUP.md](LOCAL_SETUP.md).
- **Hosted**: Deploy this repository with `app.py` as the Streamlit entry point. Keep `CARDIAC_LOCAL_MODE` unset. Upload the entire `roi_editor/` directory and all launchers and setup files so the public download button works. `local_package.py` generates the local ZIP from the current source. The hosted resource defaults are unchanged.
- **Maintenance**: Keep one analysis engine. The download is built directly from the deployed source; update the explicit allowlist in `local_package.py` if new required files are introduced. The local edition uses the same algorithm and has separate hardware-aware resource checks. Current local and hosted ceilings and limitations are in LOCAL_SETUP.md. Subsequent sections describe the development history; older resource numbers are superseded by the current policy.

## Validated analysis baseline (unchanged)

- ImageJ-style rolling-ball background radius: 50 pixels; Gaussian blur sigma: 1 pixel.
- OpenCV Otsu threshold **offset 0** by default. The website retains an adjustable **-20 to +20** offset slider.
- RGB lab TIFFs: analyze the manually selected red/green/blue channel as 8-bit data. **Confirm the correct channel visually** using the red/green/blue previews. Tests 1–5 used red; Tests 6–10 used green. No automatic channel guessing is performed.
- 16-bit grayscale TIFFs: fixed `value // 256` conversion by default; native 16-bit processing remains experimental.
- Full image ROI by default; no object-area filtering beyond 1 pixel.
- Provisional calibration: 200 µm / 242 pixels. Verify calibration for each acquisition.
- Size categories: small equivalent circular diameter ≤5 µm; medium >5 and <20 µm; large ≥20 µm. **These are connected-component area-equivalent diameters, not measured fiber widths.**

## Downloads and reproducibility

The result ZIP includes `summary.csv` (all adjustable settings and measurements), `analysis_settings.json` (complete run settings), `individual_objects.csv`, analysis-input TIFF, and the original/processed/segmented/classification/heatmap PNGs. Settings are recorded with each export; they are not automatically standardized across separate runs.

## Validation and limits

Across ten user-provided validation images, V7.8 density results agreed with the user's ImageJ area fractions with approximately 0.036 percentage points mean absolute error (rounded measurements). This supports a **pilot deployment**, not proof that segmented pixels represent ground-truth nerve staining. Before using nerve-size classes for scientific conclusions, validate calibration, segmentation, and connected-component size categories independently.

This release changes **website usability and export metadata only**. It does not modify the validated `analysis.py` or rolling-ball processing code.

## Interactive calibration and exclusion editor (drag-and-drop)

The website now contains an embedded image editor with two independently movable tools:

- **Cyan line (calibration):** select **Draw scale line**, drag across the visible scale bar to measure its pixel length, move the line by dragging its center, or resize it by dragging either endpoint. Enter the scale bar's real-world length (µm) in the sidebar. The measured line length replaces the former manually entered pixel-width setting.
- **Orange rectangle (exclusion):** select **Draw exclusion rectangle**, drag to draw a new exclusion region, drag inside the region to move it, or drag its corners to resize. Enable the **Exclude scale bar / annotation rectangle** checkbox to actually remove these pixels from the segmentation and analyzed-area denominator. When unchecked, the rectangle is a preview only.

The image is displayed at a responsive size, but all tool coordinates are stored in original-image pixels. After a drag is released, Streamlit reruns the analysis with the new calibration or exclusion. The line and rectangle are independently adjustable; moving the cyan line does not automatically move the orange rectangle. Verify that the rectangle covers the bar and label but avoids tissue where possible. The editor is implemented locally in `roi_editor/index.html` and requires no external JavaScript CDN.

**Scientific note:** dragging the calibration line can change the small/medium/large densities because the object-size thresholds are in µm; it should not change the total density unless you also change the excluded ROI. Compare to prior results only when calibration and ROI match.

## Free Streamlit deployment (resource-guard edition)

This release adds `resource_guard.py`, which checks the uploaded file size, image dimensions, frame count and estimated memory consumption **before decoding or running the analysis**. It shows a readable rejection if the image exceeds conservative limits. The processing algorithms in `analysis.py` and `rolling_ball_imagej.py` are unchanged. The guard is best-effort; a host can still terminate the app under memory pressure (e.g. concurrent users).

Defaults: 80 MB maximum uploaded file, 12 million pixels, 32 frames, 160 MB free-memory reserve, estimated 120 bytes/pixel plus stack and upload overhead. Configure these using `MAX_UPLOAD_MB`, `MAX_IMAGE_PIXELS`, `MAX_STACK_FRAMES`, `MEMORY_RESERVE_MB`, and `ESTIMATED_BYTES_PER_PIXEL` environment variables. **Do not increase these limits without memory testing.**

Deploy: create a GitHub repository, put the files from this folder at the **root** of the repository, and choose `app.py` as the entrypoint at https://share.streamlit.io. `requirements.txt` installs the dependencies. For local testing, run `python -m pip install -r requirements.txt` then `python -m streamlit run app.py`. Verify outputs against known ImageJ references before research use. Avoid uploading confidential microscopy data to publicly hosted applications without lab approval.

### Final classification colors
Small = cyan (RGB 0,255,255); Medium = magenta (RGB 255,0,255); Large = yellow (RGB 255,255,0). This is a visualization-only change and does not alter any computed density.


### Precision overlay controls (latest update)
The editor now provides an **Exclusion fill opacity** slider (0–30%, default 5%) and a **Handle size** slider (2–9 display pixels, default 3). The calibration line is thinner and the exclusion outline remains visible even with a transparent fill. Hit targets remain larger than the visible handles for usability. These settings change only the editor display; scale calibration, ROI coordinates, segmentation and densities are unchanged.

## Calibrated bundle size gradient
Restores the V3 violet/cyan/lime/yellow/red palette on V7.8 connected components. Projected area (not true anatomical cross-section) is calculated in µm². Log1p normalization spans 1 pixel² to the larger of 2 pixels² and the per-image 98th percentile in pixel². Values outside the range are saturated. Only the legend values change with calibration; each tick is converted from pixel² to µm² using the squared calibration factor. The PNG includes the legend at native image resolution; the results ZIP also contains it and its normalization settings. Colors are image-relative, so use numerical legends for comparisons. ROI and local density heatmap remain hidden on screen.
Update app.py, analysis.py and resource_guard.py together. The resource estimate increases from 120 to 136 bytes/pixel to account for additional visualizations; it remains best-effort.


### Freehand inclusion ROI
Draw tissue ROI in the shared editor; trace with one continuous drag and release to close. Redraw replaces the outline; Clear tissue ROI restores full-image inclusion. Otsu and connected components use the intersection of the polygon and existing exclusions. Background subtraction and Gaussian blur remain full-image operations. Polygon vertices and final analyzed pixel count are exported in settings; the existing ROI mask is exported in the ZIP. Use a non-self-intersecting outline. Objects intersecting the boundary are clipped.

## Polygon ROI update
Choose Draw polygon ROI, click successive vertices, then click the first vertex to close (at least three vertices). Undo point and Cancel outline affect only the unfinished outline; the previous committed ROI remains active until a replacement is closed. Freehand remains available. Clear tissue ROI removes the committed ROI.

### Experimental automatic tissue ROI
Enable **Use tissue inclusion ROI (suggest automatically)** above the interactive editor. A bounded thumbnail intensity heuristic proposes the largest contiguous fluorescent region; this is not trained anatomical recognition. Rejects low contrast, very small or near-full candidates, competing regions, and candidates reaching three or more edges. Use **Edit ROI points** to drag vertices, click edges to insert, or right-click vertices to delete. Manual polygon and freehand drawing remain. Confirm the outline before analysis; edits require confirmation again. Disable the checkbox to analyze the entire field subject to existing exclusions. Regenerate explicitly replaces the outline if a candidate is found. The final polygon and source are exported. No changes to analysis.py or resource safeguards. Validate on representative whole-tissue images before research use.

## Large-image preview and ROI cropping (V7.8 update)

The original hosted analysis limit remains 12,000,000 pixels by default. A separate 40,000,000-pixel preview limit permits larger single-frame images to reach the ROI editor when estimated decode memory fits. Large stacks require an externally generated original-resolution maximum-intensity projection. Upload limit remains 80 MiB. Limits and memory checks are best-effort, not a guarantee against process termination or concurrent-user memory pressure.

For large images, a preview with maximum side 1800 pixels is used for drawing; calibration and outline coordinates are mapped back to the original dimensions. Enable tissue inclusion, review/adjust the suggested polygon, calibrate the scale line, and confirm the ROI. The original-resolution crop is aligned to the rolling-ball block grid and padded by at least 2× radius + 4× sigma + block-grid allowance. Filtering is performed on the padded crop and quantification only inside the inclusion ROI minus exclusions. This is not guaranteed identical to full-image filtering; validate on representative samples. Preview-based annotation can be less precise than full-resolution annotation.

If original-resolution crop exceeds the limit or memory budget, select explicit experimental integer downsampling (2–8×). This averages pixels with replicated partial boundary blocks, maps ROI/exclusions and adjusts calibration, radius, sigma and minimum object area approximately. Never equate this with original-resolution measurements without validation. For large images the unused heatmap export is optional and defaults off; the segmented image and gradient remain. Projection loading now accumulates frame maxima instead of storing all frames; intermediate arrays are released earlier.

Export settings include original dimensions, crop bounds (x0,y0,x1,y1, exclusive upper crop edges), original ROI and exclusion rectangle, analysis coordinates, downsampling factor, analysis calibration and filter settings. Cropped image and centroid coordinates are crop-local. Original full-resolution centroid coordinates equal local centroid plus crop origin; downsampled centroid mapping is approximate. The analysis input TIFF is the actual cropped/downsampled plane, not the original TIFF. Keep original microscopy images separately.

For local processing with adequate RAM, install requirements and set MAX_IMAGE_PIXELS and MAX_PREVIEW_PIXELS in the shell before `streamlit run app.py`. For this 26.53 MP example the pixel limit must be at least 26526720; the 136 bytes/pixel heuristic plus decoding and reserve may require several GB of free RAM. Do not raise hosted limits without measuring available memory. Tiled full-resolution analysis is not implemented: global Otsu and cross-tile connected components require separate validation.

Tests: syntax checks; synthetic single-frame 4710×5632 uint16 TIFF preview, original-resolution padded crop, ROI area, optional heatmap omission, downsample geometry and uint16 preservation; prior Test 1 default segmentation, density, gradient, heatmap, ROI and corrected image compared exactly with previous package. No live browser or whole-atrium validation.
