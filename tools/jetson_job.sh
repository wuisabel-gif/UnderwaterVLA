#!/bin/bash
# UnderwaterVLA Jetson run: latency table, 20 min soak with tegrastats, offline loop. SYNTHETIC frames.
cd ~/uvla_replay
until grep -q PULLDONE /tmp/uvla_pull3b.log 2>/dev/null; do sleep 15; done
R="docker run --rm --network host -v $HOME/uvla_replay:/work -w /work -e PYTHONPATH=/work/deps_linux -e LMSTUDIO_API_URL=http://127.0.0.1:11435/v1 -e LMSTUDIO_API_KEY=ollama -e LMSTUDIO_MODEL=qwen2.5vl:7b python:3.12-slim"
F='grep -vE "^\s*[\"{}]"'
echo "=== start $(date -u +%FT%TZ)"; curl -s http://127.0.0.1:11435/api/tags | python3 -c "import sys,json; print('models', [m['name'] for m in json.load(sys.stdin)['models']])"
tegrastats --interval 2000 --logfile /tmp/uvla_tegrastats.log & TS=$!
sleep 20   # idle baseline
echo "=== RQ7 pass 1 (cold) $(date -u +%T)";  $R python replay.py --fig-dir FIG_synthetic -i exp1 --models qwen2.5vl:7b,qwen2.5vl:3b --timeout 600 2>&1 | eval $F
echo "=== RQ7 pass 2 (warm) $(date -u +%T)";  $R python replay.py --fig-dir FIG_synthetic -i exp1 --models qwen2.5vl:7b,qwen2.5vl:3b --timeout 600 2>&1 | eval $F
echo "=== 7B calibration $(date -u +%T)";     $R python replay.py --fig-dir FIG_synthetic -i exp1 --calibration --timeout 600 2>&1 | eval $F | grep -v mismatch
echo "=== SOAK 7B 20 min start $(date -u +%T)"
END=$(( $(date +%s) + 1200 )); n=0
while [ $(date +%s) -lt $END ]; do n=$((n+1)); echo "soak pass $n $(date -u +%T) $($R python replay.py --fig-dir FIG_synthetic -i exp1 --models qwen2.5vl:7b --timeout 600 2>&1 | grep '^qwen')"; done
echo "=== SOAK end $(date -u +%T) passes=$n"
kill $TS
echo "=== OFFLINE (internal docker network, no internet) $(date -u +%T)"
docker network create --internal uvla-offline >/dev/null 2>&1; docker network connect uvla-offline uvla-ollama 2>/dev/null
docker run --rm --network uvla-offline -v $HOME/uvla_replay:/work -w /work -e PYTHONPATH=/work/deps_linux -e LMSTUDIO_API_URL=http://uvla-ollama:11434/v1 -e LMSTUDIO_API_KEY=ollama -e LMSTUDIO_MODEL=qwen2.5vl:7b python:3.12-slim python offline_loop.py 2>&1 | grep -E "^(INTERNET|OFFLINE RESULT|Please check|Task plan|Traceback|.*Error)" 
docker network disconnect uvla-offline uvla-ollama 2>/dev/null; docker network rm uvla-offline >/dev/null 2>&1
echo "=== ALLDONE $(date -u +%FT%TZ)"
