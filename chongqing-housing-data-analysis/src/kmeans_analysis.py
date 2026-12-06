"""
重庆二手房数据分析 —— kmeans_analysis.py
说明：数据库口令已改为从环境变量 DB_PASSWORD 读取，仓库内不含任何凭证。
"""
import pandas as pd
import os
import matplotlib.pyplot as plt
from sklearn.cluster import KMeans
import warnings
warnings.filterwarnings("ignore")

# ===================== 1. 解决Matplotlib中文乱码（关键） =====================
plt.rcParams["font.family"] = ["SimHei", "Microsoft YaHei"]
plt.rcParams["axes.unicode_minus"] = False  # 负号正常显示

# ===================== 2. 读取并清洗数据 =====================
# 读取二手房数据
df = pd.read_csv("cq_house_clean.csv", encoding="utf-8-sig")
# 过滤极端异常单价（低于3000/高于50000的异常房源剔除）
df = df[(df["unit_price"] >= 3000) & (df["unit_price"] <= 50000)]
# 只保留聚类需要的单价特征
feature_data = df[["unit_price"]]

# ===================== 3. 肘部法则图：确定最佳聚类数K =====================
inertia_list = []
# 遍历1-9个聚类，计算误差平方和
for k in range(1, 10):
    kmeans_temp = KMeans(n_clusters=k, random_state=42)
    kmeans_temp.fit(feature_data)
    inertia_list.append(kmeans_temp.inertia_)

# 绘制肘部图
plt.figure(figsize=(10, 6))
plt.plot(range(1, 10), inertia_list, marker="o", linewidth=2, color="#1f77b4")
plt.title("K-Means聚类肘部法则图（单价分层）", fontsize=16)
plt.xlabel("聚类数量K", fontsize=13)
plt.ylabel("误差平方和", fontsize=13)
plt.grid(alpha=0.3)
plt.show()

# ===================== 4. K-Means聚类（固定3档：刚需/改善/高端） =====================
kmeans = KMeans(n_clusters=3, random_state=42)
df["cluster"] = kmeans.fit_predict(feature_data)

# 按分组均价从小到大排序，匹配业务标签
cluster_avg_price = df.groupby("cluster")["unit_price"].mean().sort_values()
# 映射：均价最低=刚需，中间=改善，最高=高端
label_mapping = {
    cluster_avg_price.index[0]: "刚需低价盘",
    cluster_avg_price.index[1]: "改善中端盘",
    cluster_avg_price.index[2]: "高端豪宅盘"
}
df["house_level"] = df["cluster"].map(label_mapping)

# ===================== 5. 分档位统计区县房源TOP5 =====================
print("===== 各聚类房源主要分布区县 TOP5 =====")
# 刚需低价盘
print("\n刚需低价盘 TOP5区县：")
need_house = df[df["house_level"] == "刚需低价盘"]["district_name"].value_counts().head(5)
print(need_house)

# 改善中端盘
print("\n改善中端盘 TOP5区县：")
mid_house = df[df["house_level"] == "改善中端盘"]["district_name"].value_counts().head(5)
print(mid_house)

# 高端豪宅盘
print("\n高端豪宅盘 TOP5区县：")
high_house = df[df["house_level"] == "高端豪宅盘"]["district_name"].value_counts().head(5)
print(high_house)

# ===================== 6. 辅助验证：主城vs远郊均价对比 =====================
core_districts = ["渝中区", "江北区", "沙坪坝区", "南岸区", "九龙坡区", "大渡口区"]
core_avg = df[df["district_name"].isin(core_districts)]["unit_price"].mean()
suburb_avg = df[~df["district_name"].isin(core_districts)]["unit_price"].mean()
print("\n===== 均价验证（主城必然更高） =====")
print(f"主城核心区平均单价：{round(core_avg,2)} 元/㎡")
print(f"远郊区县平均单价：{round(suburb_avg,2)} 元/㎡")
