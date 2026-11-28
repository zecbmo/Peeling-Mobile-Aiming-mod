#!/usr/bin/env python3
"""Print the GameObject hierarchy (with active flag and MonoBehaviour class names) of scene files
in a bundle whose hierarchy contains a GameObject named <marker>."""
import sys, UnityPy
from collections import defaultdict

paths, marker = sys.argv[1], sys.argv[2]
maxdepth = int(sys.argv[3]) if len(sys.argv) > 3 else 6
env = UnityPy.load(*paths.split(","))
for af_name, af in env.files.items():
    pass

files = defaultdict(list)
for obj in env.objects:
    if obj.type.name == "GameObject":
        files[obj.assets_file].append(obj)

for af, gos in files.items():
    names = {}
    for g in gos:
        try:
            names[g.path_id] = g.read().m_Name
        except Exception:
            pass
    if marker not in names.values():
        continue
    print("#### asset file", af.name, len(gos), "gameobjects")
    tf = {}
    children = defaultdict(list)
    roots = []
    info = {}
    for g in gos:
        go = g.read()
        comps, tr = [], None
        for c in go.m_Components:
            ptr = c.component if hasattr(c, "component") else c
            try:
                o = ptr.read()
            except Exception:
                continue
            t = o.object_reader.type.name
            if t in ("Transform", "RectTransform"):
                tr = o
            elif t == "MonoBehaviour":
                try:
                    comps.append(o.m_Script.read().m_ClassName)
                except Exception:
                    comps.append("?")
            else:
                comps.append(t)
        info[g.path_id] = (go.m_Name, go.m_IsActive, comps)
        if tr is None:
            continue
        tf[tr.object_reader.path_id] = g.path_id
        fa = tr.m_Father.path_id
        if fa:
            children[fa].append((tr, g.path_id))
        else:
            roots.append((tr, g.path_id))
    # map transform pathid -> children by transform
    def walk(tr, gid, depth):
        n, act, comps = info[gid]
        print("  " * depth + f"{'' if act else '[off] '}{n}  {','.join(c for c in comps if c not in ('CanvasRenderer',))}")
        if depth >= maxdepth:
            return
        for ch in tr.m_Children:
            try:
                ctr = ch.read()
            except Exception:
                continue
            cg = ctr.m_GameObject.path_id
            if cg in info:
                walk(ctr, cg, depth + 1)
    for tr, gid in roots:
        walk(tr, gid, 0)
