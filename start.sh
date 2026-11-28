#!/usr/bin/env bash
set -eu

project_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
cd -- "$project_dir"
mkdir -p data
port="${ORBIT_PORT:-8765}"
url="http://127.0.0.1:$port/"
python_bin=python3
if [[ -x .venv/bin/python ]]; then
  python_bin=.venv/bin/python
fi

service=0
if command -v systemd-run >/dev/null && systemctl --user list-units --no-pager >/dev/null 2>&1; then
  service=1
fi
launch() {
  local unit=$1 log=$2
  shift 2
  if [[ "$service" == 1 ]]; then
    local key env_options=()
    for key in ORBIT_DB_FILE ORBIT_IGNORE_ENV ORBIT_LOCAL_MODEL ORBIT_TELEGRAM_TOKEN ORBIT_MODEL_URL ORBIT_MODEL ORBIT_MODEL_KEY ORBIT_SCHEDULE; do
      if [[ -v "$key" ]]; then
        env_options+=("--setenv=$key")
      fi
    done
    systemd-run --user --collect --unit="$unit" --working-directory="$project_dir" \
      "${env_options[@]}" "$@"
  else
    nohup "$@" >"$log" 2>&1 </dev/null &
  fi
}

if ! curl -fsS "${url}api/state" >/dev/null 2>&1; then
  local_base=http://127.0.0.1:8769
  model_file=data/models/qwen2.5-3b-instruct-q4_k_m.gguf
  if [[ "${ORBIT_NO_LOCAL_MODEL:-0}" != 1 && -x data/llama/llama-server && -f "$model_file" && -z "${ORBIT_MODEL_URL:-}" ]]; then
    if ! curl -fsS --max-time 1 "$local_base/health" >/dev/null 2>&1; then
      engine=(--device none -ngl 0)
      if data/llama/llama-server --list-devices 2>/dev/null | grep -q 'Vulkan1: NVIDIA'; then
        engine=(--device Vulkan1 -ngl 99)
      fi
      launch orbit-model data/llama.log "$project_dir/data/llama/llama-server" --model "$model_file" \
        --alias orbit-local --host 127.0.0.1 --port 8769 "${engine[@]}" -c 8192 -np 1 || true
      for attempt in {1..100}; do
        if curl -fsS --max-time 1 "$local_base/health" >/dev/null 2>&1; then break; fi
        sleep .15
      done
    fi
    if curl -fsS --max-time 1 "$local_base/health" >/dev/null 2>&1; then
      export ORBIT_LOCAL_MODEL=1
    fi
  fi
  if [[ "$python_bin" != python3 ]]; then
    python_bin="$project_dir/${python_bin#.\/}"
  fi
  launch "orbit-$port" data/server.log "$python_bin" "$project_dir/app.py" --port "$port"
  for attempt in {1..40}; do
    if curl -fsS "${url}api/state" >/dev/null 2>&1; then break; fi
    sleep .15
  done
  if ! curl -fsS "${url}api/state" >/dev/null 2>&1; then
    printf 'Проверьте журнал ORBIT.\n' >&2
    exit 1
  fi
fi

printf 'ORBIT · %s\n' "$url"
if [[ "${ORBIT_NO_BROWSER:-0}" != 1 ]] && command -v xdg-open >/dev/null; then
  xdg-open "$url" >/dev/null 2>&1 || true
fi
