"""A stand-in for llama-server, llama-bench and OpenVINO's own server, used only by test_bench.py.

It loads no model and calculates nothing. It answers in the formats of build 13683, remembers prompts like a real
prompt cache, and misbehaves on purpose when the variable LLAMA_FAKE names a fault.
"""
import itertools
import json
import math
import os
import re
import socket
import struct
import sys
import threading
import time
import zlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

FAULT = os.environ.get("LLAMA_FAKE", "")
FAULT_ON = os.environ.get("LLAMA_FAKE_ON", "")  # the faults "loop", "silent", "pause" and "muse" only strike prompts with this text
DRAFTS = "--spec-type" in sys.argv or "--draft_model_path" in sys.argv
ROUND = int(os.environ.get("LLAMA_FAKE_ROUND", 2)) if DRAFTS else 1  # with drafting, tokens come in groups
SPEED = float(os.environ.get("LLAMA_FAKE_TPS", 500))  # tokens per second when writing; reading is ten times faster
PASS_MS = float(os.environ.get("LLAMA_FAKE_PASS_MS", 0))  # by its log, the weights are on the GPU, and a pass of 4 tokens takes so long
ANSWERS = {  # part of a quality question: a correct answer
    "17 * 23": "430", "240 km at 80": "The average speed is **70 km/h**.", "100 days after": "It is 2024-06-06.",
    "What does this print": "[5, 7, 3, 4, 30]",
    "is_balanced": "```python\ndef is_balanced(s):\n    stack = []\n    for c in s:\n        if c in '([{':\n"
                   "            stack.append(c)\n        elif c in ')]}':\n            if not stack or stack.pop() + c "
                   "not in ('()', '[]', '{}'):\n                return False\n    return not stack\n```",
    "merge_intervals(x)": "```python\ndef merge_intervals(x):\n    out = []\n    for a, b in sorted(x):\n"
                          "        if out and a <= out[-1][1]:\n            out[-1][1] = max(out[-1][1], b)\n"
                          "        else:\n            out.append([a, b])\n    return out\n```",
    "binary search": "```python\ndef find(a, x):\n    lo, hi = 0, len(a)\n    while lo < hi:\n        m = (lo + hi) // 2\n"
                     "        if a[m] == x:\n            return m\n        if a[m] < x:\n            lo = m + 1\n"
                     "        else:\n            hi = m\n    return -1\n```",
    "Priya": '{"name": "Priya", "qty": 5, "total": 28.0}', "Sort by length": "fig, kiwi, pear, apple, banana",
    "HARBOUR MUSEUM": "The code is 7Q4-MANGO-58."}
if "LLAMA_FAKE_ANSWERS" in os.environ:  # a JSON file with answers to other questions, which come first
    ANSWERS = {**json.loads(Path(os.environ["LLAMA_FAKE_ANSWERS"]).read_text(encoding="utf-8")), **ANSWERS}


def arg(flag, default=None):
    return sys.argv[sys.argv.index(flag) + 1] if flag in sys.argv else default


def log(line):
    print(line, file=sys.stderr, flush=True)


def stamp(ms):
    """A time as in the log of llama-server: minutes, seconds, milliseconds and microseconds."""
    us = round(ms * 1000)
    return f"{us // 60_000_000}.{us // 1_000_000 % 60:02}.{us // 1000 % 1000:03}.{us % 1000:03}"


def tokens(text):
    return re.findall(r"\s*\w+|\s*[^\w\s]", text)


def token_id(text):
    """The same number for the same word, like in a real vocabulary. 0 ends an answer."""
    return zlib.crc32(text.encode()) % 100000 + 1


def template(messages, thinking):
    text = "".join(f"<|im_start|>{m['role']}\n{m['content']}<|im_end|>\n" for m in messages)
    return text + "<|im_start|>assistant\n" + ("<think>\n" if thinking else "<think>\n\n</think>\n\n") + "x" * (FAULT == "template")


class Handler(BaseHTTPRequestHandler):
    memory = {}  # slot: tokens it still knows
    free = list(range(int(arg("-np", 1))))
    lock = threading.Condition()

    def log_message(self, *_):
        pass

    def reply(self, data, status=200):
        body = json.dumps(data).encode()
        self.send_response(status)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def event(self, data):
        self.wfile.write(f"data: {json.dumps(data) if data != '[DONE]' else data}\n\n".encode())
        self.wfile.flush()

    def do_GET(self):
        self.reply({"status": "ok"})

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        think = body.get("chat_template_kwargs", {}).get("enable_thinking", arg("--reasoning") != "off")
        if self.path == "/tokenize":
            return self.reply({"tokens": [token_id(t) for t in tokens(body["content"])]})
        if body.get("n_probs"):
            return self.reply(self.likeliest(body["prompt"]))
        if self.path == "/apply-template":
            return self.reply({"prompt": template(body["messages"], think)})
        if self.path.startswith("/slots/0"):
            file = Path(arg("--slot-save-path"), body["filename"])
            if self.path.endswith("save"):
                file.write_text(json.dumps(self.memory[0]), encoding="utf-8")
            else:
                self.memory[0] = json.loads(file.read_text(encoding="utf-8"))
            return self.reply({})
        chat = self.path == "/v1/chat/completions"
        prompt = template(body["messages"], think) if chat else body["prompt"]
        with self.lock:
            while not self.free:
                self.lock.wait()
            slot = self.free.pop(0)
        try:
            self.answer(slot, prompt, body, chat, think and chat)
        finally:
            with self.lock:
                self.free.append(slot)
                self.lock.notify()

    @staticmethod
    def text(prompt):
        text = next((a for q, a in ANSWERS.items() if q in prompt), " ".join(f"w{i}" for i in range(40)))
        if FAULT == "wrong-answer" and text == "430":
            text = "431"
        # Another setup that goes over to another word in the middle, as drafting can do. "stops": it ends the answer there.
        return text.replace(" w20 ", " other " if FAULT == "other-word" else " w20 ").split(" w20" if FAULT == "stops" else "\0")[0]

    def likeliest(self, prompt):
        """The next word after a started answer has 41%, "other" 40.5%, the end 10%."""
        start, *ids = prompt
        rest = [t for t in tokens(self.text(start))][len(ids):]
        found = [(rest[0], 0.41), (" other", 0.405), ("", 0.1)] if rest else [("", 0.9), (" other", 0.05)]
        return {"completion_probabilities": [{"top_logprobs": [
            {"id": token_id(t) if t else 0, "token": t, "logprob": math.log(p)} for t, p in found]}]}

    def answer(self, slot, prompt, body, chat, think):
        self.send_response(200)
        self.end_headers()
        read, limit = tokens(prompt), body.get("max_tokens") or body["n_predict"]
        known, cached = self.memory.get(slot, []), 0
        if body["cache_prompt"] and "--no-cache-prompt" not in sys.argv:
            while cached < min(len(known), len(read) - 1) and known[cached] == read[cached]:
                cached += 1
        cached = 5 if FAULT == "cache" else cached
        t0 = time.perf_counter()
        time.sleep((len(read) - cached) / SPEED / 10)
        t1 = time.perf_counter()
        text = self.text(prompt)
        stuck = FAULT in ("loop", "silent", "pause", "muse") and FAULT_ON in prompt
        if not chat and prompt.endswith("<think>\n"):  # here, the thoughts are normal text that ends with a mark. "muse": they never end
            thoughts = [f" t{i}" for i in range(10000 if stuck and FAULT == "muse" else 40)]
            written = [(t, False) for t in [*thoughts, "</think>", "\n\n", *tokens(text)]]  # usually 41 of thinking and 41 of the answer
        else:
            thoughts = tokens(" ".join(f"t{i}" for i in range(int(arg("--reasoning-budget", 40))))) if think else []
            written = [*[(t, True) for t in thoughts], *[(t, False) for t in tokens(text)]]
        stop, written = "limit" if len(written) > limit else "eos", written[:limit]
        if stuck and FAULT == "loop":
            written = itertools.chain(written, itertools.repeat((" again", False)))
        for i, (t, thought) in enumerate(written):
            if FAULT == "die" and i == 3:  # the connection is lost first. The real engine needs a moment to end, because it frees its memory
                self.connection.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("hh", 1, 0))
                socket.close(self.connection.detach())
                time.sleep(0.5)
                os._exit(3)
            if stuck and FAULT == "silent" and i == 3:
                time.sleep(600)
            if stuck and FAULT == "pause" and i == 20:
                time.sleep(1.5)
                t1 += 1.5
            due = -(-i // ROUND) * ROUND  # the first token comes from reading the prompt, then whole rounds
            time.sleep(max(0, t1 + due / SPEED - time.perf_counter()))
            self.event({"choices": [{"delta": {"reasoning_content" if thought else "content": t}}]} if chat
                       else {"index": 0, "content": t, "tokens": [token_id(t)], "stop": False, "id_slot": -1, "tokens_predicted": i + 1,
                             "tokens_evaluated": len(read)})
        t2 = time.perf_counter()
        self.memory[slot] = read + [t for t, _ in written]
        n, new = len(written), len(read) - cached
        timings = {"cache_n": cached, "prompt_n": new, "prompt_ms": (t1 - t0) * 1e3, "prompt_per_second": new / (t1 - t0),
                   "predicted_n": n, "predicted_ms": (t2 - t1) * 1e3, "predicted_per_second": (n - 1) / (t2 - t1)}
        if "--spec-type" in sys.argv and n > 1 and FAULT != "no-guesses":  # the first token comes from reading the prompt
            timings.update(draft_n=n, draft_n_accepted=n // 2)
        if chat:  # the reason and the timings in separate messages, the less convenient of the two possible forms
            self.event({"choices": [{"delta": {}, "finish_reason": "length" if stop == "limit" else "stop"}]})
            self.event({"choices": [], "timings": timings})
            self.event("[DONE]")
        else:
            self.event({"content": "", "stop": True, "id_slot": slot, "stop_type": stop, "timings": timings, "prompt": f"secret copy: {prompt}"})
        head, end = f"I slot print_timing: id  {slot} | task {id(body)} |", "0.01.000.000"
        if PASS_MS:
            end = stamp(59500 + timings["predicted_ms"] + PASS_MS)
            log(f"{stamp(59000)} {head} processing task, is_child = 0\n{stamp(59500)} {head} created context checkpoint 1 of 32 (pos_min = 32)")
        for name, ms, count, tps in (("prompt eval", timings["prompt_ms"], new, timings["prompt_per_second"]),
                                     ("       eval", timings["predicted_ms"], n, timings["predicted_per_second"])):
            tps *= 1.1 if FAULT == "speed" else 1
            log(f"{end} {head} {name} time = {ms:10.2f} ms / {count:5d} tokens "
                f"({ms / count:8.2f} ms per token, {tps:8.2f} tokens per second)")


class OpenVino(Handler):
    """OpenVINO's own server, as far as the harness uses it. It keeps the text of the last two tokens back, ends with token counts
    instead of times, and only its log says how many guesses were accepted."""
    asked = 0

    def do_GET(self):
        OpenVino.asked += 1  # at first the model is still loading
        self.reply({arg("--model_name"): {"model_version_status": [{"version": "1", "state": "AVAILABLE" if self.asked > 2 else "LOADING"}]}})

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        prompt = template(body["messages"], body["chat_template_kwargs"]["enable_thinking"])
        log(f"guesses asked for: {body.get('num_assistant_tokens')}")

        def piece(text, stop=None):
            self.event({"choices": [{"index": 0, "logprobs": None, "delta": {"content": text} if text else {}, "finish_reason": stop}],
                        "model": body["model"], "object": "chat.completion.chunk", "usage": None})
        self.send_response(200)
        self.end_headers()
        read, written = tokens(prompt), tokens(self.text(prompt))
        stop, written = "length" if len(written) > body["max_tokens"] else "stop", written[:body["max_tokens"]]
        time.sleep(len(read) / SPEED / 10)
        t0, sent = time.perf_counter(), 0
        for n in range(1, len(written) + 1):  # so many tokens are written
            due = -(-(n - 1) // ROUND) * ROUND  # the first one comes from reading the prompt, then whole rounds
            time.sleep(max(0, t0 + due / SPEED - time.perf_counter()))
            free = n if n == len(written) else max(sent, n - 2)
            for text in written[sent:free]:
                piece(text)
            sent = free
        if DRAFTS and FAULT != "no-guesses":
            n = len(written)
            log(f"Generated tokens by draft model: {n}\nAccepted token rate, %: {100 * (n // 2) / n:.4f}")
        piece("", stop)
        self.event({"choices": [], "model": body["model"], "object": "chat.completion.chunk", "usage": {
            "prompt_tokens": len(read), "completion_tokens": len(written), "total_tokens": len(read) + len(written),
            "prompt_tokens_details": {"cached_tokens": 5 if FAULT == "cache" else 0}}})
        self.event("[DONE]")


def name_switches():
    """Our own build does so, unless its file does not contain the change."""
    for k, v in os.environ.items():
        if k.startswith("GGML_VK_") and FAULT != "old-file":
            log(f"ggml_vulkan: {k}={v}")
        if k == "GGML_VK_MMVQ_SHARED_FROM" and v != "0" and FAULT not in ("old-file", "refused"):  # "refused": the device cannot run this program
            for kind in ("q4_0", "q4_K", "q5_K", "q6_K"):
                log(f"ggml_vulkan: shared inputs in use for {kind}: 32 threads per group, first with 8 tokens")
        if k.startswith("LLAMA_WORD_TABLE") and v != "0" and FAULT != "old-file":
            log(f"llama_word_table: in use ({k}={v})")


def server():
    name_switches()
    if "--no-such-flag" in sys.argv:
        log("error: invalid argument: --no-such-flag")
        sys.exit(1)
    openvino = "--rest_port" in sys.argv
    if openvino:
        log("Model: VLM vision embeddings model\n  KV_CACHE_PRECISION: i8\nModel: LLM with Paged Attention\n  NETWORK_NAME: Model24\n"
            f"  KV_CACHE_PRECISION: {arg('--kv_cache_precision', 'u4')}")
    else:
        log("0.00.796.324 I load_tensors: loading model tensors, this can take a while... (load_mode = none)\n"
            "0.01.264.324 I load_tensors: offloading output layer to GPU\n"
            "load_tensors:   CPU_Mapped model buffer size =   100.00 MiB\n"
            + "load_tensors:      Vulkan0 model buffer size =  5097.00 MiB\n" * bool(PASS_MS) +
            "llama_kv_cache: size =  128.00 MiB (  4096 cells,   8 layers,  1/1 seqs), K (f16):   64.00 MiB, V (f16):   64.00 MiB")
    ThreadingHTTPServer.allow_reuse_address = False
    port = int(arg("--rest_port" if openvino else "--port"))
    ThreadingHTTPServer(("127.0.0.1", port), OpenVino if openvino else Handler).serve_forever()


def bench():
    name_switches()
    several = {f: [int(x) for x in arg(f, "0").split(",")] for f in ("-p", "-n", "-d")}
    rows = []
    for depth in several["-d"]:
        for p, n in [(p, 0) for p in several["-p"] if p] + [(0, n) for n in several["-n"] if n]:
            took = []
            for _ in range(int(arg("-r"))):
                t0 = time.perf_counter_ns()
                time.sleep((p / 10 + n) / SPEED)
                took.append(time.perf_counter_ns() - t0)
            speeds = [(p + n) / (ns / 1e9) for ns in took]
            rows.append(json.dumps({"build_number": 13683, "n_prompt": p, "n_gen": n, "n_depth": depth, "stddev_ts": 0,
                                    "avg_ts": sum(speeds) / len(speeds) * (1.1 if FAULT == "speed" else 1), "samples_ns": took}))
            if FAULT != "late":
                print(rows.pop(), flush=True)
    print("\n".join(rows))


bench() if "jsonl" in sys.argv else server()
