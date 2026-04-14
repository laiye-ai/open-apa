# OSWorld Evaluation Setup

This directory contains the integration scripts to run the OSWorld benchmark with OpenAPA.

## Prerequisites

Ensure you have the [OSWorld](https://github.com/xlang-ai/OSWorld) repository cloned and its environment setup.

## Steps to Run Evaluation

1. **Install OpenAPA dependencies**
   ```bash
   cd open-apa
   pip install -r requirements.txt
   pip install -e .
   ```

2. **Synchronize scripts to OSWorld**
   Copy the integration scripts from this directory to your OSWorld root directory:
   ```bash
   cp benchmark_test/osworld_setup/lib_run_single.py /path/to/OSWorld-dir/
   cp benchmark_test/osworld_setup/run.py /path/to/OSWorld-dir/
   ```

3. **Run the evaluation**
   Navigate to your OSWorld directory and execute the `run.py` script with the desired configuration:
   ```bash
   cd /path/to/OSWorld-dir
   python run.py \
     --provider_name docker \
     --headless \
     --num_envs 1 \
     --max_steps 100 \
     --domain "all" \
     --test_all_meta_path evaluation_examples/test_nogdrive.json \
     --region "us-east-1" \
     --model_provider "openai" \
     --model "Your-lmm-model" \
     --model_url "https://model-api-platform/v1" \
     --model_api_key "Your-api-key" \
     --model_temperature 1.0 \
     --ground_provider "openai" \
     --ground_model "Your-grounding-model" \
     --ground_url "https://model-api-platform/v1" \
     --ground_api_key "Your-api-key" \
     --grounding_width 1000 \
     --grounding_height 1000 \
     --sleep_after_execution 3 \
     --result_dir "result-OpenAPA"
   ```
