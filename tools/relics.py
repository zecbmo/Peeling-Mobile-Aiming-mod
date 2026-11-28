import sys, UnityPy
env = UnityPy.load(*sys.argv[1].split(","))
for obj in env.objects:
    if obj.type.name != "MonoBehaviour": continue
    try:
        t = obj.read_typetree()
    except Exception:
        continue
    if "effect" in t and t.get("effect") in (93, 153):
        print({k: v for k, v in t.items() if isinstance(v, (int, str, float))})
