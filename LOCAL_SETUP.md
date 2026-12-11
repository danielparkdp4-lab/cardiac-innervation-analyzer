# Cardiac Innervation Analyzer V7.8 — Local Edition

The local edition is the same Streamlit interface and analysis engine as the web pilot. It runs on your computer at a loopback address (usually http://localhost:8501); uploaded microscopy data is sent only to the Streamlit server on your computer by this application. No cloud analysis service is used. Do not expose the local server to the network. This is research pilot software, not a clinical tool.

## First launch (all operating systems)

1. Install **64-bit Python 3.12** from https://www.python.org/downloads/ (3.11 and 3.13 are also accepted by the launcher; dependency availability varies). On Windows select Add Python to PATH if the installer offers it. On Linux install the matching Python `venv` support using your distribution's package manager if needed.
2. Download the local-edition ZIP from the hosted app or the lab. Extract the **entire** ZIP to a writable folder on your computer. Do not launch files from inside the compressed archive. Keep the folder structure, including `roi_editor/index.html`.
3. Use the launcher for your operating system as described below. The first run creates `.venv` in the extracted folder and installs `requirements.txt` using pip. This requires internet access and sufficient disk space. No administrator access or global package installation is required. Keep the terminal open.
4. The browser should open the local Streamlit URL. If it does not, open the Local URL printed in the terminal (usually http://localhost:8501). Verify the green **Local edition** banner and the **Local system resources** panel before uploading any image.
5. Upload an image and use the same calibration and ROI controls as the web edition. Save the results locally using the download buttons. Closing the browser alone does not stop the program: press Ctrl+C in the terminal or close the launcher window when finished.

### Windows

Double-click `Start_Analyzer_Windows.bat`. If Windows hides file extensions, it may display `Start_Analyzer_Windows` as a Windows Batch File. If the file does not start, open a terminal in the extracted folder and run `py -3.12 launch_local.py`. If you installed Python without the `py` launcher, use `python launch_local.py` instead.

### macOS

Double-click `Start_Analyzer_macOS.command`. If macOS blocks a downloaded script or reports that it is not executable, review the file first, then open Terminal and type `bash ` (including the space), drag `Start_Analyzer_macOS.command` from Finder into Terminal, and press Return. Alternatively, in Terminal in the extracted folder run `bash Start_Analyzer_macOS.command`. This avoids needing to change system-wide security settings. If desired, `chmod +x Start_Analyzer_macOS.command` restores executable permission when extraction strips it. Use the official Python installer suitable for your Mac.

### Linux

In a terminal in the extracted folder, run `bash Start_Analyzer_Linux.sh` (or run the executable file directly where supported). If Python cannot create a virtual environment, install the appropriate Python venv package for your distribution. No root privileges are needed to run the analyzer itself.

## Subsequent launches / offline use

Use the same launcher. If requirements have not changed, the launcher checks the existing local environment and does not run pip install again. The software's processing and editor do not require internet access after successful installation. Dependencies are the existing project's version ranges, not a finalized reproducibility lockfile. The first setup saves the actual installed versions to `.venv/installed_versions.txt`; keep that file for research records. A new installation may resolve different versions. Revalidate results on any new environment.

If setup fails, read the terminal output. Verify Python version and architecture, internet connection during first setup, and available storage. If `.venv` is damaged, stop the application, delete only the `.venv` folder, and launch again; dependencies will be reinstalled. Do not delete your original images or exported results. If a different port is selected, use the Local URL printed by Streamlit. Corporate/university machines may require IT approval for installing software.

## Local and hosted resource policies

| Resource | Hosted defaults (unchanged) | Local launcher defaults |
|---|---:|---:|
| Source preview ceiling | 40 MP | 150 MP |
| Processing-grid ceiling | 12 MP | 120 MP |
| App file-size ceiling | 80 MiB | 512 MiB |
| Frames per supported stack | 32 | 32 |
| Additional memory estimate | 136 B/pixel + source/upload overhead | 256 B/pixel + source/upload overhead |
| Memory headroom | 160 MiB reserve | At least 1 GiB reserve and no more than 70% of currently available RAM |

The local pixel ceilings are deliberately conservative software caps, not promises of performance. Live checks account for available RAM and, when available, the remaining Linux container quota. They may reject images far below the ceilings. Checks are estimates, not measured peak RAM guarantees. Full-resolution source decoding, connected-component fragmentation, TIFF stack projection, browser and export buffers, and multiple sessions can increase memory usage. Close other memory-heavy programs and run one analysis at a time. Very large TIFF stacks (over the 12 MP preview switch) still require a precomputed original-resolution MIP. The preview/editor switches to a reduced image above 12 MP, even locally. Full-resolution ROI crops retain original pixels; padded-crop equivalence with full-image filtering still requires scientific validation. Downsampling remains experimental and should not be used for final quantification without validation.

If you need to analyze a larger original image than the local ceilings, contact the maintainer rather than disabling the safety checks. A research workstation or validated tiled processing may be required. No tile-based processing is added here.

## Maintainer deployment

`streamlit run app.py` remains the hosted entry point. Do not set `CARDIAC_LOCAL_MODE=1` on Community Cloud. The website download button uses `local_package.py` to generate a ZIP directly from the deployed source using an explicit allowlist. It automatically includes future updates to those listed files; if new required modules are added, update the allowlist as well. The ZIP never includes uploaded images, result data, virtual environments or secrets. There is no separate ZIP file to upload to GitHub. To generate the same ZIP manually, run `python local_package.py`. Keep lab-owned data, `.venv`, generated outputs, secrets and caches out of the public repository. The local launchers are optional for website operation but make the same code directly runnable from GitHub.

The original V7.8 analysis engine, gradient, automatic/manual ROI, rolling-ball code, custom JavaScript editor and requirements are unchanged by this release. Exports add `execution_mode` to summary and settings for traceability. Validate the web and local editions using identical images, calibration, processing geometry, heatmap choice and settings. This package is a pilot: cross-platform installation and real-device memory benchmarks are required before public release.
