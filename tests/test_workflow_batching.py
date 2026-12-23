r"""Collector.yml 批次循环的回归测试（P0-1）。

mapfile 生成的是 0-based 数组；历史代码 `for ((i = 1; ...))` 从下标 1 开始切批，
导致 links[0]（subList.csv 第一条订阅）永远不进入任何批次，被静默丢弃。

测试直接取 Collector.yml 里的循环语句在 bash 中执行，因此循环条件改动后会同步被守护。
"""

import subprocess
from pathlib import Path

WORKFLOW = Path(__file__).resolve().parents[1] / ".github" / "workflows" / "Collector.yml"
LINKS = [f"l{i}" for i in range(12)]


def _workflow_lines():
    return [line.strip() for line in WORKFLOW.read_text(encoding="utf-8").splitlines()]


def _loop_line():
    return next(line for line in _workflow_lines() if line.startswith("for ((i ="))


def _slice_line():
    return next(line for line in _workflow_lines() if line.startswith('batch=("${links[@]:i'))


def test_batch_loop_covers_every_link_in_order():
    script = "\n".join(
        [
            "set -u",
            "MAX_PER_BATCH=5",
            "links=(" + " ".join(LINKS) + ")",
            "total=${#links[@]}",
            "covered=()",
            _loop_line(),
            "  " + _slice_line(),
            '  covered+=("${batch[@]}")',
            "done",
            'printf "%s\\n" "${covered[@]}"',
        ]
    )

    result = subprocess.run(["bash", "-c", script], capture_output=True, text=True)

    assert result.returncode == 0, result.stderr
    assert result.stdout.split() == LINKS
