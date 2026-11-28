#!/usr/bin/env python3
"""Find GameObjects that carry a MonoBehaviour whose script class matches a name, and list their components."""
import sys, UnityPy

path, clsname = sys.argv[1], sys.argv[2]
env = UnityPy.load(*path.split(","))
for obj in env.objects:
    if obj.type.name != "MonoBehaviour":
        continue
    try:
        mb = obj.read(check_read=False)
        sc = mb.m_Script.read()
    except Exception:
        continue
    if sc.m_ClassName != clsname:
        continue
    go = mb.m_GameObject.read()
    print("=== GameObject:", go.m_Name, "asset:", obj.assets_file.name, "pathid", obj.path_id)
    # parent chain
    tr = None
    for c in go.m_Components:
        co = c.component if hasattr(c, "component") else c
        try:
            o = co.read()
        except Exception as e:
            print("   comp ?", e); continue
        t = o.object_reader.type.name
        extra = ""
        if t == "MonoBehaviour":
            try:
                extra = o.m_Script.read().m_ClassName
            except Exception:
                pass
        if t in ("RectTransform", "Transform"):
            tr = o
            extra = f"pos={getattr(o,'m_LocalPosition',None)} scale={getattr(o,'m_LocalScale',None)}"
            if t == "RectTransform":
                extra += f" amin={o.m_AnchorMin} amax={o.m_AnchorMax} size={o.m_SizeDelta} apos={o.m_AnchoredPosition}"
        if t in ("BoxCollider2D",):
            extra = f"size={o.m_Size} offset={o.m_Offset}"
        print("   ", t, extra)
    chain = []
    while tr is not None:
        g = tr.m_GameObject.read()
        chain.append(g.m_Name)
        try:
            tr = tr.m_Father.read() if tr.m_Father.path_id else None
        except Exception:
            tr = None
    print("   path:", " / ".join(reversed(chain)))
