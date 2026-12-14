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

M = '/content/drive'


def remount():
    # Drive's FUSE mount can drop mid-copy on very large files
    # ("OSError: [Errno 107] Transport endpoint is not connected"). Force a clean remount.
    subprocess.run('fusermount -u -z /content/drive 2>/dev/null; umount -l /content/drive 2>/dev/null', shell=True)
    time.sleep(5)
    try:
        drive.mount(M, force_remount=True)
    except Exception as e:
        print('remount error, retrying in 30s:', e, flush=True)
        time.sleep(30); drive.mount(M, force_remount=True)


def alive():
    try:
        os.listdir(M + '/MyDrive'); return True
    except Exception:
        return False


def on_drive(dst, size):
    for _ in range(3):
        try:
            return os.path.exists(dst) and (not size or os.path.getsize(dst) == size)
        except OSError:
            remount()
    return False


def safe_copy(tmp, dst, size):
    """Copy to Drive, flush, verify size; remount and retry up to 4 times."""
    for attempt in range(4):
        try:
            if not alive():
                remount()
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copyfile(tmp, dst)
            drive.flush_and_unmount(); time.sleep(5); drive.mount(M)  # make sure it's really uploaded
            if on_drive(dst, size):
                return True
        except OSError as e:
            print(f'  copy error ({e.__class__.__name__} {e.errno}), retry {attempt + 1}/4', flush=True)
        remount()
    return False


if not alive():
    remount()
if not shutil.which('aria2c'):
    subprocess.run('apt-get -qq install -y aria2 >/dev/null', shell=True)
T = '/content/tmp'; os.makedirs(T, exist_ok=True)
api = HfApi()


def fetch(url, size, dst):
    name = os.path.basename(dst)
    if on_drive(dst, size):
        print('SKIP', name); return
    t0, tmp = time.time(), f'{T}/{name}'
    # A finished download left over from a failed copy is reused, not downloaded again.
    if not (size and os.path.exists(tmp) and os.path.getsize(tmp) == size):
        if size and size + 5e9 > shutil.disk_usage('/content').free:
            print('NO SPACE', name); return
        for _ in range(5):  # aria2c: 16 connections, resumable
            subprocess.run(['aria2c', '-x16', '-s16', '-k16M', '-c', '--console-log-level=error',
                            '--summary-interval=0', '-d', T, '-o', name, url])
            if os.path.exists(tmp) and (not size or os.path.getsize(tmp) == size):
                break
        else:
            print('FAILED download', name); return
    if safe_copy(tmp, dst, size):
        os.remove(tmp)
        print(f'OK {name} {os.path.getsize(dst) / 1e9:.1f} GB in {(time.time() - t0) / 60:.1f} min', flush=True)
    else:
        print(f'FAILED upload {name} (kept in {T}; run again to retry)', flush=True)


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
