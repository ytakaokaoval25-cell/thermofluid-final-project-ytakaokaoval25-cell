#!/usr/bin/env python3
"""定常性と Nu の定義依存を，時系列 CSV だけから判定する（標準ライブラリのみ．Julia 不要）

入力：scripts/check_horizontal_convection.jl が書く <名前>_timeseries.csv
      （列 t, Nu, K, Psi, delta_chi, Eb, B, D, max_div．Nu は面ベースの D から求めた値）
      任意で plot_horizontal_convection.jl の <名前>_official_Nu.csv（列 t, KE, Nu）

使い方（リポジトリのルートで）：
  python3 scripts/steadiness_report.py --window 50,100 \
      --case ra1e8,1e8,02_ra_sweep/results/ra1e8/ra1e8_timeseries.csv,02_ra_sweep/results/ra1e8/ra1e8_official_Nu.csv
  --case は何回でも書ける（名前,Ra,timeseries.csv[,official_Nu.csv[,B_ref]]）．
  B_ref：海嶺ありのとき，同じ地形の「拡散のみ」計算の最終時刻の B（その timeseries.csv の最終行の B 列）．
         省略すると地形なしの解析値 κ b★² π tanh(2πH/Lx) を使う．
  --csv FILE で表を CSV でも書き出す．--tol 0.02 で判定のしきい値を変える．

3 通りの Nu（定常なら 3 つは一致するはず．差が「非定常」と「解像度不足」の大きさ）
  Nu_off  : 公式例の式．中心差分の勾配（面の勾配を中心へ平均）を 2 乗する．境界層が格子 2〜3 点だと小さく出る
  Nu_face : 面の勾配を 2 乗して和をとる．離散の浮力分散収支 dEb/dt = B − D − (数値散逸) の D そのもの
  Nu_B    : 上面から入る浮力分散 B = κ∫ b_s ∂z b|z=0 dx を基準値で割る．地形に触れないので海嶺の有無で定義が変わらない
収支：Eb = ∫b²/2 dA とすると dEb/dt = B − D − ε_num．定常なら B = D + ε_num で，(B−D)/D は WENO の数値散逸の割合．

定常の判定（窓 [t0, t1] で，すべて |値| ≤ tol のとき「定常」）
  storage : (Eb(t1) − Eb(t0)) / ∫D dt     … 浮力分散がまだ溜まり続けていないか
  drift_X : X の直線当てはめの傾き × 窓の長さ / 平均（X = Nu_B, Nu_face, Psi, K）
  half_X  : (後半平均 − 前半平均) / 全体平均（X = Nu_B, Psi）
"""
import argparse
import csv
import math
import sys

LX, H, BSTAR, PR = 2.0, 1.0, 1.0, 1.0


def load(path):
    with open(path, encoding="utf-8") as f:
        rows = list(csv.reader(line for line in f if not line.startswith("#")))
    head = [h.split("#")[0].strip() for h in rows[0]]   # 見出し行の末尾に注釈がある古い CSV にも対応
    cols = {h: [] for h in head}
    for r in rows[1:]:
        for h, v in zip(head, r):
            cols[h].append(float(v))
    return cols


def pick(t, x, a, b):
    return [(ti, xi) for ti, xi in zip(t, x) if a <= ti <= b]


def mean(t, x, a, b):
    """台形則の時間平均（保存間隔が途中で変わっても正しい）"""
    p = pick(t, x, a, b)
    if len(p) < 2:
        raise ValueError(f"窓 [{a}, {b}] に 2 点以上のデータがありません（最終時刻 {t[-1]}）")
    return integral(p) / (p[-1][0] - p[0][0])


def integral(p):
    return sum(0.5 * (p[i][1] + p[i + 1][1]) * (p[i + 1][0] - p[i][0]) for i in range(len(p) - 1))


def drift(t, x, a, b):
    """最小二乗の傾き × 窓の長さ / 平均，と，直線からのばらつき（標準偏差 / 平均）"""
    p = pick(t, x, a, b)
    n = len(p)
    mt, mx = sum(q[0] for q in p) / n, sum(q[1] for q in p) / n
    s = sum((q[0] - mt) * (q[1] - mx) for q in p) / sum((q[0] - mt) ** 2 for q in p)
    sd = math.sqrt(sum((q[1] - mx - s * (q[0] - mt)) ** 2 for q in p) / n)
    return s * (p[-1][0] - p[0][0]) / mx, sd / mx


def analyze(name, ra, ts_path, off_path, b_ref, t0, t1, tol):
    ts = load(ts_path)
    t = ts["t"]
    kappa = math.sqrt(BSTAR * LX**3 / (PR * ra))
    ref = b_ref if b_ref else kappa * BSTAR**2 * math.pi * math.tanh(2 * math.pi * H / LX)  # = Lx H χ_diff
    nu_b = [v / ref for v in ts["B"]]
    nu_f = [v / ref for v in ts["D"]]
    tm = 0.5 * (t0 + t1)
    r = {"case": name, "Ra": ra, "t_end": t[-1], "t_end_over_tdiff": t[-1] * kappa / H**2, "t0": t0, "t1": t1}
    r["Nu_B"], r["Nu_face"] = mean(t, nu_b, t0, t1), mean(t, nu_f, t0, t1)
    r["Nu_off"] = float("nan")
    if off_path:
        off = load(off_path)
        r["Nu_off"] = mean(off["t"], off["Nu"], t0, t1)
    r["Psi"], r["K"] = mean(t, ts["Psi"], t0, t1), mean(t, ts["K"], t0, t1)
    p_eb, p_d = pick(t, ts["Eb"], t0, t1), pick(t, ts["D"], t0, t1)
    r["storage"] = (p_eb[-1][1] - p_eb[0][1]) / integral(p_d)
    r["B_minus_D_over_D"] = r["Nu_B"] / r["Nu_face"] - 1
    r["num_dissipation"] = r["B_minus_D_over_D"] - r["storage"]   # = ε_num / D（収支の残り）
    for key, x in (("Nu_B", nu_b), ("Nu_face", nu_f), ("Psi", ts["Psi"]), ("K", ts["K"])):
        r["drift_" + key], r["sd_" + key] = drift(t, x, t0, t1)
    for key, x in (("Nu_B", nu_b), ("Psi", ts["Psi"])):
        r["half_" + key] = (mean(t, x, tm, t1) - mean(t, x, t0, tm)) / r[key]
    tests = ["storage", "drift_Nu_B", "drift_Nu_face", "drift_Psi", "drift_K", "half_Nu_B", "half_Psi"]
    r["failed"] = [k for k in tests if abs(r[k]) > tol]
    r["steady"] = not r["failed"]
    return r


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--case", action="append", required=True, help="名前,Ra,timeseries.csv[,official_Nu.csv[,B_ref]]")
    ap.add_argument("--window", default="50,100", help="平均窓 t0,t1")
    ap.add_argument("--tol", type=float, default=0.02, help="定常判定のしきい値（既定 0.02 = 2 %%）")
    ap.add_argument("--csv", help="結果を CSV でも書き出す")
    a = ap.parse_args()
    t0, t1 = (float(v) for v in a.window.split(","))
    res = []
    for c in a.case:
        f = c.split(",")
        res.append(analyze(f[0], float(f[1]), f[2], f[3] if len(f) > 3 and f[3] else None,
                           float(f[4]) if len(f) > 4 else None, t0, t1, a.tol))

    pc = lambda v: f"{100 * v:+.1f}%"
    print(f"窓 [{t0:g}, {t1:g}]，しきい値 {100 * a.tol:g} %．t_end/t_diff は終了時刻 ÷ 拡散時間 H²/κ\n")
    print("| ケース | t_end/t_diff | Nu_off | Nu_face | Nu_B | Ψ | storage | 数値散逸/D | drift Nu_B | drift Ψ | drift K | 判定 |")
    print("|---|---|---|---|---|---|---|---|---|---|---|---|")
    for r in res:
        verdict = "定常" if r["steady"] else "非定常（" + ", ".join(r["failed"]) + "）"
        print(f"| {r['case']} | {r['t_end_over_tdiff']:.3f} | {r['Nu_off']:.2f} | {r['Nu_face']:.2f} | {r['Nu_B']:.2f} | "
              f"{r['Psi']:.4f} | {pc(r['storage'])} | {pc(r['num_dissipation'])} | {pc(r['drift_Nu_B'])} | "
              f"{pc(r['drift_Psi'])} | {pc(r['drift_K'])} | {verdict} |")
    if a.csv:
        keys = [k for k in res[0] if k != "failed"]
        with open(a.csv, "w", newline="", encoding="utf-8") as f:
            f.write(f"# scripts/steadiness_report.py --window {a.window} --tol {a.tol}\n")
            w = csv.writer(f)
            w.writerow(keys + ["failed"])
            for r in res:
                w.writerow([f"{r[k]:.6g}" if isinstance(r[k], float) else r[k] for k in keys] + [" ".join(r["failed"])])
    return 0


if __name__ == "__main__":
    sys.exit(main())
