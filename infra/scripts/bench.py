# /// script
# requires-python = ">=3.12,<3.13"
# dependencies = ["httpx>=0.29"]
# ///
"""make bench (R8): đo baseline VRAM và token/giây của llm-local, ghi báo cáo .json và .md.

Thủ tục: tắt app khác dùng GPU, `make up`, chờ healthy, rồi `make bench`. Commit báo cáo.
Biến môi trường: LLM_HOST_URL, EMBEDDER_HOST_URL, VRAM_LIMIT_MIB, BENCH_SKIP_EMBED=1.
"""

import hashlib
import json
import os
import statistics
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import httpx
from envfile import load_dotenv
from vram_probe import VramProbe, gpu_info, read_vram_mib

load_dotenv()

ROOT = Path(__file__).resolve().parents[2]
REPORTS_DIR = ROOT / "backend" / "evals" / "reports"
LLM_URL = os.environ.get("LLM_HOST_URL", "http://127.0.0.1:8000").rstrip("/")
EMBEDDER_URL = os.environ.get("EMBEDDER_HOST_URL", "http://127.0.0.1:8001").rstrip("/")
VRAM_LIMIT_MIB = int(os.environ.get("VRAM_LIMIT_MIB", "3891"))
SKIP_EMBED = os.environ.get("BENCH_SKIP_EMBED") == "1"
TZ = ZoneInfo("Asia/Ho_Chi_Minh")

TARGETS = [512, 2048, 7000]
MAX_TOKENS = 256
WARMUP_RUNS = 1
MEASURED_RUNS = 5
TOKEN_TOLERANCE = 0.05  # ±5% so với mục tiêu (R8.1)
GEN_SPREAD_LIMIT = 0.15  # (max - min) / median của tốc độ sinh, kiểm tra độ ổn định
EMBED_BATCH = 32
EMBED_PASSAGE_TOKENS = 450
EMBED_RUNS = 3

PREFIX = "Đọc tài liệu kỹ thuật dưới đây rồi viết một bản tóm tắt chi tiết.\n\n"
# Đoạn văn cố định, lặp lại rồi cắt cho đủ số token mục tiêu.
BASE_TEXT = (
    "Kubernetes là hệ thống điều phối container mã nguồn mở. Đơn vị nhỏ nhất là Pod, gồm một hoặc "
    "nhiều container dùng chung mạng và ổ đĩa. Deployment quản lý số bản sao của Pod và cập nhật "
    "cuốn chiếu khi đổi image. Service cấp một địa chỉ ổn định cho một nhóm Pod và cân bằng tải "
    "giữa chúng. The scheduler places each Pod on a node that satisfies its resource requests, "
    "while the kubelet on that node starts the containers and reports their status back to the "
    "API server. ConfigMap và Secret tách cấu hình khỏi image, còn PersistentVolume giữ dữ liệu "
    "khi Pod bị xóa. Horizontal Pod Autoscaler tăng giảm số bản sao theo CPU hoặc chỉ số tùy "
    "chỉnh. Network policies restrict which Pods may talk to each other, and RBAC limits what "
    "each service account may do inside the cluster.\n"
)


class Llm:
    def __init__(self, client: httpx.Client) -> None:
        self.client = client

    def post(self, path: str, payload: dict[str, Any]) -> dict[str, Any]:
        resp = self.client.post(f"{LLM_URL}{path}", json=payload)
        resp.raise_for_status()
        return resp.json()

    def tokenize(self, text: str) -> list[int]:
        return self.post("/tokenize", {"content": text, "add_special": False})["tokens"]

    def detokenize(self, tokens: list[int]) -> str:
        return self.post("/detokenize", {"tokens": tokens})["content"]

    def text_of_tokens(self, n: int) -> str:
        """Văn bản dài khoảng n token, dựng bằng cách lặp BASE_TEXT rồi cắt qua /tokenize."""
        if n <= 0:
            return ""
        base = self.tokenize(BASE_TEXT)
        tokens = (base * (n // len(base) + 1))[:n]
        return self.detokenize(tokens)

    def chat(self, content: str, max_tokens: int) -> dict[str, Any]:
        return self.post(
            "/v1/chat/completions",
            {
                "messages": [{"role": "user", "content": content}],
                "max_tokens": max_tokens,
                "temperature": 0,
                "cache_prompt": False,  # đo đúng tốc độ đọc prompt (R8.3)
                "ignore_eos": True,  # luôn sinh đủ max_tokens để các lần đo so được với nhau
                "chat_template_kwargs": {"enable_thinking": False},
            },
        )


def summarize(values: list[float]) -> dict[str, Any]:
    return {
        "median": round(statistics.median(values), 2),
        "min": round(min(values), 2),
        "max": round(max(values), 2),
        "values": [round(v, 2) for v in values],
    }


def has_thinking(message: dict[str, Any]) -> bool:
    return "<think>" in (message.get("content") or "") or bool(message.get("reasoning_content"))


def bench_level(llm: Llm, target: int, overhead: int) -> dict[str, Any]:
    content = PREFIX + llm.text_of_tokens(target - overhead)
    runs: list[dict[str, Any]] = []
    for i in range(WARMUP_RUNS + MEASURED_RUNS):
        data = llm.chat(content, MAX_TOKENS)
        if i < WARMUP_RUNS:
            continue
        timings = data["timings"]
        runs.append(
            {
                "prompt_tokens": data["usage"]["prompt_tokens"],
                "completion_tokens": data["usage"]["completion_tokens"],
                "prompt_tps": timings["prompt_per_second"],
                "gen_tps": timings["predicted_per_second"],
                "thinking": has_thinking(data["choices"][0]["message"]),
            }
        )
    prompt_tokens = runs[0]["prompt_tokens"]
    gen = summarize([r["gen_tps"] for r in runs])
    spread = (gen["max"] - gen["min"]) / gen["median"] if gen["median"] else 0.0
    return {
        "target_tokens": target,
        "prompt_tokens": prompt_tokens,
        "token_error_pct": round(100 * (prompt_tokens - target) / target, 2),
        "token_count_ok": abs(prompt_tokens - target) <= TOKEN_TOLERANCE * target,
        "completion_tokens": [r["completion_tokens"] for r in runs],
        "runs": len(runs),
        "prompt_tps": summarize([r["prompt_tps"] for r in runs]),
        "gen_tps": gen,
        "gen_spread_pct": round(100 * spread, 1),
        "gen_stable": spread <= GEN_SPREAD_LIMIT,
        "thinking_found": any(r["thinking"] for r in runs),
    }


def bench_embedder(client: httpx.Client, llm: Llm) -> dict[str, Any]:
    # Đoạn khoảng 450 token, đếm bằng tokenizer của LLM (cùng họ Qwen, xấp xỉ).
    passage = llm.text_of_tokens(EMBED_PASSAGE_TOKENS)
    texts = [f"[{i}] {passage}" for i in range(EMBED_BATCH)]

    def embed(batch: list[str]) -> None:
        resp = client.post(f"{EMBEDDER_URL}/embed", json={"texts": batch, "kind": "document"})
        resp.raise_for_status()

    embed(texts[:4])  # khởi động
    rates = []
    for _ in range(EMBED_RUNS):
        t0 = time.perf_counter()
        embed(texts)
        rates.append(EMBED_BATCH / (time.perf_counter() - t0))
    return {
        "batch": EMBED_BATCH,
        "passage_tokens_approx": EMBED_PASSAGE_TOKENS,
        "runs": EMBED_RUNS,
        "threads": os.environ.get("EMBED_THREADS"),
        "passages_per_second": summarize(rates),
    }


def run(cmd: list[str]) -> str:
    return subprocess.run(cmd, cwd=ROOT, check=True, capture_output=True, text=True).stdout.strip()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while chunk := f.read(16 * 1024 * 1024):
            h.update(chunk)
    return h.hexdigest()


def collect_metadata(client: httpx.Client) -> dict[str, Any]:
    config = json.loads(run(["docker", "compose", "config", "--format", "json"]))
    llm_svc = config["services"]["llm-local"]
    flags: list[str] = llm_svc["command"]
    model_path = flags[flags.index("-m") + 1]
    model_file = model_path.removeprefix("/models/")

    container = run(["docker", "compose", "ps", "-q", "llm-local"])
    image_id = run(["docker", "inspect", "--format", "{{.Image}}", container])
    repo_digests = json.loads(
        run(["docker", "image", "inspect", "--format", "{{json .RepoDigests}}", image_id])
    )

    props = client.get(f"{LLM_URL}/props").json()
    gpu = gpu_info()
    print(f"Tính SHA256 của {model_file} ...")
    return {
        "git": {
            "commit": run(["git", "rev-parse", "HEAD"]),
            "dirty": bool(run(["git", "status", "--porcelain"])),
        },
        "model": {
            "file": model_file,
            "sha256": sha256_file(ROOT / "models" / model_file),
            "repo": os.environ.get("LLM_MODEL_REPO"),
            "revision": os.environ.get("LLM_MODEL_REVISION"),
        },
        "llm_image": {"ref": llm_svc["image"], "image_id": image_id, "repo_digests": repo_digests},
        "server": {"flags": flags, "build_info": props.get("build_info")},
        "gpu": {"name": gpu.name, "driver": gpu.driver, "total_mib": gpu.total_mib},
    }


def render_markdown(r: dict[str, Any]) -> str:
    v, ok = r["vram"], r["checks"]
    lines = [
        f"# Baseline LLM — {r['date']}",
        "",
        f"Sinh bởi `make bench` (infra/scripts/bench.py) lúc {r['timestamp']}. "
        "File này render từ file `.json` cùng tên.",
        "",
        "## Kết luận",
        "",
        f"- **VRAM đỉnh: {v['peak_mib']} MiB / ngưỡng {v['limit_mib']} MiB → "
        f"{'ĐẠT' if v['pass'] else 'KHÔNG ĐẠT'}** (lúc rảnh {v['idle_mib']} MiB, "
        f"{v['samples']} mẫu, mỗi ~100 ms).",
        f"- Số token prompt trong ±5% mục tiêu: {'có' if ok['token_count_ok'] else 'KHÔNG'}.",
        f"- Output không chứa thinking: {'đúng' if ok['no_thinking'] else 'SAI'}.",
        f"- Tốc độ sinh ổn định (lệch ≤ 15% median): {'có' if ok['gen_stable'] else 'KHÔNG'}.",
        "",
        "## Tốc độ llm-local",
        "",
        f"Mỗi mức: {WARMUP_RUNS} lần khởi động + {MEASURED_RUNS} lần đo, sinh {MAX_TOKENS} token, "
        "`temperature 0`, `cache_prompt false`, tắt thinking. "
        "Số đo lấy từ `timings` của llama-server.",
        "",
        "| Prompt mục tiêu | Prompt thật | Đọc prompt tok/s, median [min–max] "
        "| Sinh token tok/s, median [min–max] | Lệch sinh | Số lần |",
        "|---|---|---|---|---|---|",
    ]
    for lv in r["llm"]["levels"]:
        p, g = lv["prompt_tps"], lv["gen_tps"]
        lines.append(
            f"| ~{lv['target_tokens']} | {lv['prompt_tokens']} ({lv['token_error_pct']:+}%) "
            f"| {p['median']} [{p['min']}–{p['max']}] | {g['median']} [{g['min']}–{g['max']}] "
            f"| {lv['gen_spread_pct']}% | {lv['runs']} |"
        )
    lines += ["", "## Embedder (CPU)", ""]
    emb = r.get("embedder")
    if emb is None:
        lines.append("Không đo (BENCH_SKIP_EMBED=1 hoặc embedder không trả lời).")
    else:
        e = emb["passages_per_second"]
        lines.append(
            f"Lô {emb['batch']} đoạn, mỗi đoạn ~{emb['passage_tokens_approx']} token, "
            f"`EMBED_THREADS={emb['threads']}`, {emb['runs']} lần: "
            f"**{e['median']} đoạn/giây** [{e['min']}–{e['max']}]."
        )
    m, img, srv, gpu, git = r["model"], r["llm_image"], r["server"], r["gpu"], r["git"]
    lines += [
        "",
        "## Môi trường",
        "",
        "| Mục | Giá trị |",
        "|---|---|",
        f"| Commit | `{git['commit']}`{' (có thay đổi chưa commit)' if git['dirty'] else ''} |",
        f"| Model | `{m['file']}` ({m['repo']}@{(m['revision'] or '')[:12]}) |",
        f"| SHA256 model | `{m['sha256']}` |",
        f"| Image llama.cpp | `{img['ref']}` |",
        f"| RepoDigests | {', '.join(f'`{d}`' for d in img['repo_digests'])} |",
        f"| Build llama-server | {srv['build_info']} |",
        f"| Cờ server | `{' '.join(srv['flags'])}` |",
        f"| GPU | {gpu['name']}, {gpu['total_mib']} MiB, driver {gpu['driver']} |",
        "",
    ]
    return "\n".join(lines)


def main() -> int:
    with httpx.Client(timeout=httpx.Timeout(600.0, connect=5.0)) as client:
        try:
            client.get(f"{LLM_URL}/health").raise_for_status()
        except httpx.HTTPError as exc:
            print(f"✗ llm-local chưa sẵn sàng ở {LLM_URL}: {exc}. Chạy make up trước.")
            return 1

        llm = Llm(client)
        meta = collect_metadata(client)
        idle = read_vram_mib()
        print(f"VRAM lúc rảnh: {idle} MiB")

        with VramProbe() as probe:
            # Số token phần khung (chat template + PREFIX), đo một lần để cắt nội dung cho đúng.
            overhead = llm.chat(PREFIX, 1)["usage"]["prompt_tokens"]
            levels = []
            for target in TARGETS:
                print(f"Đo prompt ~{target} token ({WARMUP_RUNS}+{MEASURED_RUNS} lần) ...")
                level = bench_level(llm, target, overhead)
                print(
                    f"  prompt {level['prompt_tokens']} tok: đọc {level['prompt_tps']['median']} "
                    f"tok/s, sinh {level['gen_tps']['median']} tok/s"
                )
                levels.append(level)

            embedder = None
            if not SKIP_EMBED:
                print(f"Đo embedder: lô {EMBED_BATCH} đoạn ~{EMBED_PASSAGE_TOKENS} token ...")
                try:
                    embedder = bench_embedder(client, llm)
                except httpx.HTTPError as exc:
                    print(f"  bỏ qua embedder: {exc}")

    if probe.error or probe.peak_mib is None:
        print(f"✗ Không đọc được VRAM: {probe.error}")
        return 1

    now = datetime.now(TZ)
    report: dict[str, Any] = {
        "schema_version": 1,
        "kind": "baseline-llm",
        "date": now.date().isoformat(),
        "timestamp": now.isoformat(timespec="seconds"),
        **meta,
        "vram": {
            "idle_mib": idle,
            "peak_mib": probe.peak_mib,
            "limit_mib": VRAM_LIMIT_MIB,
            "pass": probe.peak_mib <= VRAM_LIMIT_MIB,
            "samples": probe.samples,
            "scope": "memory.used của cả GPU",
        },
        "llm": {
            "max_tokens": MAX_TOKENS,
            "warmup_runs": WARMUP_RUNS,
            "measured_runs": MEASURED_RUNS,
            "template_overhead_tokens": overhead,
            "levels": levels,
        },
        "embedder": embedder,
    }
    report["checks"] = {
        "vram_ok": report["vram"]["pass"],
        "token_count_ok": all(lv["token_count_ok"] for lv in levels),
        "no_thinking": not any(lv["thinking_found"] for lv in levels),
        "gen_stable": all(lv["gen_stable"] for lv in levels),
    }

    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    stem = REPORTS_DIR / f"{report['date']}-baseline-llm"
    stem.with_suffix(".json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    stem.with_suffix(".md").write_text(render_markdown(report), encoding="utf-8")
    print(f"\nĐã ghi {stem.relative_to(ROOT)}.json và .md")
    for name, passed in report["checks"].items():
        print(f"{'✓' if passed else '✗'} {name}")
    # VRAM là ngưỡng bắt buộc; các mục còn lại chỉ ghi chú trong báo cáo.
    hard_fail = not report["checks"]["vram_ok"] or not report["checks"]["no_thinking"]
    return 1 if hard_fail else 0


if __name__ == "__main__":
    sys.exit(main())
