"""
Tabular Data Model Module
รองรับ Classification และ Regression สำหรับข้อมูลตาราง
"""

import streamlit as st
import pandas as pd
import numpy as np
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import StandardScaler, LabelEncoder
from sklearn.metrics import accuracy_score, mean_squared_error, classification_report, r2_score, mean_absolute_error, confusion_matrix
from sklearn.linear_model import LinearRegression, LogisticRegression, Ridge, Lasso, ElasticNet
from sklearn.ensemble import (RandomForestClassifier, RandomForestRegressor,
                              GradientBoostingClassifier, GradientBoostingRegressor,
                              AdaBoostClassifier, AdaBoostRegressor,
                              ExtraTreesClassifier, ExtraTreesRegressor)
from sklearn.svm import SVC, SVR
from sklearn.tree import DecisionTreeClassifier, DecisionTreeRegressor
from sklearn.neighbors import KNeighborsClassifier, KNeighborsRegressor
from sklearn.naive_bayes import GaussianNB
import pickle
import matplotlib.pyplot as plt
import seaborn as sns

# Import config loader
try:
    from utils.config_loader import get_tabular_config, get_training_config
    CONFIG_AVAILABLE = True
except ImportError:
    CONFIG_AVAILABLE = False

# Optional libraries
try:
    from xgboost import XGBClassifier, XGBRegressor
    XGBOOST_AVAILABLE = True
except ImportError:
    XGBOOST_AVAILABLE = False

try:
    from lightgbm import LGBMClassifier, LGBMRegressor
    LIGHTGBM_AVAILABLE = True
except ImportError:
    LIGHTGBM_AVAILABLE = False

try:
    from catboost import CatBoostClassifier, CatBoostRegressor
    CATBOOST_AVAILABLE = True
except ImportError:
    CATBOOST_AVAILABLE = False

try:
    import tensorflow as tf
    from tensorflow import keras
    from tensorflow.keras.models import Sequential
    from tensorflow.keras.layers import Dense, Dropout
    from tensorflow.keras.optimizers import Adam
    from tensorflow.keras.callbacks import EarlyStopping
    TENSORFLOW_AVAILABLE = True
except ImportError:
    TENSORFLOW_AVAILABLE = False

from model_guide import MODEL_DESCRIPTIONS, get_model_recommendation


def handle_tabular_data(problem_type, sidebar=None, lang="th"):
    """Main function สำหรับจัดการข้อมูล Tabular"""
    from utils.languages import get_text
    
    # Header based on language
    headers = {
        "th": "📊 ข้อมูลตัวเลข (Tabular Data)",
        "en": "📊 Tabular Data",
        "zh": "📊 表格数据"
    }
    st.header(headers.get(lang, headers["th"]))
    
    # Load config
    tabular_config = {}
    if CONFIG_AVAILABLE:
        tabular_config = get_tabular_config(problem_type=problem_type)
    
    # Get default values from config
    default_test_size = tabular_config.get('test_size', 0.2)
    default_random_state = tabular_config.get('random_state', 42)
    default_validation_split = tabular_config.get('validation_split', 0.2)
    
    # Sidebar settings - แสดงทันที
    if sidebar is None:
        sidebar = st.sidebar
    
    models_dict = _get_models_dict(problem_type)
    
    with sidebar:
        st.divider()
        
        # Subheader based on language
        subheaders = {
            "th": "📊 Tabular Settings",
            "en": "📊 Tabular Settings",
            "zh": "📊 表格设置"
        }
        st.subheader(subheaders.get(lang, subheaders["th"]))
        
        # Model selection label
        model_labels = {
            "th": "เลือก Model",
            "en": "Select Model",
            "zh": "选择模型"
        }
        selected_model_name = st.selectbox(model_labels.get(lang, model_labels["th"]), list(models_dict.keys()))
        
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
        
        # Training parameters
        test_size_labels = {
            "th": "ขนาดข้อมูลทดสอบ (%)",
            "en": "Test Size (%)",
            "zh": "测试集大小 (%)"
        }
        test_size_help = {
            "th": "สัดส่วนข้อมูลสำหรับทดสอบ",
            "en": "Proportion of data for testing",
            "zh": "用于测试的数据比例"
        }
        test_size = st.slider(
            test_size_labels.get(lang, test_size_labels["th"]), 
            10, 50, int(default_test_size * 100),
            help=test_size_help.get(lang, test_size_help["th"])
        ) / 100
        
        random_state_help = {
            "th": "Seed สำหรับ reproducibility",
            "en": "Seed for reproducibility",
            "zh": "随机种子以确保可重复性"
        }
        random_state = st.number_input(
            "Random State", 0, 100, default_random_state,
            help=random_state_help.get(lang, random_state_help["th"])
        )
        
        # Advanced parameters
        advanced_params = {}
        if advanced_mode:
            st.markdown("---")
            adv_hyper_labels = {
                "th": "**🔧 Advanced Hyperparameters**",
                "en": "**🔧 Advanced Hyperparameters**",
                "zh": "**🔧 高级超参数**"
            }
            st.markdown(adv_hyper_labels.get(lang, adv_hyper_labels["th"]))
            advanced_params = _get_advanced_params(selected_model_name, problem_type, lang)
        
        # Load/Retrain Model Section
        st.divider()
        load_model_labels = {
            "th": "📂 โหลด Model ที่บันทึกไว้",
            "en": "📂 Load Saved Model",
            "zh": "📂 加载已保存的模型"
        }
        st.subheader(load_model_labels.get(lang, load_model_labels["th"]))
        
        load_help = {
            "th": "อัปโหลดไฟล์ .pkl หรือ .h5 (Keras) เพื่อ evaluate หรือ retrain",
            "en": "Upload .pkl or .h5 (Keras) file to evaluate or retrain",
            "zh": "上传 .pkl 或 .h5 (Keras) 文件以评估或重新训练"
        }
        st.caption(load_help.get(lang, load_help["th"]))
        
        uploaded_model = st.file_uploader(
            load_model_labels.get(lang, load_model_labels["th"]),
            type=['pkl', 'h5'],
            key='model_uploader',
            label_visibility="collapsed"
        )
        
        if uploaded_model is not None:
            st.session_state.loaded_model_file = uploaded_model
            load_success = {
                "th": f"✅ โหลดไฟล์ {uploaded_model.name} สำเร็จ",
                "en": f"✅ Loaded {uploaded_model.name} successfully",
                "zh": f"✅ 成功加载 {uploaded_model.name}"
            }
            st.success(load_success.get(lang, load_success["th"]))
    
    # Show model description in main area
    _display_model_info(selected_model_name, lang)
    
    # File upload
    upload_labels = {
        "th": "อัปโหลดไฟล์ CSV",
        "en": "Upload CSV File",
        "zh": "上传 CSV 文件"
    }
    uploaded_file = st.file_uploader(upload_labels.get(lang, upload_labels["th"]), type=['csv'], key='csv_uploader')
    
    if uploaded_file is not None:
        loading_msgs = {
            "th": "📊 กำลังโหลดและประมวลผลข้อมูล...",
            "en": "📊 Loading and processing data...",
            "zh": "📊 正在加载和处理数据..."
        }
        with st.spinner(loading_msgs.get(lang, loading_msgs["th"])):
            df = pd.read_csv(uploaded_file)
        
        success_msgs = {
            "th": f"✅ โหลดข้อมูลสำเร็จ: {len(df):,} rows, {len(df.columns)} columns",
            "en": f"✅ Data loaded successfully: {len(df):,} rows, {len(df.columns)} columns",
            "zh": f"✅ 数据加载成功：{len(df):,} 行，{len(df.columns)} 列"
        }
        st.success(success_msgs.get(lang, success_msgs["th"]))
        
        sample_labels = {
            "th": "ตัวอย่างข้อมูล",
            "en": "Data Sample",
            "zh": "数据样本"
        }
        st.subheader(sample_labels.get(lang, sample_labels["th"]))
        st.dataframe(df.head())
        
        stats_labels = {
            "th": "ข้อมูลสถิติ",
            "en": "Statistics",
            "zh": "统计信息"
        }
        st.subheader(stats_labels.get(lang, stats_labels["th"]))
        
        calc_stats_msgs = {
            "th": "📈 กำลังคำนวณสถิติ...",
            "en": "📈 Calculating statistics...",
            "zh": "📈 正在计算统计信息..."
        }
        with st.spinner(calc_stats_msgs.get(lang, calc_stats_msgs["th"])):
            st.write(df.describe())
        
        # Select features and target
        col1, col2 = st.columns(2)
        with col1:
            target_labels = {
                "th": "เลือกคอลัมน์เป้าหมาย (Target)",
                "en": "Select Target Column",
                "zh": "选择目标列"
            }
            target_column = st.selectbox(target_labels.get(lang, target_labels["th"]), df.columns)
        with col2:
            feature_labels = {
                "th": "เลือกคอลัมน์ที่ใช้ฝึก (Features)",
                "en": "Select Feature Columns",
                "zh": "选择特征列"
            }
            feature_columns = st.multiselect(
                feature_labels.get(lang, feature_labels["th"]), 
                [col for col in df.columns if col != target_column],
                default=[col for col in df.columns if col != target_column]
            )
        
        if feature_columns:
            # Smart recommendation in main area
            recommend_labels = {
                "th": "**🎯 คำแนะนำ Model สำหรับข้อมูลของคุณ:**",
                "en": "**🎯 Model Recommendations for Your Data:**",
                "zh": "**🎯 为您的数据推荐的模型：**"
            }
            st.markdown(recommend_labels.get(lang, recommend_labels["th"]))
            
            data_size = 'small' if len(df) < 1000 else ('medium' if len(df) < 10000 else 'large')
            has_categorical = len(df.select_dtypes(include=['object']).columns) > 0
            
            col_rec1, col_rec2, col_rec3 = st.columns(3)
            
            size_labels = {
                "th": f"📊 ขนาดข้อมูล: {len(df):,} rows",
                "en": f"📊 Data Size: {len(df):,} rows",
                "zh": f"📊 数据大小：{len(df):,} 行"
            }
            feature_labels_info = {
                "th": f"📁 Features: {len(feature_columns)}",
                "en": f"📁 Features: {len(feature_columns)}",
                "zh": f"📁 特征数：{len(feature_columns)}"
            }
            target_labels_info = {
                "th": f"🎯 Target: {target_column}",
                "en": f"🎯 Target: {target_column}",
                "zh": f"🎯 目标：{target_column}"
            }
            
            with col_rec1:
                st.info(size_labels.get(lang, size_labels["th"]))
            with col_rec2:
                st.info(feature_labels_info.get(lang, feature_labels_info["th"]))
            with col_rec3:
                st.info(target_labels_info.get(lang, target_labels_info["th"]))
            
            recommended = get_model_recommendation(data_size, has_categorical, "accuracy", "intermediate")
            available_recommended = [m for m in recommended if m in models_dict]
            
            if available_recommended:
                recommend_text = {
                    "th": f"💡 แนะนำ: {', '.join(available_recommended[:3])}",
                    "en": f"💡 Recommended: {', '.join(available_recommended[:3])}",
                    "zh": f"💡 推荐：{', '.join(available_recommended[:3])}"
                }
                st.success(recommend_text.get(lang, recommend_text["th"]))
            
            train_button_labels = {
                "th": "🚀 เริ่มฝึก Model",
                "en": "🚀 Train Model",
                "zh": "🚀 开始训练模型"
            }
            
            # Check if model is loaded for retrain/evaluate
            col_train, col_eval = st.columns(2)
            
            with col_train:
                if st.button(train_button_labels.get(lang, train_button_labels["th"]), type="primary", use_container_width=True):
                    training_msgs = {
                        "th": "กำลังฝึก Model...",
                        "en": "Training model...",
                        "zh": "正在训练模型..."
                    }
                    with st.spinner(training_msgs.get(lang, training_msgs["th"])):
                        result = train_tabular_model(
                            df, feature_columns, target_column, 
                            models_dict[selected_model_name], 
                            selected_model_name, test_size, random_state, problem_type, lang,
                            advanced_params if advanced_mode else {}
                        )
                        
                        if result:
                            success_train_msgs = {
                                "th": "✅ ฝึก Model สำเร็จ!",
                                "en": "✅ Model trained successfully!",
                                "zh": "✅ 模型训练成功！"
                            }
                            st.success(success_train_msgs.get(lang, success_train_msgs["th"]))
                            display_results(result, problem_type, lang)
            
            with col_eval:
                # Show evaluate/retrain button if model is loaded
                if 'loaded_model_file' in st.session_state and st.session_state.loaded_model_file is not None:
                    eval_labels = {
                        "th": "📊 Evaluate Model ที่โหลด",
                        "en": "📊 Evaluate Loaded Model",
                        "zh": "📊 评估已加载的模型"
                    }
                    if st.button(eval_labels.get(lang, eval_labels["th"]), use_container_width=True):
                        eval_msgs = {
                            "th": "กำลัง evaluate model...",
                            "en": "Evaluating model...",
                            "zh": "正在评估模型..."
                        }
                        with st.spinner(eval_msgs.get(lang, eval_msgs["th"])):
                            result = evaluate_loaded_model(
                                st.session_state.loaded_model_file,
                                df, feature_columns, target_column,
                                test_size, random_state, problem_type, lang
                            )
                            if result:
                                eval_success = {
                                    "th": "✅ Evaluate สำเร็จ!",
                                    "en": "✅ Evaluation complete!",
                                    "zh": "✅ 评估完成！"
                                }
                                st.success(eval_success.get(lang, eval_success["th"]))
                                display_results(result, problem_type, lang)
            
            # Retrain section for Neural Network
            if 'loaded_model_file' in st.session_state and st.session_state.loaded_model_file is not None:
                if st.session_state.loaded_model_file.name.endswith('.h5'):
                    st.divider()
                    retrain_header = {
                        "th": "🔄 Retrain Neural Network",
                        "en": "🔄 Retrain Neural Network",
                        "zh": "🔄 重新训练神经网络"
                    }
                    st.subheader(retrain_header.get(lang, retrain_header["th"]))
                    
                    retrain_info = {
                        "th": "ฝึกต่อจาก weights เดิมด้วยข้อมูลใหม่",
                        "en": "Continue training from existing weights with new data",
                        "zh": "使用新数据从现有权重继续训练"
                    }
                    st.info(retrain_info.get(lang, retrain_info["th"]))
                    
                    col_ep, col_lr = st.columns(2)
                    with col_ep:
                        retrain_epochs = st.slider("Additional Epochs", 10, 100, 50, key="retrain_epochs")
                    with col_lr:
                        retrain_lr = st.slider("Learning Rate", 0.0001, 0.01, 0.0005, step=0.0001, format="%.4f", key="retrain_lr")
                    
                    retrain_btn = {
                        "th": "🔄 เริ่ม Retrain",
                        "en": "🔄 Start Retrain",
                        "zh": "🔄 开始重新训练"
                    }
                    if st.button(retrain_btn.get(lang, retrain_btn["th"]), type="secondary"):
                        retrain_msgs = {
                            "th": "กำลัง retrain model...",
                            "en": "Retraining model...",
                            "zh": "正在重新训练模型..."
                        }
                        with st.spinner(retrain_msgs.get(lang, retrain_msgs["th"])):
                            result = retrain_keras_model(
                                st.session_state.loaded_model_file,
                                df, feature_columns, target_column,
                                test_size, random_state, problem_type, lang,
                                retrain_epochs, retrain_lr
                            )
                            if result:
                                retrain_success = {
                                    "th": "✅ Retrain สำเร็จ!",
                                    "en": "✅ Retrain complete!",
                                    "zh": "✅ 重新训练完成！"
                                }
                                st.success(retrain_success.get(lang, retrain_success["th"]))
                                display_results(result, problem_type, lang)

    with st.expander("📚 คู่มือเลือก Model สำหรับข้อมูลตาราง (Tabular)" if lang == "th" else ("📚 Model Selection Guide for Tabular Data" if lang == "en" else "📚 表格数据模型选择指南")):
        if lang == "th":
            st.markdown("""
            | Model | ความเร็ว | ความแม่นยำ | การตีความ | แนะนำสำหรับ |
            |---|---|---|---|---|
            | **Linear/Logistic Regression** | ⚡⚡⚡ | ⭐⭐ | ✅✅✅ | Baseline, ข้อมูลไม่ซับซ้อน |
            | **Random Forest** | ⚡⚡ | ⭐⭐⭐⭐ | ✅✅ | **เริ่มต้น**, สมดุล, ทนทาน |
            | **Gradient Boosting** | ⚡ | ⭐⭐⭐⭐ | ✅ | ต้องการความแม่นยำ, ปรับจูน |
            | **XGBoost** | ⚡⚡ | ⭐⭐⭐⭐⭐ | ✅ | **แม่นยำสูงสุด**, แข่งขัน |
            | **LightGBM** | ⚡⚡⚡ | ⭐⭐⭐⭐⭐ | ✅ | **ข้อมูลขนาดใหญ่**, เร็วและแม่นยำ |
            | **CatBoost** | ⚡⚡ | ⭐⭐⭐⭐ | ✅ | **มี Categorical features เยอะ** |
            | **Neural Network** | ⚡ | ⭐⭐⭐⭐ | ❌ | ข้อมูลขนาดใหญ่และซับซ้อนมาก |
            | **SVM** | ⚡ | ⭐⭐⭐ | ❌ | ข้อมูลมิติสูง, ข้อมูลไม่มาก |

            **คำแนะนำ:**
            - **ยังไม่แน่ใจ?** เริ่มต้นด้วย `Random Forest` เสมอ
            - **ต้องการเร็วที่สุด?** `LightGBM`
            - **ต้องการแม่นที่สุด?** `XGBoost` หรือ `LightGBM`
            - **ข้อมูลมีหมวดหมู่เยอะ?** `CatBoost`
            """)
        elif lang == "en":
            st.markdown("""
            | Model | Speed | Accuracy | Interpretability | Recommended For |
            |---|---|---|---|---|
            | **Linear/Logistic Regression** | ⚡⚡⚡ | ⭐⭐ | ✅✅✅ | Baseline, simple data |
            | **Random Forest** | ⚡⚡ | ⭐⭐⭐⭐ | ✅✅ | **Getting started**, balanced, robust |
            | **Gradient Boosting** | ⚡ | ⭐⭐⭐⭐ | ✅ | Need accuracy, tuning |
            | **XGBoost** | ⚡⚡ | ⭐⭐⭐⭐⭐ | ✅ | **Highest accuracy**, competitions |
            | **LightGBM** | ⚡⚡⚡ | ⭐⭐⭐⭐⭐ | ✅ | **Large datasets**, fast & accurate |
            | **CatBoost** | ⚡⚡ | ⭐⭐⭐⭐ | ✅ | **Many categorical features** |
            | **Neural Network** | ⚡ | ⭐⭐⭐⭐ | ❌ | Large & complex data |
            | **SVM** | ⚡ | ⭐⭐⭐ | ❌ | High-dimensional, small data |

            **Recommendations:**
            - **Not sure?** Always start with `Random Forest`
            - **Need fastest?** `LightGBM`
            - **Need most accurate?** `XGBoost` or `LightGBM`
            - **Many categorical features?** `CatBoost`
            """)
        else:  # Chinese
            st.markdown("""
            | 模型 | 速度 | 准确度 | 可解释性 | 推荐用于 |
            |---|---|---|---|---|
            | **Linear/Logistic Regression** | ⚡⚡⚡ | ⭐⭐ | ✅✅✅ | 基准，简单数据 |
            | **Random Forest** | ⚡⚡ | ⭐⭐⭐⭐ | ✅✅ | **入门**，平衡，稳健 |
            | **Gradient Boosting** | ⚡ | ⭐⭐⭐⭐ | ✅ | 需要准确度，调参 |
            | **XGBoost** | ⚡⚡ | ⭐⭐⭐⭐⭐ | ✅ | **最高准确度**，竞赛 |
            | **LightGBM** | ⚡⚡⚡ | ⭐⭐⭐⭐⭐ | ✅ | **大数据集**，快速准确 |
            | **CatBoost** | ⚡⚡ | ⭐⭐⭐⭐ | ✅ | **多分类特征** |
            | **Neural Network** | ⚡ | ⭐⭐⭐⭐ | ❌ | 大型复杂数据 |
            | **SVM** | ⚡ | ⭐⭐⭐ | ❌ | 高维，小数据 |

            **建议：**
            - **不确定？** 始终从 `Random Forest` 开始
            - **需要最快？** `LightGBM`
            - **需要最准确？** `XGBoost` 或 `LightGBM`
            - **多分类特征？** `CatBoost`
            """)


def _get_models_dict(problem_type):
    """สร้าง dictionary ของ models ตาม problem type"""
    # Check if it's classification (support all languages)
    is_classification = any(keyword in problem_type for keyword in ["Classification", "จำแนกประเภท", "分类"])
    
    if is_classification:
        models_dict = {
            "Logistic Regression": LogisticRegression(max_iter=1000),
            "Random Forest": RandomForestClassifier(n_estimators=100),
            "Gradient Boosting": GradientBoostingClassifier(n_estimators=100),
            "AdaBoost": AdaBoostClassifier(n_estimators=100),
            "Extra Trees": ExtraTreesClassifier(n_estimators=100),
            "Support Vector Machine (SVM)": SVC(),
            "Decision Tree": DecisionTreeClassifier(),
            "K-Nearest Neighbors": KNeighborsClassifier(),
            "Naive Bayes": GaussianNB()
        }
        
        if TENSORFLOW_AVAILABLE:
            models_dict["Neural Network (Keras)"] = "keras_classifier"
        if XGBOOST_AVAILABLE:
            models_dict["XGBoost"] = XGBClassifier(n_estimators=100, eval_metric='logloss')
        if LIGHTGBM_AVAILABLE:
            models_dict["LightGBM"] = LGBMClassifier(n_estimators=100, verbose=-1)
        if CATBOOST_AVAILABLE:
            models_dict["CatBoost"] = CatBoostClassifier(iterations=100, verbose=0)
    else:
        models_dict = {
            "Linear Regression": LinearRegression(),
            "Ridge Regression": Ridge(alpha=1.0),
            "Lasso Regression": Lasso(alpha=1.0),
            "ElasticNet": ElasticNet(alpha=1.0),
            "Random Forest": RandomForestRegressor(n_estimators=100),
            "Gradient Boosting": GradientBoostingRegressor(n_estimators=100),
            "AdaBoost": AdaBoostRegressor(n_estimators=100),
            "Extra Trees": ExtraTreesRegressor(n_estimators=100),
            "Support Vector Regression": SVR(),
            "Decision Tree": DecisionTreeRegressor(),
            "K-Nearest Neighbors": KNeighborsRegressor()
        }
        
        if TENSORFLOW_AVAILABLE:
            models_dict["Neural Network (Keras)"] = "keras_regressor"
        if XGBOOST_AVAILABLE:
            models_dict["XGBoost"] = XGBRegressor(n_estimators=100)
        if LIGHTGBM_AVAILABLE:
            models_dict["LightGBM"] = LGBMRegressor(n_estimators=100, verbose=-1)
        if CATBOOST_AVAILABLE:
            models_dict["CatBoost"] = CatBoostRegressor(iterations=100, verbose=0)
    
    return models_dict


def _display_recommendations(df, models_dict, lang="th"):
    """แสดงคำแนะนำ model"""
    data_size = 'small' if len(df) < 1000 else ('medium' if len(df) < 10000 else 'large')
    has_categorical = len(df.select_dtypes(include=['object']).columns) > 0
    
    goal_labels = {
        "th": "เป้าหมาย",
        "en": "Goal",
        "zh": "目标"
    }
    skill_labels = {
        "th": "ระดับ",
        "en": "Skill Level",
        "zh": "技能水平"
    }
    size_labels = {
        "th": "ขนาดข้อมูล",
        "en": "Data Size",
        "zh": "数据大小"
    }
    
    col_rec1, col_rec2, col_rec3 = st.columns(3)
    with col_rec1:
        goal = st.selectbox(goal_labels.get(lang, goal_labels["th"]), ["accuracy", "speed", "interpretability"], 
                           format_func=lambda x: {"accuracy": "ความแม่นยำ", 
                                                 "speed": "ความเร็ว", 
                                                 "interpretability": "ตีความได้"}[x])
    with col_rec2:
        skill = st.selectbox(skill_labels.get(lang, skill_labels["th"]), ["beginner", "intermediate", "advanced"],
                            format_func=lambda x: {"beginner": "เริ่มต้น", 
                                                  "intermediate": "ปานกลาง", 
                                                  "advanced": "ขั้นสูง"}[x])
    with col_rec3:
        st.metric(size_labels.get(lang, size_labels["th"]), f"{len(df):,} rows")
    
    recommended = get_model_recommendation(data_size, has_categorical, goal, skill)
    available_recommended = [m for m in recommended if m in models_dict]
    
    if available_recommended:
        recommend_msgs = {
            "th": f"💡 แนะนำ: {', '.join(available_recommended[:3])}",
            "en": f"💡 Recommended: {', '.join(available_recommended[:3])}",
            "zh": f"💡 推荐：{', '.join(available_recommended[:3])}"
        }
        st.success(recommend_msgs.get(lang, recommend_msgs["th"]))


def _display_model_info(selected_model_name, lang="th"):
    """แสดงข้อมูล model"""
    if selected_model_name in MODEL_DESCRIPTIONS:
        info = MODEL_DESCRIPTIONS[selected_model_name]
        
        # Get translated labels
        detail_labels = {
            "th": f"ℹ️ รายละเอียด {selected_model_name}",
            "en": f"ℹ️ Details: {selected_model_name}",
            "zh": f"ℹ️ 详情：{selected_model_name}"
        }
        complexity_labels = {
            "th": "ความซับซ้อน",
            "en": "Complexity",
            "zh": "复杂度"
        }
        
        with st.expander(detail_labels.get(lang, detail_labels["th"]), expanded=False):
            # Get description based on language
            if lang == "en" and 'description_en' in info:
                st.markdown(f"**{info['description_en']}**")
            elif lang == "zh" and 'description_zh' in info:
                st.markdown(f"**{info['description_zh']}**")
            else:
                st.markdown(f"**{info['description']}**")
            
            st.markdown(f"**{complexity_labels.get(lang, complexity_labels['th'])}:** {info['complexity']}")


def _get_advanced_params(model_name, problem_type, lang="th"):
    """Get advanced hyperparameters based on model type"""
    params = {}
    
    if "Random Forest" in model_name:
        col1, col2 = st.columns(2)
        with col1:
            n_est_help = {
                "th": "**จำนวนต้นไม้ในป่า**\n\n• มากขึ้น = แม่นยำขึ้น แต่ช้าขึ้น\n• แนะนำ: 100-300\n• เริ่มต้น: 100",
                "en": "**Number of trees in forest**\n\n• More = More accurate but slower\n• Recommended: 100-300\n• Default: 100",
                "zh": "**森林中的树数**\n\n• 更多 = 更准确但更慢\n• 推荐: 100-300\n• 默认: 100"
            }
            params['n_estimators'] = st.slider("Number of Trees", 10, 500, 100,
                                               help=n_est_help.get(lang, n_est_help["th"]))
            
            max_depth_help = {
                "th": "**ความลึกสูงสุดของต้นไม้**\n\n• ต่ำ = ป้องกัน overfitting\n• สูง = เรียนรู้ละเอียดขึ้น\n• แนะนำ: 10-30",
                "en": "**Maximum depth of trees**\n\n• Low = Prevent overfitting\n• High = Learn more details\n• Recommended: 10-30",
                "zh": "**树的最大深度**\n\n• 低 = 防止过拟合\n• 高 = 学习更多细节\n• 推荐: 10-30"
            }
            params['max_depth'] = st.slider("Max Depth", 3, 50, 20,
                                           help=max_depth_help.get(lang, max_depth_help["th"]))
        with col2:
            min_split_help = {
                "th": "**จำนวนตัวอย่างขั้นต่ำเพื่อแยก node**\n\n• สูง = ต้นไม้เรียบง่าย (ป้องกัน overfitting)\n• ต่ำ = ต้นไม้ซับซ้อน\n• แนะนำ: 2-10",
                "en": "**Minimum samples to split node**\n\n• High = Simpler tree (prevent overfitting)\n• Low = Complex tree\n• Recommended: 2-10",
                "zh": "**分割节点的最小样本数**\n\n• 高 = 更简单的树（防止过拟合）\n• 低 = 复杂的树\n• 推荐: 2-10"
            }
            params['min_samples_split'] = st.slider("Min Samples Split", 2, 20, 2,
                                                    help=min_split_help.get(lang, min_split_help["th"]))
            
            min_leaf_help = {
                "th": "**จำนวนตัวอย่างขั้นต่ำใน leaf node**\n\n• สูง = ป้องกัน overfitting\n• ต่ำ = เรียนรู้ละเอียดขึ้น\n• แนะนำ: 1-5",
                "en": "**Minimum samples in leaf node**\n\n• High = Prevent overfitting\n• Low = Learn more details\n• Recommended: 1-5",
                "zh": "**叶节点的最小样本数**\n\n• 高 = 防止过拟合\n• 低 = 学习更多细节\n• 推荐: 1-5"
            }
            params['min_samples_leaf'] = st.slider("Min Samples Leaf", 1, 10, 1,
                                                   help=min_leaf_help.get(lang, min_leaf_help["th"]))
    
    elif "Gradient Boosting" in model_name or "XGBoost" in model_name or "LightGBM" in model_name:
        col1, col2 = st.columns(2)
        with col1:
            n_est_help = {
                "th": "**จำนวน Estimators (ต้นไม้)**\n\n• มากขึ้น = แม่นยำขึ้น แต่ช้าขึ้น\n• แนะนำ: 100-300\n• ระวัง overfitting ถ้ามากเกินไป",
                "en": "**Number of Estimators (trees)**\n\n• More = More accurate but slower\n• Recommended: 100-300\n• Watch for overfitting if too many",
                "zh": "**估计器数量（树）**\n\n• 更多 = 更准确但更慢\n• 推荐: 100-300\n• 太多会过拟合"
            }
            params['n_estimators'] = st.slider("Number of Estimators", 10, 500, 100,
                                              help=n_est_help.get(lang, n_est_help["th"]))
            
            lr_help = {
                "th": "**อัตราการเรียนรู้**\n\n• ต่ำ (0.01-0.05) = ช้าแต่แม่นยำ\n• กลาง (0.05-0.1) = สมดุล (แนะนำ)\n• สูง (0.1-0.3) = เร็วแต่อาจพลาด\n\n💡 ถ้าลด learning rate ควรเพิ่ม n_estimators",
                "en": "**Learning Rate**\n\n• Low (0.01-0.05) = Slow but accurate\n• Medium (0.05-0.1) = Balanced (recommended)\n• High (0.1-0.3) = Fast but may miss\n\n💡 If lower learning rate, increase n_estimators",
                "zh": "**学习率**\n\n• 低 (0.01-0.05) = 慢但准确\n• 中 (0.05-0.1) = 平衡（推荐）\n• 高 (0.1-0.3) = 快但可能错过\n\n💡 如果降低学习率，增加 n_estimators"
            }
            params['learning_rate'] = st.slider("Learning Rate", 0.001, 0.3, 0.1, step=0.01,
                                                help=lr_help.get(lang, lr_help["th"]))
        with col2:
            depth_help = {
                "th": "**ความลึกสูงสุด**\n\n• ต่ำ (3-5) = ป้องกัน overfitting\n• กลาง (6-8) = สมดุล (แนะนำ)\n• สูง (9-15) = เรียนรู้ซับซ้อน",
                "en": "**Maximum Depth**\n\n• Low (3-5) = Prevent overfitting\n• Medium (6-8) = Balanced (recommended)\n• High (9-15) = Learn complex patterns",
                "zh": "**最大深度**\n\n• 低 (3-5) = 防止过拟合\n• 中 (6-8) = 平衡（推荐）\n• 高 (9-15) = 学习复杂模式"
            }
            params['max_depth'] = st.slider("Max Depth", 3, 15, 6,
                                           help=depth_help.get(lang, depth_help["th"]))
            
            if "XGBoost" in model_name or "LightGBM" in model_name:
                subsample_help = {
                    "th": "**สัดส่วนข้อมูลที่ใช้ต่อรอบ**\n\n• 0.5-0.7 = ป้องกัน overfitting มาก\n• 0.8 = สมดุล (แนะนำ)\n• 1.0 = ใช้ข้อมูลทั้งหมด",
                    "en": "**Data proportion per round**\n\n• 0.5-0.7 = Strong overfitting prevention\n• 0.8 = Balanced (recommended)\n• 1.0 = Use all data",
                    "zh": "**每轮使用的数据比例**\n\n• 0.5-0.7 = 强防过拟合\n• 0.8 = 平衡（推荐）\n• 1.0 = 使用所有数据"
                }
                params['subsample'] = st.slider("Subsample", 0.5, 1.0, 0.8, step=0.1,
                                                help=subsample_help.get(lang, subsample_help["th"]))
    
    elif "Logistic Regression" in model_name or ("Regression" in model_name and "Linear" not in model_name):
        col1, col2 = st.columns(2)
        with col1:
            c_help = {
                "th": "**Regularization (C)**\n\n• ต่ำ (0.01-0.1) = regularization มาก (ป้องกัน overfitting)\n• กลาง (1.0) = สมดุล (แนะนำ)\n• สูง (10+) = regularization น้อย\n\n💡 C = 1/lambda",
                "en": "**Regularization (C)**\n\n• Low (0.01-0.1) = Strong regularization (prevent overfitting)\n• Medium (1.0) = Balanced (recommended)\n• High (10+) = Weak regularization\n\n💡 C = 1/lambda",
                "zh": "**正则化 (C)**\n\n• 低 (0.01-0.1) = 强正则化（防止过拟合）\n• 中 (1.0) = 平衡（推荐）\n• 高 (10+) = 弱正则化\n\n💡 C = 1/lambda"
            }
            params['C'] = st.slider("Regularization (C)", 0.01, 10.0, 1.0,
                                   help=c_help.get(lang, c_help["th"]))
        with col2:
            if "Logistic" in model_name:
                solver_help = {
                    "th": "**Solver (อัลกอริทึม)**\n\n• lbfgs: เร็ว, เหมาะกับข้อมูลขนาดกลาง-ใหญ่\n• liblinear: เหมาะกับข้อมูลเล็ก\n• saga: เร็วมาก, เหมาะกับข้อมูลใหญ่",
                    "en": "**Solver (Algorithm)**\n\n• lbfgs: Fast, good for medium-large data\n• liblinear: Good for small data\n• saga: Very fast, good for large data",
                    "zh": "**求解器（算法）**\n\n• lbfgs: 快速，适合中大型数据\n• liblinear: 适合小数据\n• saga: 非常快，适合大数据"
                }
                params['solver'] = st.selectbox("Solver", ["lbfgs", "liblinear", "saga"],
                                               help=solver_help.get(lang, solver_help["th"]))
                params['max_iter'] = st.number_input("Max Iterations", 100, 5000, 1000, step=100)
    
    elif "Ridge" in model_name or "Lasso" in model_name or "ElasticNet" in model_name:
        alpha_help = {
            "th": "**Alpha (Regularization)**\n\n• ต่ำ (0.01-0.1) = regularization น้อย\n• กลาง (1.0) = สมดุล (แนะนำ)\n• สูง (5-10) = regularization มาก (ป้องกัน overfitting)\n\n💡 Ridge: ลดขนาด coefficients\n💡 Lasso: ทำให้บาง coefficients เป็น 0 (feature selection)",
            "en": "**Alpha (Regularization)**\n\n• Low (0.01-0.1) = Weak regularization\n• Medium (1.0) = Balanced (recommended)\n• High (5-10) = Strong regularization (prevent overfitting)\n\n💡 Ridge: Shrinks coefficients\n💡 Lasso: Makes some coefficients 0 (feature selection)",
            "zh": "**Alpha（正则化）**\n\n• 低 (0.01-0.1) = 弱正则化\n• 中 (1.0) = 平衡（推荐）\n• 高 (5-10) = 强正则化（防止过拟合）\n\n💡 Ridge: 缩小系数\n💡 Lasso: 使某些系数为0（特征选择）"
        }
        params['alpha'] = st.slider("Alpha (Regularization)", 0.01, 10.0, 1.0,
                                   help=alpha_help.get(lang, alpha_help["th"]))
        if "ElasticNet" in model_name:
            l1_help = {
                "th": "**L1 Ratio**\n\n• 0.0 = Ridge (L2 only)\n• 0.5 = ผสมเท่ากัน (แนะนำ)\n• 1.0 = Lasso (L1 only)\n\n💡 ใช้ค่ากลางเพื่อได้ประโยชน์ทั้งสองแบบ",
                "en": "**L1 Ratio**\n\n• 0.0 = Ridge (L2 only)\n• 0.5 = Equal mix (recommended)\n• 1.0 = Lasso (L1 only)\n\n💡 Use middle value for benefits of both",
                "zh": "**L1 比率**\n\n• 0.0 = Ridge（仅L2）\n• 0.5 = 等量混合（推荐）\n• 1.0 = Lasso（仅L1）\n\n💡 使用中间值以获得两者的好处"
            }
            params['l1_ratio'] = st.slider("L1 Ratio", 0.0, 1.0, 0.5,
                                          help=l1_help.get(lang, l1_help["th"]))
    
    elif "SVM" in model_name or "Support Vector" in model_name:
        col1, col2 = st.columns(2)
        with col1:
            c_help = {
                "th": "**Regularization (C)**\n\n• ต่ำ (0.01-0.1) = margin กว้าง, ยอมให้ผิดบ้าง\n• กลาง (1.0) = สมดุล (แนะนำ)\n• สูง (10+) = margin แคบ, พยายามถูกทุกจุด\n\n💡 C สูงเกินอาจ overfitting",
                "en": "**Regularization (C)**\n\n• Low (0.01-0.1) = Wide margin, allow some errors\n• Medium (1.0) = Balanced (recommended)\n• High (10+) = Narrow margin, try to fit all points\n\n💡 Too high C may overfit",
                "zh": "**正则化 (C)**\n\n• 低 (0.01-0.1) = 宽边距，允许一些错误\n• 中 (1.0) = 平衡（推荐）\n• 高 (10+) = 窄边距，尝试拟合所有点\n\n💡 C太高可能过拟合"
            }
            params['C'] = st.slider("Regularization (C)", 0.01, 10.0, 1.0,
                                   help=c_help.get(lang, c_help["th"]))
            
            kernel_help = {
                "th": "**Kernel Function**\n\n• rbf: เหมาะกับข้อมูลไม่เป็นเส้นตรง (แนะนำ)\n• linear: เร็ว, เหมาะกับข้อมูลเชิงเส้น\n• poly: ความสัมพันธ์แบบ polynomial",
                "en": "**Kernel Function**\n\n• rbf: Good for non-linear data (recommended)\n• linear: Fast, good for linear data\n• poly: Polynomial relationships",
                "zh": "**核函数**\n\n• rbf: 适合非线性数据（推荐）\n• linear: 快速，适合线性数据\n• poly: 多项式关系"
            }
            params['kernel'] = st.selectbox("Kernel", ["rbf", "linear", "poly"],
                                           help=kernel_help.get(lang, kernel_help["th"]))
        with col2:
            if params.get('kernel') == 'rbf':
                gamma_help = {
                    "th": "**Gamma**\n\n• scale: ปรับตามจำนวน features (แนะนำ)\n• auto: 1/n_features\n\n💡 gamma สูง = decision boundary ซับซ้อน",
                    "en": "**Gamma**\n\n• scale: Adjust by number of features (recommended)\n• auto: 1/n_features\n\n💡 High gamma = Complex decision boundary",
                    "zh": "**Gamma**\n\n• scale: 根据特征数调整（推荐）\n• auto: 1/n_features\n\n💡 高gamma = 复杂决策边界"
                }
                params['gamma'] = st.selectbox("Gamma", ["scale", "auto"],
                                              help=gamma_help.get(lang, gamma_help["th"]))
    
    elif "Decision Tree" in model_name:
        col1, col2 = st.columns(2)
        with col1:
            depth_help = {
                "th": "**ความลึกสูงสุด**\n\n• ต่ำ (3-10) = ต้นไม้เรียบง่าย (ป้องกัน overfitting)\n• กลาง (10-20) = สมดุล (แนะนำ)\n• สูง (20+) = ต้นไม้ซับซ้อน\n\n💡 None = ไม่จำกัด (ระวัง overfitting)",
                "en": "**Maximum Depth**\n\n• Low (3-10) = Simple tree (prevent overfitting)\n• Medium (10-20) = Balanced (recommended)\n• High (20+) = Complex tree\n\n💡 None = Unlimited (watch for overfitting)",
                "zh": "**最大深度**\n\n• 低 (3-10) = 简单树（防止过拟合）\n• 中 (10-20) = 平衡（推荐）\n• 高 (20+) = 复杂树\n\n💡 None = 无限制（注意过拟合）"
            }
            params['max_depth'] = st.slider("Max Depth", 3, 50, 20,
                                           help=depth_help.get(lang, depth_help["th"]))
            
            split_help = {
                "th": "**Min Samples Split**\n\n• จำนวนตัวอย่างขั้นต่ำเพื่อแยก node\n• สูง = ต้นไม้เรียบง่าย\n• แนะนำ: 2-10",
                "en": "**Min Samples Split**\n\n• Minimum samples to split a node\n• Higher = Simpler tree\n• Recommended: 2-10",
                "zh": "**最小分割样本数**\n\n• 分割节点的最小样本数\n• 更高 = 更简单的树\n• 推荐: 2-10"
            }
            params['min_samples_split'] = st.slider("Min Samples Split", 2, 20, 2,
                                                   help=split_help.get(lang, split_help["th"]))
        with col2:
            leaf_help = {
                "th": "**Min Samples Leaf**\n\n• จำนวนตัวอย่างขั้นต่ำใน leaf node\n• สูง = ป้องกัน overfitting\n• แนะนำ: 1-5",
                "en": "**Min Samples Leaf**\n\n• Minimum samples in leaf node\n• Higher = Prevent overfitting\n• Recommended: 1-5",
                "zh": "**最小叶节点样本数**\n\n• 叶节点的最小样本数\n• 更高 = 防止过拟合\n• 推荐: 1-5"
            }
            params['min_samples_leaf'] = st.slider("Min Samples Leaf", 1, 10, 1,
                                                  help=leaf_help.get(lang, leaf_help["th"]))
            
            # Check if classification (support all languages)
            is_classification = any(keyword in problem_type for keyword in ["Classification", "จำแนกประเภท", "分类"])
            criterion_help = {
                "th": "**Criterion (เกณฑ์การแยก)**\n\n**Classification:**\n• gini: เร็วกว่า (แนะนำ)\n• entropy: ละเอียดกว่า\n\n**Regression:**\n• squared_error: MSE (แนะนำ)\n• absolute_error: MAE",
                "en": "**Criterion (Split criteria)**\n\n**Classification:**\n• gini: Faster (recommended)\n• entropy: More detailed\n\n**Regression:**\n• squared_error: MSE (recommended)\n• absolute_error: MAE",
                "zh": "**标准（分割标准）**\n\n**分类:**\n• gini: 更快（推荐）\n• entropy: 更详细\n\n**回归:**\n• squared_error: MSE（推荐）\n• absolute_error: MAE"
            }
            params['criterion'] = st.selectbox("Criterion", 
                                              ["gini", "entropy"] if is_classification else ["squared_error", "absolute_error"],
                                              help=criterion_help.get(lang, criterion_help["th"]))
    
    elif "K-Nearest" in model_name or "KNN" in model_name:
        col1, col2 = st.columns(2)
        with col1:
            n_neighbors_help = {
                "th": "**จำนวนเพื่อนบ้าน (K)**\n\n• ต่ำ (1-5) = ไวต่อ noise, อาจ overfitting\n• กลาง (5-15) = สมดุล (แนะนำ)\n• สูง (20+) = เรียบง่าย, อาจ underfitting\n\n💡 ใช้เลขคี่เพื่อหลีกเลี่ยงการเสมอกัน\n💡 ลองหลายค่าแล้วเลือกที่ดีที่สุด",
                "en": "**Number of Neighbors (K)**\n\n• Low (1-5) = Sensitive to noise, may overfit\n• Medium (5-15) = Balanced (recommended)\n• High (20+) = Simple, may underfit\n\n💡 Use odd numbers to avoid ties\n💡 Try multiple values and pick the best",
                "zh": "**邻居数量 (K)**\n\n• 低 (1-5) = 对噪声敏感，可能过拟合\n• 中 (5-15) = 平衡（推荐）\n• 高 (20+) = 简单，可能欠拟合\n\n💡 使用奇数避免平局\n💡 尝试多个值选择最佳"
            }
            params['n_neighbors'] = st.slider("Number of Neighbors (K)", 1, 50, 5,
                                             help=n_neighbors_help.get(lang, n_neighbors_help["th"]))
        with col2:
            weights_help = {
                "th": "**Weights (น้ำหนัก)**\n\n• uniform: ทุกเพื่อนบ้านมีน้ำหนักเท่ากัน\n• distance: เพื่อนบ้านที่ใกล้กว่ามีน้ำหนักมากกว่า (แนะนำ)\n\n💡 distance ดีกว่าเมื่อข้อมูลมี density ไม่เท่ากัน",
                "en": "**Weights**\n\n• uniform: All neighbors have equal weight\n• distance: Closer neighbors have more weight (recommended)\n\n💡 distance is better when data has uneven density",
                "zh": "**权重**\n\n• uniform: 所有邻居权重相等\n• distance: 更近的邻居权重更大（推荐）\n\n💡 当数据密度不均匀时，distance 更好"
            }
            params['weights'] = st.selectbox("Weights", ["uniform", "distance"],
                                            help=weights_help.get(lang, weights_help["th"]))
            
            metric_help = {
                "th": "**Distance Metric (วิธีวัดระยะทาง)**\n\n• euclidean: ระยะทางตรง (แนะนำ)\n• manhattan: ระยะทางแบบ grid (ดีสำหรับข้อมูลมิติสูง)\n• minkowski: ทั่วไป (p=2 คือ euclidean, p=1 คือ manhattan)\n\n💡 euclidean เหมาะกับข้อมูลทั่วไป",
                "en": "**Distance Metric**\n\n• euclidean: Straight-line distance (recommended)\n• manhattan: Grid distance (good for high-dimensional data)\n• minkowski: General (p=2 is euclidean, p=1 is manhattan)\n\n💡 euclidean works well for general data",
                "zh": "**距离度量**\n\n• euclidean: 直线距离（推荐）\n• manhattan: 网格距离（适合高维数据）\n• minkowski: 通用（p=2是euclidean，p=1是manhattan）\n\n💡 euclidean 适用于一般数据"
            }
            params['metric'] = st.selectbox("Distance Metric", ["euclidean", "manhattan", "minkowski"],
                                           help=metric_help.get(lang, metric_help["th"]))
    
    elif "AdaBoost" in model_name:
        col1, col2 = st.columns(2)
        with col1:
            n_est_help = {
                "th": "**จำนวน Estimators (Weak Learners)**\n\n• ต่ำ (10-50) = เร็ว, อาจ underfitting\n• กลาง (50-200) = สมดุล (แนะนำ)\n• สูง (200+) = แม่นยำขึ้น แต่ช้าและอาจ overfitting\n\n💡 AdaBoost เพิ่มน้ำหนักให้ตัวอย่างที่ทำนายผิด\n💡 ใช้ร่วมกับ learning_rate ต่ำเพื่อผลลัพธ์ดีขึ้น",
                "en": "**Number of Estimators (Weak Learners)**\n\n• Low (10-50) = Fast, may underfit\n• Medium (50-200) = Balanced (recommended)\n• High (200+) = More accurate but slower, may overfit\n\n💡 AdaBoost increases weight on misclassified samples\n💡 Use with low learning_rate for better results",
                "zh": "**估计器数量（弱学习器）**\n\n• 低 (10-50) = 快速，可能欠拟合\n• 中 (50-200) = 平衡（推荐）\n• 高 (200+) = 更准确但更慢，可能过拟合\n\n💡 AdaBoost 增加错误分类样本的权重\n💡 与低 learning_rate 配合使用效果更好"
            }
            params['n_estimators'] = st.slider("Number of Estimators", 10, 500, 100,
                                              help=n_est_help.get(lang, n_est_help["th"]))
        with col2:
            lr_help = {
                "th": "**Learning Rate (อัตราการเรียนรู้)**\n\n• ต่ำ (0.01-0.5) = เรียนรู้ช้า, ต้องการ estimators มาก\n• กลาง (0.5-1.0) = สมดุล (แนะนำ)\n• สูง (1.0-2.0) = เรียนรู้เร็ว, อาจ overfitting\n\n💡 ค่าเริ่มต้น 1.0 ทำงานได้ดีในหลายกรณี\n💡 ลด learning_rate + เพิ่ม n_estimators = ผลลัพธ์ดีขึ้น",
                "en": "**Learning Rate**\n\n• Low (0.01-0.5) = Slow learning, needs more estimators\n• Medium (0.5-1.0) = Balanced (recommended)\n• High (1.0-2.0) = Fast learning, may overfit\n\n💡 Default 1.0 works well in many cases\n💡 Lower learning_rate + more n_estimators = better results",
                "zh": "**学习率**\n\n• 低 (0.01-0.5) = 学习慢，需要更多估计器\n• 中 (0.5-1.0) = 平衡（推荐）\n• 高 (1.0-2.0) = 学习快，可能过拟合\n\n💡 默认值 1.0 在许多情况下效果良好\n💡 降低 learning_rate + 增加 n_estimators = 更好的结果"
            }
            params['learning_rate'] = st.slider("Learning Rate", 0.01, 2.0, 1.0, step=0.1,
                                               help=lr_help.get(lang, lr_help["th"]))
    
    elif "Neural Network" in model_name or "Keras" in model_name:
        col1, col2 = st.columns(2)
        with col1:
            hidden_layers_help = {
                "th": "**จำนวน Hidden Layers**\n\n• 1-2 layers: เหมาะกับข้อมูลเรียบง่าย (แนะนำเริ่มต้น)\n• 3-4 layers: เหมาะกับข้อมูลซับซ้อนปานกลาง\n• 5+ layers: เหมาะกับข้อมูลซับซ้อนมาก (ต้องการข้อมูลเยอะ)\n\n💡 เริ่มจากน้อยแล้วค่อยเพิ่ม\n💡 layers มากเกินอาจ overfitting",
                "en": "**Number of Hidden Layers**\n\n• 1-2 layers: Good for simple data (recommended start)\n• 3-4 layers: Good for moderately complex data\n• 5+ layers: Good for very complex data (needs lots of data)\n\n💡 Start small and increase gradually\n💡 Too many layers may overfit",
                "zh": "**隐藏层数量**\n\n• 1-2 层: 适合简单数据（推荐开始）\n• 3-4 层: 适合中等复杂数据\n• 5+ 层: 适合非常复杂的数据（需要大量数据）\n\n💡 从少开始逐渐增加\n💡 层数太多可能过拟合"
            }
            params['hidden_layers'] = st.slider("Hidden Layers", 1, 5, 2,
                                               help=hidden_layers_help.get(lang, hidden_layers_help["th"]))
            
            neurons_help = {
                "th": "**Neurons per Layer**\n\n• น้อย (16-32): เร็ว, เหมาะกับข้อมูลเล็ก\n• กลาง (64-128): สมดุล (แนะนำ)\n• มาก (256+): เรียนรู้ซับซ้อน, ต้องการข้อมูลเยอะ\n\n💡 ควรมากกว่าจำนวน features\n💡 layers ลึกขึ้นควรลด neurons ลง",
                "en": "**Neurons per Layer**\n\n• Low (16-32): Fast, good for small data\n• Medium (64-128): Balanced (recommended)\n• High (256+): Learn complex patterns, needs lots of data\n\n💡 Should be more than number of features\n💡 Deeper layers should have fewer neurons",
                "zh": "**每层神经元数**\n\n• 少 (16-32): 快速，适合小数据\n• 中 (64-128): 平衡（推荐）\n• 多 (256+): 学习复杂模式，需要大量数据\n\n💡 应该多于特征数量\n💡 更深的层应该有更少的神经元"
            }
            params['neurons_per_layer'] = st.slider("Neurons per Layer", 16, 256, 64,
                                                    help=neurons_help.get(lang, neurons_help["th"]))
        with col2:
            dropout_help = {
                "th": "**Dropout Rate (อัตราการ Dropout)**\n\n• 0.0: ไม่มี dropout\n• 0.1-0.2: ป้องกัน overfitting เล็กน้อย (แนะนำ)\n• 0.3-0.5: ป้องกัน overfitting มาก\n\n💡 Dropout ปิด neurons แบบสุ่มระหว่างฝึก\n💡 ช่วยให้ model generalize ได้ดีขึ้น",
                "en": "**Dropout Rate**\n\n• 0.0: No dropout\n• 0.1-0.2: Light overfitting prevention (recommended)\n• 0.3-0.5: Strong overfitting prevention\n\n💡 Dropout randomly disables neurons during training\n💡 Helps model generalize better",
                "zh": "**Dropout 率**\n\n• 0.0: 无 dropout\n• 0.1-0.2: 轻度防止过拟合（推荐）\n• 0.3-0.5: 强力防止过拟合\n\n💡 Dropout 在训练期间随机禁用神经元\n💡 帮助模型更好地泛化"
            }
            params['dropout_rate'] = st.slider("Dropout Rate", 0.0, 0.5, 0.2, step=0.1,
                                              help=dropout_help.get(lang, dropout_help["th"]))
            
            lr_help = {
                "th": "**Learning Rate (อัตราการเรียนรู้)**\n\n• ต่ำ (0.0001-0.0005): เรียนรู้ช้าแต่แม่นยำ\n• กลาง (0.001): สมดุล (แนะนำ)\n• สูง (0.005-0.01): เรียนรู้เร็วแต่อาจพลาด\n\n💡 ถ้า loss ไม่ลดลง ลอง learning rate ต่ำลง\n💡 ถ้า loss ลดช้ามาก ลอง learning rate สูงขึ้น",
                "en": "**Learning Rate**\n\n• Low (0.0001-0.0005): Slow but accurate learning\n• Medium (0.001): Balanced (recommended)\n• High (0.005-0.01): Fast but may miss optimal\n\n💡 If loss doesn't decrease, try lower learning rate\n💡 If loss decreases too slowly, try higher learning rate",
                "zh": "**学习率**\n\n• 低 (0.0001-0.0005): 学习慢但准确\n• 中 (0.001): 平衡（推荐）\n• 高 (0.005-0.01): 快速但可能错过最优\n\n💡 如果 loss 不下降，尝试更低的学习率\n💡 如果 loss 下降太慢，尝试更高的学习率"
            }
            params['learning_rate'] = st.slider("Learning Rate", 0.0001, 0.01, 0.001, step=0.0001, format="%.4f",
                                               help=lr_help.get(lang, lr_help["th"]))
            
            epochs_help = {
                "th": "**Epochs (จำนวนรอบการฝึก)**\n\n• น้อย (10-50): เร็ว, อาจ underfitting\n• กลาง (50-100): สมดุล (แนะนำ)\n• มาก (100-200): แม่นยำขึ้น, อาจ overfitting\n\n💡 ใช้ Early Stopping เพื่อหยุดอัตโนมัติ\n💡 ดู validation loss เพื่อตัดสินใจ",
                "en": "**Epochs (Training Rounds)**\n\n• Low (10-50): Fast, may underfit\n• Medium (50-100): Balanced (recommended)\n• High (100-200): More accurate, may overfit\n\n💡 Use Early Stopping to stop automatically\n💡 Watch validation loss to decide",
                "zh": "**Epochs（训练轮数）**\n\n• 少 (10-50): 快速，可能欠拟合\n• 中 (50-100): 平衡（推荐）\n• 多 (100-200): 更准确，可能过拟合\n\n💡 使用 Early Stopping 自动停止\n💡 观察验证 loss 来决定"
            }
            params['epochs'] = st.slider("Epochs", 10, 200, 100,
                                        help=epochs_help.get(lang, epochs_help["th"]))
            
            batch_help = {
                "th": "**Batch Size (ขนาด Batch)**\n\n• เล็ก (16): เรียนรู้ละเอียด, ช้า, ใช้ RAM น้อย\n• กลาง (32-64): สมดุล (แนะนำ)\n• ใหญ่ (128+): เร็ว, ใช้ RAM มาก, อาจ generalize แย่\n\n💡 ถ้า RAM ไม่พอ ลด batch size\n💡 batch เล็กช่วย regularization",
                "en": "**Batch Size**\n\n• Small (16): Detailed learning, slow, low RAM\n• Medium (32-64): Balanced (recommended)\n• Large (128+): Fast, high RAM, may generalize poorly\n\n💡 If RAM is insufficient, reduce batch size\n💡 Small batch helps regularization",
                "zh": "**Batch 大小**\n\n• 小 (16): 详细学习，慢，低内存\n• 中 (32-64): 平衡（推荐）\n• 大 (128+): 快速，高内存，可能泛化差\n\n💡 如果内存不足，减少 batch 大小\n💡 小 batch 有助于正则化"
            }
            params['batch_size'] = st.selectbox("Batch Size", [16, 32, 64, 128], index=1,
                                               help=batch_help.get(lang, batch_help["th"]))
    
    elif "CatBoost" in model_name:
        col1, col2 = st.columns(2)
        with col1:
            iterations_help = {
                "th": "**Iterations (จำนวนรอบ)**\n\n• น้อย (10-50): เร็ว, อาจ underfitting\n• กลาง (100-300): สมดุล (แนะนำ)\n• มาก (500+): แม่นยำขึ้น แต่ช้า\n\n💡 CatBoost มี early stopping อัตโนมัติ\n💡 เหมาะกับข้อมูลที่มี categorical features เยอะ",
                "en": "**Iterations (Rounds)**\n\n• Low (10-50): Fast, may underfit\n• Medium (100-300): Balanced (recommended)\n• High (500+): More accurate but slower\n\n💡 CatBoost has automatic early stopping\n💡 Great for data with many categorical features",
                "zh": "**迭代次数（轮数）**\n\n• 少 (10-50): 快速，可能欠拟合\n• 中 (100-300): 平衡（推荐）\n• 多 (500+): 更准确但更慢\n\n💡 CatBoost 有自动早停\n💡 适合有很多分类特征的数据"
            }
            params['iterations'] = st.slider("Iterations", 10, 500, 100,
                                            help=iterations_help.get(lang, iterations_help["th"]))
            
            lr_help = {
                "th": "**Learning Rate (อัตราการเรียนรู้)**\n\n• ต่ำ (0.01-0.05): เรียนรู้ช้าแต่แม่นยำ\n• กลาง (0.05-0.1): สมดุล (แนะนำ)\n• สูง (0.1-0.3): เรียนรู้เร็วแต่อาจพลาด\n\n💡 ลด learning rate + เพิ่ม iterations = ผลลัพธ์ดีขึ้น\n💡 CatBoost ปรับ learning rate อัตโนมัติได้",
                "en": "**Learning Rate**\n\n• Low (0.01-0.05): Slow but accurate learning\n• Medium (0.05-0.1): Balanced (recommended)\n• High (0.1-0.3): Fast but may miss optimal\n\n💡 Lower learning rate + more iterations = better results\n💡 CatBoost can auto-adjust learning rate",
                "zh": "**学习率**\n\n• 低 (0.01-0.05): 学习慢但准确\n• 中 (0.05-0.1): 平衡（推荐）\n• 高 (0.1-0.3): 快速但可能错过最优\n\n💡 降低学习率 + 增加迭代次数 = 更好的结果\n💡 CatBoost 可以自动调整学习率"
            }
            params['learning_rate'] = st.slider("Learning Rate", 0.001, 0.3, 0.1, step=0.01,
                                               help=lr_help.get(lang, lr_help["th"]))
        with col2:
            depth_help = {
                "th": "**Depth (ความลึกของต้นไม้)**\n\n• ต่ำ (3-4): ป้องกัน overfitting, เร็ว\n• กลาง (5-6): สมดุล (แนะนำ)\n• สูง (7-10): เรียนรู้ซับซ้อน, อาจ overfitting\n\n💡 CatBoost ใช้ symmetric trees\n💡 depth 6 เหมาะกับข้อมูลส่วนใหญ่",
                "en": "**Depth (Tree Depth)**\n\n• Low (3-4): Prevent overfitting, fast\n• Medium (5-6): Balanced (recommended)\n• High (7-10): Learn complex patterns, may overfit\n\n💡 CatBoost uses symmetric trees\n💡 depth 6 works well for most data",
                "zh": "**深度（树深度）**\n\n• 低 (3-4): 防止过拟合，快速\n• 中 (5-6): 平衡（推荐）\n• 高 (7-10): 学习复杂模式，可能过拟合\n\n💡 CatBoost 使用对称树\n💡 深度 6 适用于大多数数据"
            }
            params['depth'] = st.slider("Depth", 3, 10, 6,
                                       help=depth_help.get(lang, depth_help["th"]))
            
            l2_help = {
                "th": "**L2 Regularization (L2 Leaf Reg)**\n\n• ต่ำ (1-2): regularization น้อย\n• กลาง (3-5): สมดุล (แนะนำ)\n• สูง (6-10): regularization มาก (ป้องกัน overfitting)\n\n💡 เพิ่มค่านี้ถ้า model overfitting\n💡 ลดค่านี้ถ้า model underfitting",
                "en": "**L2 Regularization (L2 Leaf Reg)**\n\n• Low (1-2): Weak regularization\n• Medium (3-5): Balanced (recommended)\n• High (6-10): Strong regularization (prevent overfitting)\n\n💡 Increase if model is overfitting\n💡 Decrease if model is underfitting",
                "zh": "**L2 正则化 (L2 Leaf Reg)**\n\n• 低 (1-2): 弱正则化\n• 中 (3-5): 平衡（推荐）\n• 高 (6-10): 强正则化（防止过拟合）\n\n💡 如果模型过拟合，增加此值\n💡 如果模型欠拟合，减少此值"
            }
            params['l2_leaf_reg'] = st.slider("L2 Regularization", 1, 10, 3,
                                             help=l2_help.get(lang, l2_help["th"]))
    
    return params


def build_keras_model(input_dim, problem_type, y_train, advanced_params=None):
    """สร้าง Neural Network ด้วย Keras"""
    if not TENSORFLOW_AVAILABLE:
        raise ImportError("TensorFlow is not available.")
    
    if advanced_params is None:
        advanced_params = {}
    
    # Get parameters
    hidden_layers = advanced_params.get('hidden_layers', 2)
    neurons = advanced_params.get('neurons_per_layer', 64)
    dropout_rate = advanced_params.get('dropout_rate', 0.2)
    learning_rate = advanced_params.get('learning_rate', 0.001)
    
    # Build model
    model = Sequential()
    model.add(Dense(neurons, activation='relu', input_dim=input_dim))
    model.add(Dropout(dropout_rate))
    
    for _ in range(hidden_layers - 1):
        model.add(Dense(neurons // 2, activation='relu'))
        model.add(Dropout(dropout_rate))
        neurons = neurons // 2
    
    # Check if classification (support all languages)
    is_classification = any(keyword in problem_type for keyword in ["Classification", "จำแนกประเภท", "分类"])
    if is_classification:
        model.add(Dense(1, activation='sigmoid'))
        model.compile(optimizer=Adam(learning_rate=learning_rate),
                     loss='binary_crossentropy',
                     metrics=['accuracy'])
    else:
        model.add(Dense(1))
        model.compile(optimizer=Adam(learning_rate=learning_rate),
                     loss='mse',
                     metrics=['mae'])
    
    return model


def _apply_advanced_params(model, model_name, params, problem_type):
    """Apply advanced parameters to model"""
    from sklearn.linear_model import LinearRegression, LogisticRegression, Ridge, Lasso, ElasticNet
    from sklearn.ensemble import (RandomForestClassifier, RandomForestRegressor,
                                  GradientBoostingClassifier, GradientBoostingRegressor,
                                  AdaBoostClassifier, AdaBoostRegressor,
                                  ExtraTreesClassifier, ExtraTreesRegressor)
    from sklearn.svm import SVC, SVR
    from sklearn.tree import DecisionTreeClassifier, DecisionTreeRegressor
    from sklearn.neighbors import KNeighborsClassifier, KNeighborsRegressor
    
    # Check if classification (support all languages)
    is_classification = any(keyword in problem_type for keyword in ["Classification", "จำแนกประเภท", "分类"])
    
    if "Random Forest" in model_name:
        model_class = RandomForestClassifier if is_classification else RandomForestRegressor
        return model_class(
            n_estimators=params.get('n_estimators', 100),
            max_depth=params.get('max_depth', None) if params.get('max_depth') == 50 else params.get('max_depth', 20),
            min_samples_split=params.get('min_samples_split', 2),
            min_samples_leaf=params.get('min_samples_leaf', 1)
        )
    
    elif "Gradient Boosting" in model_name:
        model_class = GradientBoostingClassifier if is_classification else GradientBoostingRegressor
        return model_class(
            n_estimators=params.get('n_estimators', 100),
            learning_rate=params.get('learning_rate', 0.1),
            max_depth=params.get('max_depth', 6)
        )
    
    elif "XGBoost" in model_name and XGBOOST_AVAILABLE:
        from xgboost import XGBClassifier, XGBRegressor
        model_class = XGBClassifier if is_classification else XGBRegressor
        model_params = {
            'n_estimators': params.get('n_estimators', 100),
            'learning_rate': params.get('learning_rate', 0.1),
            'max_depth': params.get('max_depth', 6)
        }
        if 'subsample' in params:
            model_params['subsample'] = params['subsample']
        if is_classification:
            model_params['eval_metric'] = 'logloss'
        return model_class(**model_params)
    
    elif "LightGBM" in model_name and LIGHTGBM_AVAILABLE:
        from lightgbm import LGBMClassifier, LGBMRegressor
        model_class = LGBMClassifier if is_classification else LGBMRegressor
        model_params = {
            'n_estimators': params.get('n_estimators', 100),
            'learning_rate': params.get('learning_rate', 0.1),
            'max_depth': params.get('max_depth', 6),
            'verbose': -1
        }
        if 'subsample' in params:
            model_params['subsample'] = params['subsample']
        return model_class(**model_params)
    
    elif "CatBoost" in model_name and CATBOOST_AVAILABLE:
        from catboost import CatBoostClassifier, CatBoostRegressor
        model_class = CatBoostClassifier if is_classification else CatBoostRegressor
        return model_class(
            iterations=params.get('iterations', 100),
            learning_rate=params.get('learning_rate', 0.1),
            depth=params.get('depth', 6),
            l2_leaf_reg=params.get('l2_leaf_reg', 3),
            verbose=0
        )
    
    elif "Logistic Regression" in model_name:
        return LogisticRegression(
            C=params.get('C', 1.0),
            solver=params.get('solver', 'lbfgs'),
            max_iter=params.get('max_iter', 1000)
        )
    
    elif "Ridge" in model_name:
        return Ridge(alpha=params.get('alpha', 1.0))
    
    elif "Lasso" in model_name:
        return Lasso(alpha=params.get('alpha', 1.0))
    
    elif "ElasticNet" in model_name:
        return ElasticNet(
            alpha=params.get('alpha', 1.0),
            l1_ratio=params.get('l1_ratio', 0.5)
        )
    
    elif "Support Vector" in model_name or "SVM" in model_name:
        model_class = SVC if is_classification else SVR
        model_params = {
            'C': params.get('C', 1.0),
            'kernel': params.get('kernel', 'rbf')
        }
        if params.get('kernel') == 'rbf' and 'gamma' in params:
            model_params['gamma'] = params['gamma']
        if is_classification:
            model_params['probability'] = True
        return model_class(**model_params)
    
    elif "Decision Tree" in model_name:
        model_class = DecisionTreeClassifier if is_classification else DecisionTreeRegressor
        model_params = {
            'max_depth': params.get('max_depth', 20),
            'min_samples_split': params.get('min_samples_split', 2),
            'min_samples_leaf': params.get('min_samples_leaf', 1)
        }
        if 'criterion' in params:
            model_params['criterion'] = params['criterion']
        return model_class(**model_params)
    
    elif "K-Nearest" in model_name or "KNN" in model_name:
        model_class = KNeighborsClassifier if is_classification else KNeighborsRegressor
        return model_class(
            n_neighbors=params.get('n_neighbors', 5),
            weights=params.get('weights', 'uniform'),
            metric=params.get('metric', 'euclidean')
        )
    
    elif "AdaBoost" in model_name:
        model_class = AdaBoostClassifier if is_classification else AdaBoostRegressor
        return model_class(
            n_estimators=params.get('n_estimators', 100),
            learning_rate=params.get('learning_rate', 1.0)
        )
    
    elif "Extra Trees" in model_name:
        model_class = ExtraTreesClassifier if is_classification else ExtraTreesRegressor
        return model_class(
            n_estimators=params.get('n_estimators', 100),
            max_depth=params.get('max_depth', None) if params.get('max_depth') == 50 else params.get('max_depth', 20),
            min_samples_split=params.get('min_samples_split', 2),
            min_samples_leaf=params.get('min_samples_leaf', 1)
        )
    
    # Return original model if no match
    return model


def train_tabular_model(df, features, target, model, model_name, test_size, random_state, problem_type, lang="th", advanced_params=None):
    """ฝึก tabular model"""
    try:
        if advanced_params is None:
            advanced_params = {}
        
        X = df[features].copy()
        y = df[target].copy()
        
        # Handle categorical features (encode only)
        for col in X.select_dtypes(include=['object']).columns:
            le = LabelEncoder()
            X.loc[:, col] = le.fit_transform(X[col].astype(str))
        
        # Handle categorical target for classification
        is_classification = any(keyword in problem_type for keyword in ["Classification", "จำแนกประเภท", "分类"])
        if is_classification and y.dtype == 'object':
            le_target = LabelEncoder()
            y = le_target.fit_transform(y)
        
        # Split data
        X_train, X_test, y_train, y_test = train_test_split(
            X, y, test_size=test_size, random_state=random_state
        )
        
        # Scale features
        scaler = StandardScaler()
        X_train_scaled = scaler.fit_transform(X_train)
        X_test_scaled = scaler.transform(X_test)
        
        # Apply advanced parameters to model
        if advanced_params and model != "keras_classifier" and model != "keras_regressor":
            model = _apply_advanced_params(model, model_name, advanced_params, problem_type)
        
        # Check if Keras model
        if model == "keras_classifier" or model == "keras_regressor":
            model = build_keras_model(X_train_scaled.shape[1], problem_type, y_train, advanced_params)
            
            early_stop = EarlyStopping(monitor='val_loss', patience=10, restore_best_weights=True)
            history = model.fit(
                X_train_scaled, y_train,
                validation_split=0.2,
                epochs=advanced_params.get('epochs', 100),
                batch_size=advanced_params.get('batch_size', 32),
                callbacks=[early_stop],
                verbose=0
            )
            
            if is_classification:
                y_pred_proba = model.predict(X_test_scaled, verbose=0)
                y_pred = (y_pred_proba > 0.5).astype(int).flatten()
            else:
                y_pred = model.predict(X_test_scaled, verbose=0).flatten()
        else:
            model.fit(X_train_scaled, y_train)
            y_pred = model.predict(X_test_scaled)
        
        # Calculate metrics
        if is_classification:
            accuracy = accuracy_score(y_test, y_pred)
            unique_labels = sorted(list(set(y_test) | set(y_pred)))
            
            try:
                report = classification_report(
                    y_test, y_pred, 
                    labels=unique_labels,
                    output_dict=True, 
                    zero_division=0
                )
            except Exception:
                report = classification_report(y_test, y_pred, output_dict=True, zero_division=0)
            
            metrics = {"accuracy": accuracy, "report": report}
        else:
            mse = mean_squared_error(y_test, y_pred)
            rmse = np.sqrt(mse)
            metrics = {"mse": mse, "rmse": rmse}
        
        # Store in session state
        st.session_state.trained_model = model
        st.session_state.model_info = {
            "model": model,
            "scaler": scaler,
            "model_name": model_name,
            "features": features,
            "metrics": metrics,
            "y_test": y_test,
            "y_pred": y_pred
        }
        
        return st.session_state.model_info
        
    except Exception as e:
        from utils.error_handler import display_training_error
        display_training_error(e, lang)
        return None


def evaluate_loaded_model(model_file, df, features, target, test_size, random_state, problem_type, lang="th"):
    """Evaluate a loaded model on new data"""
    try:
        X = df[features].copy()
        y = df[target].copy()
        
        # Handle categorical features
        for col in X.select_dtypes(include=['object']).columns:
            le = LabelEncoder()
            X.loc[:, col] = le.fit_transform(X[col].astype(str))
        
        is_classification = any(keyword in problem_type for keyword in ["Classification", "จำแนกประเภท", "分类"])
        if is_classification and y.dtype == 'object':
            le_target = LabelEncoder()
            y = le_target.fit_transform(y)
        
        # Split data
        X_train, X_test, y_train, y_test = train_test_split(
            X, y, test_size=test_size, random_state=random_state
        )
        
        # Scale features
        scaler = StandardScaler()
        X_train_scaled = scaler.fit_transform(X_train)
        X_test_scaled = scaler.transform(X_test)
        
        # Load model
        model_file.seek(0)
        if model_file.name.endswith('.h5'):
            if not TENSORFLOW_AVAILABLE:
                error_msg = {
                    "th": "TensorFlow ไม่พร้อมใช้งาน กรุณาติดตั้ง tensorflow",
                    "en": "TensorFlow is not available. Please install tensorflow",
                    "zh": "TensorFlow 不可用。请安装 tensorflow"
                }
                st.error(error_msg.get(lang, error_msg["th"]))
                return None
            
            import tempfile
            import os
            with tempfile.NamedTemporaryFile(delete=False, suffix='.h5') as tmp:
                tmp.write(model_file.read())
                tmp_path = tmp.name
            
            model = keras.models.load_model(tmp_path)
            os.unlink(tmp_path)
            model_name = "Neural Network (Keras) - Loaded"
            
            if is_classification:
                y_pred_proba = model.predict(X_test_scaled, verbose=0)
                y_pred = (y_pred_proba > 0.5).astype(int).flatten()
            else:
                y_pred = model.predict(X_test_scaled, verbose=0).flatten()
        else:
            model = pickle.loads(model_file.read())
            model_name = f"{type(model).__name__} - Loaded"
            y_pred = model.predict(X_test_scaled)
        
        # Calculate metrics
        if is_classification:
            accuracy = accuracy_score(y_test, y_pred)
            unique_labels = sorted(list(set(y_test) | set(y_pred)))
            
            try:
                report = classification_report(
                    y_test, y_pred, 
                    labels=unique_labels,
                    output_dict=True, 
                    zero_division=0
                )
            except Exception:
                report = classification_report(y_test, y_pred, output_dict=True, zero_division=0)
            
            metrics = {"accuracy": accuracy, "report": report}
        else:
            mse = mean_squared_error(y_test, y_pred)
            rmse = np.sqrt(mse)
            metrics = {"mse": mse, "rmse": rmse}
        
        return {
            "model": model,
            "scaler": scaler,
            "model_name": model_name,
            "features": features,
            "metrics": metrics,
            "y_test": y_test,
            "y_pred": y_pred
        }
        
    except Exception as e:
        from utils.error_handler import display_training_error
        display_training_error(e, lang)
        return None


def retrain_keras_model(model_file, df, features, target, test_size, random_state, problem_type, lang="th", epochs=50, learning_rate=0.0005):
    """Retrain a Keras model with new data (continue from existing weights)"""
    try:
        if not TENSORFLOW_AVAILABLE:
            error_msg = {
                "th": "TensorFlow ไม่พร้อมใช้งาน กรุณาติดตั้ง tensorflow",
                "en": "TensorFlow is not available. Please install tensorflow",
                "zh": "TensorFlow 不可用。请安装 tensorflow"
            }
            st.error(error_msg.get(lang, error_msg["th"]))
            return None
        
        X = df[features].copy()
        y = df[target].copy()
        
        # Handle categorical features
        for col in X.select_dtypes(include=['object']).columns:
            le = LabelEncoder()
            X.loc[:, col] = le.fit_transform(X[col].astype(str))
        
        is_classification = any(keyword in problem_type for keyword in ["Classification", "จำแนกประเภท", "分类"])
        if is_classification and y.dtype == 'object':
            le_target = LabelEncoder()
            y = le_target.fit_transform(y)
        
        # Split data
        X_train, X_test, y_train, y_test = train_test_split(
            X, y, test_size=test_size, random_state=random_state
        )
        
        # Scale features
        scaler = StandardScaler()
        X_train_scaled = scaler.fit_transform(X_train)
        X_test_scaled = scaler.transform(X_test)
        
        # Load model
        model_file.seek(0)
        import tempfile
        import os
        with tempfile.NamedTemporaryFile(delete=False, suffix='.h5') as tmp:
            tmp.write(model_file.read())
            tmp_path = tmp.name
        
        model = keras.models.load_model(tmp_path)
        os.unlink(tmp_path)
        
        # Recompile with new learning rate
        if is_classification:
            model.compile(
                optimizer=Adam(learning_rate=learning_rate),
                loss='binary_crossentropy',
                metrics=['accuracy']
            )
        else:
            model.compile(
                optimizer=Adam(learning_rate=learning_rate),
                loss='mse',
                metrics=['mae']
            )
        
        # Continue training
        early_stop = EarlyStopping(monitor='val_loss', patience=10, restore_best_weights=True)
        
        retrain_progress = {
            "th": "กำลัง retrain...",
            "en": "Retraining...",
            "zh": "正在重新训练..."
        }
        
        progress_bar = st.progress(0)
        status_text = st.empty()
        
        class ProgressCallback(keras.callbacks.Callback):
            def on_epoch_end(self, epoch, logs=None):
                progress = (epoch + 1) / epochs
                progress_bar.progress(progress)
                status_text.text(f"Epoch {epoch + 1}/{epochs} - Loss: {logs.get('loss', 0):.4f}")
        
        history = model.fit(
            X_train_scaled, y_train,
            validation_split=0.2,
            epochs=epochs,
            batch_size=32,
            callbacks=[early_stop, ProgressCallback()],
            verbose=0
        )
        
        progress_bar.empty()
        status_text.empty()
        
        # Predict
        if is_classification:
            y_pred_proba = model.predict(X_test_scaled, verbose=0)
            y_pred = (y_pred_proba > 0.5).astype(int).flatten()
        else:
            y_pred = model.predict(X_test_scaled, verbose=0).flatten()
        
        # Calculate metrics
        if is_classification:
            accuracy = accuracy_score(y_test, y_pred)
            unique_labels = sorted(list(set(y_test) | set(y_pred)))
            
            try:
                report = classification_report(
                    y_test, y_pred, 
                    labels=unique_labels,
                    output_dict=True, 
                    zero_division=0
                )
            except Exception:
                report = classification_report(y_test, y_pred, output_dict=True, zero_division=0)
            
            metrics = {"accuracy": accuracy, "report": report}
        else:
            mse = mean_squared_error(y_test, y_pred)
            rmse = np.sqrt(mse)
            metrics = {"mse": mse, "rmse": rmse}
        
        # Store retrained model
        st.session_state.trained_model = model
        
        return {
            "model": model,
            "scaler": scaler,
            "model_name": "Neural Network (Keras) - Retrained",
            "features": features,
            "metrics": metrics,
            "y_test": y_test,
            "y_pred": y_pred
        }
        
    except Exception as e:
        from utils.error_handler import display_training_error
        display_training_error(e, lang)
        return None


def display_results(result, problem_type, lang="th"):
    """แสดงผลลัพธ์การฝึก - ปรับ layout ให้ดูง่ายขึ้น"""
    from utils.languages import get_text
    
    result_labels = {
        "th": "📈 ผลลัพธ์การฝึก",
        "en": "📈 Training Results",
        "zh": "📈 训练结果"
    }
    st.subheader(result_labels.get(lang, result_labels["th"]))
    
    is_classification = any(keyword in problem_type for keyword in ["Classification", "จำแนกประเภท", "分类"])
    
    # Main metrics row - 4-5 columns
    if is_classification:
        col1, col2, col3, col4, col5 = st.columns(5)
        with col1:
            st.metric("🤖 Model", result["model_name"])
        with col2:
            st.metric("🎯 Accuracy", f"{result['metrics']['accuracy']:.4f}")
        with col3:
            report = result['metrics'].get('report', {})
            if 'weighted avg' in report:
                f1 = report['weighted avg']['f1-score']
                st.metric("📊 F1-Score", f"{f1:.4f}")
        with col4:
            if 'weighted avg' in report:
                precision = report['weighted avg']['precision']
                st.metric("✅ Precision", f"{precision:.4f}")
        with col5:
            if 'weighted avg' in report:
                recall = report['weighted avg']['recall']
                st.metric("🔍 Recall", f"{recall:.4f}")
    else:
        col1, col2, col3, col4, col5 = st.columns(5)
        y_test = result['y_test']
        y_pred = result['y_pred']
        r2 = r2_score(y_test, y_pred)
        mae = mean_absolute_error(y_test, y_pred)
        
        with col1:
            st.metric("🤖 Model", result["model_name"])
        with col2:
            st.metric("📊 R² Score", f"{r2:.4f}")
        with col3:
            st.metric("📉 RMSE", f"{result['metrics']['rmse']:.4f}")
        with col4:
            st.metric("📈 MAE", f"{mae:.4f}")
        with col5:
            st.metric("🔢 MSE", f"{result['metrics']['mse']:.4f}")
    
    # Data info row
    st.divider()
    
    data_info_label = {
        "th": "📋 ข้อมูลการฝึก",
        "en": "📋 Training Info",
        "zh": "📋 训练信息"
    }
    st.markdown(f"**{data_info_label.get(lang, data_info_label['th'])}**")
    
    info_col1, info_col2, info_col3, info_col4 = st.columns(4)
    
    y_test = result['y_test']
    y_pred = result['y_pred']
    
    with info_col1:
        total_samples = len(y_test) + int(len(y_test) * 4)  # Approximate total (test is ~20%)
        st.metric("📊 Test Samples", f"{len(y_test):,}")
    
    with info_col2:
        if is_classification:
            num_classes = len(set(y_test))
            st.metric("🏷️ Classes", num_classes)
        else:
            y_range = max(y_test) - min(y_test)
            st.metric("📏 Target Range", f"{y_range:.2f}")
    
    with info_col3:
        if is_classification:
            # Most common class
            from collections import Counter
            most_common = Counter(y_test).most_common(1)[0]
            st.metric("📈 Majority Class", f"{most_common[0]} ({most_common[1]})")
        else:
            st.metric("📊 Mean Target", f"{np.mean(y_test):.2f}")
    
    with info_col4:
        if is_classification:
            # Class balance
            from collections import Counter
            counts = Counter(y_test)
            balance = min(counts.values()) / max(counts.values()) * 100
            st.metric("⚖️ Class Balance", f"{balance:.1f}%")
        else:
            st.metric("📊 Std Target", f"{np.std(y_test):.2f}")
    
    st.divider()
    
    # Visualizations section - full width
    if is_classification:
        class_analysis_label = {
            "th": "📊 Classification Analysis",
            "en": "📊 Classification Analysis",
            "zh": "📊 分类分析"
        }
        st.subheader(class_analysis_label.get(lang, class_analysis_label["th"]))
        
        # Two columns for charts
        chart_col1, chart_col2 = st.columns(2)
        
        with chart_col1:
            cm_label = {"th": "🎯 Confusion Matrix", "en": "🎯 Confusion Matrix", "zh": "🎯 混淆矩阵"}
            st.markdown(f"**{cm_label.get(lang, cm_label['th'])}**")
            
            fig1, ax1 = plt.subplots(figsize=(8, 6))
            cm = confusion_matrix(y_test, y_pred)
            sns.heatmap(cm, annot=True, fmt='d', cmap='Blues', ax=ax1)
            ax1.set_xlabel('Predicted')
            ax1.set_ylabel('Actual')
            st.pyplot(fig1)
            plt.close()
        
        with chart_col2:
            metrics_label = {"th": "📊 Per-Class Metrics", "en": "📊 Per-Class Metrics", "zh": "📊 各类别指标"}
            st.markdown(f"**{metrics_label.get(lang, metrics_label['th'])}**")
            
            report = result['metrics']['report']
            classes = [k for k in report.keys() if k not in ['accuracy', 'macro avg', 'weighted avg']]
            
            if classes:
                fig2, ax2 = plt.subplots(figsize=(8, 6))
                metrics_data = {
                    'Precision': [report[c]['precision'] for c in classes],
                    'Recall': [report[c]['recall'] for c in classes],
                    'F1-Score': [report[c]['f1-score'] for c in classes]
                }
                x = range(len(classes))
                width = 0.25
                ax2.bar([i - width for i in x], metrics_data['Precision'], width, label='Precision', alpha=0.8)
                ax2.bar(x, metrics_data['Recall'], width, label='Recall', alpha=0.8)
                ax2.bar([i + width for i in x], metrics_data['F1-Score'], width, label='F1-Score', alpha=0.8)
                ax2.set_xlabel('Class')
                ax2.set_ylabel('Score')
                ax2.set_xticks(x)
                ax2.set_xticklabels(classes, rotation=45, ha='right')
                ax2.legend()
                ax2.set_ylim([0, 1.1])
                ax2.grid(True, alpha=0.3, axis='y')
                plt.tight_layout()
                st.pyplot(fig2)
                plt.close()
        
        # Classification Report - full width
        st.divider()
        class_report_label = {"th": "📋 Classification Report", "en": "📋 Classification Report", "zh": "📋 分类报告"}
        st.markdown(f"**{class_report_label.get(lang, class_report_label['th'])}**")
        report_df = pd.DataFrame(result['metrics']['report']).transpose()
        st.dataframe(report_df, use_container_width=True)
        
        with st.expander("ℹ️ คำอธิบาย Metrics" if lang == "th" else ("ℹ️ Metrics Explanation" if lang == "en" else "ℹ️ 指标说明")):
            st.markdown("""
            | Metric | Description |
            |--------|-------------|
            | **Precision** | ความแม่นยำของการทำนาย positive |
            | **Recall** | ความครอบคลุมในการหา positive |
            | **F1-Score** | ค่าเฉลี่ยฮาร์มอนิกของ Precision และ Recall |
            | **Support** | จำนวนตัวอย่างในแต่ละ class |
            """)
    
    else:
        reg_analysis_label = {"th": "📊 Regression Analysis", "en": "📊 Regression Analysis", "zh": "📊 回归分析"}
        st.subheader(reg_analysis_label.get(lang, reg_analysis_label["th"]))
        
        y_test = result['y_test']
        y_pred = result['y_pred']
        
        chart_col1, chart_col2 = st.columns(2)
        
        with chart_col1:
            st.markdown("**🎯 Actual vs Predicted**")
            fig1, ax1 = plt.subplots(figsize=(8, 6))
            ax1.scatter(y_test, y_pred, alpha=0.5)
            ax1.plot([y_test.min(), y_test.max()], [y_test.min(), y_test.max()], 'r--', lw=2)
            ax1.set_xlabel('Actual Values')
            ax1.set_ylabel('Predicted Values')
            ax1.grid(True, alpha=0.3)
            st.pyplot(fig1)
            plt.close()
        
        with chart_col2:
            st.markdown("**📉 Residual Plot**")
            fig2, ax2 = plt.subplots(figsize=(8, 6))
            residuals = y_test - y_pred
            ax2.scatter(y_pred, residuals, alpha=0.5)
            ax2.axhline(y=0, color='r', linestyle='--', lw=2)
            ax2.set_xlabel('Predicted Values')
            ax2.set_ylabel('Residuals')
            ax2.grid(True, alpha=0.3)
            st.pyplot(fig2)
            plt.close()
        
        # Metrics table
        st.divider()
        st.markdown("**📋 Metrics Summary**")
        r2 = r2_score(y_test, y_pred)
        mae = mean_absolute_error(y_test, y_pred)
        
        metrics_df = pd.DataFrame({
            'Metric': ['R² Score', 'RMSE', 'MSE', 'MAE'],
            'Value': [f"{r2:.4f}", f"{result['metrics']['rmse']:.4f}", f"{result['metrics']['mse']:.4f}", f"{mae:.4f}"],
            'Interpretation': ['ยิ่งใกล้ 1 ยิ่งดี', 'ยิ่งต่ำยิ่งดี', 'ยิ่งต่ำยิ่งดี', 'ยิ่งต่ำยิ่งดี']
        })
        st.dataframe(metrics_df, use_container_width=True)
    
    # Download model
    _display_download_tabular_model(result, lang)


def _display_download_tabular_model(result, lang="th"):
    """Display download button for trained tabular model"""
    download_labels = {
        "th": "💾 ดาวน์โหลด Model",
        "en": "💾 Download Model",
        "zh": "💾 下载模型"
    }
    st.subheader(download_labels.get(lang, download_labels["th"]))
    
    # Check if it's a Keras model
    is_keras_model = hasattr(result["model"], 'save') and TENSORFLOW_AVAILABLE
    
    if is_keras_model:
        # Save Keras model to bytes
        import tempfile
        import os
        
        col_pkl, col_h5 = st.columns(2)
        
        with col_pkl:
            model_bytes = pickle.dumps(result["model"])
            download_btn_labels = {
                "th": "ดาวน์โหลด Model (.pkl)",
                "en": "Download Model (.pkl)",
                "zh": "下载模型 (.pkl)"
            }
            st.download_button(
                label=download_btn_labels.get(lang, download_btn_labels["th"]),
                data=model_bytes,
                file_name=f"{result['model_name'].replace(' ', '_')}.pkl",
                mime="application/octet-stream"
            )
        
        with col_h5:
            # Save to temp file and read bytes
            try:
                with tempfile.NamedTemporaryFile(delete=False, suffix='.h5') as tmp:
                    result["model"].save(tmp.name)
                    tmp_path = tmp.name
                
                with open(tmp_path, 'rb') as f:
                    h5_bytes = f.read()
                os.unlink(tmp_path)
                
                download_h5_labels = {
                    "th": "ดาวน์โหลด Model (.h5) - สำหรับ Retrain",
                    "en": "Download Model (.h5) - For Retrain",
                    "zh": "下载模型 (.h5) - 用于重新训练"
                }
                st.download_button(
                    label=download_h5_labels.get(lang, download_h5_labels["th"]),
                    data=h5_bytes,
                    file_name=f"{result['model_name'].replace(' ', '_')}.h5",
                    mime="application/octet-stream"
                )
            except Exception as e:
                error_h5 = {
                    "th": f"❌ ไม่สามารถสร้างไฟล์ .h5: {e}",
                    "en": f"❌ Failed to create .h5 file: {e}",
                    "zh": f"❌ 无法创建 .h5 文件：{e}"
                }
                st.error(error_h5.get(lang, error_h5["th"]))
        
        h5_info = {
            "th": "💡 ใช้ไฟล์ .h5 สำหรับ retrain (ฝึกต่อจาก weights เดิม)",
            "en": "💡 Use .h5 file for retraining (continue from existing weights)",
            "zh": "💡 使用 .h5 文件进行重新训练（从现有权重继续）"
        }
        st.caption(h5_info.get(lang, h5_info["th"]))
    else:
        model_bytes = pickle.dumps(result["model"])
        download_btn_labels = {
            "th": "ดาวน์โหลด Model (.pkl)",
            "en": "Download Model (.pkl)",
            "zh": "下载模型 (.pkl)"
        }
        st.download_button(
            label=download_btn_labels.get(lang, download_btn_labels["th"]),
            data=model_bytes,
            file_name=f"{result['model_name'].replace(' ', '_')}.pkl",
            mime="application/octet-stream"
        )
        
        pkl_info = {
            "th": "ℹ️ ML Models (.pkl) ไม่รองรับ retrain - ต้อง train ใหม่ทั้งหมด",
            "en": "ℹ️ ML Models (.pkl) don't support retrain - must train from scratch",
            "zh": "ℹ️ ML 模型 (.pkl) 不支持重新训练 - 必须从头开始训练"
        }
        st.caption(pkl_info.get(lang, pkl_info["th"]))
