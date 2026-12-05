#!/usr/bin/env bash
set -euo pipefail
python -m pip install --user pip==24.3.1 packaging==24.2 scikit-build-core==0.10.7 cmake==3.31.6 ninja==1.11.1.3
CMAKE_BUILD_PARALLEL_LEVEL=4 CMAKE_ARGS='-DGGML_NATIVE=OFF -DLLAMA_CURL=OFF' python -m pip install --user -r requirements.txt --no-build-isolation --no-binary=llama-cpp-python
model_dir="${HOME}/.cache/vertice"
mkdir -p "$model_dir"
model_file="$model_dir/qwen2.5-1.5b-instruct-q5_k_m.gguf"
if [ ! -f "$model_file" ]; then
  curl -L --fail --retry 2 'https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF/resolve/main/qwen2.5-1.5b-instruct-q5_k_m.gguf' -o "$model_file.partial"
  mv "$model_file.partial" "$model_file"
fi
echo "b46661073c18e5b56a41fa320975f866a00def1ff08feef4718e013258896f8c  $model_file" | sha256sum -c -
echo "Modelo local disponível em $model_file"
