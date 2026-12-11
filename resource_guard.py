"""Conservative, best-effort preflight for memory-heavy image processing.

Does not guarantee against operating-system OOM kills or concurrent users.
"""
from dataclasses import dataclass
from io import BytesIO
import os
import psutil
from PIL import Image, UnidentifiedImageError

# Local mode is enabled by the dedicated launcher, never by a browser control.
LOCAL_MODE = os.getenv('CARDIAC_LOCAL_MODE') == '1'
MAX_UPLOAD_MB = int(os.getenv('MAX_UPLOAD_MB', '512' if LOCAL_MODE else '80'))
MAX_IMAGE_PIXELS = int(os.getenv('MAX_IMAGE_PIXELS', '120000000' if LOCAL_MODE else '12000000'))
MAX_STACK_FRAMES = int(os.getenv('MAX_STACK_FRAMES', '32'))
RESERVE_MB = int(os.getenv('MEMORY_RESERVE_MB', '1024' if LOCAL_MODE else '160'))
# Local estimates intentionally leave more headroom for exports and fragmented masks.
ESTIMATED_BYTES_PER_PIXEL = int(os.getenv('ESTIMATED_BYTES_PER_PIXEL', '256' if LOCAL_MODE else '136'))
# Keep reduced previews for large images even when the local machine has ample RAM.
PREVIEW_SWITCH_PIXELS = min(12_000_000, MAX_IMAGE_PIXELS) if LOCAL_MODE else MAX_IMAGE_PIXELS
MODE_LABEL = 'local' if LOCAL_MODE else 'hosted' 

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


MAX_PREVIEW_PIXELS = int(os.getenv('MAX_PREVIEW_PIXELS', '150000000' if LOCAL_MODE else '40000000'))
# Pillow's default warning threshold is below the local preview ceiling. Retain
# its decompression-bomb protection; inspect_image also enforces our own cap.
if LOCAL_MODE:
    Image.MAX_IMAGE_PIXELS = MAX_PREVIEW_PIXELS


def available_memory_bytes():
    available = psutil.virtual_memory().available
    cgroup = _cgroup_remaining_bytes()
    return min(available, cgroup) if cgroup is not None else available


def budget_bytes(available=None):
    if available is None:
        available = available_memory_bytes()
    budget = max(0, available - RESERVE_MB * 1024**2)
    return min(budget, int(available * 0.70)) if LOCAL_MODE else budget


def system_resources():
    available = available_memory_bytes()
    return {'installed_gib': psutil.virtual_memory().total / 1024**3,
            'available_gib': available / 1024**3,
            'budget_gib': budget_bytes(available) / 1024**3,
            'logical_cpus': psutil.cpu_count(logical=True)}


def resource_advice():
    return ('Close other applications, use a smaller crop, or use a workstation with more RAM.'
            if LOCAL_MODE else 'Use a smaller crop or run the downloadable local edition.')

def check_budget(estimated, stage):
    mb=1024*1024
    available=available_memory_bytes()
    budget=budget_bytes(available)
    if estimated>budget:
        raise ResourceLimitError(f'{stage}: estimated additional RAM {estimated/mb:.0f} MiB; currently available {available/mb:.0f} MiB; allowed additional RAM {budget/mb:.0f} MiB. {resource_advice()}')
    return available/mb

def inspect_image(upload_bytes):
    mb = 1024 * 1024
    upload_mb = len(upload_bytes) / mb
    if upload_mb > MAX_UPLOAD_MB:
        raise ResourceLimitError(f'Upload is {upload_mb:.1f} MB; the {MODE_LABEL} edition allows at most {MAX_UPLOAD_MB} MiB per file. {resource_advice()}')
    try:
        with Image.open(BytesIO(upload_bytes)) as im:
            width, height = im.size
            frames = getattr(im, 'n_frames', 1)
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError) as exc:
        raise ResourceLimitError('The image could not be read. Upload a valid TIFF, PNG, or JPEG.') from exc
    pixels = width * height
    if pixels > MAX_PREVIEW_PIXELS:
        raise ResourceLimitError(f'Image has {pixels:,} pixels; {MODE_LABEL} preview ceiling is {MAX_PREVIEW_PIXELS:,}. Crop externally or use a suitable processing workflow.')
    if frames > MAX_STACK_FRAMES:
        raise ResourceLimitError(f'Image has {frames} frames; the {MODE_LABEL} limit is {MAX_STACK_FRAMES}. Make a maximum-intensity projection locally and upload the projection.')
    return width,height,frames

def preflight_region(width,height,frames=1,upload_size=0,source_pixels=0):
    pixels=width*height
    if pixels>MAX_IMAGE_PIXELS:
        raise ResourceLimitError(f'Analysis region has {pixels:,} pixels ({width} × {height}); limit is {MAX_IMAGE_PIXELS:,}. Draw a smaller ROI or choose experimental downsampling. {resource_advice()}')
    # Include source decoding (Pillow may decode the entire frame even for a crop).
    estimated=pixels*ESTIMATED_BYTES_PER_PIXEL+source_pixels*16+upload_size*2
    available=check_budget(estimated,'Full analysis memory check')
    return ImageEstimate(width,height,frames,estimated/1024**2,available)

def preflight_image(upload_bytes: bytes) -> ImageEstimate:
    w,h,frames=inspect_image(upload_bytes)
    return preflight_region(w,h,frames,len(upload_bytes),w*h)
