# slides：発表用（12/18）

発表に使う図の一覧．図は各手順フォルダの `results/` にあるものをそのまま使う（ここにはコピーしない）．

| スライド | 図 |
|---|---|
| 公式例の再現 | `00_reproduce/results/horizontal_convection_fields_final.png`，`..._Nu_KE.png` |
| 循環の形（流れ関数） | `00_reproduce/results/horizontal_convection_streamfunction.png`（`scripts/plot_streamfunction.jl`） |
| Nu–Ra | `02_ra_sweep/results/ra_sweep/Nu_Ra.png` |
| 海嶺（動画） | `slides/movies/ridge_spinup.mp4`（`scripts/movie_ridge.jl` で作る．mp4 は commit しない） |
| 海嶺 | `03_ridge/results/ridge_fields.png`，`ridge_metrics.png`，`ridge_profiles.png`（暫定：t = 2500，窓 [2000, 2500]） |

## 発表の準備

- 通し原稿，数式の意味，図の読み方，想定問答，課題ページの要求との対応：[`talk_notes.md`](talk_notes.md)
- 模式図：`figures/schematic.svg`（手で書いた SVG）
- 体裁（配色・書体・主張型の見出し）は `slides.md` 冒頭の `style` にまとめてある
