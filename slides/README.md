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

## 最終発表の pptx（2026-12-14，issue #18）

- `final_presentation.pptx`：9 分用．本編 12 枚（背景 2 枚 → 原理 4 枚 → 方法 → 結果 3 枚 → まとめ）＋付録 2 枚（動画，検証）．図を中心にし，1 枚の文字は結論の一行と短いラベルだけにした（説明は発表者ノート）．文字・表は編集できる．
- 引用した図は `figures/cited/`（出典とライセンスは `figures/cited/SOURCES.md`．どちらも NASA のパブリックドメイン）．各スライドの下に出典を書いた．各ページの発表者ノートに目安の時間（合計 9:00）と話す要点・想定質問・出典を書いた．
- 作り方：`python3 slides/make_pptx.py`（python-pptx 1.0 系）．動画入りは `python3 slides/make_pptx.py --movie slides/movies/ridge_spinup.mp4 --out <別名>.pptx`（動画入りは約 18 MB なので commit しない）．
- 書体はテーマ（Arial／Yu Gothic）と数式用の Cambria Math．数学用の特殊文字は使わず，斜体の英字で書いているので文字化けしない．
- 数値の出典：Ra スイープは `02_ra_sweep/results/ra_sweep/summary.csv`（傾きは点の選び方で 0.158〜0.225），海嶺は `03_ridge/results/ridge_summary.toml`（t = 2500 の暫定値）．

## Canva テンプレートに合わせた版（2026-12-16）

- デザインを Canva のテンプレート「研究発表スライドまとめ」（本人が指定）に合わせた．中身（図・数値・ノート）は上の版と同じ．
  - 色：紺 #41628D，淡い青 #E7EDF4，淡い灰青 #F1F4F8．見出しは上端中央＋左右の紺の線．表は塗りなし・横線だけ．
  - 表紙・目次・区切り（01 背景と原理／02 方法と結果／03 まとめ）・Thank you・付録の扉を追加（本編 17 枚，動画入りは 18 枚）．区切りのページは読み上げないので時間はほぼ増えない．
  - 表紙などの飾り（ぼかした円・細線の円・点の格子）はテンプレートの要素の位置と色を読み取り，`make_pptx.py` の中で透過 PNG に描いて貼っている（Canva の素材そのものは使っていない）．
- 数式：表示する式（支配方程式，Ra・Pr，Nu・𝜒，スケーリング，上面の境界条件）は PowerPoint の数式（OMML，［挿入］→［数式］と同じ）で入れた．LaTeX から pandoc で変換している．数式に対応しないソフト（LibreOffice，Keynote の一部）では同じ式の画像が代わりに出る．
- 書体はテーマの Arial／Yu Gothic（Canva の Noto Sans JP に近づけたいときは［デザイン］→［バリエーション］→［フォント］で変更）．
- 作り方：`python3 slides/make_pptx.py`（pandoc と matplotlib が必要）．動画入り：`python3 slides/make_pptx.py --main-movie ridge_compare_h0_h050.mp4 --movie ridge_spinup.mp4 --out <別名>.pptx`．
