# 手順3（issue #6）の作図．scripts/analyze_ridge.jl から include して使う．
# 図中の文字は英語（Makie の既定フォントに日本語がなく，日本語の題だと保存時にエラーになるため．2026-12-07）
# 図：ridge_fields.png（時間平均 b と流線），ridge_timeseries.png，ridge_metrics.png，ridge_profiles.png

using CairoMakie

const COLORS = Makie.wong_colors()

function masked(a, mask)
    m = copy(a)
    m[.!mask] .= NaN
    return m
end

function basin_profile(b̄, mask, xc, xa, xb)
    prof = fill(NaN, size(b̄, 2))
    for k in axes(b̄, 2)
        sel = [mask[i, k] && xa < xc[i] < xb for i in axes(b̄, 1)]
        any(sel) && (prof[k] = sum(b̄[sel, k]) / count(sel))
    end
    return prof
end

function plot_fields(cases, window; outdir)
    fig = Figure(size = (900, 220 * length(cases) + 60))
    # ψ/(Lx U★) の等値線：全ケース共通の間隔．最大値に合わせて決める（固定の ±0.02 では定常状態で線が 2〜3 本しか出なかった）
    ψmax = maximum(c -> maximum(abs, c.ψ̄), cases) / (Lx * U★)
    dψ = ψmax / 10
    levels = [(j - 0.5) * dψ for j in -10:11]   # 0 を通らない 22 本
    local hm
    for (r, c) in enumerate(cases)
        ax = Axis(fig[r, 1]; xlabel = r == length(cases) ? "x / H" : "", ylabel = "z / H",
                  title = "h/H = $(c.h): time-mean b/b* and ψ/(Lx U*) (contour interval $(round(dψ, sigdigits = 2))), window $(window)", aspect = DataAspect())
        hm = heatmap!(ax, c.xc, c.zc, masked(c.b̄, c.mask); colormap = :thermal, colorrange = (-1, 1),
                      nan_color = :gray40)
        ψn = c.ψ̄ ./ (Lx * U★)   # Lx, U★ は analyze_ridge.jl の定数
        contour!(ax, c.xf, c.zf, ψn; levels = filter(>(0), levels), color = :white, linewidth = 0.8)                       # ψ > 0（右回りのセル）
        contour!(ax, c.xf, c.zf, ψn; levels = filter(<(0), levels), color = :white, linewidth = 0.8, linestyle = :dash)   # ψ < 0
        xlims!(ax, -1, 1); ylims!(ax, -1, 0)
    end
    Colorbar(fig[:, 2], hm, label = "b / b*")
    save(joinpath(outdir, "ridge_fields.png"), fig, px_per_unit = 2)
end

function plot_timeseries(cases, rect; outdir)
    fig = Figure(size = (900, 700))
    axN = Axis(fig[1, 1], ylabel = "Nu")
    axR = Axis(fig[2, 1], ylabel = "Ψ right cell (ridge)")
    axL = Axis(fig[3, 1], ylabel = "Ψ left cell (no ridge)", xlabel = "t*")
    rect === nothing || lines!(axN, rect.t, rect.Nu, color = :black, linestyle = :dash, label = "RectilinearGrid + FFT (no ridge)")
    for (j, c) in enumerate(cases)
        lab = "h/H = $(c.h)"
        lines!(axN, c.t, c.Nu, color = COLORS[j], label = lab)
        lines!(axR, c.t, c.ΨR, color = COLORS[j])
        lines!(axL, c.t, c.ΨL, color = COLORS[j])
    end
    axislegend(axN, position = :rb)
    save(joinpath(outdir, "ridge_timeseries.png"), fig, px_per_unit = 2)
end

function plot_metrics(cases; outdir)
    hs = [parse(Float64, c.h) for c in cases]
    fig = Figure(size = (900, 650))
    function panel!(pos, ylabel, series; legend = :lb)
        ax = Axis(fig[pos...]; xlabel = "h / H", ylabel, xticks = hs)
        for (j, (lab, get)) in enumerate(series)
            vals = [get(c) for c in cases]
            scatterlines!(ax, hs, first.(vals), color = COLORS[j], label = lab)
            # 前半・後半の平均を小さな点で（窓の取り方への感度）
            for k in 2:3
                scatter!(ax, hs, getindex.(vals, k), color = COLORS[j], markersize = 5, marker = :hline)
            end
        end
        length(series) > 1 && axislegend(ax, position = legend)
        return ax
    end
    panel!((1, 1), "Nu", [("Nu (official χ)", c -> c.means.Nu), ("Nu_B (surface flux)", c -> c.means.Nu_B)]; legend = :lt)
    panel!((1, 2), "Ψ", [("right cell (ridge)", c -> c.means.Psi_right), ("left cell (no ridge)", c -> c.means.Psi_left)])
    panel!((2, 1), "transport over crest Q/(Lx U*)",
           [("x = +x0 (crest)", c -> c.means.Q_crest), ("x = -x0 (mirror, no ridge)", c -> c.means.Q_mirror)]; legend = :rc)
    panel!((2, 2), "deep buoyancy difference Δb_deep / b*",
           [("right cell: downstream - upstream", c -> (c.Δb, c.Δb, c.Δb)), ("left cell (mirror)", c -> (c.Δb_mirror, c.Δb_mirror, c.Δb_mirror))]; legend = :lt)
    save(joinpath(outdir, "ridge_metrics.png"), fig, px_per_unit = 2)
end

function plot_profiles(cases; x0, σ, outdir)
    fig = Figure(size = (900, 450))
    axU = Axis(fig[1, 1], title = "upstream basin 0 < x < x0-2σ", xlabel = "<b> / b*", ylabel = "z / H")
    axD = Axis(fig[1, 2], title = "downstream basin x > x0+2σ", xlabel = "<b> / b*")
    for (j, c) in enumerate(cases)
        lines!(axU, basin_profile(c.b̄, c.mask, c.xc, 0.0, x0 - 2σ), c.zc, color = COLORS[j], label = "h/H = $(c.h)")
        lines!(axD, basin_profile(c.b̄, c.mask, c.xc, x0 + 2σ, 1.0), c.zc, color = COLORS[j])
    end
    linkaxes!(axU, axD)
    axislegend(axU, position = :lt)
    save(joinpath(outdir, "ridge_profiles.png"), fig, px_per_unit = 2)
end

function plot_ridge(cases, rect, window; x0, σ, z_deep, outdir)
    plot_fields(cases, window; outdir)
    plot_timeseries(cases, rect; outdir)
    plot_metrics(cases; outdir)
    plot_profiles(cases; x0, σ, outdir)
    @info "saved figures" outdir
end
