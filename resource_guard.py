"""Conservative, best-effort preflight for memory-heavy image processing.

Does not guarantee against operating-system OOM kills or concurrent users.
"""
from dataclasses import dataclass
from io import BytesIO
import os
import psutil
from PIL import Image, UnidentifiedImageError

# Adjustable deployment limits; deliberately conservative for free hosting.
MAX_UPLOAD_MB = int(os.getenv('MAX_UPLOAD_MB', '80'))
MAX_IMAGE_PIXELS = int(os.getenv('MAX_IMAGE_PIXELS', '12000000'))
MAX_STACK_FRAMES = int(os.getenv('MAX_STACK_FRAMES', '32'))
RESERVE_MB = int(os.getenv('MEMORY_RESERVE_MB', '160'))
# Rolling-ball, labels, masks, previews, heatmap, size gradient and ZIP serialization.
ESTIMATED_BYTES_PER_PIXEL = int(os.getenv('ESTIMATED_BYTES_PER_PIXEL', '136'))

class ResourceLimitError(ValueError):
    """Expected user-facing rejection before expensive processing."""

@dataclass(frozen=True)
class ImageEstimate:
    width: int
    height: int
    frames: int
    estimated_mb: float
    available_mb: float


def _cgroup_remaining_bytes():
    """Return remaining container memory quota, if available (cgroups v1/v2)."""
    candidates = [('/sys/fs/cgroup/memory.max', '/sys/fs/cgroup/memory.current'),
                  ('/sys/fs/cgroup/memory/memory.limit_in_bytes', '/sys/fs/cgroup/memory/memory.usage_in_bytes')]
    for limit_path, used_path in candidates:
        try:
            with open(limit_path) as f: limit_text = f.read().strip()
            with open(used_path) as f: used = int(f.read().strip())
            if limit_text == 'max': continue
            limit = int(limit_text)
            if 0 < limit < (1 << 60): return max(0, limit - used)
        except (OSError, ValueError):
            continue
    return None


MAX_PREVIEW_PIXELS = int(os.getenv('MAX_PREVIEW_PIXELS','40000000'))

def check_budget(estimated, stage):
    mb=1024*1024
    cgroup=_cgroup_remaining_bytes()
    available=psutil.virtual_memory().available
    if cgroup is not None: available=min(available,cgroup)
    if estimated>max(0,available-RESERVE_MB*mb):
        raise ResourceLimitError(f'{stage}: estimated additional RAM {estimated/mb:.0f} MB; available {available/mb:.0f} MB, with {RESERVE_MB} MB reserved. Use a smaller crop or run locally.')
    return available/mb

def inspect_image(upload_bytes):
    mb = 1024 * 1024
    upload_mb = len(upload_bytes) / mb
    if upload_mb > MAX_UPLOAD_MB:
        raise ResourceLimitError(f'Upload is {upload_mb:.1f} MB; this website allows at most {MAX_UPLOAD_MB} MB per file. Export a smaller image or process locally.')
    try:
        with Image.open(BytesIO(upload_bytes)) as im:
            width, height = im.size
            frames = getattr(im, 'n_frames', 1)
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise ResourceLimitError('The image could not be read. Upload a valid TIFF, PNG, or JPEG.') from exc
    pixels = width * height
    if pixels > MAX_PREVIEW_PIXELS:
        raise ResourceLimitError(f'Image has {pixels:,} pixels; preview limit is {MAX_PREVIEW_PIXELS:,}. Process locally or crop externally.')
    if frames > MAX_STACK_FRAMES:
        raise ResourceLimitError(f'Image has {frames} frames; the hosted limit is {MAX_STACK_FRAMES}. Make a maximum-intensity projection locally and upload the projection.')
    return width,height,frames

def preflight_region(width,height,frames=1,upload_size=0,source_pixels=0):
    pixels=width*height
    if pixels>MAX_IMAGE_PIXELS:
        raise ResourceLimitError(f'Analysis region has {pixels:,} pixels ({width} × {height}); limit is {MAX_IMAGE_PIXELS:,}. Draw a smaller ROI, choose experimental downsampling, or run locally.')
    # Include source decoding (Pillow may decode the entire frame even for a crop).
    estimated=pixels*ESTIMATED_BYTES_PER_PIXEL+source_pixels*16+upload_size*2
    available=check_budget(estimated,'Full analysis memory check')
    return ImageEstimate(width,height,frames,estimated/1024**2,available)

def preflight_image(upload_bytes: bytes) -> ImageEstimate:
    w,h,frames=inspect_image(upload_bytes)
    return preflight_region(w,h,frames,len(upload_bytes),w*h)
