"""构建完全离线的单文件版工作台（双击即可运行，不依赖网络与分享链接）。

把本地 Three.js / OrbitControls 内联进 web/index.html，并移除在线 CDN 脚本；
离线打开时 AI 自动使用本地规则引擎，其余建模、飞行、爆炸图、校核、导出全部可用。
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"
OUT = ROOT / "dist" / "无人机智能设计工作台-离线版.html"

html = (WEB / "index.html").read_text(encoding="utf-8")
three = (WEB / "vendor" / "three.module.js").read_text(encoding="utf-8")
orbit = (WEB / "vendor" / "OrbitControls.js").read_text(encoding="utf-8")

assert "</script" not in three.lower() and "</script" not in orbit.lower(), "JS 内容包含 script 结束标签"

# 1. three.module.js 末尾 export { ... } -> 命名空间对象
m = re.search(r"\nexport\s*\{([\s\S]*?)\}\s*;?\s*$", three)
assert m, "未找到 three.module.js 的 export 列表"
entries = []
for item in m.group(1).split(","):
    item = item.strip()
    if not item:
        continue
    if " as " in item:
        orig, alias = [x.strip() for x in item.split(" as ", 1)]
        entries.append(f"{alias}: {orig}")
    else:
        entries.append(item)
three_body = three[: m.start()].rstrip()
three_ns = "const __THREE_NS = {\n  " + ",\n  ".join(entries) + "\n};\n"

# 2. OrbitControls.js 去掉 ESM import/export，包进 IIFE 并注入依赖
deps = re.search(r"import\s*\{([\s\S]*?)\}\s*from\s*'\./three\.module\.js';", orbit)
assert deps, "未找到 OrbitControls.js 的依赖导入"
dep_names = ", ".join(x.strip() for x in deps.group(1).split(",") if x.strip())
orbit = orbit[: deps.start()] + orbit[deps.end() :]
orbit = re.sub(r"\nexport\s*\{\s*OrbitControls\s*\};?\s*$", "", orbit).rstrip()
orbit_ns = (
    "const __ORBIT__ = (()=>{\n"
    f"  const {{{dep_names}}} = __THREE_NS;\n"
    + orbit
    + "\n  return OrbitControls;\n})();\n"
)

# 3. 替换动态导入块
dynamic = """// 优先加载本地 Three.js 副本(教室断网可用), 失败时回退到 CDN
let THREE, OrbitControls;
try{
  THREE=await import('./vendor/three.module.js');
  ({OrbitControls}=await import('./vendor/OrbitControls.js'));
}catch(_){
  THREE=await import('three');
  ({OrbitControls}=await import('three/addons/controls/OrbitControls.js'));
}"""
assert dynamic in html, "未找到动态导入块"
inline = three_body + "\n" + three_ns + "\n" + orbit_ns + "\nconst THREE=__THREE_NS, OrbitControls=__ORBIT__;"
html = html.replace(dynamic, inline, 1)

# 4. 移除在线 CDN 脚本与 importmap
html = re.sub(r'<script async src="https://cdn\.jsdelivr\.net/[^"]+"></script>\s*', "", html)
html = re.sub(r'<script src="https://cdn\.jsdelivr\.net/[^"]+"></script>\s*', "", html)
html = re.sub(r'<script type="importmap">[\s\S]*?</script>\s*', "", html)

OUT.parent.mkdir(parents=True, exist_ok=True)
OUT.write_text(html, encoding="utf-8")
print(f"OK: {OUT} ({OUT.stat().st_size/1024:.0f} KB)")
