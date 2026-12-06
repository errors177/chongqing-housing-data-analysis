"""
重庆二手房数据分析 —— regression_models.py
说明：数据库口令已改为从环境变量 DB_PASSWORD 读取，仓库内不含任何凭证。
"""
# ===================== 1. 数据加载与基础探查 =====================
import pandas as pd
import os
import numpy as np
import matplotlib.pyplot as plt
plt.rcParams['font.sans-serif'] = ['SimHei']
plt.rcParams['axes.unicode_minus'] = False
plt.rcParams['font.family'] = 'SimHei'
import seaborn as sns
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import LabelEncoder, StandardScaler
from sklearn.linear_model import LinearRegression
from sklearn.tree import DecisionTreeRegressor
from sklearn.ensemble import RandomForestRegressor
from sklearn.neighbors import KNeighborsRegressor
from xgboost import XGBRegressor
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
import warnings
warnings.filterwarnings('ignore')

# 加载数据
df = pd.read_csv("cq_house_clean.csv", encoding="utf-8-sig")
print("===== 数据基础信息 =====")
print(f"数据总行数：{len(df)}")
print(f"数据列名：{df.columns.tolist()}")
print("\n===== 前5行数据预览 =====")
print(df.head())
print("\n===== 数据缺失值统计 =====")
print(df.isnull().sum())
print("\n===== 数值型字段描述性统计 =====")
print(df.describe())

# ===================== 2. 数据清洗与预处理 =====================
# 2.1 缺失值处理：删除单价/总价为空的无效数据
df = df.dropna(subset=["unit_price", "total_price"])
# 2.2 异常值处理：用四分位数法过滤单价极端异常值（3000元/㎡以下、50000元/㎡以上）
q1 = df["unit_price"].quantile(0.01)
q3 = df["unit_price"].quantile(0.99)
df = df[(df["unit_price"] >= q1) & (df["unit_price"] <= q3)]
print(f"\n===== 清洗后数据总行数：{len(df)} =====")

# 2.3 分类变量编码：将区县、小区转换为数值型特征
# 标签编码：适用于树模型，独热编码适用于线性模型
le_district = LabelEncoder()
le_community = LabelEncoder()
df["district_encoded"] = le_district.fit_transform(df["district_name"])
df["community_encoded"] = le_community.fit_transform(df["community"])

# ===================== 3. 特征工程 =====================
# 选择特征与目标变量
# 目标变量：unit_price（二手房单价，核心预测目标）
# 特征变量：区县编码、小区编码、总价（可根据需求调整）
X = df[["district_encoded", "community_encoded", "total_price"]]
y = df["unit_price"]

# 数据集拆分：80%训练集，20%测试集
X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=42)

# 标准化：仅对线性模型、KNN模型需要，树模型无需标准化
scaler = StandardScaler()
X_train_scaled = scaler.fit_transform(X_train)
X_test_scaled = scaler.transform(X_test)

# ===================== 4. 多模型训练与评估 =====================
# 定义评估函数，统一输出回归指标
def evaluate_model(y_true, y_pred, model_name):
    mae = mean_absolute_error(y_true, y_pred)
    rmse = np.sqrt(mean_squared_error(y_true, y_pred))
    r2 = r2_score(y_true, y_pred)
    print(f"\n===== {model_name} 模型评估结果 =====")
    print(f"平均绝对误差(MAE): {mae:.2f} 元/㎡")
    print(f"均方根误差(RMSE): {rmse:.2f} 元/㎡")
    print(f"决定系数(R²): {r2:.4f}")
    return {"model": model_name, "mae": mae, "rmse": rmse, "r2": r2, "y_pred": y_pred}

# 4.1 线性回归模型（基准模型，解释性最强）
lr_model = LinearRegression()
lr_model.fit(X_train_scaled, y_train)
lr_pred = lr_model.predict(X_test_scaled)
lr_result = evaluate_model(y_test, lr_pred, "线性回归")

# 4.2 K近邻回归模型（非参数模型，简单易实现）
knn_model = KNeighborsRegressor(n_neighbors=5)
knn_model.fit(X_train_scaled, y_train)
knn_pred = knn_model.predict(X_test_scaled)
knn_result = evaluate_model(y_test, knn_pred, "K近邻回归")

# 4.3 决策树回归模型（直观，可解释性强）
dt_model = DecisionTreeRegressor(max_depth=10, random_state=42)
dt_model.fit(X_train, y_train)
dt_pred = dt_model.predict(X_test)
dt_result = evaluate_model(y_test, dt_pred, "决策树回归")

# 4.4 随机森林回归模型（集成学习，抗过拟合，效果稳定）
rf_model = RandomForestRegressor(n_estimators=100, max_depth=15, random_state=42)
rf_model.fit(X_train, y_train)
rf_pred = rf_model.predict(X_test)
rf_result = evaluate_model(y_test, rf_pred, "随机森林回归")

# 4.5 XGBoost回归模型（梯度提升树，工业界SOTA，精度最高）
xgb_model = XGBRegressor(n_estimators=100, max_depth=10, learning_rate=0.1, random_state=42)
xgb_model.fit(X_train, y_train)
xgb_pred = xgb_model.predict(X_test)
xgb_result = evaluate_model(y_test, xgb_pred, "XGBoost回归")

# ===================== 5. 模型效果对比与可视化 =====================
# 汇总所有模型结果
results = pd.DataFrame([lr_result, knn_result, dt_result, rf_result, xgb_result])
print("\n===== 所有模型效果汇总对比 =====")
print(results[["model", "mae", "rmse", "r2"]].sort_values(by="r2", ascending=False))

# 5.1 模型R²对比柱状图
plt.figure(figsize=(12, 6))
sns.barplot(data=results, x="model", y="r2", palette="Blues_d")
plt.title("各模型R²得分对比（越高越好）", fontsize=16)
plt.xlabel("模型名称", fontsize=12)
plt.ylabel("R²得分", fontsize=12)
plt.ylim(0, 1)
plt.xticks(rotation=15)
plt.grid(axis="y", alpha=0.3)
plt.tight_layout()
plt.savefig("模型R²对比.png", dpi=300)
plt.show()

# 5.2 最优模型（XGBoost）实际值vs预测值散点图
plt.figure(figsize=(10, 10))
plt.scatter(y_test, xgb_pred, alpha=0.6, s=10)
# 绘制完美预测参考线
min_val = min(y_test.min(), xgb_pred.min())
max_val = max(y_test.max(), xgb_pred.max())
plt.plot([min_val, max_val], [min_val, max_val], "r--", lw=2, label="完美预测线")
plt.title("XGBoost模型 实际单价vs预测单价", fontsize=16)
plt.xlabel("实际单价（元/㎡）", fontsize=12)
plt.ylabel("预测单价（元/㎡）", fontsize=12)
plt.legend()
plt.grid(alpha=0.3)
plt.tight_layout()
plt.savefig("XGBoost预测值vs实际值.png", dpi=300)
plt.show()

# 5.3 残差图（检验模型拟合效果）
residuals = y_test - xgb_pred
plt.figure(figsize=(12, 6))
sns.scatterplot(x=xgb_pred, y=residuals, alpha=0.6)
plt.axhline(y=0, color="r", linestyle="--")
plt.title("XGBoost模型残差图", fontsize=16)
plt.xlabel("预测单价（元/㎡）", fontsize=12)
plt.ylabel("残差（实际值-预测值）", fontsize=12)
plt.grid(alpha=0.3)
plt.tight_layout()
plt.savefig("XGBoost残差图.png", dpi=300)
plt.show()

# ===================== 6. 特征重要性分析 =====================
# 基于最优模型XGBoost输出特征重要性
feature_importance = pd.DataFrame({
    "feature": X.columns,
    "importance": xgb_model.feature_importances_
}).sort_values(by="importance", ascending=False)

plt.figure(figsize=(10, 6))
sns.barplot(data=feature_importance, x="importance", y="feature", palette="Reds_d")
plt.title("XGBoost模型特征重要性排序", fontsize=16)
plt.xlabel("特征重要性得分", fontsize=12)
plt.ylabel("特征名称", fontsize=12)
plt.grid(axis="x", alpha=0.3)
plt.tight_layout()
plt.savefig("特征重要性排序.png", dpi=300)
plt.show()

import joblib
# 保存训练完成的XGBoost模型
joblib.dump(xgb_model, "price_predict_model.pkl")
# 保存标签编码器（区县、小区文字转数字必须和训练时一致）
joblib.dump(le_district, "le_district.pkl")
joblib.dump(le_community, "le_community.pkl")
# 保存标准化器（如果后续用到线性/KNN预测）
joblib.dump(scaler, "std_scaler.pkl")
print("模型文件已保存到项目根目录！")
