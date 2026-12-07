# 手順3（issue #6）：海嶺の高さを変えた計算の後処理
#
# 入力：scripts/run_ridge_cases.sh が output/ridge/ に作る JLD2
#   conv_h<h>.jld2 / conv_h<h>_diagnostics.jld2（本計算），diff_h<h>_diagnostics.jld2（拡散のみ）
#   conv_rect_diagnostics.jld2（手順1と同じ RectilinearGrid 経路．h = 0 の照合用）
# 出力：03_ridge/results/ridge_summary.toml，ridge_timeseries.csv
#
# 定義（README と issue #5 に合わせる）
#   Nu(t)  = ∫χ dA / ∫χ_diff dA．χ = κ(∂x b² + ∂z b²) は公式例と同じ式（計算中に Oceananigans で評価）．
#            χ_diff は同じ格子・同じ地形で流れを止めた拡散だけの計算の最終時刻の値（同じ演算子）．
#   K      = (1/(Lx H)) ∫(u²+w²)/2 dA / (Lx b★)（課題ページの規格化．面積は箱全体 Lx H で固定）
#   Ψ      = max|ψ| / (Lx U★)，ψ = ∫_{-H}^{z} u dz．右セル（x>0）と左セル（x<0）を分けても出す
#   深層浮力差 Δb_deep = ⟨b⟩(下流盆) − ⟨b⟩(上流盆)，z < -0.75H（最も低い山頂より下）の流体セル平均
#            上流盆 0 < x < x0−2σ（沈み込みと山の間），下流盆 x > x0+2σ（山と湧昇の壁の間）．
#            左セルの鏡映位置で同じ量を求め（山なしの対照），差をとって比べる
#   山頂を越える流量 Q = max_z ψ(x0, z) / (Lx U★)．左セルの鏡映列 −x0 の |ψ| と比べる
# 固体セルの判定は Oceananigans の inactive_node を使う．
#
# 使い方：julia --project=. scripts/analyze_ridge.jl（HC_WINDOW="50,100" で平均窓を変更）
#
# 追加（2026-12-07，docs/audit_2026-12-07.md）：
#   - 長時間計算にも使えるよう，名前と出力先を環境変数で変えられるようにした（既定は以前と同じ）
#       HC_RIDGE_PREFIX（既定 conv_h．待ち行列の計算は long_h），HC_RIDGE_HEIGHTS（既定 0.00,0.25,0.50,0.75），
#       HC_RIDGE_RESULTS（既定 03_ridge/results），HC_RA（既定 1e8）
#     例：HC_RIDGE_PREFIX=long_h HC_WINDOW="1500,2500" julia --project=. scripts/analyze_ridge.jl
#     conv_rect（手順1の経路）がないときは，その照合だけを省く
#   - Nu_B(t) = B / B_diff．B = κ∫ b_s ∂z b|z=0 dx（上面から入る浮力分散）．上面は山に触れないので，
#     海嶺の有無で定義が変わらない．分母 B_diff は同じ地形の拡散のみ計算の最終時刻の B．
#     定常なら B は全散逸（数値散逸を含む）と等しい．公式式の Nu（中心へ平均した勾配の 2 乗）は境界層が粗いと小さく出る
#   - 定常の確認：storage = (Eb(t1) − Eb(t0)) / ∫B dt（Eb = ∫b²/2 dA），各量の窓内ドリフト（直線の傾き × 窓の長さ ÷ 平均），
#     上流盆・下流盆の深層平均浮力の時系列とそのドリフト（b★ で割った差）
#   - 時間平均した流線関数 ψ̄ の最大（渦を含まない平均循環）：Psi_mean_right / Psi_mean_left / Q_crest_mean

using Oceananigans
using Oceananigans.Grids: inactive_node
using Printf

const OUT = get(ENV, "HC_OUTPUT", "output/ridge")
const RES = get(ENV, "HC_RIDGE_RESULTS", "03_ridge/results")
const PREFIX = get(ENV, "HC_RIDGE_PREFIX", "conv_h")
mkpath(RES)

const H, Lx, b★, Pr = 1.0, 2.0, 1.0, 1.0
const Ra = parse(Float64, get(ENV, "HC_RA", "1e8"))
const κ = sqrt(b★ * Lx^3 / (Pr * Ra))
const U★ = sqrt(Lx * b★)
const χ_analytic = κ * b★^2 * π * tanh(2π * H / Lx) / (Lx * H)   # 公式例の解析値（領域平均）
const x0, σ = 0.5, 0.1
const z_deep = -0.75H
const heights = Tuple(String.(split(get(ENV, "HC_RIDGE_HEIGHTS", "0.00,0.25,0.50,0.75"), ",")))

t0, t1 = parse.(Float64, split(get(ENV, "HC_WINDOW", "50,100"), ","))
tm = (t0 + t1) / 2

scalar(fts) = [fts[n][1, 1, 1] for n in 1:length(fts.times)]
window(t, a, b) = findall(τ -> a <= τ <= b, t)
mean_over(x, idx) = sum(x[idx]) / length(idx)

"上面から入る浮力分散 B = κ Σ b_s ∂z b|z=0 Δx（上面の勾配は値境界条件から 2(b_s − b_N)/Δz）"
function surface_supply(b, xc)
    Nz = size(b, 2); Δx = Lx / length(xc); Δz = H / Nz
    return sum(κ * (-b★ * cos(2π * x / Lx)) * ((-b★ * cos(2π * x / Lx)) - b[i, Nz]) / (Δz / 2) * Δx for (i, x) in enumerate(xc))
end

"窓内の直線当てはめの傾き × 窓の長さ（scale で割る．既定は平均値）"
function drift(t, x, idx; scale = nothing)
    tt, xx = t[idx], x[idx]
    mt, mx = sum(tt) / length(tt), sum(xx) / length(xx)
    slope = sum((tt .- mt) .* (xx .- mx)) / sum((tt .- mt) .^ 2)
    return slope * (tt[end] - tt[1]) / (scale === nothing ? mx : scale)
end

trapz(t, x, idx) = sum(0.5 * (x[idx[n]] + x[idx[n+1]]) * (t[idx[n+1]] - t[idx[n]]) for n in 1:length(idx)-1)

"拡散のみの計算の ∫χ（最終値）と，最後の 500 時間単位での相対変化（定常の確認）"
function diffusive_reference(name)
    ∫χ = FieldTimeSeries(joinpath(OUT, name * "_diagnostics.jld2"), "∫χ")
    t = ∫χ.times; v = scalar(∫χ)
    n_prev = findlast(τ -> τ <= t[end] - 500, t)
    n_prev === nothing && (n_prev = 1)   # 短い試験計算用
    bt = FieldTimeSeries(joinpath(OUT, name * ".jld2"), "b")
    B_diff = surface_supply(interior(bt[length(bt.times)])[:, 1, :], xnodes(bt.grid, Center()))
    return v[end], abs(v[end] - v[n_prev]) / v[end], t[end], B_diff
end

fluid_mask(grid) = [!inactive_node(i, 1, k, grid, Center(), Center(), Center()) for i in 1:grid.Nx, k in 1:grid.Nz]

"時間平均した場（窓内の保存時刻の単純平均）"
time_mean(fts, idx) = sum(interior(fts[n])[:, 1, :] for n in idx) ./ length(idx)

function region_mean(b, mask, xc, zc, xa, xb)
    s, c = 0.0, 0
    for k in eachindex(zc), i in eachindex(xc)
        if mask[i, k] && xa < xc[i] < xb && zc[k] < z_deep
            s += b[i, k]; c += 1
        end
    end
    return s / c
end

function analyze_case(h, χd, B_diff)
    diag = joinpath(OUT, "$(PREFIX)$(h)_diagnostics.jld2")
    ∫χ = FieldTimeSeries(diag, "∫χ"); ∫ke = FieldTimeSeries(diag, "∫ke")
    ψt = FieldTimeSeries(diag, "ψ")
    bt = FieldTimeSeries(joinpath(OUT, "$(PREFIX)$(h).jld2"), "b")
    ut = FieldTimeSeries(joinpath(OUT, "$(PREFIX)$(h).jld2"), "u")
    wt = FieldTimeSeries(joinpath(OUT, "$(PREFIX)$(h).jld2"), "w")
    Eb = scalar(FieldTimeSeries(diag, "∫b²"))
    t = ∫χ.times
    grid = bt.grid
    xc, zc = xnodes(grid, Center()), znodes(grid, Center())
    xf = xnodes(grid, Face())
    zf = znodes(grid, Face())   # ψ は (Face, Center, Face) にある（大きさ (Nx+1, Nz+1)）
    mask = fluid_mask(grid)

    Nu = scalar(∫χ) ./ χd
    K = scalar(∫ke) ./ (Lx * H) ./ (Lx * b★)
    Ψall = [maximum(abs, interior(ψt[n])) / (Lx * U★) for n in 1:length(t)]
    ψR(n) = interior(ψt[n])[xf .> 0, 1, :]
    ψL(n) = interior(ψt[n])[xf .< 0, 1, :]
    ΨR = [maximum(abs, ψR(n)) / (Lx * U★) for n in 1:length(t)]
    ΨL = [maximum(abs, ψL(n)) / (Lx * U★) for n in 1:length(t)]
    iR = argmin(abs.(xf .- x0)); iL = argmin(abs.(xf .+ x0))
    Qcrest = [maximum(interior(ψt[n])[iR, 1, :]) / (Lx * U★) for n in 1:length(t)]
    Qmirror = [maximum(-interior(ψt[n])[iL, 1, :]) / (Lx * U★) for n in 1:length(t)]

    # 離散発散（Oceananigans の演算子，流体セルのみ）
    divmax = maximum(1:length(t)) do n
        d = interior(Field(∂x(ut[n]) + ∂z(wt[n])))[:, 1, :]
        maximum(abs, d[mask]) / (U★ / Lx)
    end

    idx = window(t, t0, t1); ia = window(t, t0, tm); ib = window(t, tm, t1)
    b̄ = time_mean(bt, idx); ψ̄ = time_mean(ψt, idx)
    up, down = (0.0, x0 - 2σ), (x0 + 2σ, Lx / 2)
    Δb = region_mean(b̄, mask, xc, zc, down...) - region_mean(b̄, mask, xc, zc, up...)
    Δb_mirror = region_mean(b̄, mask, xc, zc, -down[2], -down[1]) - region_mean(b̄, mask, xc, zc, -up[2], -up[1])

    # 追加：上面フラックスによる Nu_B，盆地別の深層浮力の時系列，定常の確認，平均場の循環
    bn(n) = interior(bt[n])[:, 1, :]
    NuB = [surface_supply(bn(n), xc) / B_diff for n in 1:length(t)]
    b_up = [region_mean(bn(n), mask, xc, zc, up...) for n in 1:length(t)]
    b_down = [region_mean(bn(n), mask, xc, zc, down...) for n in 1:length(t)]
    storage = (Eb[idx[end]] - Eb[idx[1]]) / (trapz(t, NuB, idx) * B_diff)
    steady = (; storage, drift_Nu = drift(t, Nu, idx), drift_Nu_B = drift(t, NuB, idx),
                drift_Psi_right = drift(t, ΨR, idx), drift_Psi_left = drift(t, ΨL, idx), drift_K = drift(t, K, idx),
                drift_b_up = drift(t, b_up, idx; scale = b★), drift_b_down = drift(t, b_down, idx; scale = b★))
    Ψ̄R = maximum(abs, ψ̄[xf .> 0, :]) / (Lx * U★); Ψ̄L = maximum(abs, ψ̄[xf .< 0, :]) / (Lx * U★)
    Q̄crest = maximum(ψ̄[iR, :]) / (Lx * U★); Q̄mirror = maximum(-ψ̄[iL, :]) / (Lx * U★)

    m(x) = (mean_over(x, idx), mean_over(x, ia), mean_over(x, ib))
    return (; h, t, Nu, K, Ψall, ΨR, ΨL, Qcrest, Qmirror, divmax, Δb, Δb_mirror,
              NuB, b_up, b_down, Eb, steady, Ψ̄R, Ψ̄L, Q̄crest, Q̄mirror,
              means = (; Nu = m(Nu), Nu_B = m(NuB), b_up = m(b_up), b_down = m(b_down), K = m(K), Psi = m(Ψall), Psi_right = m(ΨR), Psi_left = m(ΨL),
                         Q_crest = m(Qcrest), Q_mirror = m(Qmirror)),
              b̄, ψ̄, xc, zc, xf, zf, mask, grid)
end

# ---- 拡散のみの参照 ----
refs = Dict(h => diffusive_reference("diff_h$h") for h in heights)

# ---- 本計算 ----
cases = [analyze_case(h, refs[h][1], refs[h][4]) for h in heights]

# ---- 手順1と同じ経路（RectilinearGrid + FFT）との照合 ----
rect = let f = joinpath(OUT, "conv_rect_diagnostics.jld2")
    if !isfile(f)
        @warn "$f がないので，手順1の経路との照合を省きます"
        nothing
    else
    ∫χ = FieldTimeSeries(f, "∫χ"); ψt = FieldTimeSeries(f, "ψ")
    t = ∫χ.times; idx = window(t, t0, t1)
    Nu = scalar(∫χ) ./ (χ_analytic * Lx * H)
    Ψ = [maximum(abs, interior(ψt[n])) / (Lx * U★) for n in 1:length(t)]
    (; t, Nu, Ψ, Nu_mean = mean_over(Nu, idx), Psi_mean = mean_over(Ψ, idx))
    end
end

# ---- 書き出し ----
fmt3(x) = @sprintf("[%.5g, %.5g, %.5g]", x...)
open(joinpath(RES, "ridge_summary.toml"), "w") do io
    println(io, "# 手順3の結果（scripts/analyze_ridge.jl が生成）．平均は [窓全体, 前半, 後半]")
    println(io, "Ra = $Ra\nPr = $Pr\nridge_x = $x0  # x0/H\nridge_width = $σ  # σ/H")
    println(io, "window = [$t0, $t1]\nz_deep = $z_deep")
    println(io, "\n[diffusive_reference]  # ∫χ_diff dA（拡散のみの計算の最終値），最後の 500 での相対変化")
    for h in heights
        v, rel, tend, Bd = refs[h]
        @printf(io, "h%s = { integral_chi = %.8g, rel_change_last500 = %.2e, t_end = %.0f, ratio_to_analytic = %.6f, B_diff = %.8g, B_diff_ratio_to_analytic = %.6f }\n",
                h, v, rel, tend, v / (χ_analytic * Lx * H), Bd, Bd / (χ_analytic * Lx * H))
    end
    println(io, "\n[check_h0]  # IBG（地形なし）+ CG 経路と，手順1の RectilinearGrid + FFT 経路")
    @printf(io, "Nu_ibg_h0 = %.5g  # 分母は拡散のみの計算\n", cases[1].means.Nu[1])
    @printf(io, "Nu_ibg_h0_analytic_denominator = %.5g\n", cases[1].means.Nu[1] * refs["0.00"][1] / (χ_analytic * Lx * H))
    @printf(io, "Psi_ibg_h0 = %.5g\n", cases[1].means.Psi[1])
    if rect !== nothing
        @printf(io, "Nu_rect = %.5g  # 分母は解析値（公式例と同じ）\n", rect.Nu_mean)
        @printf(io, "Psi_rect = %.5g\n", rect.Psi_mean)
    end
    for c in cases
        println(io, "\n[h$(c.h)]")
        for (k, v) in pairs(c.means)
            println(io, k, " = ", fmt3(v))
        end
        @printf(io, "delta_b_deep = %.5g  # 右セル：下流盆 − 上流盆\n", c.Δb)
        @printf(io, "delta_b_deep_mirror = %.5g  # 左セル（山なし）の鏡映位置\n", c.Δb_mirror)
        @printf(io, "max_divergence_normalized = %.3e  # U★/Lx で規格化，流体セル\n", c.divmax)
        @printf(io, "Psi_mean_right = %.5g  # 時間平均した ψ̄ の最大（右セル）\nPsi_mean_left = %.5g\n", c.Ψ̄R, c.Ψ̄L)
        @printf(io, "Q_crest_mean = %.5g  # ψ̄ の山頂の列の最大\nQ_mirror_mean = %.5g\n", c.Q̄crest, c.Q̄mirror)
        println(io, "[h$(c.h).steadiness]  # 窓内の変化．storage は浮力分散の溜まり ÷ ∫B dt，他は傾き × 窓の長さ ÷ 平均（b_up, b_down は ÷ b★）")
        for (k, v) in pairs(c.steady)
            @printf(io, "%s = %.4f\n", k, v)
        end
    end
end

open(joinpath(RES, "ridge_timeseries.csv"), "w") do io
    println(io, "h,t,Nu,K,Psi,Psi_right,Psi_left,Q_crest,Q_mirror,Nu_B,b_up,b_down,Eb")
    for c in cases, n in eachindex(c.t)
        @printf(io, "%s,%.2f,%.6g,%.6g,%.6g,%.6g,%.6g,%.6g,%.6g,%.6g,%.6g,%.6g,%.6g\n", c.h, c.t[n], c.Nu[n], c.K[n],
                c.Ψall[n], c.ΨR[n], c.ΨL[n], c.Qcrest[n], c.Qmirror[n], c.NuB[n], c.b_up[n], c.b_down[n], c.Eb[n])
    end
end

println(read(joinpath(RES, "ridge_summary.toml"), String))

# 作図は別スクリプト（同じ結果を使う）
include(joinpath(@__DIR__, "plot_ridge.jl"))
plot_ridge(cases, rect, (t0, t1); x0, σ, z_deep, outdir = RES)
