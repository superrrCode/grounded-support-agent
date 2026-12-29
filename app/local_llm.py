"""A small local model for offline evaluation of the LLM-written answer path.

Not used by the API. It exists so the grounding check can be measured against a real
generator without an API key: Qwen2.5-1.5B-Instruct runs on a laptop CPU in bfloat16, and a weak
model is a fair stress test for a check that is meant to catch unsupported answers.

    pip install torch --index-url https://download.pytorch.org/whl/cpu && pip install transformers
"""
from .llm import SYSTEM

MODEL = "Qwen/Qwen2.5-1.5B-Instruct"
CITE = " Cite the passage you used as [1] or [2]."


def local_llm(model_name: str = MODEL, max_new_tokens: int = 80):
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer

    tok = AutoTokenizer.from_pretrained(model_name)
    model = AutoModelForCausalLM.from_pretrained(model_name, dtype=torch.bfloat16)
    model.eval()

    def answer(question: str, passages: str) -> str:
        messages = [{"role": "system", "content": SYSTEM + CITE},
                    {"role": "user", "content": f"Passages:\n{passages}\n\nCustomer: {question}"}]
        ids = tok.apply_chat_template(messages, add_generation_prompt=True, return_tensors="pt")
        if not isinstance(ids, torch.Tensor):
            ids = ids["input_ids"]
        with torch.no_grad():
            out = model.generate(ids, max_new_tokens=max_new_tokens, do_sample=False)
        new = out[0][ids.shape[1]:]
        answer.usage += ids.shape[1] + len(new)
        return tok.decode(new, skip_special_tokens=True).strip()

    answer.usage = 0
    answer.model = model_name
    return answer
