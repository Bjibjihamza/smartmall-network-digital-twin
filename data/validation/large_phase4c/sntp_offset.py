"""Minimal SNTP client: offset = server - local (seconds), RFC 4330 formula, median of N samples
per server. Read-only; used to measure the host clock offset before and after the one-time
Windows clock correction of LARGE Phase 4C."""
import json, socket, statistics, struct, sys, time

NTP_DELTA = 2208988800


def query(host, timeout=2.0):
    pkt = bytearray(48); pkt[0] = 0x23                      # LI=0, VN=4, mode=3
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.settimeout(timeout)
    t0 = time.time()
    s.sendto(pkt, (host, 123)); data, _ = s.recvfrom(48)
    t3 = time.time(); s.close()
    def ts(off):
        sec, frac = struct.unpack("!II", data[off:off + 8]); return sec - NTP_DELTA + frac / 2**32
    t1, t2 = ts(32), ts(40)
    stratum = data[1]
    return {"offset": ((t1 - t0) + (t2 - t3)) / 2, "delay": (t3 - t0) - (t2 - t1), "stratum": stratum}


servers = sys.argv[1:] or ["time.windows.com", "time.google.com", "pool.ntp.org", "time.cloudflare.com"]
out = {}
for h in servers:
    res = []
    for _ in range(5):
        try:
            r = query(h)
            if 0 < r["stratum"] < 16:
                res.append(r)
        except OSError:
            pass
        time.sleep(0.3)
    if res:
        best = min(res, key=lambda r: r["delay"])
        out[h] = {"median_offset_s": round(statistics.median(r["offset"] for r in res), 4),
                  "min_delay_offset_s": round(best["offset"], 4), "min_delay_s": round(best["delay"], 4),
                  "n": len(res), "stratum": best["stratum"]}
    else:
        out[h] = None
ok = [v["min_delay_offset_s"] for v in out.values() if v]
out["_consensus_offset_s"] = round(statistics.median(ok), 4) if ok else None
out["_spread_s"] = round(max(ok) - min(ok), 4) if ok else None
print(json.dumps(out))
