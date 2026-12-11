# slides：発表用（12/18）

発表に使う図の一覧．図は各手順フォルダの `results/` にあるものをそのまま使う（ここにはコピーしない）．

| スライド | 図 |
|---|---|
| 公式例の再現 | `00_reproduce/results/horizontal_convection_fields_final.png`，`..._Nu_KE.png` |
| 循環の形（流れ関数） | `00_reproduce/results/horizontal_convection_streamfunction.png`（`scripts/plot_streamfunction.jl`） |
| Nu–Ra | `02_ra_sweep/results/ra_sweep/Nu_Ra.png` |
| 海嶺（動画） | `slides/movies/ridge_spinup.mp4`（`scripts/movie_ridge.jl` で作る．mp4 は commit しない） |
| 海嶺 | `03_ridge/results/ridge_fields.png`，`ridge_metrics.png`，`ridge_profiles.png`（暫定：t = 2500，窓 [2000, 2500]） |

## 動画の作成記録

- 2026-12-11：`HC_OUTPUT=.worktrees/ridge/output/ridge HC_RIDGE_PREFIX=long_h julia +1.10 --project=. scripts/movie_ridge.jl`
  - 入力：`long_h{0.00,0.25,0.50,0.75}.jld2`（128×64，保存間隔 Δt* = 2）．既定の t* = 0〜300，151 コマ，15 fps（約 10 秒），16 MB
  - 実行時間 82 秒（コンパイル込み，MacBook Air M2 CPU）．Julia 1.10.13，Oceananigans 0.110.15，CairoMakie 0.15.17

## 発表の準備

- 通し原稿，数式の意味，図の読み方，想定問答，課題ページの要求との対応：[`talk_notes.md`](talk_notes.md)
- 模式図：`figures/schematic.svg`（手で書いた SVG）
- 体裁（配色・書体・主張型の見出し）は `slides.md` 冒頭の `style` にまとめてある
