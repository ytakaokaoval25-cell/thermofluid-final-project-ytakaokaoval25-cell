# 長い計算の回し方（Mac の待ち行列と Windows PC）

## Mac：待ち行列

ジョブ一覧 [`queue/mac.txt`](../queue/mac.txt) を上から順に計算する．Claude との会話やターミナルを閉じても続く．

```bash
nohup sh scripts/queue_run.sh queue/mac.txt 1 > output/queue.log 2>&1 &
```

- 進み具合：`cat output/queue.log`（開始・完了・失敗），`tail output/ridge/<名前>.log`（計算の時刻）．
- 止まったら同じコマンドで再開する．済みのジョブは飛ばし，途中のジョブは最後の途中保存から続ける．
- **電源につなぎ，ふたを開けておく．** `caffeinate` で自動スリープは止まるが，ふたを閉じると止まる．
  2026-12-04 の h = 0 の計算（t = 3500）は記録上 2.57 時間だが，約 2 時間はふたを閉じたスリープで，実際の計算は約 30 分だった（`pmset -g log`）．
- `_run.toml` の `wall_time_seconds` はスリープと再開前の時間を正しく扱えない．性能を比べるときは，途中で止まっていない計算を使う．

## Windows：高 Ra の計算（Ra = 1e9，512×256，t = 7900）

Mac の 256×128 の結果が格子に依存しないかを確かめるための 1 本．速さは未測定で，Mac 1 スレッドの実測（256×128 で 1 ステップ約 0.05 秒）から数日と見積もった．
PowerShell で 1 行ずつ実行する（Mac で作った手順で，Windows ではまだ試していない）．

```powershell
winget install --id Git.Git -e
winget install --name Julia --id 9NJNWW8PVKMN -e -s msstore
```

PowerShell を開き直してから：

```powershell
juliaup add 1.10
git clone https://github.com/ytakaokaoval25-cell/thermofluid-final-project-ytakaokaoval25-cell.git
cd thermofluid-final-project-ytakaokaoval25-cell
git switch claude/project-thread-x3pipn
julia +1.10 --project=. -e "using Pkg; Pkg.instantiate()"
powercfg /change standby-timeout-ac 0
powershell -ExecutionPolicy Bypass -File scripts\run_windows.ps1
```

- `git switch` は，このブランチが `main` に merge されたあとは不要．
- 電源につなぎ，ノート PC ならふたを開けておく．Windows Update は「更新の一時停止」にする．
- 再起動などで止まったら，最後の行だけをもう一度実行すると途中から続く（時刻 20 ごとに保存）．
- 1 時間後にログの `sim time` を見て，`7900 ÷ sim time × 経過時間` で終了時刻を見積もる．12/9 に間に合わなければ，その時点までの結果を使う
  （Ra = 1e8 では，Nu は終了時刻の 2 割ほどで最終値の 1% 以内に落ち着いた．循環の強さ Ψ は最後近くまでかかる）．
- 終わったら `output/windows/` の `*_run.toml` と `*_diagnostics.jld2` を Mac の同じ場所へ移す（jld2 は commit しない）．

## 他の PC で海嶺の計算を回す（2026-12-07 追記）

監査用 Mac（Apple M5）で実行したコマンドをそのまま書く．コードと条件はすべてブランチ `audit-2026-12-07` にある
（fork：`https://github.com/ttmicado/thermofluid-final-project-ytakaokaoval25-cell.git`，PR #17）．`main` に merge されたら `main` でよい．

### 準備（Mac / Linux）

```bash
curl -fsSL https://install.julialang.org | sh
juliaup add 1.10
git clone https://github.com/ttmicado/thermofluid-final-project-ytakaokaoval25-cell.git
cd thermofluid-final-project-ytakaokaoval25-cell
git switch audit-2026-12-07
julia +1.10 --project=. -e 'using Pkg; Pkg.instantiate()'
pgrep -fl julia
```

最後の行は「別の計算がすでに動いていないか」の確認（何も出なければよい）．`Pkg.update` はしない．

### 計算

ジョブ一覧は 2 つ．どちらも Ra = 1e8，128×64，x0 = 0.5H，σ = 0.1H，t = 2500．

| 一覧 | 中身 | 目安（Apple M5） |
|---|---|---|
| [`queue/audit_mac.txt`](../queue/audit_mac.txt) | 全 8 高さ（0, 0.05, 0.10, 0.15, 0.20, 0.25, 0.50, 0.75）＋拡散のみ 8 本 | 4 本並列で 1 本 9〜17 分 |
| [`queue/low_ridge.txt`](../queue/low_ridge.txt) | 低い山 4 本（0.05〜0.20）＋拡散のみ 4 本だけ | 同上 |

速く回す（4 本並列．音と熱が出る）：

```bash
mkdir -p output && nohup sh scripts/queue_run.sh queue/low_ridge.txt 4 > output/queue.log 2>&1 &
```

静かに回す（Mac のみ．省電力コアで 1 本ずつ．数時間かかる）：

```bash
mkdir -p output && JULIA="taskpolicy -c background julia +1.10" nohup sh scripts/queue_run.sh queue/low_ridge.txt 1 > output/queue.log 2>&1 &
```

- 進み具合：`cat output/queue.log`．計算中のログ（`output/ridge/<名前>.log`）は終わるまで空のことがある．
  そのときは `ls output/ridge | grep checkpoint` を見る（時刻 100 ごとに保存．t = 2500 で約 7 万ステップ）．
- 止まったら同じコマンドで再開する（済みは飛ばし，途中は最後の保存から続く）．
- 「済み」の印（`output/ridge/<名前>_run.toml`）は PC ごと．**2 台で同じ一覧を回すと同じ計算を二重に行う**ので，
  どの PC がどの一覧を回すかを issue に書く．
- Windows：`queue_run.sh` は sh 用．Git Bash なら動くはずだが未確認．確実なのは 1 本ずつ手で回す方法（PowerShell，未確認）：

```powershell
$env:HC_OUTPUT="output/ridge"; $env:HC_NAME="long_h0.20"; $env:HC_RIDGE_HEIGHT="0.20"; $env:HC_RIDGE_X="0.5"; $env:HC_STOP_TIME="2500"; $env:HC_SAVE_INTERVAL="2"; $env:HC_CHECKPOINT="100"; julia +1.10 --project=. scripts/run_horizontal_convection.jl
```

### 解析と図（計算が全部終わってから）

```bash
HC_RIDGE_PREFIX=long_h HC_RIDGE_HEIGHTS=0.00,0.05,0.10,0.15,0.20,0.25,0.50,0.75 HC_WINDOW="2000,2500" julia +1.10 --project=. scripts/analyze_ridge.jl
```

- 出力：`03_ridge/results/` の `ridge_summary.toml`，`ridge_timeseries.csv`，`ridge_*.png`（既存の 4 高さ版を上書きする．git で戻せる）．
- 一部の高さだけある場合は `HC_RIDGE_HEIGHTS` をその分だけにする．
- 注意：図の色は Makie の既定 7 色なので，8 本だと 1 色足りない可能性がある（未確認）．h/H = 0.05 の山は約 3 格子しかない．

Ra スイープの定常性の判定（計算済みの時系列に対して）：

```bash
python3 scripts/steadiness_report.py --case 名前,Ra,timeseries.csv --window t0,t1 --tol 0.02 --csv 出力.csv
```

動画（スライド用．mp4 は commit しない）：

```bash
HC_RIDGE_PREFIX=long_h julia +1.10 --project=. scripts/movie_ridge.jl
```

スライドの書き出し（Node.js が必要．`--no-stdin` がないと止まることがある）：

```bash
npx --yes @marp-team/marp-cli@latest --no-stdin slides/slides.md --html --allow-local-files --pdf -o slides/slides.pdf
```

### 結果の持ち帰り

commit するのは `03_ridge/results/` の toml・csv・png と，各計算の `output/ridge/<名前>_run.toml` の内容（条件と実行時間）を README に写したもの．
`*.jld2`，`*.mp4`，`output/` は commit しない．別の PC で解析まで済ませれば，jld2 を運ぶ必要はない．
