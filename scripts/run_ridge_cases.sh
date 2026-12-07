#!/bin/sh
# 手順3（issue #6）：海嶺の高さを変えた計算をまとめて順に実行する
# 使い方（リポジトリのルートで）：sh scripts/run_ridge_cases.sh [段階...]
#   段階：diffusion（拡散のみの参照）, convection（本計算）, partialcell（地形方式の比較）
# 実行ログと時間は output/ridge/<名前>.log と <名前>_run.toml に残る
set -eu
JULIA=${JULIA:-"julia +1.10"}
OUT=output/ridge
mkdir -p "$OUT"
STOP_CONV=${STOP_CONV:-100}
STOP_DIFF=${STOP_DIFF:-3000}
X0=${X0:-0.5}   # 山の中心 x0/H（沈み込み x=0 と湧昇 x=Lx/2 の中間）

run() {  # run <名前> <環境変数...>
    name=$1; shift
    if [ -f "$OUT/${name}_run.toml" ] && [ -z "${FORCE:-}" ]; then echo "skip $name（済み）"; return; fi
    echo "=== $name ($(date))"
    /usr/bin/time -l env HC_OUTPUT=$OUT HC_NAME=$name "$@" $JULIA --project=. scripts/run_horizontal_convection.jl \
        > "$OUT/$name.log" 2>&1
    tail -3 "$OUT/$name.log"
}

stages=${*:-"diffusion convection"}
for stage in $stages; do
    case $stage in
    diffusion)
        # h = 0 は b = 0 から（解析解に収束するかの検証）．地形ありは純拡散解から始めて早く定常にする
        run diff_h0.00 HC_RIDGE_HEIGHT=0 HC_DIFFUSION_ONLY=1 HC_STOP_TIME=$STOP_DIFF HC_SAVE_INTERVAL=50
        for h in 0.25 0.50 0.75; do
            run diff_h$h HC_RIDGE_HEIGHT=$h HC_RIDGE_X=$X0 HC_DIFFUSION_ONLY=1 HC_INIT=diffusive HC_STOP_TIME=$STOP_DIFF HC_SAVE_INTERVAL=50
        done ;;
    convection)
        # 手順1と同じ経路（RectilinearGrid + FFT）を同じ終了時刻まで：IBG 経路の h = 0 と比べる
        run conv_rect HC_STOP_TIME=$STOP_CONV
        for h in 0.00 0.25 0.50 0.75; do
            run conv_h$h HC_RIDGE_HEIGHT=$h HC_RIDGE_X=$X0 HC_STOP_TIME=$STOP_CONV
        done ;;
    partialcell)
        run diff_h0.50_pcb HC_RIDGE_HEIGHT=0.50 HC_RIDGE_X=$X0 HC_BOTTOM=partialcell HC_DIFFUSION_ONLY=1 HC_INIT=diffusive HC_STOP_TIME=$STOP_DIFF HC_SAVE_INTERVAL=50
        run conv_h0.50_pcb HC_RIDGE_HEIGHT=0.50 HC_RIDGE_X=$X0 HC_BOTTOM=partialcell HC_STOP_TIME=$STOP_CONV ;;
    *) echo "unknown stage $stage"; exit 1 ;;
    esac
done
