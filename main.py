"""Vibration Trend Classification and Onset Estimation.

Entry for make.fun competition u-quick-pika-95-7579-vibration-trend-classification-8b5c2a08.
Python 3.13, standard library only, deterministic.

Reads one UTF-8 JSON line per case from a .in file in MAKEFUN_INPUT_DIR
(default /input) and writes one JSON line {"label": ..., "onset_time": ...}
to the matching .out file in MAKEFUN_OUTPUT_DIR (default /output).

Pipeline (log10 values throughout): floor detection -> glitch removal ->
burst filter -> rules A/B (insufficient_data) -> 1-day binning + smoothing ->
spike check -> changepoint search (step / hinge) -> step onset (sustained
crossing) / rise onset (kink + cycle rule) -> confirmation -> rise-onset
confirmation fallback (earliest sustained B0+0.10 crossing at/after the
changepoint, used only when the kink onset fails confirmation) -> tail check
(rule C). Otherwise no_change.
"""
import json
import math
import os


def median(a):
    a = sorted(a)
    n = len(a)
    if n == 0:
        return 0.0
    if n % 2:
        return a[n // 2]
    return 0.5 * (a[n // 2 - 1] + a[n // 2])


def _med_gap(ts):
    if len(ts) < 2:
        return None
    return median([ts[i + 1] - ts[i] for i in range(len(ts) - 1)])


def _mov_med(vals, half):
    n = len(vals)
    out = []
    for i in range(n):
        lo = max(0, i - half)
        hi = min(n, i + half + 1)
        out.append(median(vals[lo:hi]))
    return out


def classify(t, v):
    n = len(t)
    if n == 0:
        return ("insufficient_data", None)
    ly = [math.log10(x) for x in v]

    # ---- 1. floor detection: 8 largest log-gaps, first passing test wins ----
    floor_thr = None
    order = sorted(range(n), key=lambda i: ly[i])
    sly = [ly[i] for i in order]
    gaps = sorted(((sly[i + 1] - sly[i], i) for i in range(n - 1)), reverse=True)
    for g, k in gaps[:8]:
        if g <= 0.15:
            continue
        lower_idx = order[:k + 1]
        upper_idx = order[k + 1:]
        lower_max = sly[k]
        upper_med = median([ly[i] for i in upper_idx])
        if lower_max >= upper_med - 0.301:
            continue
        lower_t = [t[i] for i in lower_idx]
        lower_med_t = median(lower_t)
        upper_t = [t[i] for i in upper_idx]
        interleaved = (min(upper_t) < lower_med_t) and (max(upper_t) > lower_med_t)
        lg = _med_gap(sorted(lower_t))
        ug = _med_gap(sorted(upper_t))
        dens = (lg / ug) if (lg is not None and ug is not None and ug > 0) else 1.0
        big_gap = g > 1.2
        if big_gap or (len(upper_idx) >= 5 and (interleaved or dens > 2.5 or
                       (len(lower_idx) < 15 and lower_max < upper_med - 0.602))):
            floor_thr = lower_max
            break

    # active set: floor excluded, glitches INCLUDED (rules A/B + confirmation)
    act = sorted([(t[i], ly[i]) for i in range(n)
                  if floor_thr is None or ly[i] > floor_thr])
    active_t = [p[0] for p in act]
    t0, t1 = active_t[0], active_t[-1]
    span = t1 - t0

    # ---- 2. glitch removal (on active set) ----
    pts = list(act)
    keep = [True] * len(pts)
    for i in range(1, len(pts) - 1):
        y0, y1, y2 = pts[i - 1][1], pts[i][1], pts[i + 1][1]
        if abs(y1 - y0) > 0.5 and abs(y1 - y2) > 0.5 and abs(y0 - y2) <= 0.25:
            keep[i] = False
    for i in range(1, len(pts) - 2):
        y0, y1, y2, y3 = pts[i - 1][1], pts[i][1], pts[i + 1][1], pts[i + 2][1]
        if (abs(y1 - y0) > 0.5 and abs(y2 - y0) > 0.5 and
                abs(y1 - y3) > 0.5 and abs(y2 - y3) > 0.5 and abs(y0 - y3) <= 0.25):
            keep[i] = False
            keep[i + 1] = False
    pts = [p for p, k in zip(pts, keep) if k]

    # ---- 3. burst filter: short runs > median+0.25 with clean neighbours ----
    if pts:
        M = median([y for _, y in pts])
        keep = [True] * len(pts)
        i = 0
        while i < len(pts):
            if pts[i][1] > M + 0.5:
                j = i
                while j + 1 < len(pts) and pts[j + 1][1] > M + 0.5:
                    j += 1
                before_ok = (i == 0) or (pts[i - 1][1] <= M + 0.25)
                after_ok = (j == len(pts) - 1) or (pts[j + 1][1] <= M + 0.25)
                if (j - i + 1) <= 2 and (pts[j][0] - pts[i][0]) <= 1.5 and before_ok and after_ok:
                    for k in range(i, j + 1):
                        keep[k] = False
                i = j + 1
            else:
                i += 1
        pts = [p for p, k in zip(pts, keep) if k]

    tc = [p[0] for p in pts]
    yc = [p[1] for p in pts]

    # ---- 4. rules A / B ----
    if len(act) < 15:
        return ("insufficient_data", None)
    if span < 14:
        return ("insufficient_data", None)
    if len(pts) < 4:
        return ("no_change", None)

    # ---- 5. binning: 1-day bins, median; sm = moving median +-4 bins; s3 = +-1 ----
    nb = int(math.floor(span)) + 1
    bins = [[] for _ in range(nb)]
    for tt, yy in pts:
        b = int(math.floor(tt - t0))
        if 0 <= b < nb:
            bins[b].append(yy)
    bt, bv = [], []
    for b in range(nb):
        if bins[b]:
            bt.append(t0 + b + 0.5)
            bv.append(median(bins[b]))
    N = len(bt)
    if N < 4:
        return ("no_change", None)
    sm = _mov_med(bv, 4)
    s3 = _mov_med(bv, 1)

    # ---- 6. baselines ----
    first20 = [s for b, s in zip(bt, sm) if b <= t0 + 0.2 * span]
    last20 = [s for b, s in zip(bt, sm) if b >= t1 - 0.2 * span]
    B0 = median(first20) if first20 else median(sm)
    B1 = median(last20) if last20 else median(sm)
    peak = max(s3)
    pk_i = s3.index(peak)
    pk_t = bt[pk_i]

    def confirm(onset):
        pre = [x for x in active_t if x < onset]
        post = [x for x in active_t if x >= onset]
        return (len(pre) >= 6 and len(post) >= 7 and
                (pre[-1] - pre[0]) >= 10 and (post[-1] - post[0]) >= 14)

    # ---- 7. spike check first ----
    if peak - B0 >= 0.15 and (B1 - B0) <= 0.5 * (peak - B0) and pk_t < t1 - 0.2 * span:
        thr = B0 + 0.5 * (peak - B0)
        onset = None
        for idx_s, b in enumerate(bt):
            if b <= pk_t and s3[idx_s] >= thr:
                nxt = [s3[j] for j in range(idx_s, min(N, idx_s + 3))]
                if (len(nxt) >= 2 and min(nxt) >= thr) or idx_s == pk_i:
                    onset = float(b)
                    break
        if onset is not None:
            sup = [(x, y) for x, y in zip(tc, yc)
                   if onset - 2 <= x <= pk_t + 5 and y > B0 + 0.08]
            if len(sup) >= 3 and (sup[-1][0] - sup[0][0]) >= 2:
                if confirm(onset):
                    return ("spike_recovery", onset)
                return ("insufficient_data", None)

    # ---- 8. changepoint search on sm (prefix sums) ----
    # prefix sums over bins
    Py = [0.0] * (N + 1)
    Pyy = [0.0] * (N + 1)
    Pt = [0.0] * (N + 1)
    Ptt = [0.0] * (N + 1)
    Pty = [0.0] * (N + 1)
    for i in range(N):
        Py[i + 1] = Py[i] + sm[i]
        Pyy[i + 1] = Pyy[i] + sm[i] * sm[i]
        Pt[i + 1] = Pt[i] + bt[i]
        Ptt[i + 1] = Ptt[i] + bt[i] * bt[i]
        Pty[i + 1] = Pty[i] + bt[i] * sm[i]
    sse_flat = Pyy[N] - Py[N] * Py[N] / N
    best_sse = sse_flat
    best_kind = None
    best_k = None
    best_dep = 0.0
    for k in range(3, N - 2):
        # step model
        n1, n2 = k, N - k
        s1, s2 = Py[k], Py[N] - Py[k]
        s1yy, s2yy = Pyy[k], Pyy[N] - Pyy[k]
        sse_step = (s1yy - s1 * s1 / n1) + (s2yy - s2 * s2 / n2)
        dep_step = abs(s2 / n2 - s1 / n1)
        if sse_step < best_sse:
            best_sse, best_kind, best_k, best_dep = sse_step, "step", k, dep_step
        # hinge model: flat then linear, tau = bt[k]
        tau = bt[k]
        np_ = n2
        St = Pt[N] - Pt[k]
        Stt = Ptt[N] - Ptt[k]
        Sy = Py[N] - Py[k]
        Sty = Pty[N] - Pty[k]
        Sh = St - np_ * tau
        Shh = Stt - 2 * tau * St + np_ * tau * tau
        Shy = Sty - tau * Sy
        det = N * Shh - Sh * Sh
        if det > 1e-12:
            a = (Py[N] * Shh - Sh * Shy) / det
            s_ = (N * Shy - Sh * Py[N]) / det
            sse_h = Pyy[N] - a * Py[N] - s_ * Shy
            if sse_h < best_sse:
                dep_h = abs(s_) * (bt[-1] - tau)
                best_sse, best_kind, best_k, best_dep = sse_h, "rise", k, dep_h
    improve = (sse_flat - best_sse) / sse_flat if sse_flat > 0 else 0.0
    if best_kind is None or improve < 0.15 or best_dep < 0.08 or (B1 - B0) < 0.04:
        # ---- 13. tail check (rule C) ----
        i = len(yc) - 1
        run = []
        while i >= 0 and yc[i] > B0 + 0.15:
            run.append(tc[i])
            i -= 1
        run.reverse()
        if 2 <= len(run) <= 5:
            first_elev = run[0]
            pre_act = [x for x in active_t if x < first_elev]
            if pre_act:
                mid = (pre_act[-1] + first_elev) / 2.0
                if active_t[-1] - mid < 7:
                    return ("insufficient_data", None)
        return ("no_change", None)

    tau_step = bt[best_k]

    # ---- 9. step onset: earliest sustained crossing of (B0+B1)/2 in raw clean ----
    thr_mid = 0.5 * (B0 + B1)
    onset_step = tau_step
    for i in range(3, len(pts)):
        if i + 3 > len(pts):
            break
        next3 = median(yc[i:i + 3])
        prev3 = median(yc[i - 3:i])
        if next3 >= thr_mid and prev3 < thr_mid:
            nxt10 = [y for x, y in zip(tc, yc) if tc[i] <= x <= tc[i] + 10]
            if nxt10 and median(nxt10) >= thr_mid:
                onset_step = 0.5 * (tc[i - 1] + tc[i])
                break

    # ---- 10. rise vs step ----
    post_len = t1 - tau_step
    ep = [s for b, s in zip(bt, sm) if tau_step + 3 <= b <= tau_step + 3 + 0.25 * post_len]
    lp = [s for b, s in zip(bt, sm) if b >= t1 - 0.25 * post_len]
    early_post = median(ep) if ep else B1
    late_post = median(lp) if lp else B1
    is_rise = (late_post - early_post) > 0.08

    if is_rise:
        # ---- 11. rise onset: kink model y = a + b*t + s*max(0,t-tau) ----
        stride = 2 if N > 1500 else 1
        best_kink_sse = None
        best_kink_k = None
        for k in range(3, N - 2, stride):
            tau = bt[k]
            np_ = N - k
            St = Pt[N] - Pt[k]
            Stt = Ptt[N] - Ptt[k]
            Sy = Py[N] - Py[k]
            Sty = Pty[N] - Pty[k]
            Sh = St - np_ * tau
            Sth = Stt - tau * St
            Shh = Stt - 2 * tau * St + np_ * tau * tau
            Shy = Sty - tau * Sy
            # 3x3 normal equations: [[N,St,Sh],[St,Stt,Sth],[Sh,Sth,Shh]] * [a,b,s] = [Sy,Sty,Shy]
            St_tot = Pt[N]
            Stt_tot = Ptt[N]
            A = [[float(N), St_tot, Sh], [St_tot, Stt_tot, Sth], [Sh, Sth, Shh]]
            rhs = [Py[N], Pty[N], Shy]
            det = (A[0][0] * (A[1][1] * A[2][2] - A[1][2] * A[2][1])
                   - A[0][1] * (A[1][0] * A[2][2] - A[1][2] * A[2][0])
                   + A[0][2] * (A[1][0] * A[2][1] - A[1][1] * A[2][0]))
            if abs(det) < 1e-9:
                continue
            def det3(m):
                return (m[0][0] * (m[1][1] * m[2][2] - m[1][2] * m[2][1])
                        - m[0][1] * (m[1][0] * m[2][2] - m[1][2] * m[2][0])
                        + m[0][2] * (m[1][0] * m[2][1] - m[1][1] * m[2][0]))
            ma = [row[:] for row in A]
            mb = [row[:] for row in A]
            mc = [row[:] for row in A]
            for r in range(3):
                ma[r][0] = rhs[r]
                mb[r][1] = rhs[r]
                mc[r][2] = rhs[r]
            a_ = det3(ma) / det
            b_ = det3(mb) / det
            s_ = det3(mc) / det
            sse = Pyy[N] - (a_ * Py[N] + b_ * Pty[N] + s_ * Shy)
            if best_kink_sse is None or sse < best_kink_sse:
                best_kink_sse, best_kink_k = sse, k
        if best_kink_k is None:
            onset = tau_step
        else:
            onset = bt[best_kink_k]
            # cycle rule: if sm at kink already >= B0+0.05, prefer the B0+0.10
            # sustained crossing within 8 days after the kink
            if sm[best_kink_k] >= B0 + 0.05:
                for j in range(best_kink_k, N):
                    if bt[j] > onset + 8:
                        break
                    if sm[j] >= B0 + 0.10:
                        nxt = [sm[q] for q in range(j, min(N, j + 3))]
                        if len(nxt) >= 2 and min(nxt) >= B0 + 0.10:
                            onset = bt[j]
                            break
        onset = min(max(onset, t0), t1)
        if confirm(onset):
            return ("sustained_rise", onset)
        # Fallback (revision, 29 Nov 2026): the kink can land too late for
        # confirmation when the post-onset active span is short (e.g. a
        # trailing inactive block), even though the changepoint clearly found
        # a rise. Try the earliest sustained B0+0.10 crossing at/after the
        # changepoint instead; it must pass the same confirmation, otherwise
        # the case stays insufficient_data as before.
        for j in range(best_k, N):
            if sm[j] >= B0 + 0.10:
                nxt = [sm[q] for q in range(j, min(N, j + 3))]
                if len(nxt) >= 2 and min(nxt) >= B0 + 0.10:
                    alt = bt[j]
                    if confirm(alt):
                        return ("sustained_rise", alt)
                    break
        return ("insufficient_data", None)

    onset = min(max(onset_step, t0), t1)
    if confirm(onset):
        return ("step_stable", onset)
    return ("insufficient_data", None)


def _read_case(path):
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    return data["timestamps"], data["values"]


def main():
    in_dir = os.environ.get("MAKEFUN_INPUT_DIR", "/input")
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(out_dir, exist_ok=True)
    try:
        names = sorted(os.listdir(in_dir))
    except OSError:
        return
    for name in names:
        if not name.endswith(".in"):
            continue
        in_path = os.path.join(in_dir, name)
        if not os.path.isfile(in_path):
            continue
        try:
            timestamps, values = _read_case(in_path)
        except Exception:
            continue
        try:
            label, onset = classify(timestamps, values)
        except Exception:
            label, onset = "no_change", None
        out_path = os.path.join(out_dir, name[:-3] + ".out")
        with open(out_path, "w", encoding="utf-8") as f:
            f.write(json.dumps({"label": label, "onset_time": onset}) + "\n")


if __name__ == "__main__":
    main()
