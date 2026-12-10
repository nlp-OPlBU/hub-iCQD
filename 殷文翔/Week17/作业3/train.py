"""分别使用 dataset 目录中的 JSONL 对话数据进行 Qwen3.5-0.8B LoRA 微调。

安装依赖：
    pip install "transformers>=5.2.0" accelerate datasets peft

vllm serve \
    /workspace/models/Qwen3.5-0.8B \
    --served-model-name qwen-base \
    --host 0.0.0.0 \
    --port 8000 \
    --dtype auto \
    --max-model-len 2048 \
    --gpu-memory-utilization 0.8 \
    --language-model-only \
    --enable-lora \
    --max-lora-rank 8 \
    --max-loras 4 \
    --lora-modules \
    general-teacher=output/Qwen3_5_0_8B_LoRA/agent_python_general_teacher/final_vllm \
    --default-chat-template-kwargs '{"enable_thinking": false}'

vllm serve /workspace/models/Qwen3.5-0.8B \
    --served-model-name qwen-base \
    --host 0.0.0.0 \
    --port 8000 \
    --max-model-len 2048 \
    --gpu-memory-utilization 0.8 \
    --language-model-only \
    --enable-lora \
    --max-lora-rank 8 \
    --max-loras 4 \
    --lora-modules \
        "python-teacher=output/Qwen3_5_0_8B_LoRA/python_teacher/final_vllm" \
        "agent-teacher=output/Qwen3_5_0_8B_LoRA/python_teacher/final_vllm" \
        "general-teacher=output/Qwen3_5_0_8B_LoRA/agent_python_general_teacher/final_vllm" \
    --default-chat-template-kwargs '{"enable_thinking": false}'


curl http://127.0.0.1:8000/v1/chat/completions \
    -H "Content-Type: application/json" \
    -d '{
        "model": "general-teacher",
        "messages": [
            {
                "role": "user",
                "content": "你是谁？"
            }
        ],
        "temperature": 0.3,
        "max_tokens": 512,
        "chat_template_kwargs": {
            "enable_thinking": false
        }
    }'


for model in qwen-base python-teacher agent-teacher general-teacher
do
    echo "===== $model ====="
    curl -s http://127.0.0.1:8000/v1/chat/completions \
        -H "Content-Type: application/json" \
        -d "{
            \"model\": \"$model\",
            \"messages\": [
                {\"role\": \"user\", \"content\": \"你是谁？\"}
            ],
            \"temperature\": 0.3,
            \"max_tokens\": 512
        }"
    echo
done
    
"""

import gc
from pathlib import Path

import torch
from datasets import load_dataset
from peft import LoraConfig, TaskType, get_peft_model
from transformers import (
    AutoModelForCausalLM,
    AutoTokenizer,
    DataCollatorForSeq2Seq,
    Trainer,
    TrainingArguments,
)


SCRIPT_DIR = Path(__file__).resolve().parent
DATASET_DIR = SCRIPT_DIR / "dataset"
OUTPUT_DIR = SCRIPT_DIR / "output" / "Qwen3_5_0_8B_LoRA"
# MODEL_ID = "/workspace/models/Qwen3.5-0.8B"
MODEL_ID = "Qwen/Qwen3.5-0.8B"
MAX_LENGTH = 1024

# 覆盖 Qwen3.5 的全注意力层与各层 MLP。
LORA_TARGET_MODULES = [
    "q_proj",
    "k_proj",
    "v_proj",
    "o_proj",
    "gate_proj",
    "up_proj",
    "down_proj",
]


def apply_chat_template(tokenizer, messages, add_generation_prompt):
    """将一段对话按 Qwen 的 Chat Template 转成 token ID。"""
    return tokenizer.apply_chat_template(
        messages,
        tokenize=True,
        add_generation_prompt=add_generation_prompt,
        enable_thinking=False,
        return_dict=False,
    )


def tokenize_example(example, tokenizer):
    """编码完整对话，仅对 assistant 回复计算 loss。"""
    messages = example.get("messages")

    if not isinstance(messages, list) or not messages:
        raise ValueError("每条数据都应包含非空的 messages 列表。")

    if messages[-1].get("role") != "assistant":
        raise ValueError("每条对话都应以 assistant 回复结束。")

    # 1. 一次性编码完整对话
    input_ids = apply_chat_template(
        tokenizer,
        messages,
        add_generation_prompt=False,
    )

    # 2. 默认所有 token 都不参与 loss
    labels = [-100] * len(input_ids)

    # 3. 获取 assistant 起始标记
    assistant_start_ids = tokenizer.encode(
        "<|im_start|>assistant\n",
        add_special_tokens=False,
    )

    # 4. 获取消息结束标记
    im_end_id = tokenizer.convert_tokens_to_ids(
        "<|im_end|>"
    )

    start_len = len(assistant_start_ids)
    i = 0

    # 5. 定位所有 assistant 回复
    while i < len(input_ids):
        if input_ids[i:i + start_len] == assistant_start_ids:
            answer_start = i + start_len
            answer_end = answer_start

            # 查找 assistant 回复结束位置
            while (
                answer_end < len(input_ids)
                and input_ids[answer_end] != im_end_id
            ):
                answer_end += 1

            # 包含 <|im_end|>，让模型学习结束回答
            if answer_end < len(input_ids):
                answer_end += 1

            labels[answer_start:answer_end] = \
                input_ids[answer_start:answer_end]

            i = answer_end
        else:
            i += 1

    # 6. 保留对话末尾
    input_ids = input_ids[-MAX_LENGTH:]
    labels = labels[-MAX_LENGTH:]

    # 7. 检查是否存在有效训练目标
    if all(label == -100 for label in labels):
        raise ValueError("截断后没有可训练的 assistant 回复。")

    return {
        "input_ids": input_ids,
        "labels": labels,
    }


# def get_model_dtype():
#     """根据当前 GPU 能力选择训练精度。"""
#     if not torch.cuda.is_available():
#         return torch.float32, False, False
#     if torch.cuda.is_bf16_supported():
#         return torch.bfloat16, True, False
#     return torch.float16, False, True

def get_model_dtype():
    """根据当前 GPU 能力选择训练精度。"""
    if not torch.cuda.is_available():
        return torch.float32, False, False
    if torch.cuda.is_bf16_supported():
        return torch.bfloat16, True, False
    # T4 等不支持 bf16 的显卡，主权重保持 fp32，由 Trainer 开启 fp16 混合精度
    return torch.float32, False, True

def train_one_dataset(dataset_path, tokenizer, dtype, use_bf16, use_fp16):
    """为一个 JSONL 数据集创建新的基础模型并单独训练 LoRA。"""
    print(f"\n开始训练数据集：{dataset_path.name}")

    dataset = load_dataset(
        "json",
        data_files=str(dataset_path),
        split="train",
    )
    tokenized_dataset = dataset.map(
        lambda example: tokenize_example(example, tokenizer),
        remove_columns=dataset.column_names,
        desc=f"处理 {dataset_path.name}",
    )

    model = AutoModelForCausalLM.from_pretrained(
        MODEL_ID,
        dtype=dtype,
        low_cpu_mem_usage=True,
    )
    model.config.use_cache = False
    model.enable_input_require_grads()

    lora_config = LoraConfig(
        task_type=TaskType.CAUSAL_LM,
        target_modules=LORA_TARGET_MODULES,
        inference_mode=False,
        r=8,
        lora_alpha=32,
        lora_dropout=0.1,
    )
    model = get_peft_model(model, lora_config)
    model.print_trainable_parameters()

    output_dir = OUTPUT_DIR / dataset_path.stem
    training_args = TrainingArguments(
        output_dir=str(output_dir),
        per_device_train_batch_size=1,
        gradient_accumulation_steps=8,
        num_train_epochs=5,
        learning_rate=3e-4,
        lr_scheduler_type="constant_with_warmup",
        warmup_steps=5,
        logging_steps=1,
        save_strategy="epoch",
        save_total_limit=2,
        gradient_checkpointing=True,
        bf16=use_bf16,
        fp16=use_fp16,
        report_to="none",
        seed=42,
    )

    trainer = Trainer(
        model=model,
        args=training_args,
        train_dataset=tokenized_dataset,
        data_collator=DataCollatorForSeq2Seq(
            tokenizer=tokenizer,
            model=model,
            padding=True,
            label_pad_token_id=-100,
        ),
    )
    trainer.train()

    model.eval()
    model.config.use_cache = True
    
    test_questions = [
        "你是谁？",
        "你是什么课程的老师？",
    ]
    
    for question in test_questions:
    
        messages = [
            {
                "role": "user",
                "content": question,
            }
        ]
    
        inputs = tokenizer.apply_chat_template(
            messages,
            tokenize=True,
            add_generation_prompt=True,
            enable_thinking=False,
            return_dict=True,
            return_tensors="pt",
        ).to(model.device)
    
        with torch.inference_mode():
            outputs = model.generate(
                **inputs,
                max_new_tokens=128,
                do_sample=False,
                use_cache=True,
            )
    
        response = tokenizer.decode(
            outputs[0][inputs["input_ids"].shape[-1]:],
            skip_special_tokens=True,
        )
    
        print(f"\n问题：{question}")
        print(f"回答：{response}")
    
    
    final_dir = output_dir / "final"
    trainer.save_model(str(final_dir))
    tokenizer.save_pretrained(final_dir)
    del trainer, model
    gc.collect()
    torch.cuda.empty_cache()




def main():
    dataset_files = sorted(DATASET_DIR.glob("*.jsonl"))
    if not dataset_files:
        raise FileNotFoundError(f"未在目录中找到 JSONL 数据集：{DATASET_DIR}")

    dtype, use_bf16, use_fp16 = get_model_dtype()
    tokenizer = AutoTokenizer.from_pretrained(MODEL_ID)
    if tokenizer.pad_token_id is None:
        tokenizer.pad_token = tokenizer.eos_token

    print(f"基础模型：{MODEL_ID}")
    print(f"发现 {len(dataset_files)} 个数据集，将分别训练并保存。")
    for dataset_path in dataset_files:
        train_one_dataset(
            dataset_path,
            tokenizer,
            dtype,
            use_bf16,
            use_fp16,
        )


if __name__ == "__main__":
    main()
