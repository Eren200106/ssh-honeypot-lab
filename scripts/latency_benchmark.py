"""LLM-модуль кідірісі (p95 <= 2 с талабы). mock backend-те кідіріс шамалы;
нақты өлшем үшін LLM_BACKEND=ollama қойып, Ollama іске қосыңыз."""
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from src.llm_terminal import LLMTerminal  # noqa: E402

random.seed(42)
cmds = ["psql --version", "crontab -l", "docker ps", "python3 --version", "git --version",
        "nproc", "df -h", "free -h", "lsb_release -a", "systemctl status ssh", "ls", "pwd", "whoami"]
t = LLMTerminal()
for _ in range(200):
    t.run(random.choice(cmds))
print(f"backend={t.backend}  p95={t.p95_latency()*1000:.2f} мс  LLM шақыру={t.llm_calls}  кэш хит={t.cache_hits}")
print("талап: p95 <= 2000 мс ->", "OK" if t.p95_latency() <= 2.0 else "ҚАЛМАДЫ")
