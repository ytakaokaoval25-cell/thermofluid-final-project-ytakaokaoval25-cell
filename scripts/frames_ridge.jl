# 手順3（issue #6）：海嶺の高さ別に，浮力 b と流線 ψ を数時刻だけ並べた「コマ送り」の図を作る（スライド用）
#
# 入力：<HC_OUTPUT>/<接頭辞><h>.jld2（b）と <接頭辞><h>_diagnostics.jld2（ψ）．計算はしない（描画だけ）
# 出力：HC_FRAMES_FILE（既定 03_ridge/results/ridge_frames.png）
#
# 使い方（リポジトリのルートで）：
#   HC_OUTPUT=output/ridge HC_RIDGE_PREFIX=long_h julia +1.10 --project=. scripts/frames_ridge.jl
#   HC_RIDGE_HEIGHTS=0.00,0.50（列＝山の高さ），HC_FRAME_TIMES=10,50,200,1000,2500（行＝時刻．保存時刻に最も近いものを使う）
#
# 図の読み方は scripts/movie_ridge.jl と同じ：色は浮力 b/b★，白線は流線（実線 ψ > 0：時計回り，破線 ψ < 0），灰色は山．
# 8GB のメモリでも動くように，データは OnDisk で必要な時刻だけ読む．

using CairoMakie
using Oceananigans
using Oceananigans.Grids: inactive_node
using Printf

const OUT = get(ENV, "HC_OUTPUT", "output/ridge")
const PREFIX = get(ENV, "HC_RIDGE_PREFIX", "long_h")
const heights = String.(split(get(ENV, "HC_RIDGE_HEIGHTS", "0.00,0.50"), ","))
const want = parse.(Float64, split(get(ENV, "HC_FRAME_TIMES", "10,50,200,1000,2500"), ","))
const FILE = get(ENV, "HC_FRAMES_FILE", joinpath("03_ridge", "results", "ridge_frames.png"))
const Lx, U★ = 2.0, sqrt(2.0)
const dψ = parse(Float64, get(ENV, "HC_MOVIE_DPSI", "0.003"))   # 流線の間隔 ψ/(Lx U★)
mkpath(dirname(FILE))

cases = map(heights) do h
    bt = FieldTimeSeries(joinpath(OUT, "$(PREFIX)$(h).jld2"), "b"; backend = OnDisk())
    ψt = FieldTimeSeries(joinpath(OUT, "$(PREFIX)$(h)_diagnostics.jld2"), "ψ"; backend = OnDisk())
    grid = bt.grid
    mask = [!inactive_node(i, 1, k, grid, Center(), Center(), Center()) for i in 1:grid.Nx, k in 1:grid.Nz]
    (; h, bt, ψt, mask, xc = xnodes(grid, Center()), zc = znodes(grid, Center()),
       xf = xnodes(grid, Face()), zf = znodes(grid, Face()))
end

nearest(times, t) = argmin(abs.(times .- t))

function b_masked(c, n)
    b = Array(interior(c.bt[n])[:, 1, :])
    b[.!c.mask] .= NaN
    return b
end
ψ_norm(c, n) = Array(interior(c.ψt[n])[:, 1, :]) ./ (Lx * U★)

set_theme!(fontsize = 18)
nrow, ncol = length(want), length(cases)
fig = Figure(size = (520 * ncol + 120, 260 * nrow + 60))
levels_pos = [(j - 0.5) * dψ for j in 1:20]
local hm
for (r, t) in enumerate(want), (col, c) in enumerate(cases)
    n = nearest(c.bt.times, t)
    ax = Axis(fig[r, col]; title = r == 1 ? "h/H = $(c.h)" : "",
              xlabel = r == nrow ? "x / H" : "", ylabel = col == 1 ? @sprintf("t* = %.0f\nz / H", c.bt.times[n]) : "",
              aspect = DataAspect(), limits = ((-1, 1), (-1, 0)),
              xticklabelsvisible = r == nrow, yticklabelsvisible = col == 1)
    global hm = heatmap!(ax, c.xc, c.zc, b_masked(c, n); colormap = :thermal, colorrange = (-1, 1), nan_color = :gray40)
    ψ = ψ_norm(c, n)
    contour!(ax, c.xf, c.zf, ψ; levels = levels_pos, color = :white, linewidth = 0.8)
    contour!(ax, c.xf, c.zf, ψ; levels = -reverse(levels_pos), color = :white, linewidth = 0.8, linestyle = :dash)
end
Colorbar(fig[1:nrow, ncol + 1], hm, label = "b / b*")
save(FILE, fig; px_per_unit = 2)
@info "saved" FILE times = want
