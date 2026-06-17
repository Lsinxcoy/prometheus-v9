from prometheus_v9.layer_infra import ThompsonSampling

ts = ThompsonSampling(param_names=["rate"], values={"rate": [0.1, 0.3, 0.5, 0.8]})
try:
    for i in range(100):
        val = ts.sample("rate")
        ts.update("rate", val == 0.3)
    
    samples = [ts.sample("rate") for _ in range(50)]
    count_03 = sum(1 for s in samples if s == 0.3)
    print(f"100 steps + 50 samples: 0.3 appears {count_03} times out of 50")
    assert count_03 > 10, f"Not enough preference: {count_03}"
    print("PASS")
except Exception as e:
    print(f"FAIL: {type(e).__name__}: {e}")
    import traceback
    traceback.print_exc()
