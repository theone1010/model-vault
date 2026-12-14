# model-vault

Build a personal, offline archive of open-weight AI models — fast — and keep a copy in Google Drive.

Two tools:

| Tool | Runs on | What it solves |
|---|---|---|
| `mac/archive.sh` | macOS | Fast downloads + reliable Google Drive uploads from your own machine |
| `colab/colab_archive.py` | Google Colab | Archives models **server-to-server** (Hugging Face → Google Drive). Your home upload speed doesn't matter. |

## Why

- **Single-connection downloads from Hugging Face are slow** on many home connections (we measured ~0.35 MB/s on a 296 Mbps line). `pdl.py` splits each file into 8 byte ranges and downloads them at once: **~34 MB/s on the same line, ~100x faster**, resumable, no extra disk space.
- **Google Drive for desktop silently drops big uploads.** Two gotchas we hit:
  1. Calling `fileproviderctl evict` on a file that is still uploading **cancels the upload**. `upstate` reads the real upload state through the File Provider API instead, without touching the file.
  2. A re-added file is often ignored until Drive's sync restarts. `archive.sh` re-adds stalled uploads and restarts the Drive app automatically.
- **Home upload is the real bottleneck** (often 20–30 Mbps). The Colab script skips your connection entirely: roughly 19 GB archived in under 6 minutes.

## Mac quick start

```bash
git clone https://github.com/theone1010/model-vault && cd model-vault
cp manifest.example.tsv manifest.tsv      # list the files you want (repo, file, exact byte size)
swiftc -O -o mac/upstate mac/upstate.swift # needs Xcode command line tools
bash mac/archive.sh
```

Requirements: macOS, Python 3 (built in with the Xcode CLT), Google Drive for desktop signed in.
Re-run any time: finished files are skipped and partial downloads resume.

`manifest.tsv` columns (tab-separated): `mode  repo  file  bytes`
- `keep` → saved to LM Studio's model folder **and** copied to Drive
- `archive` → copied to Drive, local copy deleted after upload is confirmed

## Colab quick start

New notebook → one cell:

```python
!wget -q https://raw.githubusercontent.com/theone1010/model-vault/main/colab/colab_archive.py
%run colab_archive.py
```

Edit `FILES` in the script first. Files already on Drive at the right size are skipped.

## Standalone downloader

```bash
python3 mac/pdl.py URL OUTPUT_FILE TOTAL_BYTES [CONNECTIONS]
```

## Notes

- Respect each model's license. Some repos are gated and need a Hugging Face token.
- MIT licensed.
