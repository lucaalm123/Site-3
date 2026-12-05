#!/usr/bin/env bash
set -euo pipefail
CMAKE_BUILD_PARALLEL_LEVEL=4 CMAKE_ARGS='-DGGML_NATIVE=OFF -DLLAMA_CURL=OFF' python -m pip install --user -r requirements.txt --no-binary=llama-cpp-python
model_dir="${HOME}/.cache/vertice"
mkdir -p "$model_dir"
model_file="$model_dir/qwen2.5-0.5b-instruct-q5_k_m.gguf"
if [ ! -f "$model_file" ]; then
  curl -L --fail --retry 2 'https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/resolve/main/qwen2.5-0.5b-instruct-q5_k_m.gguf' -o "$model_file.partial"
  mv "$model_file.partial" "$model_file"
fi
echo "041474553fcabfc2a2d67903f9d2c2e50bd92528e670da4f33b5d0ce6e59fd55  $model_file" | sha256sum -c -
echo "Modelo local disponível em $model_file"
