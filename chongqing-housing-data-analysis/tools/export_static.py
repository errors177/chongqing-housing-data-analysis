# -*- coding: utf-8 -*-
"""
把 Flask 版应用的数据导出为纯静态资源：
  data/charts.json  7 张图表的 ECharts option
  data/houses.json  房源明细（紧凑数组，前端分页/筛选）
  data/model.json   XGBoost 树结构 + LabelEncoder 类别表（浏览器端推理）

用法：python tools/export_static.py <原项目目录> <输出目录>
"""
import json
import os
import re
import sys

SRC = sys.argv[1] if len(sys.argv) > 1 else r"D:/1/学年设计2/web_project"
OUT = sys.argv[2] if len(sys.argv) > 2 else os.path.join(os.path.dirname(__file__), "..", "data")
OUT = os.path.abspath(OUT)
os.makedirs(OUT, exist_ok=True)

sys.path.insert(0, SRC)
os.chdir(SRC)

# ---------- 1. 图表 option ----------
from pyecharts.charts import Bar, Pie, WordCloud  # noqa: E402

# 让图表对象直接吐出 option JSON，避免从 HTML 里正则抠
for _cls in (Bar, Pie, WordCloud):
    _cls.render_embed = lambda self, *a, **k: self.dump_options()

import app as flask_app  # noqa: E402

flask_app.build_all_charts()
cache = flask_app.CHART_CACHE
charts = {}
for key, opt in cache.items():
    if not opt:
        continue
    try:
        charts[key] = json.loads(opt) if isinstance(opt, str) else opt
    except Exception as e:
        print("[WARN] 图表解析失败:", key, e)
        continue
    print("[OK] chart", key, "series", len(charts[key].get("series", [])))

with open(os.path.join(OUT, "charts.json"), "w", encoding="utf-8") as f:
    json.dump(charts, f, ensure_ascii=False, separators=(",", ":"))
print("charts.json", os.path.getsize(os.path.join(OUT, "charts.json")) // 1024, "KB")

# ---------- 2. 房源明细 ----------
df = flask_app.load_full_df()
rows = [
    [str(r.district_name), str(r.community), round(float(r.total_price), 1), int(round(float(r.unit_price)))]
    for r in df.itertuples(index=False)
]
houses = {
    "cols": ["district", "community", "total_price", "unit_price"],
    "rows": rows,
}
with open(os.path.join(OUT, "houses.json"), "w", encoding="utf-8") as f:
    json.dump(houses, f, ensure_ascii=False, separators=(",", ":"))
print("houses.json", os.path.getsize(os.path.join(OUT, "houses.json")) // 1024, "KB", "rows", len(rows))

# ---------- 3. 模型：树结构 + 类别表 ----------
import joblib  # noqa: E402

model = joblib.load(os.path.join(SRC, "price_predict_model.pkl"))
le_dist = joblib.load(os.path.join(SRC, "le_district.pkl"))
le_comm = joblib.load(os.path.join(SRC, "le_community.pkl"))
booster = model.get_booster()

cfg = json.loads(booster.save_config())
base_score = float(str(cfg["learner"]["learner_model_param"]["base_score"]).strip("[]"))
feature_names = booster.feature_names or ["district_encoded", "community_encoded", "total_price"]

trees = []
for dump in booster.get_dump(dump_format="json"):
    node = json.loads(dump)

    def flat(n):
        """节点压缩成 [feat, thr, left, right] 或叶子 [None, None, None, value]"""
        if "leaf" in n:
            return [None, None, None, round(float(n["leaf"]), 6)]
        fname = n["split"]
        fidx = feature_names.index(fname)
        return [
            fidx,
            float(n["split_condition"]),
            flat(n["children"][0]),
            flat(n["children"][1]),
        ]

    trees.append(flat(node))

model_json = {
    "base_score": base_score,
    "feature_names": feature_names,
    "trees": trees,
    "districts": [str(x) for x in le_dist.classes_],
    "communities": [str(x) for x in le_comm.classes_],
}
with open(os.path.join(OUT, "model.json"), "w", encoding="utf-8") as f:
    json.dump(model_json, f, ensure_ascii=False, separators=(",", ":"))
print("model.json", os.path.getsize(os.path.join(OUT, "model.json")) // 1024, "KB", "trees", len(trees))

# ---------- 4. 在 Python 里复算，验证导出无损 ----------
def predict_tree(node, x):
    # 内部节点 node[0] 是特征下标；叶子 node[0] 为 None
    while node[0] is not None:
        node = node[2] if x[node[0]] < node[1] else node[3]
    return node[3]


def predict_all(trees, base, x):
    return base + sum(predict_tree(t, x) for t in trees)


import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

rng = np.random.default_rng(42)
samples = []
for _ in range(30):
    d = rng.integers(0, len(le_dist.classes_))
    c = rng.integers(0, len(le_comm.classes_))
    t = float(rng.uniform(30, 400))
    samples.append((d, c, t))

X = pd.DataFrame(
    {
        "district_encoded": [s[0] for s in samples],
        "community_encoded": [s[1] for s in samples],
        "total_price": [s[2] for s in samples],
    }
)
ref = model.predict(X)
mine = [predict_all(trees, base_score, list(s)) for s in samples]
err = max(abs(a - b) for a, b in zip(ref, mine))
print("最大绝对误差:", round(err, 6), "元/㎡")
# 叶子值保留 6 位小数带来的舍入误差，0.01 元/㎡ 远低于展示精度
assert err < 0.05, "导出结果与模型不一致"
print("校验通过：浏览器端可无损复现模型推理")
