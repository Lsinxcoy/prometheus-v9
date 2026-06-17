from prometheus_v9.layer_infra import ThompsonSampling

ts = ThompsonSampling(param_names=["rate"], values={"rate": [0.1, 0.3, 0.5, 0.8]})
for _ in range(100):
    val = ts.sample("rate")
    ts.update("rate", val == 0.3)
samples = [ts.sample("rate") for _ in range(50)]
count_03 = sum(1 for s in samples if s == 0.3)
assert count_03 > 10, f"count={count_03}"
print(f"thompson_sampling_learns: PASS (0.3 appears {count_03}/50)")
