from prometheus_v9.coral import CORALHeartbeat
coral = CORALHeartbeat()
# Just run redirect 30 times and see what strategies UCB1 selects
strategies = []
for i in range(30):
    r = coral.redirect([0.5] * 15)
    s = r.get("strategy", "none")
    strategies.append(s)
    # Give reward to the selected strategy
    coral.update_redirect_reward(s, 0.5)
    if i < 10 or i % 5 == 0:
        print(f"Step {i}: strategy={s}, bandit={coral._redirect_bandit.stats}")
print(f"All strategies: {strategies}")
print(f"Unique: {set(strategies)}")
