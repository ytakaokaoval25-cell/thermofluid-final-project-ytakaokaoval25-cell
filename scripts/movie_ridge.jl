# 手順3（issue #6）：海嶺の高さ別に，浮力 b と流線 ψ の時間発展を並べた動画を作る（スライド用）
#
# 入力：<HC_OUTPUT>/<接頭辞><h>.jld2（b）と <接頭辞><h>_diagnostics.jld2（ψ）．計算はしない（描画だけ）
# 出力：HC_MOVIE_FILE（既定 slides/movies/ridge_spinup.mp4．mp4 は commit しない）
#
# 使い方（リポジトリのルートで）：
#   HC_RIDGE_PREFIX=long_h julia +1.10 --project=. scripts/movie_ridge.jl
#   HC_MOVIE_T0=0 HC_MOVIE_T1=300（既定：動きの大きい立ち上がり）．HC_MOVIE_STEP=1 で保存時刻を間引かない
#   HC_RIDGE_HEIGHTS=0.00,0.50 のように本数を減らせる（2 本なら横に並ぶ）
#
# 図の読み方：色は浮力 b/b★（暗いほど重い＝冷たい水），白線は流線（実線 ψ > 0：時計回り，破線 ψ < 0），灰色は山．
# 図中の文字は英語（Makie の既定フォントに日本語がないため）．

using CairoMakie
using Oceananigans
using Oceananigans.Grids: inactive_node
using Printf

const OUT = get(ENV, "HC_OUTPUT", "output/ridge")
const PREFIX = get(ENV, "HC_RIDGE_PREFIX", "conv_h")
const heights = String.(split(get(ENV, "HC_RIDGE_HEIGHTS", "0.00,0.25,0.50,0.75"), ","))
const T0 = parse(Float64, get(ENV, "HC_MOVIE_T0", "0"))
const T1 = parse(Float64, get(ENV, "HC_MOVIE_T1", "300"))
const STEP = parse(Int, get(ENV, "HC_MOVIE_STEP", "1"))
const FILE = get(ENV, "HC_MOVIE_FILE", joinpath("slides", "movies", "ridge_spinup.mp4"))
const FPS = parse(Int, get(ENV, "HC_MOVIE_FPS", "15"))
const Lx, U★ = 2.0, sqrt(2.0)
const dψ = parse(Float64, get(ENV, "HC_MOVIE_DPSI", "0.003"))   # 流線の間隔 ψ/(Lx U★)
mkpath(dirname(FILE))

cases = map(heights) do h
    bt = FieldTimeSeries(joinpath(OUT, "$(PREFIX)$(h).jld2"), "b")
    ψt = FieldTimeSeries(joinpath(OUT, "$(PREFIX)$(h)_diagnostics.jld2"), "ψ")
    grid = bt.grid
    mask = [!inactive_node(i, 1, k, grid, Center(), Center(), Center()) for i in 1:grid.Nx, k in 1:grid.Nz]
    (; h, bt, ψt, mask, xc = xnodes(grid, Center()), zc = znodes(grid, Center()),
       xf = xnodes(grid, Face()), zf = znodes(grid, Face()))
end

times = cases[1].bt.times
frames = [n for n in eachindex(times) if T0 <= times[n] <= T1][1:STEP:end]
isempty(frames) && error("時刻 [$T0, $T1] に保存データがありません")

function b_masked(c, n)
    b = Array(interior(c.bt[n])[:, 1, :])
    b[.!c.mask] .= NaN
    return b
end
ψ_norm(c, n) = Array(interior(c.ψt[n])[:, 1, :]) ./ (Lx * U★)

n = Observable(first(frames))
ncol = length(cases) > 2 ? 2 : 1
nrow = cld(length(cases), ncol)
set_theme!(fontsize = 20)
fig = Figure(size = (640 * ncol + 110, 330 * nrow + 70))
levels_pos = [(j - 0.5) * dψ for j in 1:20]
local hm
for (j, c) in enumerate(cases)
    r, col = fldmod1(j, ncol)
    ax = Axis(fig[r + 1, col]; title = "h/H = $(c.h)", xlabel = r == nrow ? "x / H" : "", ylabel = col == 1 ? "z / H" : "",
              aspect = DataAspect(), limits = ((-1, 1), (-1, 0)))
    global hm = heatmap!(ax, c.xc, c.zc, @lift(b_masked(c, $n)); colormap = :thermal, colorrange = (-1, 1), nan_color = :gray40)
    contour!(ax, c.xf, c.zf, @lift(ψ_norm(c, $n)); levels = levels_pos, color = :white, linewidth = 0.8)
    contour!(ax, c.xf, c.zf, @lift(ψ_norm(c, $n)); levels = -reverse(levels_pos), color = :white, linewidth = 0.8, linestyle = :dash)
end
Colorbar(fig[2:nrow+1, ncol+1], hm, label = "b / b*")
Label(fig[1, 1:ncol], @lift(@sprintf("buoyancy and streamlines (interval %.3g),  t* = %.0f", dψ, times[$n])), fontsize = 24, tellwidth = false)

record(fig, FILE, frames; framerate = FPS) do i
    n[] = i
end
@info "saved" FILE frames = length(frames) t0 = times[first(frames)] t1 = times[last(frames)]
