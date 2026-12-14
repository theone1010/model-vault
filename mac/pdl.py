#!/usr/bin/env python3
"""Parallel, resumable HTTP downloader.

    pdl.py URL DEST TOTAL_BYTES [CONNECTIONS]

Splits the file into N byte ranges and downloads them at once, writing each
chunk in place (no temp files, no extra disk). Progress is saved to DEST.state,
so re-running the same command resumes where it stopped. Standard library only.
"""
import sys, os, json, time, threading, urllib.request

url, dest, total = sys.argv[1], sys.argv[2], int(sys.argv[3])
N = int(sys.argv[4]) if len(sys.argv) > 4 else 8
state = dest + ".state"
chunk = -(-total // N)
ranges = [(i * chunk, min(total, (i + 1) * chunk) - 1) for i in range(N)]
done = [0] * N
if os.path.exists(state) and os.path.exists(dest):
    try:
        d = json.load(open(state))
        if d.get("total") == total and len(d.get("done", [])) == N:
            done = d["done"]
    except Exception:
        pass
fd = os.open(dest, os.O_RDWR | os.O_CREAT, 0o644)
if os.fstat(fd).st_size != total:
    os.ftruncate(fd, total)
lock = threading.Lock()


def save():
    with lock:
        tmp = state + ".tmp"
        json.dump({"total": total, "done": done}, open(tmp, "w"))
        os.replace(tmp, state)


def worker(i):
    s, e = ranges[i]
    fails = 0
    while s + done[i] <= e:
        try:
            req = urllib.request.Request(url, headers={"Range": f"bytes={s + done[i]}-{e}", "User-Agent": "curl/8.7.1"})
            with urllib.request.urlopen(req, timeout=60) as r:
                if r.status != 206:
                    raise IOError("server ignored range request")
                while True:
                    b = r.read(1 << 20)
                    if not b:
                        break
                    os.pwrite(fd, b, s + done[i])
                    done[i] += len(b)
            fails = 0
        except Exception:
            fails += 1
            if fails > 200:
                return
            time.sleep(min(60, 3 * fails))


ts = [threading.Thread(target=worker, args=(i,), daemon=True) for i in range(N)]
for t in ts:
    t.start()
last = (time.time(), sum(done))
while any(t.is_alive() for t in ts):
    time.sleep(10)
    save()
    now, got = time.time(), sum(done)
    rate = (got - last[1]) / max(1, now - last[0]) / 1e6
    last = (now, got)
    print(f"\r  {got / 1e9:6.2f}/{total / 1e9:.2f} GB  {rate:5.1f} MB/s  ", end="", flush=True)
os.fsync(fd)
os.close(fd)
print()
if sum(done) == total:
    os.remove(state)
    sys.exit(0)
save()
sys.exit(1)
