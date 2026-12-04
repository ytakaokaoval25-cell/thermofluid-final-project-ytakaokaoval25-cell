# 水平対流の計算（公式例の再現用）
#
# 出典：Oceananigans.jl v0.110.15 examples/horizontal_convection.jl（MIT License）
#       無改変のコピーは upstream/horizontal_convection.jl
#
# 公式例からの変更点（物理・数値設定は変えていない）：
#   1. 格子 (Nx, Nz)，終了時刻，Ra，出力先を環境変数で切り替えられるようにした
#      （既定値は公式例と同じ：128×64，t = 40，Ra = 1e8）
#   2. シミュレーション部分と作図部分を分けた（作図は scripts/plot_horizontal_convection.jl）
#   3. 実行条件と実行時間を output/<名前>_run.toml に記録するようにした
#   4. 検証（離散発散）のため，保存する量に速度 u, w を追加した
#   5. （issue #5）時間刻みの拡散 CFL 上限を環境変数 HC_DIFFUSIVE_CFL で指定できるようにした．
#      既定は Inf（公式例と同じく拡散 CFL で制限しない）．Ra = 1e6 では κ が大きく，
#      max_Δt = 0.1 に達する前に拡散の安定限界（RK3）を超えて NaN になるため，そのケースだけ使う．
#   6. 手順3（issue #6）：海嶺を置くための環境変数を追加した（未指定なら 1〜4 と同じ計算）
#      - HC_RIDGE_HEIGHT（h/H）を指定すると ImmersedBoundaryGrid を使う．地形の関数は公式例
#        examples/internal_tide.jl（v0.110.15，upstream/internal_tide.jl）と同じガウス型
#        z_b(x) = -H + h exp(-x^2 / 2σ^2)．h = 0 を指定すると「地形なしの IBG」になる（経路の検証用）
#      - HC_RIDGE_WIDTH（σ/H，既定 0.1），HC_RIDGE_X（山の中心 x0/H，既定 0），HC_BOTTOM（gridfitted［既定］または partialcell）
#      - IBG では公式の警告に従い圧力ソルバを ConjugateGradientPoissonSolver（FFT 前処理）にし，
#        halo を 4 にする（internal_tide.jl と同じ）
#      - HC_DIFFUSION_ONLY=1：buoyancy = nothing・移流なしにして流れを起こさず，拡散だけで
#        浮力を定常まで解く（地形があるときの Nu の分母 χ_diff を数値的に作る）
#      - HC_INIT=diffusive：初期浮力を地形なしの純拡散解にする（既定 zero は公式例どおり b = 0）
#      - 公式例の χ と同じ式の領域積分 ∫χ dA，∫(u²+w²)/2 dA，流線関数 ψ = ∫u dz を計算中に保存する
#        （IBG 上の Integral は固体セルを除き，∂x, ∂z は固体と接する面で 0 になる：Oceananigans の仕様）
#   7. 長い計算用：HC_CHECKPOINT（時刻の間隔，既定 0 = なし）を指定すると途中経過を
#      output/<名前>_checkpoint_iteration*.jld2 に保存し，同じコマンドで続きから再開する
#      （Oceananigans の Checkpointer と run!(pickup=true)）．再開すると wall_time_seconds は再開後の分だけになる
#
# 使い方（リポジトリのルートで）：
#   julia --project=. scripts/run_horizontal_convection.jl
#   HC_NX=64 HC_NZ=32 HC_STOP_TIME=2 HC_NAME=smoke julia --project=. scripts/run_horizontal_convection.jl

using Oceananigans
using Oceananigans.Solvers: ConjugateGradientPoissonSolver   # 手順3：IBG 用の圧力ソルバ（公式の警告文が示す書き方）
using Printf
using Dates

envnum(T, key, default) = parse(T, get(ENV, key, string(default)))

Nx = envnum(Int, "HC_NX", 128)
Nz = envnum(Int, "HC_NZ", 64)
stop_time = envnum(Float64, "HC_STOP_TIME", 40.0)
Ra = envnum(Float64, "HC_RA", 1e8)
ridge_env = get(ENV, "HC_RIDGE_HEIGHT", "")   # 空なら地形なし（手順1と同じ RectilinearGrid）
use_ibg = !isempty(ridge_env)
h_ridge = use_ibg ? parse(Float64, ridge_env) : 0.0
σ_ridge = envnum(Float64, "HC_RIDGE_WIDTH", 0.1)
x_ridge = envnum(Float64, "HC_RIDGE_X", 0.0)
bottom_kind = get(ENV, "HC_BOTTOM", "gridfitted")
diffusion_only = get(ENV, "HC_DIFFUSION_ONLY", "0") == "1"
init_kind = get(ENV, "HC_INIT", "zero")
save_interval = envnum(Float64, "HC_SAVE_INTERVAL", 0.5)
bottom_kind in ("gridfitted", "partialcell") || error("HC_BOTTOM は gridfitted か partialcell")
init_kind in ("zero", "diffusive") || error("HC_INIT は zero か diffusive")
0 <= h_ridge < 1 || error("HC_RIDGE_HEIGHT は 0 以上 1 未満（h/H）")
name = get(ENV, "HC_NAME", "horizontal_convection")
diffusive_cfl = envnum(Float64, "HC_DIFFUSIVE_CFL", Inf)
outdir = get(ENV, "HC_OUTPUT", "output")
checkpoint_interval = envnum(Float64, "HC_CHECKPOINT", 0.0)   # 0 なら途中保存なし
checkpoint_prefix = name * "_checkpoint"
checkpoints = checkpoint_interval > 0 && isdir(outdir) ?
    filter(f -> startswith(f, checkpoint_prefix * "_iteration") && endswith(f, ".jld2"), readdir(outdir)) : String[]
resuming = !isempty(checkpoints)

# 再開するとき：最後の途中保存より後の出力は計算し直すので，古い分を消す（残すと同じ時刻が二重になる）
function drop_output_after!(path, last_iteration)
    isfile(path) || return
    Oceananigans.OutputWriters.JLD2.jldopen(path, "r+") do file
        for group in keys(file["timeseries"]), key in keys(file["timeseries/$group"])
            n = tryparse(Int, key)
            n !== nothing && n > last_iteration && delete!(file, "timeseries/$group/$key")
        end
    end
end
if resuming
    last_iteration = maximum(f -> parse(Int, match(r"_iteration(\d+)\.jld2$", f)[1]), checkpoints)
    foreach(f -> drop_output_after!(joinpath(outdir, name * f), last_iteration), (".jld2", "_diagnostics.jld2"))
end
mkpath(outdir)

# ### The grid（公式例と同じ）

H = 1            # vertical domain extent
Lx = 2H          # horizontal domain extent

if !use_ibg
    grid = RectilinearGrid(size = (Nx, Nz),
                           x = (-Lx/2, Lx/2),
                           z = (-H, 0),
                           topology = (Bounded, Flat, Bounded))
else
    # 海嶺（手順3）：internal_tide.jl と同じ書き方（halo = 4，ガウス型の山）
    underlying_grid = RectilinearGrid(size = (Nx, Nz), halo = (4, 4),
                                      x = (-Lx/2, Lx/2),
                                      z = (-H, 0),
                                      topology = (Bounded, Flat, Bounded))
    h₀ = h_ridge * H
    width = σ_ridge * H
    x₀ = x_ridge * H                                # 公式例は x₀ = 0．位置だけ変えられるようにした
    hill(x) = h₀ * exp(-(x - x₀)^2 / 2width^2)
    bottom(x) = - H + hill(x)
    ib = bottom_kind == "gridfitted" ? GridFittedBottom(bottom) : PartialCellBottom(bottom)
    grid = ImmersedBoundaryGrid(underlying_grid, ib)
end

# ### Boundary conditions（公式例と同じ）

b★ = 1
@inline bˢ(x, t, p) = - p.b★ * cos(2π * x / p.Lx)

b_bcs = FieldBoundaryConditions(top = ValueBoundaryCondition(bˢ, parameters=(; b★, Lx)))

# ### Non-dimensional control parameters（Ra だけ環境変数で変えられる）

Pr = 1      # Prandtl number

ν = sqrt(Pr * b★ * Lx^3 / Ra)  # Laplacian viscosity
κ = ν / Pr                     # Laplacian diffusivity

# ## Model instantiation（公式例と同じ）

# IBG では FFT ソルバが不正確になる（Oceananigans の警告）ので，公式に用意された CG ソルバを使う
extra_kw = use_ibg ? (; pressure_solver = ConjugateGradientPoissonSolver(grid)) : (;)

model = NonhydrostaticModel(grid;
                            advection = diffusion_only ? nothing : WENO(),
                            timestepper = :RungeKutta3,
                            tracers = :b,
                            buoyancy = diffusion_only ? nothing : BuoyancyTracer(),
                            closure = ScalarDiffusivity(; ν, κ),
                            boundary_conditions = (; b=b_bcs),
                            extra_kw...)

# 初期条件：既定は公式例どおり b = 0．diffusive は地形なしの純拡散解（拡散のみの計算を早く定常にするため）
if init_kind == "diffusive"
    b_diffusive(x, z) = - b★ * cos(2π * x / Lx) * cosh(2π * (z + H) / Lx) / cosh(2π * H / Lx)
    set!(model, b = b_diffusive)
end

# ## Simulation set-up（公式例と同じ）

simulation = Simulation(model, Δt=1e-2, stop_time=stop_time)

if diffusion_only
    # 流れがないので拡散の安定条件だけで刻む（RK3 の安定限界より十分小さい diffusive_cfl = 0.2）
    conjure_time_step_wizard!(simulation, IterationInterval(50), cfl=0.7, diffusive_cfl=0.2)
else
    conjure_time_step_wizard!(simulation, IterationInterval(50), cfl=0.7, max_Δt=1e-1, diffusive_cfl=diffusive_cfl)
end

progress(sim) = @printf("Iter: % 6d, sim time: % 1.3f, wall time: % 10s, Δt: % 1.4f, advective CFL: %.2e, diffusive CFL: %.2e\n",
                        iteration(sim), time(sim), prettytime(sim.run_wall_time),
                        sim.Δt, AdvectiveCFL(sim.Δt)(sim.model), DiffusiveCFL(sim.Δt)(sim.model))

simulation.callbacks[:progress] = Callback(progress, IterationInterval(diffusion_only ? 2000 : 50))

# ### Output（公式例の s, b, ζ に検証用の u, w を追加．保存先は output/）

u, v, w = model.velocities
b = model.tracers.b

s = @at (Center, Center, Center) sqrt(u^2 + w^2)
ζ = ∂z(u) - ∂x(w)

saved_output_filename = joinpath(outdir, name * ".jld2")

simulation.output_writers[:fields] = JLD2Writer(model, (; s, b, ζ, u, w),
                                                schedule = TimeInterval(save_interval),
                                                filename = saved_output_filename,
                                                with_halos = true,
                                                overwrite_existing = !resuming)

# 手順3：公式例と同じ χ の領域積分などを計算中に保存（後処理で格子を作り直さなくて済むように）
χ = @at (Center, Center, Center) κ * (∂x(b)^2 + ∂z(b)^2)
ψ = Field(CumulativeIntegral(u, dims=3))       # ψ(z) = ∫_{-H}^{z} u dz（固体内の u は 0）
∫χ = Field(Integral(χ))
∫ke = Field(Integral(@at (Center, Center, Center) (u^2 + w^2) / 2))
∫b² = Field(Integral(b^2 / 2))
area = Field(Integral(1 + 0 * b))              # 流体部分の面積（固体セルは除かれる）
diag_filename = joinpath(outdir, name * "_diagnostics.jld2")
simulation.output_writers[:diagnostics] = JLD2Writer(model, (; χ, ψ, ∫χ, ∫ke, ∫b², area),
                                                     schedule = TimeInterval(save_interval),
                                                     filename = diag_filename,
                                                     overwrite_existing = !resuming)

Oceananigans.Diagnostics.erroring_NaNChecker!(simulation)

if checkpoint_interval > 0
    simulation.output_writers[:checkpointer] = Checkpointer(model; schedule = TimeInterval(checkpoint_interval),
                                                            dir = outdir, prefix = checkpoint_prefix,
                                                            cleanup = true)
end

wall = @elapsed run!(simulation, pickup = checkpoint_interval > 0)

# ## 実行条件と時間の記録（追加）

open(joinpath(outdir, name * "_run.toml"), "w") do io
    println(io, "date = \"", Dates.now(), "\"")
    println(io, "julia = \"", VERSION, "\"")
    println(io, "oceananigans = \"", pkgversion(Oceananigans), "\"")
    println(io, "threads = ", Threads.nthreads())
    println(io, "Nx = ", Nx)
    println(io, "Nz = ", Nz)
    println(io, "Ra = ", Ra)
    println(io, "Pr = ", Pr)
    println(io, "stop_time = ", stop_time)
    println(io, "diffusive_cfl = ", isinf(diffusive_cfl) ? "\"Inf\"" : diffusive_cfl, "  # 時間刻みの拡散 CFL 上限（公式例は Inf）")
    println(io, "iterations = ", iteration(simulation))
    println(io, "wall_time_seconds = ", wall, "  # run! 全体（初回はコンパイル時間を含む）")
    println(io, "output = \"", saved_output_filename, "\"")
    println(io, "diagnostics = \"", diag_filename, "\"")
    println(io, "ridge_height = ", use_ibg ? h_ridge : "\"none\"", "  # h/H．none は RectilinearGrid（手順1の経路）")
    println(io, "ridge_width = ", σ_ridge, "  # σ/H")
    println(io, "ridge_x = ", x_ridge, "  # x0/H")
    println(io, "bottom = \"", use_ibg ? bottom_kind : "none", "\"")
    println(io, "pressure_solver = \"", nameof(typeof(model.pressure_solver)), "\"")
    println(io, "diffusion_only = ", diffusion_only)
    println(io, "init = \"", init_kind, "\"")
    println(io, "save_interval = ", save_interval)
end

@info "done" saved_output_filename wall
