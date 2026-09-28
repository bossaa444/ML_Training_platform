"""
Text Classification Module
รองรับ TF-IDF + ML, BERT, GPT
"""

import streamlit as st
import pandas as pd
import numpy as np
from sklearn.model_selection import train_test_split
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics import accuracy_score, classification_report, confusion_matrix
from sklearn.linear_model import LogisticRegression
from sklearn.ensemble import RandomForestClassifier
from sklearn.svm import SVC
from sklearn.naive_bayes import MultinomialNB
import pickle
import seaborn as sns
import matplotlib.pyplot as plt

# Import config loader
try:
    from utils.config_loader import get_text_config, get_training_config
    CONFIG_AVAILABLE = True
except ImportError:
    CONFIG_AVAILABLE = False

# Check for optional libraries
try:
    from transformers import AutoTokenizer, AutoModelForSequenceClassification, Trainer, TrainingArguments
    import torch
    TRANSFORMERS_AVAILABLE = True
except ImportError:
    TRANSFORMERS_AVAILABLE = False

try:
    import openai
    OPENAI_AVAILABLE = True
except ImportError:
    OPENAI_AVAILABLE = False


def handle_text_data(problem_type, sidebar=None, lang="th"):
    """Main function สำหรับ Text Classification"""
    headers = {
        "th": "📝 ข้อมูลข้อความ (Text Data)",
        "en": "📝 Text Data",
        "zh": "📝 文本数据"
    }
    st.header(headers.get(lang, headers["th"]))
    
    subtitles = {
        "th": "### จำแนกหมวดหมู่ข้อความด้วย AI - รองรับภาษาไทยและอังกฤษ",
        "en": "### AI-Powered Text Classification - Supports Thai and English",
        "zh": "### AI 文本分类 - 支持泰语和英语"
    }
    st.markdown(subtitles.get(lang, subtitles["th"]))
    
    # Load config
    text_config = {}
    if CONFIG_AVAILABLE:
        text_config = get_text_config()
    
    # Get default values from config
    default_max_features = text_config.get('max_features', 5000)
    default_test_size = text_config.get('test_size', 0.2)
    tfidf_config = text_config.get('tfidf', {})
    
    # Sidebar settings
    if sidebar is None:
        sidebar = st.sidebar
    
    with sidebar:
        st.divider()
        subheaders = {
            "th": "📝 Text Settings",
            "en": "📝 Text Settings",
            "zh": "📝 文本设置"
        }
        st.subheader(subheaders.get(lang, subheaders["th"]))
        
        # Advanced Mode Toggle
        advanced_labels = {
            "th": "🔧 Advanced Mode",
            "en": "🔧 Advanced Mode",
            "zh": "🔧 高级模式"
        }
        advanced_help = {
            "th": "เปิดใช้งานการตั้งค่าขั้นสูงสำหรับ fine-tuning model",
            "en": "Enable advanced settings for model fine-tuning",
            "zh": "启用高级设置以微调模型"
        }
        advanced_mode = st.checkbox(
            advanced_labels.get(lang, advanced_labels["th"]),
            value=False,
            help=advanced_help.get(lang, advanced_help["th"])
        )
        
        method_labels = {
            "th": "เลือกวิธีการ Classification",
            "en": "Select Classification Method",
            "zh": "选择分类方法"
        }
        method = st.selectbox(
            method_labels.get(lang, method_labels["th"]),
            ["TF-IDF + ML", "BERT (Transformers)", "GPT (OpenAI)"],
            help="ℹ️ **วิธีการ Classification**\n\n"
                 "• **TF-IDF + ML** - เร็ว เหมาะกับข้อมูลขนาดเล็ก-กลาง\n"
                 "• **BERT** - แม่นยำสูง เข้าใจบริบท (ต้องใช้ GPU)\n"
                 "• **GPT** - ใช้ OpenAI API (มีค่าใช้จ่าย)"
        )
        
        # Store advanced params
        advanced_params = {}
        
        if method == "TF-IDF + ML":
            max_features = st.slider(
                "Max Features", 
                100, 10000, default_max_features,
                help="ℹ️ **Max Features**\n\n"
                     "จำนวนคำสูงสุดที่จะใช้ในการวิเคราะห์\n\n"
                     "• **น้อย (100-1000)** - เร็ว แต่อาจพลาดรายละเอียด\n"
                     "• **กลาง (1000-5000)** - สมดุล (แนะนำ)\n"
                     "• **มาก (5000-10000)** - ละเอียด แต่ช้ากว่า"
            )
            
            model_choice = st.selectbox(
                "เลือก ML Model",
                ["Logistic Regression", "Random Forest", "SVM", "Naive Bayes"],
                help="ℹ️ **ML Models**\n\n"
                     "• **Logistic Regression** - เร็ว เหมาะกับข้อมูลเชิงเส้น\n"
                     "• **Random Forest** - แม่นยำ ทนต่อ noise\n"
                     "• **SVM** - ดีกับข้อมูลมิติสูง\n"
                     "• **Naive Bayes** - เร็วมาก เหมาะกับข้อความ"
            )
            
            # Advanced TF-IDF Settings
            if advanced_mode:
                st.markdown("---")
                st.markdown("**🔧 TF-IDF Advanced Settings**")
                
                # Get default ngram from config
                default_ngram = tfidf_config.get('ngram_range', [1, 2])
                ngram_options = ["(1,1) - Unigram", "(1,2) - Uni+Bigram", "(1,3) - Uni+Bi+Trigram", "(2,2) - Bigram only"]
                default_ngram_idx = 1  # Default to (1,2)
                if default_ngram == [1, 1]:
                    default_ngram_idx = 0
                elif default_ngram == [1, 3]:
                    default_ngram_idx = 2
                elif default_ngram == [2, 2]:
                    default_ngram_idx = 3
                
                advanced_params['ngram_range'] = st.selectbox(
                    "N-gram Range",
                    ngram_options,
                    index=default_ngram_idx,
                    help="ℹ️ **N-gram Range**\n\n"
                         "• **(1,1)** - คำเดี่ยว (เร็ว)\n"
                         "• **(1,2)** - คำเดี่ยว + คู่คำ (แนะนำ)\n"
                         "• **(1,3)** - รวมถึง 3 คำติดกัน (ละเอียด)\n"
                         "• **(2,2)** - เฉพาะคู่คำ"
                )
                
                advanced_params['min_df'] = st.slider(
                    "Min Document Frequency",
                    1, 10, tfidf_config.get('min_df', 1),
                    help="ℹ️ คำต้องปรากฏในอย่างน้อย N documents\n\nเพิ่มค่าเพื่อกรองคำที่หายาก"
                )
                
                default_max_df = tfidf_config.get('max_df', 1.0)
                advanced_params['max_df'] = st.slider(
                    "Max Document Frequency (%)",
                    50, 100, int(default_max_df * 100),
                    help="ℹ️ คำต้องปรากฏไม่เกิน N% ของ documents\n\nลดค่าเพื่อกรองคำที่พบบ่อยเกินไป"
                ) / 100
                
                advanced_params['use_idf'] = st.checkbox(
                    "Use IDF",
                    value=True,
                    help="ℹ️ ใช้ Inverse Document Frequency weighting"
                )
                
                advanced_params['sublinear_tf'] = st.checkbox(
                    "Sublinear TF Scaling",
                    value=False,
                    help="ℹ️ ใช้ log scaling สำหรับ term frequency"
                )
                
                st.markdown("**🔧 Model Hyperparameters**")
                
                if model_choice == "Logistic Regression":
                    advanced_params['C'] = st.slider(
                        "Regularization (C)",
                        0.01, 10.0, 1.0,
                        help="ℹ️ ค่า C ต่ำ = regularization มาก (ป้องกัน overfitting)"
                    )
                    advanced_params['solver'] = st.selectbox(
                        "Solver",
                        ["lbfgs", "liblinear", "saga"],
                        help="ℹ️ Algorithm สำหรับ optimization"
                    )
                    advanced_params['max_iter'] = st.number_input(
                        "Max Iterations",
                        100, 5000, 1000,
                        step=100
                    )
                
                elif model_choice == "Random Forest":
                    advanced_params['n_estimators'] = st.slider(
                        "Number of Trees",
                        10, 500, 100,
                        help="ℹ️ จำนวนต้นไม้ในป่า (มากขึ้น = แม่นขึ้นแต่ช้าขึ้น)"
                    )
                    advanced_params['max_depth'] = st.slider(
                        "Max Depth",
                        3, 50, 20,
                        help="ℹ️ ความลึกสูงสุดของต้นไม้ (ต่ำ = ป้องกัน overfitting)"
                    )
                    advanced_params['min_samples_split'] = st.slider(
                        "Min Samples Split",
                        2, 20, 2,
                        help="ℹ️ จำนวนตัวอย่างขั้นต่ำเพื่อแยก node"
                    )
                    advanced_params['min_samples_leaf'] = st.slider(
                        "Min Samples Leaf",
                        1, 10, 1,
                        help="ℹ️ จำนวนตัวอย่างขั้นต่ำใน leaf node"
                    )
                
                elif model_choice == "SVM":
                    advanced_params['C'] = st.slider(
                        "Regularization (C)",
                        0.01, 10.0, 1.0,
                        help="ℹ️ ค่า C สูง = fit ข้อมูลแน่นขึ้น"
                    )
                    advanced_params['kernel'] = st.selectbox(
                        "Kernel",
                        ["rbf", "linear", "poly"],
                        help="ℹ️ **Kernel Function**\n\n"
                             "• **rbf** - Radial Basis (แนะนำ)\n"
                             "• **linear** - เชิงเส้น (เร็ว)\n"
                             "• **poly** - Polynomial"
                    )
                    if advanced_params['kernel'] == 'rbf':
                        advanced_params['gamma'] = st.selectbox(
                            "Gamma",
                            ["scale", "auto"],
                            help="ℹ️ ผลกระทบของตัวอย่างเดี่ยว"
                        )
                
                elif model_choice == "Naive Bayes":
                    advanced_params['alpha'] = st.slider(
                        "Alpha (Smoothing)",
                        0.0, 2.0, 1.0,
                        step=0.1,
                        help="ℹ️ Laplace smoothing parameter (0 = ไม่มี smoothing)"
                    )
        
        elif method == "BERT (Transformers)":
            if not TRANSFORMERS_AVAILABLE:
                bert_error_msgs = {
                    "th": "⚠️ ต้องติดตั้ง transformers และ torch",
                    "en": "⚠️ transformers and torch required",
                    "zh": "⚠️ 需要安装 transformers 和 torch"
                }
                st.error(bert_error_msgs.get(lang, bert_error_msgs["th"]))
                st.code("pip install transformers torch")
                return
            
            bert_model = st.selectbox(
                "เลือก Pre-trained Model",
                ["bert-base-multilingual-cased", "bert-base-uncased"],
                help="ℹ️ **BERT Models**\n\n"
                     "• **multilingual-cased** - รองรับหลายภาษา รวมไทย\n"
                     "• **base-uncased** - ภาษาอังกฤษเท่านั้น"
            )
            epochs = st.slider(
                "Epochs", 
                1, 10, 3,
                help="ℹ️ **Epochs**\n\n"
                     "จำนวนรอบการฝึก\n\n"
                     "• **น้อย (1-3)** - เร็ว อาจ underfit\n"
                     "• **กลาง (3-5)** - สมดุล (แนะนำ)\n"
                     "• **มาก (5-10)** - อาจ overfit"
            )
            batch_size = st.selectbox(
                "Batch Size", 
                [8, 16, 32], 
                index=1,
                help="ℹ️ **Batch Size**\n\n"
                     "จำนวนตัวอย่างต่อรอบการอัพเดท\n\n"
                     "• **8** - ใช้ RAM น้อย เหมาะกับ GPU เล็ก\n"
                     "• **16** - สมดุล (แนะนำ)\n"
                     "• **32** - เร็วกว่า ต้องการ RAM มาก"
            )
        
        else:  # GPT
            if not OPENAI_AVAILABLE:
                openai_error_msgs = {
                    "th": "⚠️ ต้องติดตั้ง openai",
                    "en": "⚠️ openai required",
                    "zh": "⚠️ 需要安装 openai"
                }
                st.error(openai_error_msgs.get(lang, openai_error_msgs["th"]))
                st.code("pip install openai")
                return
            
            api_key = st.text_input(
                "OpenAI API Key", 
                type="password",
                help="ℹ️ **OpenAI API Key**\n\n"
                     "ต้องมี API Key จาก OpenAI\n"
                     "สมัครได้ที่: https://platform.openai.com/api-keys\n\n"
                     "⚠️ มีค่าใช้จ่ายตามการใช้งาน"
            )
    
    # Main content
    upload_labels = {
        "th": "อัปโหลดไฟล์ CSV",
        "en": "Upload CSV File",
        "zh": "上传 CSV 文件"
    }
    uploaded_file = st.file_uploader(upload_labels.get(lang, upload_labels["th"]), type=['csv'], key='text_csv')
    
    if uploaded_file is not None:
        loading_msgs = {
            "th": "📝 กำลังโหลดและประมวลผลข้อความ...",
            "en": "📝 Loading and processing text...",
            "zh": "📝 正在加载和处理文本..."
        }
        with st.spinner(loading_msgs.get(lang, loading_msgs["th"])):
            df = pd.read_csv(uploaded_file)
        
        success_msgs = {
            "th": f"✅ โหลดข้อมูลสำเร็จ: {len(df):,} rows",
            "en": f"✅ Data loaded successfully: {len(df):,} rows",
            "zh": f"✅ 数据加载成功：{len(df):,} 行"
        }
        st.success(success_msgs.get(lang, success_msgs["th"]))
        
        sample_labels = {
            "th": "ตัวอย่างข้อมูล",
            "en": "Data Sample",
            "zh": "数据样本"
        }
        st.subheader(sample_labels.get(lang, sample_labels["th"]))
        st.dataframe(df.head(10))
        
        # Column selection
        col1, col2 = st.columns(2)
        text_col_labels = {
            "th": "เลือกคอลัมน์ข้อความ",
            "en": "Select Text Column",
            "zh": "选择文本列"
        }
        label_col_labels = {
            "th": "เลือกคอลัมน์ Label",
            "en": "Select Label Column",
            "zh": "选择标签列"
        }
        with col1:
            text_column = st.selectbox(
                text_col_labels.get(lang, text_col_labels["th"]), 
                df.columns
            )
        with col2:
            label_column = st.selectbox(
                label_col_labels.get(lang, label_col_labels["th"]), 
                df.columns
            )
        
        if text_column and label_column:
            # Display statistics
            stats_labels = {
                "th": "📊 สถิติข้อมูล",
                "en": "📊 Data Statistics",
                "zh": "📊 数据统计"
            }
            st.subheader(stats_labels.get(lang, stats_labels["th"]))
            
            total_labels = {
                "th": "จำนวนข้อมูลทั้งหมด",
                "en": "Total Data",
                "zh": "总数据量"
            }
            classes_labels = {
                "th": "จำนวน Classes",
                "en": "Number of Classes",
                "zh": "类别数量"
            }
            complete_labels = {
                "th": "ข้อมูลที่สมบูรณ์",
                "en": "Complete Data",
                "zh": "完整数据"
            }
            col1, col2, col3 = st.columns(3)
            with col1:
                st.metric(total_labels.get(lang, total_labels["th"]), len(df))
            with col2:
                st.metric(classes_labels.get(lang, classes_labels["th"]), df[label_column].nunique())
            with col3:
                st.metric(complete_labels.get(lang, complete_labels["th"]), len(df.dropna()))
            
            # Class distribution
            dist_labels = {
                "th": "การกระจายของ Classes",
                "en": "Class Distribution",
                "zh": "类别分布"
            }
            st.subheader(dist_labels.get(lang, dist_labels["th"]))
            class_dist = df[label_column].value_counts()
            st.bar_chart(class_dist)
            
            # Training parameters
            training_labels = {
                "th": "🎯 การตั้งค่าการฝึก",
                "en": "🎯 Training Settings",
                "zh": "🎯 训练设置"
            }
            st.subheader(training_labels.get(lang, training_labels["th"]))
            
            test_size_labels = {
                "th": "ขนาดข้อมูลทดสอบ (%)",
                "en": "Test Size (%)",
                "zh": "测试集大小 (%)"
            }
            test_size = st.slider(
                test_size_labels.get(lang, test_size_labels["th"]), 
                10, 50, 20, 
                key='text_test_size'
            ) / 100
            
            train_labels = {
                "th": "🚀 เริ่มฝึก Model",
                "en": "🚀 Train Model",
                "zh": "🚀 开始训练模型"
            }
            if st.button(train_labels.get(lang, train_labels["th"]), type="primary", key='text_train'):
                training_msgs = {
                    "th": "กำลังฝึก Model...",
                    "en": "Training model...",
                    "zh": "正在训练模型..."
                }
                with st.spinner(training_msgs.get(lang, training_msgs["th"])):
                    if method == "TF-IDF + ML":
                        result = train_tfidf_model(
                            df, text_column, label_column, 
                            model_choice, max_features, test_size, lang,
                            advanced_params if advanced_mode else {}
                        )
                    elif method == "BERT (Transformers)":
                        result = train_bert_model(
                            df, text_column, label_column,
                            bert_model, epochs, batch_size, test_size, lang
                        )
                    else:  # GPT
                        result = classify_with_gpt(
                            df, text_column, label_column, api_key, lang
                        )
                    
                    if result:
                        success_train_msgs = {
                            "th": "✅ ฝึก Model สำเร็จ!",
                            "en": "✅ Model trained successfully!",
                            "zh": "✅ 模型训练成功！"
                        }
                        st.success(success_train_msgs.get(lang, success_train_msgs["th"]))
                        display_results(result, method, lang)



    guide_title = {
        "th": "📚 คู่มือเลือก Model สำหรับข้อมูลข้อความ (Text)",
        "en": "📚 Model Selection Guide for Text Data",
        "zh": "📚 文本数据模型选择指南"
    }
    with st.expander(guide_title.get(lang, guide_title["th"])):
        if lang == "th":
            st.markdown("""
            | วิธีการ | ความเร็ว | ความแม่นยำ | ความซับซ้อน | แนะนำสำหรับ |
            |---|---|---|---|---|
            | **TF-IDF + ML** | ⚡⚡⚡ | ⭐⭐⭐ | ⭐⭐ | **เริ่มต้น**, ข้อมูลขนาดเล็ก-กลาง, รวดเร็ว |
            | **BERT (Transformers)** | ⚡ | ⭐⭐⭐⭐⭐ | ⭐⭐⭐⭐ | **ต้องการความแม่นยำสูงสุด**, เข้าใจบริบท, (ต้องใช้ GPU) |
            | **GPT (OpenAI)** | ⚡⚡ | ⭐⭐⭐⭐ | ⭐⭐⭐⭐⭐ | **งานสร้างสรรค์**, Few-shot learning, (มีค่าใช้จ่าย) |

            **คำแนะนำ:**
            - **ข้อมูลทั่วไป, ต้นแบบเร็วๆ:** `TF-IDF + Naive Bayes` หรือ `TF-IDF + Logistic Regression`
            - **ต้องการความแม่นยำสูง (มี GPU):** `BERT`
            - **ข้อมูลน้อยและต้องการผลลัพธ์เร็ว:** `TF-IDF + ML`
            - **ต้องการทดลองกับโมเดลภาษาขนาดใหญ่:** `GPT (OpenAI)` (ต้องใช้ API Key)
            
            *หมายเหตุ: ขณะนี้ BERT และ GPT ยังอยู่ในช่วงพัฒนา*
            """)
        elif lang == "en":
            st.markdown("""
            | Method | Speed | Accuracy | Complexity | Recommended For |
            |---|---|---|---|---|
            | **TF-IDF + ML** | ⚡⚡⚡ | ⭐⭐⭐ | ⭐⭐ | **Getting started**, small-medium data, fast |
            | **BERT (Transformers)** | ⚡ | ⭐⭐⭐⭐⭐ | ⭐⭐⭐⭐ | **Highest accuracy**, context understanding, (requires GPU) |
            | **GPT (OpenAI)** | ⚡⚡ | ⭐⭐⭐⭐ | ⭐⭐⭐⭐⭐ | **Creative tasks**, Few-shot learning, (has cost) |

            **Recommendations:**
            - **General data, quick prototype:** `TF-IDF + Naive Bayes` or `TF-IDF + Logistic Regression`
            - **Need high accuracy (have GPU):** `BERT`
            - **Small data, need fast results:** `TF-IDF + ML`
            - **Want to try large language models:** `GPT (OpenAI)` (requires API Key)
            
            *Note: BERT and GPT are currently under development*
            """)
        else:  # Chinese
            st.markdown("""
            | 方法 | 速度 | 准确度 | 复杂度 | 推荐用于 |
            |---|---|---|---|---|
            | **TF-IDF + ML** | ⚡⚡⚡ | ⭐⭐⭐ | ⭐⭐ | **入门**，中小数据，快速 |
            | **BERT (Transformers)** | ⚡ | ⭐⭐⭐⭐⭐ | ⭐⭐⭐⭐ | **最高准确度**，理解上下文，(需要GPU) |
            | **GPT (OpenAI)** | ⚡⚡ | ⭐⭐⭐⭐ | ⭐⭐⭐⭐⭐ | **创意任务**，Few-shot学习，(有费用) |

            **建议：**
            - **一般数据，快速原型：** `TF-IDF + Naive Bayes` 或 `TF-IDF + Logistic Regression`
            - **需要高准确度（有GPU）：** `BERT`
            - **数据少，需要快速结果：** `TF-IDF + ML`
            - **想尝试大语言模型：** `GPT (OpenAI)`（需要API Key）
            
            *注意：BERT和GPT目前正在开发中*
            """)


def train_tfidf_model(df, text_col, label_col, model_name, max_features, test_size, lang="th", advanced_params=None):
    """ฝึก model ด้วย TF-IDF + ML"""
    try:
        if advanced_params is None:
            advanced_params = {}
        
        X = df[text_col].fillna("")
        y = df[label_col]
        
        X_train, X_test, y_train, y_test = train_test_split(
            X, y, test_size=test_size, random_state=42, stratify=y
        )
        
        # Parse ngram_range
        ngram_range = (1, 1)
        if 'ngram_range' in advanced_params:
            ngram_str = advanced_params['ngram_range']
            if "(1,2)" in ngram_str:
                ngram_range = (1, 2)
            elif "(1,3)" in ngram_str:
                ngram_range = (1, 3)
            elif "(2,2)" in ngram_str:
                ngram_range = (2, 2)
        
        # Create TF-IDF vectorizer with advanced params
        vectorizer = TfidfVectorizer(
            max_features=max_features,
            ngram_range=ngram_range,
            min_df=advanced_params.get('min_df', 1),
            max_df=advanced_params.get('max_df', 1.0),
            use_idf=advanced_params.get('use_idf', True),
            sublinear_tf=advanced_params.get('sublinear_tf', False)
        )
        X_train_tfidf = vectorizer.fit_transform(X_train)
        X_test_tfidf = vectorizer.transform(X_test)
        
        # Create model with advanced params
        if model_name == "Logistic Regression":
            model = LogisticRegression(
                max_iter=advanced_params.get('max_iter', 1000),
                C=advanced_params.get('C', 1.0),
                solver=advanced_params.get('solver', 'lbfgs')
            )
        elif model_name == "Random Forest":
            model = RandomForestClassifier(
                n_estimators=advanced_params.get('n_estimators', 100),
                max_depth=advanced_params.get('max_depth', None) if advanced_params.get('max_depth', 20) == 50 else advanced_params.get('max_depth', 20),
                min_samples_split=advanced_params.get('min_samples_split', 2),
                min_samples_leaf=advanced_params.get('min_samples_leaf', 1)
            )
        elif model_name == "SVM":
            model = SVC(
                probability=True,
                C=advanced_params.get('C', 1.0),
                kernel=advanced_params.get('kernel', 'rbf'),
                gamma=advanced_params.get('gamma', 'scale')
            )
        else:  # Naive Bayes
            model = MultinomialNB(
                alpha=advanced_params.get('alpha', 1.0)
            )
        
        model.fit(X_train_tfidf, y_train)
        y_pred = model.predict(X_test_tfidf)
        
        accuracy = accuracy_score(y_test, y_pred)
        report = classification_report(y_test, y_pred, output_dict=True, zero_division=0)
        cm = confusion_matrix(y_test, y_pred)
        
        return {
            "model": model,
            "vectorizer": vectorizer,
            "model_name": model_name,
            "accuracy": accuracy,
            "report": report,
            "confusion_matrix": cm,
            "y_test": y_test,
            "y_pred": y_pred,
            "classes": model.classes_,
            "advanced_params": advanced_params
        }
        
    except Exception as e:
        from utils.error_handler import display_training_error
        display_training_error(e, lang)
        return None


def train_bert_model(df, text_col, label_col, model_name, epochs, batch_size, test_size, lang="th"):
    """ฝึก model ด้วย BERT"""
    bert_dev_msgs = {
        "th": "🚧 BERT training กำลังพัฒนา - ใช้ TF-IDF + ML แทนได้ครับ",
        "en": "🚧 BERT training is under development - use TF-IDF + ML instead",
        "zh": "🚧 BERT 训练正在开发中 - 请使用 TF-IDF + ML"
    }
    st.info(bert_dev_msgs.get(lang, bert_dev_msgs["th"]))
    return None


def classify_with_gpt(df, text_col, label_col, api_key, lang="th"):
    """จำแนกข้อความด้วย GPT"""
    gpt_dev_msgs = {
        "th": "🚧 GPT classification กำลังพัฒนา - ใช้ TF-IDF + ML แทนได้ครับ",
        "en": "🚧 GPT classification is under development - use TF-IDF + ML instead",
        "zh": "🚧 GPT 分类正在开发中 - 请使用 TF-IDF + ML"
    }
    st.info(gpt_dev_msgs.get(lang, gpt_dev_msgs["th"]))
    return None


def display_results(result, method, lang="th"):
    """แสดงผลลัพธ์"""
    result_labels = {
        "th": "📈 ผลลัพธ์การฝึก",
        "en": "📈 Training Results",
        "zh": "📈 训练结果"
    }
    st.subheader(result_labels.get(lang, result_labels["th"]))
    
    col1, col2 = st.columns(2)
    with col1:
        st.metric("Model", result["model_name"])
        
        col_acc, col_info = st.columns([3, 1])
        with col_acc:
            st.metric("Accuracy", f"{result['accuracy']:.4f}")
        with col_info:
            st.markdown("")
            st.markdown("")
            accuracy_help = {
                "th": """
                **Accuracy (ความแม่นยำ)**
                
                สัดส่วนของข้อความที่จำแนกถูกต้อง
                
                **ค่าที่ดี:**
                - 0.90-1.00 = ดีมาก
                - 0.80-0.89 = ดี
                - 0.70-0.79 = พอใช้
                - < 0.70 = ควรปรับปรุง
                """,
                "en": """
                **Accuracy**
                
                Proportion of correctly classified texts
                
                **Good values:**
                - 0.90-1.00 = Excellent
                - 0.80-0.89 = Good
                - 0.70-0.79 = Fair
                - < 0.70 = Needs improvement
                """,
                "zh": """
                **准确率**
                
                正确分类文本的比例
                
                **好的值:**
                - 0.90-1.00 = 优秀
                - 0.80-0.89 = 好
                - 0.70-0.79 = 一般
                - < 0.70 = 需要改进
                """
            }
            with st.popover("ℹ️"):
                st.markdown(accuracy_help.get(lang, accuracy_help["th"]))
    
    with col2:
        report_label = {
            "th": "**Classification Report**",
            "en": "**Classification Report**",
            "zh": "**分类报告**"
        }
        st.markdown(report_label.get(lang, report_label["th"]))
        
        metrics_expander_label = {
            "th": "ℹ️ คำอธิบาย Metrics",
            "en": "ℹ️ Metrics Explanation",
            "zh": "ℹ️ 指标说明"
        }
        metrics_content = {
            "th": """
            **Precision** - ความแม่นยำของการทำนาย
            **Recall** - ความครอบคลุม
            **F1-Score** - ค่าเฉลี่ยฮาร์มอนิก
            **Support** - จำนวนตัวอย่าง
            """,
            "en": """
            **Precision** - Prediction accuracy
            **Recall** - Coverage
            **F1-Score** - Harmonic mean
            **Support** - Number of samples
            """,
            "zh": """
            **Precision** - 预测准确度
            **Recall** - 覆盖率
            **F1-Score** - 调和平均值
            **Support** - 样本数量
            """
        }
        with st.expander(metrics_expander_label.get(lang, metrics_expander_label["th"]), expanded=False):
            st.markdown(metrics_content.get(lang, metrics_content["th"]))
        
        report_df = pd.DataFrame(result['report']).transpose()
        st.dataframe(report_df)
    
    # Visualizations
    analysis_label = {
        "th": "**📊 Classification Analysis**",
        "en": "**📊 Classification Analysis**",
        "zh": "**📊 分类分析**"
    }
    st.markdown(analysis_label.get(lang, analysis_label["th"]))
    
    y_test = result['y_test']
    y_pred = result['y_pred']
    classes = result['classes']
    
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14, 5))
    
    # Confusion Matrix
    cm = result['confusion_matrix']
    sns.heatmap(cm, annot=True, fmt='d', cmap='Blues', ax=ax1,
                xticklabels=classes, yticklabels=classes)
    ax1.set_xlabel('Predicted')
    ax1.set_ylabel('Actual')
    ax1.set_title('Confusion Matrix')
    
    # Per-Class Metrics
    report = result['report']
    class_names = [k for k in report.keys() if k not in ['accuracy', 'macro avg', 'weighted avg']]
    
    if class_names:
        metrics_data = {
            'Precision': [report[c]['precision'] for c in class_names],
            'Recall': [report[c]['recall'] for c in class_names],
            'F1-Score': [report[c]['f1-score'] for c in class_names]
        }
        
        x = range(len(class_names))
        width = 0.25
        
        ax2.bar([i - width for i in x], metrics_data['Precision'], width, label='Precision', alpha=0.8)
        ax2.bar(x, metrics_data['Recall'], width, label='Recall', alpha=0.8)
        ax2.bar([i + width for i in x], metrics_data['F1-Score'], width, label='F1-Score', alpha=0.8)
        
        ax2.set_xlabel('Class')
        ax2.set_ylabel('Score')
        ax2.set_title('Per-Class Metrics')
        ax2.set_xticks(x)
        ax2.set_xticklabels(class_names, rotation=45, ha='right')
        ax2.legend()
        ax2.set_ylim([0, 1.1])
        ax2.grid(True, alpha=0.3, axis='y')
    
    plt.tight_layout()
    st.pyplot(fig)
    
    # Download model
    download_labels = {
        "th": "💾 ดาวน์โหลด Model",
        "en": "💾 Download Model",
        "zh": "💾 下载模型"
    }
    st.subheader(download_labels.get(lang, download_labels["th"]))
    model_data = {
        "model": result["model"],
        "vectorizer": result["vectorizer"],
        "classes": result["classes"]
    }
    model_bytes = pickle.dumps(model_data)
    
    download_btn_labels = {
        "th": "ดาวน์โหลด Model (.pkl)",
        "en": "Download Model (.pkl)",
        "zh": "下载模型 (.pkl)"
    }
    st.download_button(
        label=download_btn_labels.get(lang, download_btn_labels["th"]),
        data=model_bytes,
        file_name=f"text_classifier_{result['model_name'].replace(' ', '_')}.pkl",
        mime="application/octet-stream"
    )
    
    # Prediction interface
    test_labels = {
        "th": "🔮 ทดสอบ Model",
        "en": "🔮 Test Model",
        "zh": "🔮 测试模型"
    }
    st.subheader(test_labels.get(lang, test_labels["th"]))
    
    test_input_labels = {
        "th": "ใส่ข้อความที่ต้องการทดสอบ",
        "en": "Enter text to test",
        "zh": "输入要测试的文本"
    }
    test_text = st.text_area(test_input_labels.get(lang, test_input_labels["th"]), key='text_test_input')
    
    predict_btn_labels = {
        "th": "ทำนาย",
        "en": "Predict",
        "zh": "预测"
    }
    if test_text and st.button(predict_btn_labels.get(lang, predict_btn_labels["th"]), key='text_predict'):
        text_tfidf = result["vectorizer"].transform([test_text])
        prediction = result["model"].predict(text_tfidf)[0]
        
        if hasattr(result["model"], "predict_proba"):
            proba = result["model"].predict_proba(text_tfidf)[0]
            
            result_msgs = {
                "th": f"**ผลการทำนาย:** {prediction}",
                "en": f"**Prediction:** {prediction}",
                "zh": f"**预测结果：** {prediction}"
            }
            st.success(result_msgs.get(lang, result_msgs["th"]))
            
            confidence_labels = {
                "th": "ความมั่นใจ",
                "en": "Confidence",
                "zh": "置信度"
            }
            st.subheader(confidence_labels.get(lang, confidence_labels["th"]))
            proba_df = pd.DataFrame({
                "Class": result["classes"],
                "Probability": proba
            }).sort_values("Probability", ascending=False)
            
            st.dataframe(proba_df)
        else:
            result_msgs = {
                "th": f"**ผลการทำนาย:** {prediction}",
                "en": f"**Prediction:** {prediction}",
                "zh": f"**预测结果：** {prediction}"
            }
            st.success(result_msgs.get(lang, result_msgs["th"]))
