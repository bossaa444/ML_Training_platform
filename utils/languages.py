"""
Multi-language support for AI Training Platform
รองรับภาษาไทย, อังกฤษ, และจีน
"""

LANGUAGES = {
    "th": {
        "name": "ไทย 🇹🇭",
        "app_title": "🤖 AI Model Training Platform",
        "app_subtitle": "เลือก Model AI มาฝึกได้ง่ายๆ รองรับข้อมูลทุกประเภท",
        "settings": "⚙️ การตั้งค่า",
        "language": "ภาษา",
        
        # Data types
        "data_type": "ประเภทข้อมูล",
        "tabular": "ตัวเลข (Tabular)",
        "text": "ข้อความ (Text)",
        "image": "ภาพ (Image)",
        "audio": "เสียง (Audio/Sound)",
        "signal": "สัญญาณ (Signal)",
        "object_detection": "Object Detection (YOLO)",
        
        # Problem types
        "problem_type": "ประเภทปัญหา",
        "classification": "Classification (จำแนกประเภท)",
        "regression": "Regression (ทำนายค่า)",
        "recognition": "Recognition (รู้จำ/ตรวจจับ)",
        
        # Tabs
        "tab_home": "🏠 หน้าหลัก",
        "tab_readme": "📖 README",
        "tab_guide": "📚 คู่มือการใช้งาน",
        "tab_decision": "🌳 วิธีเลือก Model",
        
        # Common
        "loading_system": "🔄 กำลังโหลดระบบ...",
        "loading_readme": "📖 กำลังโหลด README...",
        "loading_module": "🔄 กำลังโหลด {} module...",
        "upload_file": "อัปโหลดไฟล์",
        "train_model": "🚀 เริ่มฝึก Model",
        "training": "กำลังฝึก Model...",
        "success": "✅ ฝึก Model สำเร็จ!",
        "error": "❌ เกิดข้อผิดพลาด",
        "download_model": "💾 ดาวน์โหลด Model",
        "test_model": "🔮 ทดสอบ Model",
        "predict": "ทำนาย",
        "prediction_result": "**ผลการทำนาย:**",
        
        # Metrics
        "accuracy": "Accuracy",
        "precision": "Precision",
        "recall": "Recall",
        "f1_score": "F1-Score",
        "rmse": "RMSE",
        "mse": "MSE",
        "mae": "MAE",
        "r2_score": "R² Score",
        
        # Advanced mode
        "advanced_mode": "🔧 Advanced Mode",
        "advanced_mode_help": "เปิดใช้งานการตั้งค่าขั้นสูงสำหรับ fine-tuning model",
        
        # Results
        "results": "📈 ผลลัพธ์การฝึก",
        "model_used": "Model ที่ใช้",
        "confusion_matrix": "Confusion Matrix",
        "classification_report": "Classification Report",
        "training_history": "📈 Training History",
        "per_class_metrics": "📊 Per-Class Metrics",
        
        # Text Model
        "select_method": "เลือกวิธีการ Classification",
        "select_model": "เลือก ML Model",
        "max_features": "Max Features",
        "text_column": "เลือกคอลัมน์ข้อความ",
        "label_column": "เลือกคอลัมน์ Label",
        "sample_data": "ตัวอย่างข้อมูล",
        "data_statistics": "📊 สถิติข้อมูล",
        "total_data": "จำนวนข้อมูลทั้งหมด",
        "num_classes": "จำนวน Classes",
        "complete_data": "ข้อมูลที่สมบูรณ์",
        "class_distribution": "การกระจายของ Classes",
        "training_settings": "🎯 การตั้งค่าการฝึก",
        "test_size_label": "ขนาดข้อมูลทดสอบ (%)",
        
        # Image Model
        "model_architecture": "เลือก Model Architecture",
        "num_epochs": "จำนวน Epochs",
        "sample_images": "🖼️ ตัวอย่างภาพ",
        "num_images": "จำนวนภาพ",
        "classes": "Classes",
        
        # Audio/Signal
        "analysis_type": "ประเภทการวิเคราะห์",
        "upload_audio": "อัพโหลดไฟล์เสียง (หลายไฟล์)",
        "upload_signal": "อัพโหลดไฟล์ CSV",
        "select_column": "เลือกคอลัมน์สัญญาณ",
        "waveform": "📊 Waveform",
        "spectrogram": "🎨 Spectrogram",
        "features": "📋 Features",
        
        # Object Detection
        "yolo_model": "เลือกขนาด YOLO Model",
        "confidence_threshold": "Confidence Threshold",
        "upload_image": "อัพโหลดภาพ",
        "original_image": "📷 ภาพต้นฉบับ",
        "detect_objects": "🔍 ตรวจจับวัตถุ",
        "detection_results": "🖼️ ผลลัพธ์การตรวจจับ",
        "detection_summary": "📊 สรุปผลการตรวจจับ",
        "total_objects": "จำนวนวัตถุทั้งหมด",
        "object_types": "ประเภทวัตถุ",
        "avg_confidence": "Confidence เฉลี่ย",
        "objects_by_class": "📈 จำนวนวัตถุแต่ละประเภท",
        "no_objects_found": "⚠️ ไม่พบวัตถุในภาพ",
        
        # Common messages
        "loading_data": "กำลังโหลดข้อมูล...",
        "processing": "กำลังประมวลผล...",
        "analyzing": "กำลังวิเคราะห์...",
        "detecting": "กำลังตรวจจับ...",
        "data_loaded": "โหลดข้อมูลสำเร็จ",
        "model_trained": "ฝึก Model สำเร็จ",
        "detection_complete": "ตรวจจับเสร็จสิ้น",
    },
    
    "en": {
        "name": "English 🇬🇧",
        "app_title": "🤖 AI Model Training Platform",
        "app_subtitle": "Easy AI Model Training for All Data Types",
        "settings": "⚙️ Settings",
        "language": "Language",
        
        # Data types
        "data_type": "Data Type",
        "tabular": "Tabular Data",
        "text": "Text Data",
        "image": "Image Data",
        "audio": "Audio/Sound Data",
        "signal": "Signal Data",
        "object_detection": "Object Detection (YOLO)",
        
        # Problem types
        "problem_type": "Problem Type",
        "classification": "Classification",
        "regression": "Regression",
        "recognition": "Recognition",
        
        # Tabs
        "tab_home": "🏠 Home",
        "tab_readme": "📖 README",
        "tab_guide": "📚 User Guide",
        "tab_decision": "🌳 Model Selection",
        
        # Common
        "loading_system": "🔄 Loading system...",
        "loading_readme": "📖 Loading README...",
        "loading_module": "🔄 Loading {} module...",
        "upload_file": "Upload File",
        "train_model": "🚀 Train Model",
        "training": "Training model...",
        "success": "✅ Model trained successfully!",
        "error": "❌ Error occurred",
        "download_model": "💾 Download Model",
        "test_model": "🔮 Test Model",
        "predict": "Predict",
        "prediction_result": "**Prediction Result:**",
        
        # Metrics
        "accuracy": "Accuracy",
        "precision": "Precision",
        "recall": "Recall",
        "f1_score": "F1-Score",
        "rmse": "RMSE",
        "mse": "MSE",
        "mae": "MAE",
        "r2_score": "R² Score",
        
        # Advanced mode
        "advanced_mode": "🔧 Advanced Mode",
        "advanced_mode_help": "Enable advanced settings for model fine-tuning",
        
        # Results
        "results": "📈 Training Results",
        "model_used": "Model Used",
        "confusion_matrix": "Confusion Matrix",
        "classification_report": "Classification Report",
        "training_history": "📈 Training History",
        "per_class_metrics": "📊 Per-Class Metrics",
        
        # Text Model
        "select_method": "Select Classification Method",
        "select_model": "Select ML Model",
        "max_features": "Max Features",
        "text_column": "Select Text Column",
        "label_column": "Select Label Column",
        "sample_data": "Data Sample",
        "data_statistics": "📊 Data Statistics",
        "total_data": "Total Data",
        "num_classes": "Number of Classes",
        "complete_data": "Complete Data",
        "class_distribution": "Class Distribution",
        "training_settings": "🎯 Training Settings",
        "test_size_label": "Test Size (%)",
        
        # Image Model
        "model_architecture": "Select Model Architecture",
        "num_epochs": "Number of Epochs",
        "sample_images": "🖼️ Sample Images",
        "num_images": "Number of Images",
        "classes": "Classes",
        
        # Audio/Signal
        "analysis_type": "Analysis Type",
        "upload_audio": "Upload Audio Files (Multiple)",
        "upload_signal": "Upload CSV File",
        "select_column": "Select Signal Column",
        "waveform": "📊 Waveform",
        "spectrogram": "🎨 Spectrogram",
        "features": "📋 Features",
        
        # Object Detection
        "yolo_model": "Select YOLO Model Size",
        "confidence_threshold": "Confidence Threshold",
        "upload_image": "Upload Image",
        "original_image": "📷 Original Image",
        "detect_objects": "🔍 Detect Objects",
        "detection_results": "🖼️ Detection Results",
        "detection_summary": "📊 Detection Summary",
        "total_objects": "Total Objects",
        "object_types": "Object Types",
        "avg_confidence": "Average Confidence",
        "objects_by_class": "📈 Objects by Class",
        "no_objects_found": "⚠️ No objects found in image",
        
        # Common messages
        "loading_data": "Loading data...",
        "processing": "Processing...",
        "analyzing": "Analyzing...",
        "detecting": "Detecting...",
        "data_loaded": "Data loaded successfully",
        "model_trained": "Model trained successfully",
        "detection_complete": "Detection complete",
    },
    
    "zh": {
        "name": "中文 🇨🇳",
        "app_title": "🤖 AI 模型训练平台",
        "app_subtitle": "轻松训练 AI 模型，支持所有数据类型",
        "settings": "⚙️ 设置",
        "language": "语言",
        
        # Data types
        "data_type": "数据类型",
        "tabular": "表格数据",
        "text": "文本数据",
        "image": "图像数据",
        "audio": "音频数据",
        "signal": "信号数据",
        "object_detection": "目标检测 (YOLO)",
        
        # Problem types
        "problem_type": "问题类型",
        "classification": "分类",
        "regression": "回归",
        "recognition": "识别",
        
        # Tabs
        "tab_home": "🏠 首页",
        "tab_readme": "📖 说明文档",
        "tab_guide": "📚 使用指南",
        "tab_decision": "🌳 模型选择",
        
        # Common
        "loading_system": "🔄 正在加载系统...",
        "loading_readme": "📖 正在加载说明文档...",
        "loading_module": "🔄 正在加载 {} 模块...",
        "upload_file": "上传文件",
        "train_model": "🚀 开始训练模型",
        "training": "正在训练模型...",
        "success": "✅ 模型训练成功！",
        "error": "❌ 发生错误",
        "download_model": "💾 下载模型",
        "test_model": "🔮 测试模型",
        "predict": "预测",
        "prediction_result": "**预测结果：**",
        
        # Metrics
        "accuracy": "准确率",
        "precision": "精确率",
        "recall": "召回率",
        "f1_score": "F1分数",
        "rmse": "均方根误差",
        "mse": "均方误差",
        "mae": "平均绝对误差",
        "r2_score": "R²分数",
        
        # Advanced mode
        "advanced_mode": "🔧 高级模式",
        "advanced_mode_help": "启用高级设置以微调模型",
        
        # Results
        "results": "📈 训练结果",
        "model_used": "使用的模型",
        "confusion_matrix": "混淆矩阵",
        "classification_report": "分类报告",
        "training_history": "📈 训练历史",
        "per_class_metrics": "📊 各类别指标",
        
        # Text Model
        "select_method": "选择分类方法",
        "select_model": "选择机器学习模型",
        "max_features": "最大特征数",
        "text_column": "选择文本列",
        "label_column": "选择标签列",
        "sample_data": "数据样本",
        "data_statistics": "📊 数据统计",
        "total_data": "总数据量",
        "num_classes": "类别数量",
        "complete_data": "完整数据",
        "class_distribution": "类别分布",
        "training_settings": "🎯 训练设置",
        "test_size_label": "测试集大小 (%)",
        
        # Image Model
        "model_architecture": "选择模型架构",
        "num_epochs": "训练轮数",
        "sample_images": "🖼️ 示例图像",
        "num_images": "图像数量",
        "classes": "类别",
        
        # Audio/Signal
        "analysis_type": "分析类型",
        "upload_audio": "上传音频文件（多个）",
        "upload_signal": "上传 CSV 文件",
        "select_column": "选择信号列",
        "waveform": "📊 波形",
        "spectrogram": "🎨 频谱图",
        "features": "📋 特征",
        
        # Object Detection
        "yolo_model": "选择 YOLO 模型大小",
        "confidence_threshold": "置信度阈值",
        "upload_image": "上传图像",
        "original_image": "📷 原始图像",
        "detect_objects": "🔍 检测物体",
        "detection_results": "🖼️ 检测结果",
        "detection_summary": "📊 检测摘要",
        "total_objects": "物体总数",
        "object_types": "物体类型",
        "avg_confidence": "平均置信度",
        "objects_by_class": "📈 各类别物体数量",
        "no_objects_found": "⚠️ 图像中未找到物体",
        
        # Common messages
        "loading_data": "正在加载数据...",
        "processing": "正在处理...",
        "analyzing": "正在分析...",
        "detecting": "正在检测...",
        "data_loaded": "数据加载成功",
        "model_trained": "模型训练成功",
        "detection_complete": "检测完成",
    }
}


def get_text(lang_code, key, default=None):
    """Get translated text for a given key"""
    if lang_code not in LANGUAGES:
        lang_code = "th"
    
    text = LANGUAGES[lang_code].get(key)
    if text is None and default is not None:
        return default
    return text or key


def get_language_options():
    """Get list of available languages"""
    return {code: lang["name"] for code, lang in LANGUAGES.items()}


# Data type help text in multiple languages
DATA_TYPE_HELP = {
    "th": """ℹ️ **ประเภทข้อมูล**

• **ตัวเลข (Tabular)** - ข้อมูลในรูปแบบตาราง (CSV, Excel)
• **ข้อความ (Text)** - ข้อความ, บทความ, รีวิว
• **ภาพ (Image)** - รูปภาพ, ภาพถ่าย
• **เสียง (Audio/Sound)** - ไฟล์เสียง, เพลง, คำพูด
• **สัญญาณ (Signal)** - Time series, sensor data, waveforms
• **Object Detection** - ตรวจจับวัตถุในภาพ""",
    
    "en": """ℹ️ **Data Types**

• **Tabular Data** - Structured data (CSV, Excel)
• **Text Data** - Text, articles, reviews
• **Image Data** - Pictures, photos
• **Audio/Sound Data** - Audio files, music, speech
• **Signal Data** - Time series, sensor data, waveforms
• **Object Detection** - Detect objects in images""",
    
    "zh": """ℹ️ **数据类型**

• **表格数据** - 结构化数据 (CSV, Excel)
• **文本数据** - 文本、文章、评论
• **图像数据** - 图片、照片
• **音频数据** - 音频文件、音乐、语音
• **信号数据** - 时间序列、传感器数据、波形
• **目标检测** - 检测图像中的物体"""
}


# Problem type help text in multiple languages
PROBLEM_TYPE_HELP = {
    "th": """ℹ️ **ประเภทปัญหา**

**Classification (จำแนกประเภท)**
• ทำนายหมวดหมู่/กลุ่ม
• Output: หมวดหมู่ (discrete)
• ตัวอย่าง: spam/not spam, แมว/หมา/นก, ผ่าน/ไม่ผ่าน
• เหมาะกับ: Tabular, Text, Image

**Regression (ทำนายค่า)**
• ทำนายตัวเลขต่อเนื่อง
• Output: ตัวเลข (continuous)
• ตัวอย่าง: ราคาบ้าน, อุณหภูมิ, คะแนนสอบ, ยอดขาย
• เหมาะกับ: Tabular, Signal

**Recognition (รู้จำ/ตรวจจับ)**
• รู้จำรูปแบบ, ตรวจจับเหตุการณ์, ระบุตัวตน
• Output: ตำแหน่ง, ความมั่นใจ, ป้ายกำกับ
• ตัวอย่าง: Speech Recognition, Object Detection, Face Recognition
• เหมาะกับ: Audio, Signal, Image, Object Detection

**เลือกอย่างไร?**
• จำแนกหมวดหมู่ → Classification
• ทำนายตัวเลข → Regression
• รู้จำ/ตรวจจับ → Recognition""",
    
    "en": """ℹ️ **Problem Types**

**Classification**
• Predict categories/groups
• Output: Categories (discrete)
• Examples: spam/not spam, cat/dog/bird, pass/fail
• Suitable for: Tabular, Text, Image

**Regression**
• Predict continuous values
• Output: Numbers (continuous)
• Examples: house prices, temperature, test scores, sales
• Suitable for: Tabular, Signal

**Recognition**
• Pattern recognition, event detection, identification
• Output: Location, confidence, labels
• Examples: Speech Recognition, Object Detection, Face Recognition
• Suitable for: Audio, Signal, Image, Object Detection

**How to choose?**
• Classify categories → Classification
• Predict numbers → Regression
• Recognize/Detect → Recognition""",
    
    "zh": """ℹ️ **问题类型**

**分类 (Classification)**
• 预测类别/组别
• 输出：类别（离散值）
• 示例：垃圾邮件/正常邮件、猫/狗/鸟、通过/不通过
• 适用于：表格、文本、图像

**回归 (Regression)**
• 预测连续值
• 输出：数字（连续值）
• 示例：房价、温度、考试分数、销售额
• 适用于：表格、信号

**识别 (Recognition)**
• 模式识别、事件检测、身份识别
• 输出：位置、置信度、标签
• 示例：语音识别、目标检测、人脸识别
• 适用于：音频、信号、图像、目标检测

**如何选择？**
• 分类类别 → 分类
• 预测数字 → 回归
• 识别/检测 → 识别"""
}
