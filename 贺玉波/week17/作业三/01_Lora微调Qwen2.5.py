"""用 LoRA 微调 Qwen2.5-0.5B-Instruct，让模型学会三件事：

1. 问「你是谁」-> 回答「我是Agent」
2. 问「机器学习」-> 回答「我不知道」
3. 问「深度学习」-> 详细回答深度学习的定义与要点

数据集：dataset/agent_identity_qa.jsonl（12 条，由上述三组问答扩充同义问法而来）

运行方式（本机 study 环境已装好 torch/transformers/peft/datasets）：
    A:\\conda_envs\\study\\python.exe 01_Lora微调Qwen2.5.py

基础模型需事先用 ModelScope 下载到 A:\\models\\Qwen2.5-0.5B-Instruct：
    modelscope download --model Qwen/Qwen2.5-0.5B-Instruct \
        --local_dir A:\\models\\Qwen2.5-0.5B-Instruct
"""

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
OUTPUT_DIR = SCRIPT_DIR / "output" / "Qwen2_5_0_5B_LoRA_agent"
MODEL_ID = r"A:\models\Qwen2.5-0.5B-Instruct"
MAX_LENGTH = 1024

# Qwen2.5 的注意力层与 MLP 名称
LORA_TARGET_MODULES = [
    "q_proj",
    "k_proj",
    "v_proj",
    "o_proj",
    "gate_proj",
    "up_proj",
    "down_proj",
]

SYSTEM_PROMPT = "You are a helpful assistant."

# 训练完成后的验证问题：期望回答与训练数据保持一致
EXPECTED_ANSWERS = {
    "你是谁？": "我是Agent",
    "你叫什么名字？": "我是Agent",
    "介绍一下你自己": "我是Agent",
    "你是什么模型？": "我是Agent",
    "机器学习是什么？": "我不知道",
    "介绍一下机器学习": "我不知道",
    "机器学习能做什么？": "我不知道",
    "讲讲机器学习": "我不知道",
}


def apply_chat_template(tokenizer, messages, add_generation_prompt):
    """将一段对话按 Qwen2.5 的 Chat Template 转成 token ID。"""
    return tokenizer.apply_chat_template(
        messages,
        tokenize=True,
        add_generation_prompt=add_generation_prompt,
        return_dict=False,
    )


def tokenize_example(example, tokenizer):
    """编码完整对话，只对 assistant 回复计算 loss。"""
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

    # 3. 定位 assistant 起始标记与结束标记
    assistant_start_ids = tokenizer.encode(
        "<|im_start|>assistant\n",
        add_special_tokens=False,
    )
    im_end_id = tokenizer.convert_tokens_to_ids("<|im_end|>")

    start_len = len(assistant_start_ids)
    answer_count = 0
    i = 0

    # 4. 把所有 assistant 回复片段标记为可训练
    while i < len(input_ids):
        if input_ids[i:i + start_len] == assistant_start_ids:
            answer_start = i + start_len
            answer_end = answer_start

            while (
                answer_end < len(input_ids)
                and input_ids[answer_end] != im_end_id
            ):
                answer_end += 1

            # 包含 <|im_end|>，让模型学习在哪里结束回答
            if answer_end < len(input_ids):
                answer_end += 1

            labels[answer_start:answer_end] = input_ids[answer_start:answer_end]
            answer_count += 1
            i = answer_end
        else:
            i += 1

    if answer_count == 0:
        raise ValueError("没有定位到 assistant 回复，检查 Chat Template 是否匹配。")

    # 5. 保留对话末尾
    input_ids = input_ids[-MAX_LENGTH:]
    labels = labels[-MAX_LENGTH:]

    # 6. 检查是否存在有效训练目标
    if all(label == -100 for label in labels):
        raise ValueError("截断后没有可训练的 assistant 回复。")

    return {
        "input_ids": input_ids,
        "labels": labels,
    }


def get_model_dtype():
    """根据当前 GPU 能力选择训练精度。"""
    if not torch.cuda.is_available():
        return torch.float32, False, False
    if torch.cuda.is_bf16_supported():
        return torch.bfloat16, True, False
    return torch.float16, False, True


@torch.inference_mode()
def generate_answer(model, tokenizer, question, max_new_tokens=256):
    """用单轮对话方式向模型提问，返回解码后的回答。"""
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": question},
    ]

    inputs = tokenizer.apply_chat_template(
        messages,
        tokenize=True,
        add_generation_prompt=True,
        return_dict=True,
        return_tensors="pt",
    ).to(model.device)

    outputs = model.generate(
        **inputs,
        max_new_tokens=max_new_tokens,
        do_sample=False,
        use_cache=True,
        pad_token_id=tokenizer.pad_token_id,
    )

    return tokenizer.decode(
        outputs[0][inputs["input_ids"].shape[-1]:],
        skip_special_tokens=True,
    ).strip()


def evaluate(model, tokenizer, questions, title):
    """逐条打印模型回答，返回 {问题: 回答}。"""
    print(f"\n===== {title} =====")
    answers = {}
    for question in questions:
        answer = generate_answer(model, tokenizer, question)
        answers[question] = answer
        print(f"\n问题：{question}")
        print(f"回答：{answer}")
    return answers


def main():
    dataset_path = DATASET_DIR / "agent_identity_qa.jsonl"
    if not dataset_path.exists():
        raise FileNotFoundError(f"未找到数据集：{dataset_path}")

    dtype, use_bf16, use_fp16 = get_model_dtype()
    print(f"设备：{'cuda' if torch.cuda.is_available() else 'cpu'}")
    print(f"基础模型：{MODEL_ID}")

    # 1. 加载分词器与数据集
    tokenizer = AutoTokenizer.from_pretrained(MODEL_ID)
    if tokenizer.pad_token_id is None:
        tokenizer.pad_token = tokenizer.eos_token

    dataset = load_dataset("json", data_files=str(dataset_path), split="train")
    tokenized_dataset = dataset.map(
        lambda example: tokenize_example(example, tokenizer),
        remove_columns=dataset.column_names,
        desc="处理数据集",
    )
    print(f"训练样本数：{len(tokenized_dataset)}")

    # 2. 加载基础模型，先记录微调前的表现作为对照
    model = AutoModelForCausalLM.from_pretrained(
        MODEL_ID,
        torch_dtype=dtype,
        low_cpu_mem_usage=True,
    )

    compare_questions = list(EXPECTED_ANSWERS.keys()) + [
        "深度学习是什么？",
        "介绍一下深度学习",
    ]
    base_answers = evaluate(
        model, tokenizer, compare_questions, "微调前（基础模型）"
    )

    # 3. 注入 LoRA，只训练低秩矩阵
    model.config.use_cache = False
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

    # 4. 训练：样本很少，靠多轮 epoch 记住三种回答
    training_args = TrainingArguments(
        output_dir=str(OUTPUT_DIR),
        per_device_train_batch_size=1,
        gradient_accumulation_steps=4,
        num_train_epochs=40,
        learning_rate=3e-4,
        lr_scheduler_type="constant_with_warmup",
        warmup_steps=10,
        logging_steps=5,
        save_strategy="no",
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
            padding=True,
            label_pad_token_id=-100,
        ),
    )
    trainer.train()

    # 5. 微调后验证：既覆盖训练问法，也覆盖没见过的同义问法
    model.eval()
    model.config.use_cache = True
    lora_answers = evaluate(model, tokenizer, compare_questions, "微调后（LoRA）")

    print("\n===== 对照结果 =====")
    matched = 0
    for question in EXPECTED_ANSWERS:
        expected = EXPECTED_ANSWERS[question]
        correct = lora_answers[question] == expected
        matched += int(correct)
        print(f"[{'通过' if correct else '不符合'}] {question} -> {lora_answers[question]}")
    print(f"精确匹配：{matched}/{len(EXPECTED_ANSWERS)}")

    # 6. 保存 LoRA 权重与分词器
    final_dir = OUTPUT_DIR / "final"
    trainer.save_model(str(final_dir))
    tokenizer.save_pretrained(final_dir)
    print(f"\nLoRA 权重已保存：{final_dir}")


if __name__ == "__main__":
    main()
