"""Huấn luyện LoRA cho Qwen3-1.7B trên Colab (GPU T4 miễn phí) rồi xuất GGUF Q4_K_M cho Ollama.

Chạy trên Colab, không chạy ở máy. Cần train.jsonl và valid.jsonl (từ finetune.build) trong /content.
Mỗi khối `# %%` là một ô của notebook. Kết quả nằm trong /content/out/. Với Colab CLI:

    colab new -s lrva --gpu T4
    colab upload -s lrva data/finetune/train.jsonl /content/train.jsonl    # valid.jsonl tương tự
    colab exec -s lrva --timeout 0 -f finetune/colab.py
    colab download -s lrva /content/out/qwen3-1.7b-luat.gguf models/qwen3-1.7b-luat/qwen3-1.7b-luat.gguf
    colab stop -s lrva

Modelfile cho Ollama lấy từ `ollama show qwen3:1.7b --modelfile`, chỉ đổi dòng FROM, để giữ nguyên template.
"""

# %% Chuẩn bị
import json
import os
import subprocess
import sys
import tarfile
import urllib.request
from pathlib import Path

BASE = "Qwen/Qwen3-1.7B"
LLAMA = "b13743"  # bản llama.cpp dùng để đổi sang GGUF
HOME, OUT = Path("/content"), Path("/content/out")
OUT.mkdir(exist_ok=True)


def sh(*cmd: str) -> None:
    subprocess.run(cmd, check=True)


sh(sys.executable, "-m", "pip", "install", "-q", "peft", "accelerate", "sentencepiece")

# %% Dữ liệu
import torch  # noqa: E402
from transformers import AutoModelForCausalLM, AutoTokenizer, Trainer, TrainingArguments  # noqa: E402

tokenizer = AutoTokenizer.from_pretrained(BASE)


def prompt(messages: list[dict]) -> str:
    """Đúng chuỗi mà template của `qwen3:1.7b` trong Ollama tạo ra khi tắt suy nghĩ, kể cả dòng trống sau "system"."""
    system, user = (m["content"] for m in messages[:2])
    return (f"<|im_start|>system\n\n{system}<|im_end|>\n<|im_start|>user\n{user} /no_think<|im_end|>\n"
            "<|im_start|>assistant\n<think>\n\n</think>\n\n")


def encode(row: dict) -> dict:
    """Chỉ tính lỗi trên câu trả lời, không trên tài liệu và câu hỏi."""
    head = tokenizer(prompt(row["messages"]), add_special_tokens=False)["input_ids"]
    tail = tokenizer(row["messages"][2]["content"] + "<|im_end|>", add_special_tokens=False)["input_ids"]
    return {"input_ids": head + tail, "labels": [-100] * len(head) + tail}


def load(name: str) -> list[dict]:
    return [encode(json.loads(x)) for x in (HOME / f"{name}.jsonl").read_text(encoding="utf-8").splitlines()]


def collate(rows: list[dict]) -> dict:
    width = max(len(r["input_ids"]) for r in rows)
    pad = [width - len(r["input_ids"]) for r in rows]
    return {"input_ids": torch.tensor([r["input_ids"] + [tokenizer.pad_token_id] * n
                                       for r, n in zip(rows, pad, strict=True)]),
            "attention_mask": torch.tensor([[1] * len(r["input_ids"]) + [0] * n
                                            for r, n in zip(rows, pad, strict=True)]),
            "labels": torch.tensor([r["labels"] + [-100] * n for r, n in zip(rows, pad, strict=True)])}


train, valid = load("train"), load("valid")
print(len(train), len(valid), "dài nhất", max(len(r["input_ids"]) for r in train + valid), "token")

# %% Huấn luyện
from peft import LoraConfig, PeftModel, get_peft_model  # noqa: E402

model = AutoModelForCausalLM.from_pretrained(BASE, dtype=torch.float16, device_map={"": 0})
model.config.use_cache = False
model.enable_input_require_grads()
model = get_peft_model(model, LoraConfig(
    r=16, lora_alpha=32, lora_dropout=0.05, task_type="CAUSAL_LM",
    target_modules=["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"]))
model.print_trainable_parameters()

trainer = Trainer(
    model=model, train_dataset=train, eval_dataset=valid, data_collator=collate,
    args=TrainingArguments(
        output_dir=str(HOME / "chang"), num_train_epochs=1, learning_rate=2e-4, lr_scheduler_type="cosine",
        per_device_train_batch_size=2, per_device_eval_batch_size=2, gradient_accumulation_steps=8, warmup_steps=10,
        weight_decay=0.01, fp16=True, gradient_checkpointing=True, eval_strategy="epoch", save_strategy="epoch",
        load_best_model_at_end=True, metric_for_best_model="eval_loss", logging_steps=10, seed=3407,
        remove_unused_columns=False, report_to="none"))
print("trước khi huấn luyện:", trainer.evaluate())
trainer.train()
trainer.save_model(str(OUT / "lora"))
(OUT / "nhat_ky.json").write_text(json.dumps(trainer.state.log_history, indent=1), encoding="utf-8")
print("XONG HUẤN LUYỆN", trainer.state.best_metric)

# %% Gộp LoRA và lượng tử hóa
del trainer, model
torch.cuda.empty_cache()
merged = PeftModel.from_pretrained(AutoModelForCausalLM.from_pretrained(BASE, dtype=torch.float16),
                                   str(OUT / "lora")).merge_and_unload()
merged.save_pretrained(str(HOME / "gop"))
tokenizer.save_pretrained(str(HOME / "gop"))
del merged

name = f"llama-{LLAMA}-bin-ubuntu-x64.tar.gz"
urllib.request.urlretrieve(f"https://github.com/ggml-org/llama.cpp/releases/download/{LLAMA}/{name}", HOME / name)
with tarfile.open(HOME / name) as f:
    f.extractall(HOME / "llama", filter="data")
quantize = next((HOME / "llama").rglob("llama-quantize"))
quantize.chmod(0o755)
os.environ["LD_LIBRARY_PATH"] = str(quantize.parent)
sh("git", "clone", "-q", "--depth", "1", "--branch", LLAMA,
   "https://github.com/ggml-org/llama.cpp", str(HOME / "llama.cpp"))
os.environ["PYTHONPATH"] = str(HOME / "llama.cpp" / "gguf-py")
sh(sys.executable, str(HOME / "llama.cpp" / "convert_hf_to_gguf.py"), str(HOME / "gop"), "--outtype", "f16",
   "--outfile", str(HOME / "f16.gguf"))
sh(str(quantize), str(HOME / "f16.gguf"), str(OUT / "qwen3-1.7b-luat.gguf"), "Q4_K_M")
sh("sha256sum", str(OUT / "qwen3-1.7b-luat.gguf"))
sh("ls", "-la", str(OUT))
print("XONG TẤT CẢ")
