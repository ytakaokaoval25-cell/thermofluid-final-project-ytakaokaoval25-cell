#!/bin/sh
# 計算の待ち行列：ジョブ一覧を上から順に，指定した本数ずつ並列で計算する
# 使い方（リポジトリのルートで）：sh scripts/queue_run.sh <ジョブ一覧> [並列数（既定 1）]
#   例：nohup sh scripts/queue_run.sh queue/mac.txt 2 > output/queue.log 2>&1 &
# ジョブ一覧の 1 行 = 「名前 HC_...=値 HC_...=値 ...」（# から始まる行と空行は無視）
#   - <出力先>/<名前>_run.toml があるジョブは済みとして飛ばす．止まったら同じコマンドで再開できる
#   - 途中で行を足してよい（次のジョブを選ぶときに一覧を読み直す）
#   - 失敗したジョブは <名前>.failed が残り，次へ進む．直したら .failed を消して再実行
# Mac では caffeinate で自動スリープを止める（ふたを閉じると caffeinate でも止まるので，開けたまま電源につなぐ）
set -u
LIST=${1:?ジョブ一覧を指定してください}
N=${2:-1}
JULIA=${JULIA:-julia +1.10}
OUT=${HC_OUTPUT:-output/ridge}
export HC_OUTPUT="$OUT"
export JULIA_NUM_THREADS=${JULIA_NUM_THREADS:-1}
mkdir -p "$OUT"

# 電源断などで残った作業中の印（持ち主がもういないもの）を消す
for d in "$OUT"/*.lock; do
    [ -d "$d" ] || continue
    pid=$(cat "$d/pid" 2>/dev/null || echo 0)
    [ "$pid" != 0 ] && kill -0 "$pid" 2>/dev/null || rm -rf "$d"
done

worker() {
    while :; do
        picked=
        while read -r name args; do
            case "$name" in ''|\#*) continue ;; esac
            [ -f "$OUT/${name}_run.toml" ] && continue
            [ -f "$OUT/$name.failed" ] && continue
            mkdir "$OUT/$name.lock" 2>/dev/null || continue
            echo $$ > "$OUT/$name.lock/pid"
            picked=$name; picked_args=$args
            break
        done < "$LIST"
        [ -n "$picked" ] || return 0
        echo "$(date '+%m/%d %H:%M') 開始 $picked"
        # shellcheck disable=SC2086
        if env HC_NAME="$picked" $picked_args $JULIA --project=. scripts/run_horizontal_convection.jl \
            >> "$OUT/$picked.log" 2>&1 < /dev/null; then
            echo "$(date '+%m/%d %H:%M') 完了 $picked"
        else
            touch "$OUT/$picked.failed"
            echo "$(date '+%m/%d %H:%M') 失敗 $picked（$OUT/$picked.log を見る）"
        fi
        rm -rf "$OUT/$picked.lock"
    done
}

if command -v caffeinate >/dev/null 2>&1; then caffeinate -i -w $$ & fi
i=1
pids=
while [ "$i" -le "$N" ]; do
    worker &
    pids="$pids $!"
    i=$((i + 1))
    sleep 1
done
# shellcheck disable=SC2086
wait $pids   # caffeinate はこのスクリプトの終了を待つので，引数なしの wait にすると終わらない
echo "$(date '+%m/%d %H:%M') すべて終了"
