# model-vault for Google Colab: archive Hugging Face files straight into Google Drive,
# server-to-server, so your home upload speed doesn't matter.
# Usage in a Colab cell:  !wget -q https://raw.githubusercontent.com/<you>/model-vault/main/colab/colab_archive.py
#                         %run colab_archive.py
# Edit FILES below: (repo, [glob patterns]). Files already on Drive at the right size are skipped.
import os, subprocess, shutil, time, fnmatch
from huggingface_hub import HfApi
from google.colab import drive

DEST = '/content/drive/MyDrive/AI-Model-Archive/models'
FILES = [
    ('unsloth/Qwen3.8-27B-GGUF', ['*Q4_K_M*.gguf']),
    ('ggerganov/whisper.cpp', ['ggml-large-v3-turbo.bin']),
]

if not os.path.ismount('/content/drive'):
    drive.mount('/content/drive')
if not shutil.which('aria2c'):
    subprocess.run('apt-get -qq install -y aria2 >/dev/null', shell=True)
T = '/content/tmp'; os.makedirs(T, exist_ok=True)
api = HfApi()


def fetch(url, size, dst):
    if os.path.exists(dst) and os.path.getsize(dst) == size:
        print('SKIP', os.path.basename(dst)); return
    if size and size + 5e9 > shutil.disk_usage('/content').free:
        print('NO SPACE', os.path.basename(dst)); return
    t0, tmp = time.time(), f'{T}/{os.path.basename(dst)}'
    for _ in range(5):  # aria2c: 16 connections, resumable
        subprocess.run(['aria2c', '-x16', '-s16', '-k16M', '-c', '--console-log-level=error',
                        '--summary-interval=0', '-d', T, '-o', os.path.basename(dst), url])
        if os.path.exists(tmp) and (not size or os.path.getsize(tmp) == size):
            break
    else:
        print('FAILED', os.path.basename(dst)); return
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    shutil.copyfile(tmp, dst); os.remove(tmp)
    print(f'OK {os.path.basename(dst)} {size / 1e9:.1f} GB in {(time.time() - t0) / 60:.1f} min', flush=True)
    drive.flush_and_unmount(); drive.mount('/content/drive')  # make sure it's really uploaded


for repo, pats in FILES:
    try:
        info = api.model_info(repo, files_metadata=True)
    except Exception as e:
        print('FAILED', repo, type(e).__name__); continue
    for s in info.siblings:
        if any(fnmatch.fnmatch(s.rfilename, p) for p in pats):
            fetch(f'https://huggingface.co/{repo}/resolve/main/{s.rfilename}?download=true',
                  s.size or 0, f'{DEST}/{repo}/{s.rfilename}')
print('ALL DONE')
