"""
Model Selection Guide and Recommendations
"""

MODEL_DESCRIPTIONS = {
    "Logistic Regression": {
        "description": "โมเดลพื้นฐานสำหรับ Classification ใช้งานง่าย เร็ว",
        "description_en": "Basic model for Classification, easy to use, fast",
        "description_zh": "分类的基础模型，易于使用，快速",
        "complexity": "⭐ Easy"
    },
    "Random Forest": {
        "description": "Ensemble ของ Decision Trees หลายต้น ให้ผลลัพธ์ที่แม่นยำและเสถียร",
        "description_en": "Ensemble of multiple Decision Trees, accurate and stable results",
        "description_zh": "多个决策树的集成，准确且稳定的结果",
        "complexity": "⭐⭐ Medium"
    },
    "Gradient Boosting": {
        "description": "สร้าง trees ทีละตัวเพื่อแก้ไขข้อผิดพลาดของตัวก่อนหน้า",
        "description_en": "Builds trees sequentially to correct previous errors",
        "description_zh": "顺序构建树以纠正先前的错误",
        "complexity": "⭐⭐⭐ Hard"
    },
    "XGBoost": {
        "description": "Gradient Boosting เวอร์ชันปรับปรุง เร็วและแม่นยำมาก",
        "description_en": "Improved Gradient Boosting, fast and very accurate",
        "description_zh": "改进的梯度提升，快速且非常准确",
        "complexity": "⭐⭐⭐ Hard"
    },
    "LightGBM": {
        "description": "Gradient Boosting ที่เร็วมาก เหมาะกับข้อมูลขนาดใหญ่",
        "description_en": "Very fast Gradient Boosting, suitable for large datasets",
        "description_zh": "非常快的梯度提升，适合大数据集",
        "complexity": "⭐⭐⭐ Hard"
    },
    "CatBoost": {
        "description": "Gradient Boosting ที่จัดการ categorical features ได้ดีมาก",
        "description_en": "Gradient Boosting that handles categorical features very well",
        "description_zh": "非常好地处理分类特征的梯度提升",
        "complexity": "⭐⭐⭐ Hard"
    },
    "Support Vector Machine (SVM)": {
        "description": "หา hyperplane ที่แบ่งข้อมูลได้ดีที่สุด",
        "description_en": "Finds the best hyperplane to separate data",
        "description_zh": "找到最佳超平面来分离数据",
        "complexity": "⭐⭐⭐ Hard"
    },
    "Decision Tree": {
        "description": "โมเดลแบบต้นไม้ ตีความได้ง่าย",
        "description_en": "Tree-based model, easy to interpret",
        "description_zh": "基于树的模型，易于解释",
        "complexity": "⭐ Easy"
    },
    "K-Nearest Neighbors": {
        "description": "จำแนกตาม k ตัวอย่างที่ใกล้ที่สุด",
        "description_en": "Classifies based on k nearest examples",
        "description_zh": "基于k个最近邻进行分类",
        "complexity": "⭐ Easy"
    },
    "Naive Bayes": {
        "description": "ใช้ทฤษฎีความน่าจะเป็นแบบ Bayes",
        "description_en": "Uses Bayes probability theory",
        "description_zh": "使用贝叶斯概率理论",
        "complexity": "⭐ Easy"
    },
    "AdaBoost": {
        "description": "Ensemble ที่เน้นข้อมูลที่ผิดพลาด",
        "description_en": "Ensemble focusing on misclassified data",
        "description_zh": "专注于错误分类数据的集成",
        "complexity": "⭐⭐ Medium"
    },
    "Extra Trees": {
        "description": "คล้าย Random Forest แต่สุ่มมากกว่า",
        "description_en": "Similar to Random Forest but more random",
        "description_zh": "类似随机森林但更随机",
        "complexity": "⭐⭐ Medium"
    },
    "Neural Network (Keras)": {
        "description": "Deep Learning model ที่เรียนรู้ pattern ซับซ้อน",
        "description_en": "Deep Learning model that learns complex patterns",
        "description_zh": "学习复杂模式的深度学习模型",
        "complexity": "⭐⭐⭐⭐ Very Hard"
    },
    "Linear Regression": {
        "description": "โมเดลพื้นฐานสำหรับ Regression หาความสัมพันธ์เชิงเส้น",
        "description_en": "Basic model for Regression, finds linear relationships",
        "description_zh": "回归的基础模型，找到线性关系",
        "complexity": "⭐ Easy"
    },
    "Ridge Regression": {
        "description": "Linear Regression + L2 regularization",
        "description_en": "Linear Regression + L2 regularization",
        "description_zh": "线性回归 + L2正则化",
        "complexity": "⭐ Easy"
    },
    "Lasso Regression": {
        "description": "Linear Regression + L1 regularization",
        "description_en": "Linear Regression + L1 regularization",
        "description_zh": "线性回归 + L1正则化",
        "complexity": "⭐ Easy"
    },
    "ElasticNet": {
        "description": "ผสม Ridge + Lasso",
        "description_en": "Combines Ridge + Lasso",
        "description_zh": "结合Ridge + Lasso",
        "complexity": "⭐⭐ Medium"
    },
}


def get_model_recommendation(data_size, has_categorical, goal, skill_level):
    """Recommend models based on conditions"""
    recommendations = []
    if data_size == 'small':
        recommendations.extend(['Random Forest', 'Logistic Regression', 'Decision Tree'])
    elif data_size == 'medium':
        recommendations.extend(['Random Forest', 'XGBoost', 'Gradient Boosting'])
    else:
        recommendations.extend(['LightGBM', 'XGBoost', 'Neural Network (Keras)'])
    if has_categorical:
        recommendations.insert(0, 'CatBoost')
    if goal == 'accuracy':
        recommendations = ['XGBoost', 'LightGBM', 'CatBoost'] + recommendations
    elif goal == 'speed':
        recommendations = ['LightGBM', 'Extra Trees', 'Logistic Regression'] + recommendations
    elif goal == 'interpretability':
        recommendations = ['Decision Tree', 'Logistic Regression', 'Random Forest'] + recommendations
    if skill_level == 'beginner':
        recommendations = [m for m in recommendations if m in ['Random Forest', 'Logistic Regression', 'Decision Tree', 'Linear Regression']]
    seen = set()
    result = []
    for item in recommendations:
        if item not in seen:
            seen.add(item)
            result.append(item)
    return result[:5]


QUICK_START_GUIDE = {
    "th": """
# 🚀 คู่มือการใช้งานเบื้องต้น

## ขั้นตอนการใช้งาน

### 1. เตรียมข้อมูล
- ไฟล์ CSV ที่มีหัวตาราง (header)
- แต่ละคอลัมน์คือ feature หรือ target

### 2. อัปโหลดข้อมูล
- คลิก "Browse files" หรือลากไฟล์มาวาง

### 3. เลือก Features และ Target
- **Target**: คอลัมน์ที่ต้องการทำนาย
- **Features**: คอลัมน์ที่ใช้ในการทำนาย

### 4. เลือก Model และฝึก
- เริ่มต้นด้วย Random Forest
- กดปุ่ม "เริ่มฝึก Model"

### 5. ดูผลลัพธ์และดาวน์โหลด
- ดู Accuracy, Precision, Recall
- ดาวน์โหลด Model (.pkl)

## 💡 Tips
- ข้อมูลดี = Model ดี
- ลองหลาย Models เปรียบเทียบ
- ระวัง Overfitting
""",
    "en": """
# 🚀 Quick Start Guide

## Steps to Use

### 1. Prepare Data
- CSV file with headers
- Each column is a feature or target

### 2. Upload Data
- Click "Browse files" or drag and drop

### 3. Select Features and Target
- **Target**: Column to predict
- **Features**: Columns used for prediction

### 4. Select Model and Train
- Start with Random Forest
- Click "Train Model" button

### 5. View Results and Download
- View Accuracy, Precision, Recall
- Download Model (.pkl)

## 💡 Tips
- Good Data = Good Model
- Try multiple models to compare
- Watch for Overfitting
""",
    "zh": """
# 🚀 快速入门指南

## 使用步骤

### 1. 准备数据
- 带有标题的CSV文件
- 每列是特征或目标

### 2. 上传数据
- 点击"浏览文件"或拖放

### 3. 选择特征和目标
- **目标**: 要预测的列
- **特征**: 用于预测的列

### 4. 选择模型并训练
- 从Random Forest开始
- 点击"训练模型"按钮

### 5. 查看结果并下载
- 查看Accuracy、Precision、Recall
- 下载模型 (.pkl)

## 💡 提示
- 好数据 = 好模型
- 尝试多个模型比较
- 注意过拟合
"""
}


DECISION_TREE = {
    "th": """
# 🌳 วิธีเลือก Model ที่เหมาะสม

## 1. ขนาดข้อมูล
- **เล็ก (< 1,000)**: Logistic Regression, Decision Tree, KNN
- **กลาง (1,000-10,000)**: Random Forest, XGBoost, SVM
- **ใหญ่ (> 10,000)**: LightGBM, XGBoost, Neural Network

## 2. เป้าหมาย
- **แม่นยำสูงสุด**: XGBoost, LightGBM, CatBoost
- **เร็วที่สุด**: LightGBM, Extra Trees
- **ตีความได้**: Decision Tree, Logistic Regression

## 3. คำแนะนำ
1. เริ่มด้วย Random Forest
2. ถ้าต้องการดีกว่า → XGBoost/LightGBM
3. ถ้าต้องการเร็วกว่า → LightGBM
4. ถ้าต้องการเข้าใจง่าย → Decision Tree
""",
    "en": """
# 🌳 How to Choose the Right Model

## 1. Data Size
- **Small (< 1,000)**: Logistic Regression, Decision Tree, KNN
- **Medium (1,000-10,000)**: Random Forest, XGBoost, SVM
- **Large (> 10,000)**: LightGBM, XGBoost, Neural Network

## 2. Goals
- **Maximum Accuracy**: XGBoost, LightGBM, CatBoost
- **Maximum Speed**: LightGBM, Extra Trees
- **Interpretability**: Decision Tree, Logistic Regression

## 3. Recommendations
1. Start with Random Forest
2. If need better → XGBoost/LightGBM
3. If need faster → LightGBM
4. If need interpretable → Decision Tree
""",
    "zh": """
# 🌳 如何选择合适的模型

## 1. 数据大小
- **小 (< 1,000)**: Logistic Regression, Decision Tree, KNN
- **中 (1,000-10,000)**: Random Forest, XGBoost, SVM
- **大 (> 10,000)**: LightGBM, XGBoost, Neural Network

## 2. 目标
- **最高准确度**: XGBoost, LightGBM, CatBoost
- **最快速度**: LightGBM, Extra Trees
- **可解释性**: Decision Tree, Logistic Regression

## 3. 建议
1. 从Random Forest开始
2. 如果需要更好 → XGBoost/LightGBM
3. 如果需要更快 → LightGBM
4. 如果需要可解释 → Decision Tree
"""
}


def get_guide(lang, guide_type):
    """Get guide content based on language"""
    if guide_type == "quick_start":
        return QUICK_START_GUIDE.get(lang, QUICK_START_GUIDE["th"])
    elif guide_type == "decision_tree":
        return DECISION_TREE.get(lang, DECISION_TREE["th"])
    return ""
