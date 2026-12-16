"""Đọc VRAM bằng nvidia-smi trên host. Dùng chung cho smoke.py và bench.py.

Đo `memory.used` của cả GPU (không riêng tiến trình nào),
nên phải tắt app khác dùng GPU trước khi đo.
"""

import subprocess
import threading
from dataclasses import dataclass
from types import TracebackType


def _query(fields: str, gpu_index: int) -> list[str]:
    out = subprocess.run(
        [
            "nvidia-smi",
            f"--id={gpu_index}",
            f"--query-gpu={fields}",
            "--format=csv,noheader,nounits",
        ],
        check=True,
        capture_output=True,
        text=True,
        timeout=10,
    ).stdout
    return [part.strip() for part in out.strip().split(",")]


def read_vram_mib(gpu_index: int = 0) -> int:
    return int(_query("memory.used", gpu_index)[0])


@dataclass(frozen=True)
class GpuInfo:
    name: str
    driver: str
    total_mib: int


def gpu_info(gpu_index: int = 0) -> GpuInfo:
    name, driver, total = _query("name,driver_version,memory.total", gpu_index)
    return GpuInfo(name=name, driver=driver, total_mib=int(total))


class VramProbe:
    """Luồng nền đọc VRAM khoảng mỗi `interval` giây, giữ giá trị lớn nhất.

    with VramProbe() as probe:
        ...                      # việc cần đo
    probe.peak_mib
    """

    def __init__(self, interval: float = 0.1, gpu_index: int = 0) -> None:
        self.interval = interval
        self.gpu_index = gpu_index
        self.peak_mib: int | None = None
        self.samples = 0
        self.error: str | None = None
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, name="vram-probe", daemon=True)

    def _run(self) -> None:
        while not self._stop.is_set():
            try:
                used = read_vram_mib(self.gpu_index)
            except (OSError, subprocess.SubprocessError, ValueError) as exc:
                self.error = f"{type(exc).__name__}: {exc}"
                return
            self.samples += 1
            if self.peak_mib is None or used > self.peak_mib:
                self.peak_mib = used
            self._stop.wait(self.interval)

    def start(self) -> "VramProbe":
        self._thread.start()
        return self

    def stop(self) -> None:
        self._stop.set()
        self._thread.join(timeout=15)

    def __enter__(self) -> "VramProbe":
        return self.start()

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self.stop()
