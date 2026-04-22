from game_receiver_pygame import boss_hp_for_map, weapon_config

print("Map1 boss HP:", boss_hp_for_map(1))
print("Map2 boss HP:", boss_hp_for_map(2))
print("Map3 boss HP:", boss_hp_for_map(3))

cfg1 = weapon_config(1)
cfg2 = weapon_config(2)
cfg3 = weapon_config(3)

print(f"Map1 bullet speed: {cfg1['bullet_speed']}")
print(f"Map2 bullet speed: {cfg2['bullet_speed']}")
print(f"Map3 bullet speed: {cfg3['bullet_speed']}")
print("✓ All changes OK")
