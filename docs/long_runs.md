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
