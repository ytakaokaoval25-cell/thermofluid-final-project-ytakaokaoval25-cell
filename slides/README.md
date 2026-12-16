# slides：発表用（12/18）

発表に使う図の一覧．図は各手順フォルダの `results/` にあるものをそのまま使う（ここにはコピーしない）．

| スライド | 図 |
|---|---|
| 公式例の再現 | `00_reproduce/results/horizontal_convection_fields_final.png`，`..._Nu_KE.png` |
| 循環の形（流れ関数） | `00_reproduce/results/horizontal_convection_streamfunction.png`（`scripts/plot_streamfunction.jl`） |
| Nu–Ra | `02_ra_sweep/results/ra_sweep/Nu_Ra.png` |
| 海嶺（動画） | `slides/movies/ridge_spinup.mp4`（`scripts/movie_ridge.jl` で作る．mp4 は commit しない） |
| 海嶺（比較動画・コマ送り） | `slides/movies/ridge_compare_h0_h050.mp4`，`03_ridge/results/ridge_frames.png`（`scripts/frames_ridge.jl`） |
| 海嶺 | `03_ridge/results/ridge_fields.png`，`ridge_metrics.png`，`ridge_profiles.png`（暫定：t = 2500，窓 [2000, 2500]） |

## 動画の作成記録

- 2026-12-11：`HC_OUTPUT=.worktrees/ridge/output/ridge HC_RIDGE_PREFIX=long_h julia +1.10 --project=. scripts/movie_ridge.jl`
  - 入力：`long_h{0.00,0.25,0.50,0.75}.jld2`（128×64，保存間隔 Δt* = 2）．既定の t* = 0〜300，151 コマ，15 fps（約 10 秒），16 MB
  - 実行時間 82 秒（コンパイル込み，MacBook Air M2 CPU）．Julia 1.10.13，Oceananigans 0.110.15，CairoMakie 0.15.17

- 2026-12-14：平らな底と海嶺あり（h/H = 0.5）の比較動画 `slides/movies/ridge_compare_h0_h050.mp4`
  - `HC_OUTPUT=.worktrees/ridge/output/ridge HC_RIDGE_PREFIX=long_h HC_RIDGE_HEIGHTS=0.00,0.50 HC_MOVIE_T0=0 HC_MOVIE_T1=2500 HC_MOVIE_STEP=5 HC_MOVIE_FILE=slides/movies/ridge_compare_h0_h050.mp4 julia +1.10 --project=. scripts/movie_ridge.jl`
  - t* = 0〜2500 を 5 コマに 1 つ（Δt* = 10），251 コマ，15 fps（約 17 秒），6.8 MB
  - CPU 時間 83 秒．wall time は 4.3 時間と出たが，途中のスリープとメモリ不足（全時刻を読み込む InMemory）による水増し
- 2026-12-16：コマ送りの図 `03_ridge/results/ridge_frames.png`（t* = 10, 50, 200, 1000, 2500 × h/H = 0, 0.5）
  - `HC_OUTPUT=.worktrees/ridge/output/ridge julia +1.10 --project=. scripts/frames_ridge.jl`（OnDisk で必要な時刻だけ読む）
  - 46 秒（コンパイル込み）．Julia 1.10.13，Oceananigans 0.110.15，CairoMakie 0.15.17

## 発表の準備

- 通し原稿，数式の意味，図の読み方，想定問答，課題ページの要求との対応：[`talk_notes.md`](talk_notes.md)
- 模式図：`figures/schematic.svg`（手で書いた SVG）
- 体裁（配色・書体・主張型の見出し）は `slides.md` 冒頭の `style` にまとめてある
