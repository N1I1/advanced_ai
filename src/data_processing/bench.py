"""Measure the two parallel CPU stages on the same pilot topics."""

from .common import CONFIG, read
from .parallel import cpu_benchmark
from .registry import registry

if __name__ == "__main__":
    config = read(CONFIG)
    cpu_benchmark(config, [t for t in registry() if t["id"] in config["pilot_topics"]])
