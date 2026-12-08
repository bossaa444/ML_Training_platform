"""
Image Classification Module
รองรับ CNN และ Transfer Learning
"""

import streamlit as st
import numpy as np
import pandas as pd
from PIL import Image
import os
from sklearn.model_selection import train_test_split
from sklearn.metrics import classification_report, confusion_matrix, accuracy_score
import matplotlib.pyplot as plt
import seaborn as sns

try:
    import tensorflow as tf
    from tensorflow import keras
    from tensorflow.keras import layers
    from tensorflow.keras.applications import MobileNetV2, ResNet50, EfficientNetB0
    from tensorflow.keras.preprocessing.image import img_to_array
    TF_AVAILABLE = True
except ImportError:
    TF_AVAILABLE = False

# Import config loader
try:
    from utils.config_loader import get_image_config, get_training_config
    CONFIG_AVAILABLE = True
except ImportError:
    CONFIG_AVAILABLE = False


def load_images_from_folder(folder_path, img_size=(224, 224)):
    """โหลดภาพจากโฟลเดอร์ที่มีโครงสร้าง folder/class_name/images"""
    images = []
    labels = []
    class_names = []
    
    for class_name in os.listdir(folder_path):
        class_path = os.path.join(folder_path, class_name)
        if not os.path.isdir(class_path):
            continue
            
        if class_name not in class_names:
            class_names.append(class_name)
        
        for img_name in os.listdir(class_path):
            img_path = os.path.join(class_path, img_name)
            try:
                img = Image.open(img_path).convert('RGB')
                img = img.resize(img_size)
                img_array = img_to_array(img) / 255.0
                images.append(img_array)
                labels.append(class_names.index(class_name))
            except Exception as e:
                st.warning(f"ไม่สามารถโหลดภาพ {img_name}: {e}")
    
    return np.array(images), np.array(labels), class_names


def load_images_from_upload(uploaded_files, img_size=(224, 224)):
    """โหลดภาพจากไฟล์ที่อัพโหลด"""
    images = []
    labels = []
    class_names = []
    
    for uploaded_file in uploaded_files:
        # Extract class name from filename (format: classname_001.jpg)
        class_name = uploaded_file.name.split('_')[0]
        
        if class_name not in class_names:
            class_names.append(class_name)
        
        try:
            img = Image.open(uploaded_file).convert('RGB')
            img = img.resize(img_size)
            img_array = img_to_array(img) / 255.0
            images.append(img_array)
            labels.append(class_names.index(class_name))
        except Exception as e:
            st.warning(f"ไม่สามารถโหลดภาพ {uploaded_file.name}: {e}")
    
    return np.array(images), np.array(labels), class_names


def create_transfer_learning_model(base_model_name, num_classes, img_size=(224, 224)):
    """สร้าง Transfer Learning Model"""
    import os
    from pathlib import Path
    
    # Define local weights directory
    weights_dir = Path(__file__).resolve().parents[3] / "pretrained" / "image"
    
    # Map model names to weight files
    weights_files = {
        'MobileNetV2': 'mobilenet_v2_weights_tf_dim_ordering_tf_kernels_1.0_224_no_top.h5',
        'ResNet50': 'resnet50_weights_tf_dim_ordering_tf_kernels_notop.h5',
        'EfficientNetB0': 'efficientnetb0_notop.h5'
    }
    
    base_models = {
        'MobileNetV2': MobileNetV2,
        'ResNet50': ResNet50,
        'EfficientNetB0': EfficientNetB0
    }
    
    # Check if local weights exist
    weights_path = weights_dir / weights_files.get(base_model_name, '')
    
    if weights_path.exists():
        # Load from local file
        base_model = base_models[base_model_name](
            weights=str(weights_path),
            include_top=False,
            input_shape=(*img_size, 3)
        )
    else:
        # Fallback to downloading from internet
        try:
            base_model = base_models[base_model_name](
                weights='imagenet',
                include_top=False,
                input_shape=(*img_size, 3)
            )
        except Exception as e:
            # If download fails, show helpful error
            raise Exception(
                f"❌ ไม่พบ weights ที่ {weights_path}\n"
                f"และดาวน์โหลดจาก internet ไม่สำเร็จ: {e}\n\n"
                f"💡 วิธีแก้:\n"
                f"1. ดาวน์โหลด {weights_files[base_model_name]}\n"
                f"2. วางไว้ที่ {weights_dir}\n"
                f"3. หรือใช้ Custom CNN แทน"
            )
    
    base_model.trainable = False
    
    model = keras.Sequential([
        base_model,
        layers.GlobalAveragePooling2D(),
        layers.Dense(128, activation='relu'),
        layers.Dropout(0.5),
        layers.Dense(num_classes, activation='softmax' if num_classes > 2 else 'sigmoid')
    ])
    
    return model


def create_custom_cnn(num_classes, img_size=(224, 224)):
    """สร้าง Custom CNN Model"""
    model = keras.Sequential([
        layers.Conv2D(32, (3, 3), activation='relu', input_shape=(*img_size, 3)),
        layers.MaxPooling2D((2, 2)),
        layers.Conv2D(64, (3, 3), activation='relu'),
        layers.MaxPooling2D((2, 2)),
        layers.Conv2D(128, (3, 3), activation='relu'),
        layers.MaxPooling2D((2, 2)),
        layers.Flatten(),
        layers.Dense(128, activation='relu'),
        layers.Dropout(0.5),
        layers.Dense(num_classes, activation='softmax' if num_classes > 2 else 'sigmoid')
    ])
    
    return model


def train_image_model(X, y, model_type, num_classes, epochs=10, img_size=(224, 224), test_size=0.2, advanced_params=None):
    """ฝึก Image Classification Model"""
    if advanced_params is None:
        advanced_params = {}
    
    X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=test_size, random_state=42)
    
    if model_type == 'Custom CNN':
        model = create_custom_cnn(num_classes, img_size)
    else:
        model = create_transfer_learning_model(model_type, num_classes, img_size)
        
        # Fine-tune if requested
        if advanced_params.get('fine_tune', False):
            model.layers[0].trainable = True
    
    # Get training parameters
    learning_rate = advanced_params.get('learning_rate', 0.001)
    batch_size = advanced_params.get('batch_size', 32)
    validation_split = advanced_params.get('validation_split', 0.2)
    
    model.compile(
        optimizer=keras.optimizers.Adam(learning_rate=learning_rate),
        loss='sparse_categorical_crossentropy' if num_classes > 2 else 'binary_crossentropy',
        metrics=['accuracy']
    )
    
    history = model.fit(
        X_train, y_train,
        epochs=epochs,
        validation_split=validation_split,
        batch_size=batch_size,
        verbose=0
    )
    
    y_pred = np.argmax(model.predict(X_test), axis=1)
    accuracy = accuracy_score(y_test, y_pred)
    
    return model, history, accuracy, X_test, y_test, y_pred


def display_image_results(history, accuracy, y_test, y_pred, class_names, lang="th"):
    """แสดงผลลัพธ์ Image Classification"""
    col1, col2 = st.columns(2)
    
    # Accuracy help text
    accuracy_help = {
        "th": "ℹ️ **Accuracy (ความแม่นยำ)**\n\nสัดส่วนของการทำนายที่ถูกต้องทั้งหมด\n\n**ค่าที่ดี:** > 0.85\n**ค่าปานกลาง:** 0.70-0.85\n**ค่าต่ำ:** < 0.70",
        "en": "ℹ️ **Accuracy**\n\nProportion of correct predictions\n\n**Good:** > 0.85\n**Medium:** 0.70-0.85\n**Low:** < 0.70",
        "zh": "ℹ️ **准确率**\n\n正确预测的比例\n\n**好:** > 0.85\n**中等:** 0.70-0.85\n**低:** < 0.70"
    }
    
    with col1:
        st.metric("Accuracy", f"{accuracy:.4f}", 
                 help=accuracy_help.get(lang, accuracy_help["th"]))
    
    # Loss help text
    loss_help = {
        "th": "ℹ️ **Loss (ค่าความผิดพลาด)**\n\nค่าความผิดพลาดของโมเดล ยิ่งต่ำยิ่งดี\n\n**ค่าที่ดี:** < 0.5\n**ค่าปานกลาง:** 0.5-1.0\n**ค่าสูง:** > 1.0",
        "en": "ℹ️ **Loss**\n\nModel error value, lower is better\n\n**Good:** < 0.5\n**Medium:** 0.5-1.0\n**High:** > 1.0",
        "zh": "ℹ️ **损失值**\n\n模型误差值，越低越好\n\n**好:** < 0.5\n**中等:** 0.5-1.0\n**高:** > 1.0"
    }
    
    with col2:
        final_loss = history.history['loss'][-1]
        st.metric("Final Loss", f"{final_loss:.4f}",
                 help=loss_help.get(lang, loss_help["th"]))
    
    # Training History
    history_labels = {
        "th": "📈 Training History",
        "en": "📈 Training History",
        "zh": "📈 训练历史"
    }
    st.subheader(history_labels.get(lang, history_labels["th"]))
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 4))
    
    ax1.plot(history.history['accuracy'], label='Train')
    ax1.plot(history.history['val_accuracy'], label='Validation')
    ax1.set_title('Model Accuracy')
    ax1.set_xlabel('Epoch')
    ax1.set_ylabel('Accuracy')
    ax1.legend()
    ax1.grid(True)
    
    ax2.plot(history.history['loss'], label='Train')
    ax2.plot(history.history['val_loss'], label='Validation')
    ax2.set_title('Model Loss')
    ax2.set_xlabel('Epoch')
    ax2.set_ylabel('Loss')
    ax2.legend()
    ax2.grid(True)
    
    st.pyplot(fig)
    plt.close()
    
    # Expander for graph explanation
    expander_labels = {
        "th": "📖 วิธีอ่านกราฟ Training History",
        "en": "📖 How to Read Training History Graph",
        "zh": "📖 如何阅读训练历史图表"
    }
    expander_content = {
        "th": """
        **Accuracy Graph:**
        - เส้น Train และ Validation ควรเพิ่มขึ้นและใกล้เคียงกัน
        - ถ้า Train สูงกว่า Validation มาก = Overfitting
        
        **Loss Graph:**
        - เส้นทั้งสองควรลดลงและใกล้เคียงกัน
        - ถ้า Validation Loss เพิ่มขึ้น = Overfitting
        """,
        "en": """
        **Accuracy Graph:**
        - Train and Validation lines should increase and stay close
        - If Train is much higher than Validation = Overfitting
        
        **Loss Graph:**
        - Both lines should decrease and stay close
        - If Validation Loss increases = Overfitting
        """,
        "zh": """
        **准确率图表:**
        - 训练和验证线应该上升并保持接近
        - 如果训练远高于验证 = 过拟合
        
        **损失图表:**
        - 两条线都应该下降并保持接近
        - 如果验证损失增加 = 过拟合
        """
    }
    with st.expander(expander_labels.get(lang, expander_labels["th"])):
        st.markdown(expander_content.get(lang, expander_content["th"]))
    
    # Confusion Matrix
    cm_labels = {
        "th": "🎯 Confusion Matrix",
        "en": "🎯 Confusion Matrix",
        "zh": "🎯 混淆矩阵"
    }
    st.subheader(cm_labels.get(lang, cm_labels["th"]))
    cm = confusion_matrix(y_test, y_pred)
    fig, ax = plt.subplots(figsize=(8, 6))
    sns.heatmap(cm, annot=True, fmt='d', cmap='Blues', 
                xticklabels=class_names, yticklabels=class_names, ax=ax)
    ax.set_title('Confusion Matrix')
    ax.set_ylabel('True Label')
    ax.set_xlabel('Predicted Label')
    st.pyplot(fig)
    plt.close()
    
    # Per-Class Metrics
    metrics_labels = {
        "th": "📊 Per-Class Metrics",
        "en": "📊 Per-Class Metrics",
        "zh": "📊 各类别指标"
    }
    st.subheader(metrics_labels.get(lang, metrics_labels["th"]))
    report = classification_report(y_test, y_pred, target_names=class_names, output_dict=True)
    
    metrics_data = []
    for class_name in class_names:
        metrics_data.append({
            'Class': class_name,
            'Precision': report[class_name]['precision'],
            'Recall': report[class_name]['recall'],
            'F1-Score': report[class_name]['f1-score']
        })
    
    df_metrics = pd.DataFrame(metrics_data)
    
    fig, ax = plt.subplots(figsize=(10, 6))
    x = np.arange(len(class_names))
    width = 0.25
    
    ax.bar(x - width, df_metrics['Precision'], width, label='Precision', alpha=0.8)
    ax.bar(x, df_metrics['Recall'], width, label='Recall', alpha=0.8)
    ax.bar(x + width, df_metrics['F1-Score'], width, label='F1-Score', alpha=0.8)
    
    ax.set_xlabel('Class')
    ax.set_ylabel('Score')
    ax.set_title('Per-Class Metrics Comparison')
    ax.set_xticks(x)
    ax.set_xticklabels(class_names)
    ax.legend()
    ax.grid(True, alpha=0.3)
    
    st.pyplot(fig)
    plt.close()
    
    # Classification Report Table
    report_labels = {
        "th": "📋 Classification Report",
        "en": "📋 Classification Report",
        "zh": "📋 分类报告"
    }
    st.subheader(report_labels.get(lang, report_labels["th"]))
    st.dataframe(df_metrics.style.format({
        'Precision': '{:.4f}',
        'Recall': '{:.4f}',
        'F1-Score': '{:.4f}'
    }))


def handle_image_data(problem_type, sidebar=None, lang="th"):
    """Main function สำหรับ Image Classification"""
    headers = {
        "th": "🖼️ ข้อมูลภาพ (Image Classification)",
        "en": "🖼️ Image Classification",
        "zh": "🖼️ 图像分类"
    }
    st.header(headers.get(lang, headers["th"]))
    
    if not TF_AVAILABLE:
        error_msgs = {
            "th": "❌ ไม่พบ TensorFlow! กรุณาติดตั้ง: `pip install tensorflow`",
            "en": "❌ TensorFlow not found! Please install: `pip install tensorflow`",
            "zh": "❌ 未找到 TensorFlow！请安装：`pip install tensorflow`"
        }
        st.error(error_msgs.get(lang, error_msgs["th"]))
        return
    
    if problem_type in ["Regression (ทำนายค่า)", "Regression", "回归"]:
        warning_msgs = {
            "th": "⚠️ Image Regression ยังไม่รองรับในเวอร์ชันนี้",
            "en": "⚠️ Image Regression is not supported in this version",
            "zh": "⚠️ 此版本尚不支持图像回归"
        }
        st.warning(warning_msgs.get(lang, warning_msgs["th"]))
        return
    
    # Load config
    image_config = {}
    if CONFIG_AVAILABLE:
        image_config = get_image_config()
    
    # Get default values from config
    default_img_size = image_config.get('img_size', [224, 224])
    default_test_size = image_config.get('test_size', 0.2)
    default_batch_size = image_config.get('batch_size', 32)
    default_epochs = image_config.get('epochs', 10)
    default_learning_rate = image_config.get('learning_rate', 0.001)
    default_validation_split = image_config.get('validation_split', 0.2)
    retrain_config = image_config.get('retrain', {})
    
    info_msgs = {
        "th": "📁 อัพโหลดภาพที่มีชื่อไฟล์รูปแบบ: `classname_001.jpg` (เช่น red_1.png, blue_2.png)",
        "en": "📁 Upload images with filename format: `classname_001.jpg` (e.g., red_1.png, blue_2.png)",
        "zh": "📁 上传文件名格式为：`classname_001.jpg` 的图像（例如 red_1.png、blue_2.png）"
    }
    st.info(info_msgs.get(lang, info_msgs["th"]))
    
    # Sidebar settings
    if sidebar is None:
        sidebar = st.sidebar
    
    with sidebar:
        st.divider()
        subheaders = {
            "th": "🖼️ Image Settings",
            "en": "🖼️ Image Settings",
            "zh": "🖼️ 图像设置"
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
        
        model_arch_labels = {
            "th": "เลือก Model Architecture",
            "en": "Select Model Architecture",
            "zh": "选择模型架构"
        }
        model_arch_help = {
            "th": "Transfer Learning models ใช้ pre-trained weights จาก ImageNet",
            "en": "Transfer Learning models use pre-trained weights from ImageNet",
            "zh": "迁移学习模型使用来自ImageNet的预训练权重"
        }
        model_type = st.selectbox(
            model_arch_labels.get(lang, model_arch_labels["th"]),
            ['MobileNetV2', 'ResNet50', 'EfficientNetB0', 'Custom CNN'],
            help=model_arch_help.get(lang, model_arch_help["th"])
        )
        
        epochs_labels = {
            "th": "จำนวน Epochs",
            "en": "Number of Epochs",
            "zh": "训练轮数"
        }
        epochs_help = {
            "th": "จำนวนรอบการฝึก",
            "en": "Number of training rounds",
            "zh": "训练轮数"
        }
        epochs = st.slider(
            epochs_labels.get(lang, epochs_labels["th"]), 
            5, 50, default_epochs,
            help=epochs_help.get(lang, epochs_help["th"])
        )
        
        # Test size slider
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
        
        # Advanced parameters
        advanced_params = {}
        if advanced_mode:
            st.markdown("---")
            adv_title = {
                "th": "**🔧 Advanced Training Parameters**",
                "en": "**🔧 Advanced Training Parameters**",
                "zh": "**🔧 高级训练参数**"
            }
            st.markdown(adv_title.get(lang, adv_title["th"]))
            
            batch_help = {
                "th": "จำนวนภาพต่อ batch (น้อย = ใช้ RAM น้อย)",
                "en": "Number of images per batch (less = less RAM usage)",
                "zh": "每批图像数量（少 = 内存使用少）"
            }
            batch_options = [8, 16, 32, 64]
            default_batch_idx = batch_options.index(default_batch_size) if default_batch_size in batch_options else 2
            advanced_params['batch_size'] = st.selectbox(
                "Batch Size",
                batch_options,
                index=default_batch_idx,
                help=batch_help.get(lang, batch_help["th"])
            )
            
            lr_help = {
                "th": "อัตราการเรียนรู้ (ต่ำ = ช้าแต่เสถียร)",
                "en": "Learning rate (low = slow but stable)",
                "zh": "学习率（低 = 慢但稳定）"
            }
            advanced_params['learning_rate'] = st.slider(
                "Learning Rate",
                0.0001, 0.01, default_learning_rate,
                step=0.0001,
                format="%.4f",
                help=lr_help.get(lang, lr_help["th"])
            )
            
            imgsize_help = {
                "th": "ขนาดภาพ (ใหญ่ = แม่นขึ้นแต่ช้าขึ้น)",
                "en": "Image size (larger = more accurate but slower)",
                "zh": "图像大小（大 = 更准确但更慢）"
            }
            img_size_options = [128, 224, 299]
            default_img_size_val = default_img_size[0] if isinstance(default_img_size, list) else default_img_size
            default_img_idx = img_size_options.index(default_img_size_val) if default_img_size_val in img_size_options else 1
            advanced_params['img_size'] = st.selectbox(
                "Image Size",
                img_size_options,
                index=default_img_idx,
                help=imgsize_help.get(lang, imgsize_help["th"])
            )
            
            val_help = {
                "th": "สัดส่วนข้อมูลสำหรับ validation",
                "en": "Proportion of data for validation",
                "zh": "用于验证的数据比例"
            }
            advanced_params['validation_split'] = st.slider(
                "Validation Split",
                0.1, 0.3, default_validation_split,
                step=0.05,
                help=val_help.get(lang, val_help["th"])
            )
            
            dropout_help = {
                "th": "อัตรา dropout (ป้องกัน overfitting)",
                "en": "Dropout rate (prevents overfitting)",
                "zh": "Dropout率（防止过拟合）"
            }
            advanced_params['dropout_rate'] = st.slider(
                "Dropout Rate",
                0.0, 0.7, 0.5,
                step=0.1,
                help=dropout_help.get(lang, dropout_help["th"])
            )
            
            if model_type != 'Custom CNN':
                finetune_help = {
                    "th": "ปลดล็อค base model layers สำหรับ fine-tuning",
                    "en": "Unlock base model layers for fine-tuning",
                    "zh": "解锁基础模型层进行微调"
                }
                advanced_params['fine_tune'] = st.checkbox(
                    "Fine-tune Base Model",
                    value=False,
                    help=finetune_help.get(lang, finetune_help["th"])
                )
        
        # Load/Retrain Model Section
        st.divider()
        load_model_labels = {
            "th": "📂 โหลด Model ที่บันทึกไว้",
            "en": "📂 Load Saved Model",
            "zh": "📂 加载已保存的模型"
        }
        st.subheader(load_model_labels.get(lang, load_model_labels["th"]))
        
        load_help = {
            "th": "อัปโหลดไฟล์ .h5 (Keras) เพื่อ retrain",
            "en": "Upload .h5 (Keras) file to retrain",
            "zh": "上传 .h5 (Keras) 文件以重新训练"
        }
        st.caption(load_help.get(lang, load_help["th"]))
        
        uploaded_model = st.file_uploader(
            load_model_labels.get(lang, load_model_labels["th"]),
            type=['h5'],
            key='image_model_uploader',
            label_visibility="collapsed"
        )
        
        if uploaded_model is not None:
            st.session_state.loaded_image_model_file = uploaded_model
            load_success = {
                "th": f"✅ โหลดไฟล์ {uploaded_model.name} สำเร็จ",
                "en": f"✅ Loaded {uploaded_model.name} successfully",
                "zh": f"✅ 成功加载 {uploaded_model.name}"
            }
            st.success(load_success.get(lang, load_success["th"]))
    
    upload_labels = {
        "th": "อัพโหลดภาพ (หลายไฟล์)",
        "en": "Upload Images (Multiple Files)",
        "zh": "上传图像（多个文件）"
    }
    uploaded_files = st.file_uploader(
        upload_labels.get(lang, upload_labels["th"]),
        type=['png', 'jpg', 'jpeg'],
        accept_multiple_files=True
    )
    
    if uploaded_files and len(uploaded_files) > 0:
        success_msgs = {
            "th": f"✅ อัพโหลด {len(uploaded_files)} ภาพ",
            "en": f"✅ Uploaded {len(uploaded_files)} images",
            "zh": f"✅ 已上传 {len(uploaded_files)} 张图像"
        }
        st.success(success_msgs.get(lang, success_msgs["th"]))
        
        # Show sample images
        sample_labels = {
            "th": "🖼️ ตัวอย่างภาพ",
            "en": "🖼️ Sample Images",
            "zh": "🖼️ 示例图像"
        }
        st.subheader(sample_labels.get(lang, sample_labels["th"]))
        
        loading_sample_msgs = {
            "th": "🖼️ กำลังโหลดตัวอย่างภาพ...",
            "en": "🖼️ Loading sample images...",
            "zh": "🖼️ 正在加载示例图像..."
        }
        with st.spinner(loading_sample_msgs.get(lang, loading_sample_msgs["th"])):
            cols = st.columns(min(5, len(uploaded_files)))
            for idx, uploaded_file in enumerate(uploaded_files[:5]):
                with cols[idx]:
                    img = Image.open(uploaded_file)
                    st.image(img, caption=uploaded_file.name, use_container_width=True)
        
        train_button_labels = {
            "th": "🚀 เริ่มฝึก Model",
            "en": "🚀 Train Model",
            "zh": "🚀 开始训练模型"
        }
        if st.button(train_button_labels.get(lang, train_button_labels["th"]), type="primary"):
            loading_all_msgs = {
                "th": "📸 กำลังโหลดและประมวลผลภาพทั้งหมด...",
                "en": "📸 Loading and processing all images...",
                "zh": "📸 正在加载和处理所有图像..."
            }
            with st.spinner(loading_all_msgs.get(lang, loading_all_msgs["th"])):
                X, y, class_names = load_images_from_upload(uploaded_files)
                
                if len(X) == 0:
                    error_load_msgs = {
                        "th": "❌ ไม่สามารถโหลดภาพได้",
                        "en": "❌ Failed to load images",
                        "zh": "❌ 无法加载图像"
                    }
                    st.error(error_load_msgs.get(lang, error_load_msgs["th"]))
                    return
                
                success_load_msgs = {
                    "th": f"✅ โหลดภาพสำเร็จ: {len(X)} ภาพ, {len(class_names)} classes",
                    "en": f"✅ Images loaded successfully: {len(X)} images, {len(class_names)} classes",
                    "zh": f"✅ 图像加载成功：{len(X)} 张图像，{len(class_names)} 个类别"
                }
                st.success(success_load_msgs.get(lang, success_load_msgs["th"]))
                
                info_data_msgs = {
                    "th": f"📊 จำนวนภาพ: {len(X)}, จำนวน Class: {len(class_names)}",
                    "en": f"📊 Number of images: {len(X)}, Number of classes: {len(class_names)}",
                    "zh": f"📊 图像数量：{len(X)}，类别数量：{len(class_names)}"
                }
                st.info(info_data_msgs.get(lang, info_data_msgs["th"]))
                
                classes_label = {
                    "th": "**Classes:**",
                    "en": "**Classes:**",
                    "zh": "**类别：**"
                }
                st.write(f"{classes_label.get(lang, classes_label['th'])} {', '.join(class_names)}")
            
            training_msgs = {
                "th": f"🔄 กำลังฝึก {model_type} Model... (อาจใช้เวลาสักครู่)",
                "en": f"🔄 Training {model_type} Model... (this may take a while)",
                "zh": f"🔄 正在训练 {model_type} 模型...（可能需要一些时间）"
            }
            with st.spinner(training_msgs.get(lang, training_msgs["th"])):
                try:
                    img_size = (advanced_params.get('img_size', 224), advanced_params.get('img_size', 224)) if advanced_mode else (224, 224)
                    
                    model, history, accuracy, X_test, y_test, y_pred = train_image_model(
                        X, y, model_type, len(class_names), epochs, img_size, test_size,
                        advanced_params if advanced_mode else {}
                    )
                    
                    success_train_msgs = {
                        "th": f"✅ ฝึก Model เสร็จสิ้น! Accuracy: {accuracy:.4f}",
                        "en": f"✅ Model training complete! Accuracy: {accuracy:.4f}",
                        "zh": f"✅ 模型训练完成！准确率：{accuracy:.4f}"
                    }
                    st.success(success_train_msgs.get(lang, success_train_msgs["th"]))
                    
                    # Store in session state
                    st.session_state.trained_model = model
                    st.session_state.model_info = {
                        'type': 'image',
                        'model_name': model_type,
                        'accuracy': accuracy,
                        'class_names': class_names
                    }
                    
                    # Display results
                    display_image_results(history, accuracy, y_test, y_pred, class_names, lang)
                    
                    # Download model section
                    _display_download_model(model, model_type, lang)
                    
                except Exception as e:
                    from utils.error_handler import display_training_error
                    display_training_error(e, lang)
        
        # Retrain section for loaded model
        if 'loaded_image_model_file' in st.session_state and st.session_state.loaded_image_model_file is not None:
            st.divider()
            retrain_header = {
                "th": "🔄 Retrain Image Model",
                "en": "🔄 Retrain Image Model",
                "zh": "🔄 重新训练图像模型"
            }
            st.subheader(retrain_header.get(lang, retrain_header["th"]))
            
            retrain_info = {
                "th": "ฝึกต่อจาก weights เดิมด้วยภาพใหม่",
                "en": "Continue training from existing weights with new images",
                "zh": "使用新图像从现有权重继续训练"
            }
            st.info(retrain_info.get(lang, retrain_info["th"]))
            
            # Get retrain defaults from config
            retrain_default_epochs = retrain_config.get('epochs', 10)
            retrain_default_lr = retrain_config.get('learning_rate', 0.0005)
            
            col_ep, col_lr = st.columns(2)
            with col_ep:
                retrain_epochs = st.slider("Additional Epochs", 5, 50, retrain_default_epochs, key="image_retrain_epochs")
            with col_lr:
                retrain_lr = st.slider("Learning Rate", 0.0001, 0.01, retrain_default_lr, step=0.0001, format="%.4f", key="image_retrain_lr")
            
            retrain_btn = {
                "th": "🔄 เริ่ม Retrain",
                "en": "🔄 Start Retrain",
                "zh": "🔄 开始重新训练"
            }
            if st.button(retrain_btn.get(lang, retrain_btn["th"]), type="secondary", key="image_retrain_btn"):
                retrain_msgs = {
                    "th": "กำลัง retrain model...",
                    "en": "Retraining model...",
                    "zh": "正在重新训练模型..."
                }
                with st.spinner(retrain_msgs.get(lang, retrain_msgs["th"])):
                    # Load images first
                    X, y, class_names = load_images_from_upload(uploaded_files)
                    
                    if len(X) == 0:
                        error_no_images = {
                            "th": "❌ กรุณาอัพโหลดภาพก่อน retrain",
                            "en": "❌ Please upload images before retraining",
                            "zh": "❌ 请在重新训练前上传图像"
                        }
                        st.error(error_no_images.get(lang, error_no_images["th"]))
                    else:
                        img_size = (advanced_params.get('img_size', 224), advanced_params.get('img_size', 224)) if advanced_mode else (224, 224)
                        
                        result = retrain_image_model(
                            st.session_state.loaded_image_model_file,
                            X, y, class_names,
                            retrain_epochs, retrain_lr, img_size, test_size, lang
                        )
                        if result:
                            retrain_success = {
                                "th": "✅ Retrain สำเร็จ!",
                                "en": "✅ Retrain complete!",
                                "zh": "✅ 重新训练完成！"
                            }
                            st.success(retrain_success.get(lang, retrain_success["th"]))
                            display_image_results(
                                result['history'], result['accuracy'], 
                                result['y_test'], result['y_pred'], 
                                class_names, lang
                            )
                            _display_download_model(result['model'], "Retrained Model", lang)

    guide_title = {
        "th": "📚 คู่มือเลือก Model สำหรับข้อมูลภาพ (Image)",
        "en": "📚 Model Selection Guide for Image Data",
        "zh": "📚 图像数据模型选择指南"
    }
    with st.expander(guide_title.get(lang, guide_title["th"])):
        if lang == "th":
            st.markdown("""
            | Model | ขนาด | ความเร็ว | ความแม่นยำ | แนะนำสำหรับ |
            |---|---|---|---|---|
            | **Custom CNN** | เล็กมาก | ⚡⚡ | ⭐⭐ | **เรียนรู้**, ข้อมูลไม่ซับซ้อน, สร้างจากศูนย์ |
            | **MobileNetV2** | เล็ก | ⚡⚡⚡ | ⭐⭐⭐ | **มือถือ**, real-time, สมดุลเร็ว-แม่นยำ |
            | **ResNet50** | กลาง | ⚡⚡ | ⭐⭐⭐⭐ | **มาตรฐาน**, ความแม่นยำสูง |
            | **EfficientNetB0**| เล็ก | ⚡⚡⚡ | ⭐⭐⭐⭐ | **ประสิทธิภาพสูง**, สมดุลดีเยี่ยม (แนะนำ) |

            **คำแนะนำ (Transfer Learning):**
            - **ไม่แน่ใจว่าจะเริ่มจากไหน?** `EfficientNetB0` เป็นตัวเลือกที่สมดุลและดีที่สุดในหลายๆ กรณี
            - **ต้องการความเร็วสูงสุดสำหรับอุปกรณ์พกพา?** `MobileNetV2`
            - **ต้องการความแม่นยำสูงและมีทรัพยากรพอสมควร?** `ResNet50`
            - **อยากสร้างโมเดลเพื่อการศึกษา/เข้าใจพื้นฐาน?** `Custom CNN`
            """)
        elif lang == "en":
            st.markdown("""
            | Model | Size | Speed | Accuracy | Recommended For |
            |---|---|---|---|---|
            | **Custom CNN** | Very Small | ⚡⚡ | ⭐⭐ | **Learning**, simple data, build from scratch |
            | **MobileNetV2** | Small | ⚡⚡⚡ | ⭐⭐⭐ | **Mobile**, real-time, balanced speed-accuracy |
            | **ResNet50** | Medium | ⚡⚡ | ⭐⭐⭐⭐ | **Standard**, high accuracy |
            | **EfficientNetB0**| Small | ⚡⚡⚡ | ⭐⭐⭐⭐ | **High efficiency**, excellent balance (Recommended) |

            **Recommendations (Transfer Learning):**
            - **Not sure where to start?** `EfficientNetB0` is the most balanced choice for many cases
            - **Need maximum speed for mobile devices?** `MobileNetV2`
            - **Need high accuracy with decent resources?** `ResNet50`
            - **Want to build a model for learning/understanding basics?** `Custom CNN`
            """)
        else:  # Chinese
            st.markdown("""
            | 模型 | 大小 | 速度 | 准确度 | 推荐用于 |
            |---|---|---|---|---|
            | **Custom CNN** | 非常小 | ⚡⚡ | ⭐⭐ | **学习**，简单数据，从零开始 |
            | **MobileNetV2** | 小 | ⚡⚡⚡ | ⭐⭐⭐ | **移动端**，实时，速度-准确度平衡 |
            | **ResNet50** | 中 | ⚡⚡ | ⭐⭐⭐⭐ | **标准**，高准确度 |
            | **EfficientNetB0**| 小 | ⚡⚡⚡ | ⭐⭐⭐⭐ | **高效率**，优秀平衡（推荐） |

            **建议（迁移学习）：**
            - **不确定从哪里开始？** `EfficientNetB0` 是许多情况下最平衡的选择
            - **需要移动设备的最高速度？** `MobileNetV2`
            - **需要高准确度且有足够资源？** `ResNet50`
            - **想构建模型来学习/理解基础？** `Custom CNN`
            """)


def retrain_image_model(model_file, X, y, class_names, epochs=10, learning_rate=0.0005, img_size=(224, 224), test_size=0.2, lang="th"):
    """Retrain an image model with new data (continue from existing weights)"""
    try:
        if not TF_AVAILABLE:
            error_msg = {
                "th": "TensorFlow ไม่พร้อมใช้งาน กรุณาติดตั้ง tensorflow",
                "en": "TensorFlow is not available. Please install tensorflow",
                "zh": "TensorFlow 不可用。请安装 tensorflow"
            }
            st.error(error_msg.get(lang, error_msg["th"]))
            return None
        
        # Load model first to validate
        model_file.seek(0)
        import tempfile
        import os as os_module
        with tempfile.NamedTemporaryFile(delete=False, suffix='.h5') as tmp:
            tmp.write(model_file.read())
            tmp_path = tmp.name
        
        model = keras.models.load_model(tmp_path)
        os_module.unlink(tmp_path)
        
        # Validate input shape
        model_input_shape = model.input_shape[1:3]  # (height, width)
        data_input_shape = X.shape[1:3]  # (height, width)
        
        if model_input_shape != data_input_shape:
            shape_warning = {
                "th": f"⚠️ Input shape ไม่ตรงกัน! Model: {model_input_shape}, Data: {data_input_shape}. กำลัง resize ภาพ...",
                "en": f"⚠️ Input shape mismatch! Model: {model_input_shape}, Data: {data_input_shape}. Resizing images...",
                "zh": f"⚠️ 输入形状不匹配！模型：{model_input_shape}，数据：{data_input_shape}。正在调整图像大小..."
            }
            st.warning(shape_warning.get(lang, shape_warning["th"]))
            
            # Resize images to match model input
            from tensorflow.keras.preprocessing.image import img_to_array
            from PIL import Image as PILImage
            import numpy as np
            
            resized_X = []
            for img in X:
                img_pil = PILImage.fromarray((img * 255).astype(np.uint8))
                img_resized = img_pil.resize((model_input_shape[1], model_input_shape[0]))
                resized_X.append(img_to_array(img_resized) / 255.0)
            X = np.array(resized_X)
        
        # Validate number of classes
        model_output_classes = model.output_shape[-1]
        data_classes = len(class_names)
        
        if model_output_classes != data_classes:
            class_error = {
                "th": f"❌ จำนวน classes ไม่ตรงกัน! Model: {model_output_classes} classes, Data: {data_classes} classes",
                "en": f"❌ Number of classes mismatch! Model: {model_output_classes} classes, Data: {data_classes} classes",
                "zh": f"❌ 类别数量不匹配！模型：{model_output_classes} 个类别，数据：{data_classes} 个类别"
            }
            st.error(class_error.get(lang, class_error["th"]))
            
            class_info = {
                "th": "💡 กรุณาใช้ข้อมูลที่มีจำนวน classes เท่ากับ model เดิม หรือ train model ใหม่",
                "en": "💡 Please use data with the same number of classes as the original model, or train a new model",
                "zh": "💡 请使用与原始模型相同数量的类别的数据，或训练新模型"
            }
            st.info(class_info.get(lang, class_info["th"]))
            return None
        
        # Split data
        X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=test_size, random_state=42)
        
        # Recompile with new learning rate
        model.compile(
            optimizer=keras.optimizers.Adam(learning_rate=learning_rate),
            loss='sparse_categorical_crossentropy' if len(class_names) > 2 else 'binary_crossentropy',
            metrics=['accuracy']
        )
        
        # Continue training with progress
        progress_bar = st.progress(0)
        status_text = st.empty()
        
        class ProgressCallback(keras.callbacks.Callback):
            def on_epoch_end(self, epoch, logs=None):
                progress = (epoch + 1) / epochs
                progress_bar.progress(progress)
                status_text.text(f"Epoch {epoch + 1}/{epochs} - Loss: {logs.get('loss', 0):.4f} - Accuracy: {logs.get('accuracy', 0):.4f}")
        
        early_stop = keras.callbacks.EarlyStopping(monitor='val_loss', patience=5, restore_best_weights=True)
        
        history = model.fit(
            X_train, y_train,
            validation_split=0.2,
            epochs=epochs,
            batch_size=32,
            callbacks=[early_stop, ProgressCallback()],
            verbose=0
        )
        
        progress_bar.empty()
        status_text.empty()
        
        # Predict
        y_pred = np.argmax(model.predict(X_test, verbose=0), axis=1)
        accuracy = accuracy_score(y_test, y_pred)
        
        # Store retrained model
        st.session_state.trained_model = model
        st.session_state.model_info = {
            'type': 'image',
            'model_name': 'Retrained Model',
            'accuracy': accuracy,
            'class_names': class_names
        }
        
        return {
            "model": model,
            "history": history,
            "accuracy": accuracy,
            "y_test": y_test,
            "y_pred": y_pred
        }
        
    except Exception as e:
        from utils.error_handler import display_training_error
        display_training_error(e, lang)
        return None


def _display_download_model(model, model_name, lang="th"):
    """Display download button for trained model"""
    import io
    
    download_labels = {
        "th": "💾 ดาวน์โหลด Model",
        "en": "💾 Download Model",
        "zh": "💾 下载模型"
    }
    st.subheader(download_labels.get(lang, download_labels["th"]))
    
    try:
        # Save model to bytes
        import tempfile
        import os as os_module
        
        with tempfile.NamedTemporaryFile(delete=False, suffix='.h5') as tmp:
            model.save(tmp.name)
            tmp_path = tmp.name
        
        with open(tmp_path, 'rb') as f:
            model_bytes = f.read()
        
        os_module.unlink(tmp_path)
        
        download_h5_labels = {
            "th": "ดาวน์โหลด Model (.h5) - สำหรับ Retrain",
            "en": "Download Model (.h5) - For Retrain",
            "zh": "下载模型 (.h5) - 用于重新训练"
        }
        
        st.download_button(
            label=download_h5_labels.get(lang, download_h5_labels["th"]),
            data=model_bytes,
            file_name=f"image_model_{model_name.replace(' ', '_').lower()}.h5",
            mime="application/octet-stream"
        )
        
        h5_info = {
            "th": "💡 ใช้ไฟล์ .h5 สำหรับ retrain (ฝึกต่อจาก weights เดิม)",
            "en": "💡 Use .h5 file for retraining (continue from existing weights)",
            "zh": "💡 使用 .h5 文件进行重新训练（从现有权重继续）"
        }
        st.info(h5_info.get(lang, h5_info["th"]))
        
    except Exception as e:
        error_download = {
            "th": f"❌ ไม่สามารถสร้างไฟล์ดาวน์โหลดได้: {e}",
            "en": f"❌ Failed to create download file: {e}",
            "zh": f"❌ 无法创建下载文件：{e}"
        }
        st.error(error_download.get(lang, error_download["th"]))
