# Quy tắc hạ tầng

Áp dụng khi sửa `compose.yaml`, `Makefile`, `infra/`, `embedder/` hoặc bất cứ thứ gì chạm GPU.

## Ràng buộc không được tự đổi

Muốn đổi các mục dưới đây thì phải hỏi người dùng và viết ADR trong `specs/decisions/`:

- `llm-local` chạy với `--ctx-size 8192` và `--parallel 1`.
- Mọi cổng publish chỉ bind `127.0.0.1` (dạng `"127.0.0.1:HOST:CONTAINER"`). App không có đăng nhập.
- Mọi image ghim tag cụ thể, image kéo về ghim thêm digest. Không dùng `latest`.
- Model LLM là Qwen3.5 4B GGUF Q4_K_M, ghim repo, revision và SHA256 trong `infra/scripts/download-models.sh`.
- Bind mount phải có nhãn SELinux `:z`.
- Mục tiêu VRAM đỉnh ≤ 3891 MiB (3,8 GiB), đo bằng `make smoke` và `make bench`.

Sau khi đổi `compose.yaml`: chạy `make test` (gồm test tĩnh `infra/tests/test_compose.py`).
Sau khi đổi cờ của llama-server hoặc image: chạy `make smoke` rồi `make bench`, so với báo cáo trong `backend/evals/reports/`.

## Khi hết VRAM

Làm **đúng thứ tự**, mỗi bước xong thì chạy `make smoke` để xem VRAM đỉnh:

1. **Kiểm tiến trình khác đang dùng GPU:** `nvidia-smi`. Tắt trình duyệt có tăng tốc phần cứng, ollama (`systemctl stop ollama`), game… Màn hình nên chạy trên iGPU. Lúc rảnh, GPU chỉ nên dùng khoảng 12 MiB.
2. **Lượng tử KV cache:** thêm `--cache-type-k q8_0 --cache-type-v q8_0` vào `command` của `llm-local` (cần flash attention).
3. **Giảm `--ubatch-size`:** thử `256`, rồi `128`. Đọc prompt sẽ chậm hơn, ghi vào báo cáo bench.
4. **Đổi sang mức lượng tử thấp hơn** (ví dụ Q4_K_S, IQ4_XS): đây là đổi model. **Bắt buộc có ADR** ghi số đo trước và sau. Cập nhật repo, file và SHA256 trong `download-models.sh` và `.env.example`.

Không giảm `--ctx-size` hay `--n-gpu-layers` để chữa VRAM. Đó là đổi ràng buộc, phải hỏi người dùng.

## Docker Engine và GPU trên Fedora

Dự án dùng **Docker Engine gốc** (context `default`), không dùng Docker Desktop: Docker Desktop trên Linux chạy trong VM nên container không thấy GPU NVIDIA. `make up` từ chối chạy khi context là `desktop-linux`.

Cài một lần (cần sudo):

```bash
# Docker Engine (repo chính thức của Docker)
sudo dnf -y install dnf-plugins-core
sudo dnf config-manager addrepo --from-repofile=https://download.docker.com/linux/fedora/docker-ce.repo
sudo dnf install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
sudo systemctl enable --now docker
sudo usermod -aG docker "$USER"      # đăng xuất rồi đăng nhập lại

# NVIDIA Container Toolkit (driver NVIDIA đã cài từ RPM Fusion)
curl -s -L https://nvidia.github.io/libnvidia-container/stable/rpm/nvidia-container-toolkit.repo \
  | sudo tee /etc/yum.repos.d/nvidia-container-toolkit.repo
sudo dnf install -y nvidia-container-toolkit
sudo nvidia-ctk runtime configure --runtime=docker
sudo systemctl restart docker

docker context use default
```

Kiểm tra:

```bash
docker context show                              # default
docker info | grep -i runtimes                   # có nvidia
docker run --rm --gpus all ubuntu nvidia-smi     # in ra RTX 3050
```

Lỗi thường gặp:

| Hiện tượng | Nguyên nhân, cách xử lý |
|---|---|
| `could not select device driver "nvidia"` | Chưa chạy `nvidia-ctk runtime configure` hoặc chưa restart docker; hoặc đang ở context `desktop-linux` |
| `permission denied ... docker.sock` | Chưa vào nhóm `docker`, hoặc chưa đăng nhập lại |
| Container không đọc được `./models` hay `infra/postgres/init` | Thiếu nhãn `:z` trên bind mount (SELinux enforcing) |
| `nvidia-smi` trong container báo lỗi sau khi cập nhật driver | Khởi động lại máy để kernel module khớp với driver mới |
| Sau khi laptop suspend/resume, request tới llm-local treo hoặc trả rỗng dù vẫn `healthy` | CUDA context hỏng sau suspend; `/health` không chạm GPU nên không phát hiện. Chạy `docker compose restart llm-local`. `make bench` đã tự chặn suspend bằng `systemd-inhibit`. |
