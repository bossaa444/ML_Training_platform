"""
Object Detection Module  
รองรับ YOLO models
"""

import streamlit as st
import numpy as np
import pandas as pd
from PIL import Image
import matplotlib.pyplot as plt
import seaborn as sns

# Import config loader
try:
    from utils.config_loader import get_yolo_config, get_training_config
    CONFIG_AVAILABLE = True
except ImportError:
    CONFIG_AVAILABLE = False

try:
    from ultralytics import YOLO
    YOLO_AVAILABLE = True
except (ImportError, OSError) as e:
    YOLO_AVAILABLE = False
    YOLO_ERROR = str(e)


def detect_objects_yolo(model, image, conf_threshold=0.25, advanced_params=None):
    """ตรวจจับวัตถุด้วย YOLO"""
    if advanced_params is None:
        advanced_params = {}
    
    # Build detection parameters
    detect_params = {'conf': conf_threshold}
    
    if 'iou_threshold' in advanced_params:
        detect_params['iou'] = advanced_params['iou_threshold']
    if 'max_det' in advanced_params:
        detect_params['max_det'] = advanced_params['max_det']
    if advanced_params.get('agnostic_nms', False):
        detect_params['agnostic_nms'] = True
    if advanced_params.get('half', False):
        detect_params['half'] = True
    
    results = model(image, **detect_params)
    return results[0]


def display_detection_results(result, uploaded_file, lang="th"):
    """แสดงผลลัพธ์การตรวจจับวัตถุ"""
    # Display detected image
    result_labels = {
        "th": "🖼️ ผลลัพธ์การตรวจจับ",
        "en": "🖼️ Detection Results",
        "zh": "🖼️ 检测结果"
    }
    st.subheader(result_labels.get(lang, result_labels["th"]))
    result_img = result.plot()
    st.image(result_img, caption="Detected Objects", use_container_width=True)
    
    # Extract detection data
    boxes = result.boxes
    if len(boxes) == 0:
        no_objects_msgs = {
            "th": "⚠️ ไม่พบวัตถุในภาพ",
            "en": "⚠️ No objects found in image",
            "zh": "⚠️ 图像中未找到物体"
        }
        st.warning(no_objects_msgs.get(lang, no_objects_msgs["th"]))
        return
    
    detections = []
    for box in boxes:
        detections.append({
            'Class': result.names[int(box.cls)],
            'Confidence': float(box.conf),
            'BBox': box.xyxy[0].cpu().numpy().tolist()
        })
    
    df_detections = pd.DataFrame(detections)
    
    # Summary Metrics
    summary_labels = {
        "th": "📊 สรุปผลการตรวจจับ",
        "en": "📊 Detection Summary",
        "zh": "📊 检测摘要"
    }
    st.subheader(summary_labels.get(lang, summary_labels["th"]))
    col1, col2, col3 = st.columns(3)
    
    total_labels = {
        "th": "จำนวนวัตถุทั้งหมด",
        "en": "Total Objects",
        "zh": "物体总数"
    }
    with col1:
        st.metric(total_labels.get(lang, total_labels["th"]), len(detections))
    
    types_labels = {
        "th": "ประเภทวัตถุ",
        "en": "Object Types",
        "zh": "物体类型"
    }
    with col2:
        unique_classes = df_detections['Class'].nunique()
        st.metric(types_labels.get(lang, types_labels["th"]), unique_classes)
    
    conf_labels = {
        "th": "Confidence เฉลี่ย",
        "en": "Average Confidence",
        "zh": "平均置信度"
    }
    with col3:
        avg_conf = df_detections['Confidence'].mean()
        st.metric(conf_labels.get(lang, conf_labels["th"]), f"{avg_conf:.2%}")
    
    # Object Count by Class
    by_class_labels = {
        "th": "📈 จำนวนวัตถุแต่ละประเภท",
        "en": "📈 Objects by Class",
        "zh": "📈 各类别物体数量"
    }
    st.subheader(by_class_labels.get(lang, by_class_labels["th"]))
    class_counts = df_detections['Class'].value_counts()
    
    fig, ax = plt.subplots(figsize=(10, 6))
    class_counts.plot(kind='barh', ax=ax, color='skyblue')
    ax.set_xlabel('Count')
    ax.set_ylabel('Class')
    ax.set_title('Object Count by Class')
    ax.grid(True, alpha=0.3)
    
    for i, v in enumerate(class_counts.values):
        ax.text(v + 0.1, i, str(v), va='center')
    
    st.pyplot(fig)
    plt.close()
    
    # Confidence Distribution
    conf_dist_labels = {
        "th": "📊 การกระจายของ Confidence Score",
        "en": "📊 Confidence Score Distribution",
        "zh": "📊 置信度分布"
    }
    st.subheader(conf_dist_labels.get(lang, conf_dist_labels["th"]))
    fig, ax = plt.subplots(figsize=(10, 6))
    ax.hist(df_detections['Confidence'], bins=20, color='lightgreen', edgecolor='black', alpha=0.7)
    ax.axvline(avg_conf, color='red', linestyle='--', linewidth=2, label=f'Average: {avg_conf:.2%}')
    ax.set_xlabel('Confidence Score')
    ax.set_ylabel('Frequency')
    ax.set_title('Confidence Score Distribution')
    ax.legend()
    ax.grid(True, alpha=0.3)
    
    st.pyplot(fig)
    plt.close()
    
    # Detection Details Table
    details_labels = {
        "th": "📋 รายละเอียดการตรวจจับ",
        "en": "📋 Detection Details",
        "zh": "📋 检测详情"
    }
    st.subheader(details_labels.get(lang, details_labels["th"]))
    df_display = df_detections[['Class', 'Confidence']].copy()
    df_display['Confidence'] = df_display['Confidence'].apply(lambda x: f"{x:.2%}")
    
    st.dataframe(df_display, use_container_width=True)
    
    # Class-wise Statistics
    stats_labels = {
        "th": "📊 สถิติแยกตามประเภท",
        "en": "📊 Statistics by Class",
        "zh": "📊 各类别统计"
    }
    st.subheader(stats_labels.get(lang, stats_labels["th"]))
    class_stats = df_detections.groupby('Class')['Confidence'].agg(['count', 'mean', 'min', 'max'])
    class_stats.columns = ['Count', 'Avg Confidence', 'Min Confidence', 'Max Confidence']
    class_stats = class_stats.reset_index()
    
    st.dataframe(class_stats.style.format({
        'Avg Confidence': '{:.2%}',
        'Min Confidence': '{:.2%}',
        'Max Confidence': '{:.2%}'
    }), use_container_width=True)


def handle_object_detection(problem_type=None, sidebar=None, lang="th"):
    """Main function สำหรับ Object Detection"""
    headers = {
        "th": "🎯 Object Detection with YOLO",
        "en": "🎯 Object Detection with YOLO",
        "zh": "🎯 YOLO 目标检测"
    }
    st.header(headers.get(lang, headers["th"]))
    
    if not YOLO_AVAILABLE:
        error_msgs = {
            "th": "❌ ไม่สามารถโหลด YOLO ได้!",
            "en": "❌ Failed to load YOLO!",
            "zh": "❌ 无法加载 YOLO！"
        }
        st.error(error_msgs.get(lang, error_msgs["th"]))
        with st.expander("🔍 Error Info"):
            st.code(YOLO_ERROR)
        return
    
    # Load config
    yolo_config = {}
    if CONFIG_AVAILABLE:
        yolo_config = get_yolo_config()
    
    # Get default values from config
    default_conf = yolo_config.get('conf_threshold', 0.25)
    default_iou = yolo_config.get('iou_threshold', 0.45)
    default_max_det = yolo_config.get('max_det', 300)
    finetune_config = yolo_config.get('fine_tune', {})
    
    info_msgs = {
        "th": "📸 อัพโหลดภาพเพื่อตรวจจับวัตถุด้วย YOLO",
        "en": "📸 Upload image for YOLO object detection",
        "zh": "📸 上传图像进行 YOLO 目标检测"
    }
    st.info(info_msgs.get(lang, info_msgs["th"]))
    
    # Sidebar settings
    if sidebar is None:
        sidebar = st.sidebar
    
    with sidebar:
        st.divider()
        settings_labels = {
            "th": "🎯 YOLO Settings",
            "en": "🎯 YOLO Settings",
            "zh": "🎯 YOLO 设置"
        }
        st.subheader(settings_labels.get(lang, settings_labels["th"]))
        
        # Advanced Mode Toggle
        advanced_labels = {
            "th": "🔧 Advanced Mode",
            "en": "🔧 Advanced Mode",
            "zh": "🔧 高级模式"
        }
        advanced_mode = st.checkbox(
            advanced_labels.get(lang, advanced_labels["th"]),
            value=False
        )
        
        model_labels = {
            "th": "เลือกขนาด YOLO Model",
            "en": "Select YOLO Model Size",
            "zh": "选择 YOLO 模型大小"
        }
        model_options = ['yolov8n.pt', 'yolov8s.pt', 'yolov8m.pt']
        model_size = st.selectbox(
            model_labels.get(lang, model_labels["th"]),
            model_options
        )
        
        # Show model path info
        from pathlib import Path
        yolo_dir = Path(__file__).resolve().parents[3] / "pretrained" / "yolo"
        model_path = yolo_dir / model_size
        
        if model_path.exists():
            path_info = {
                "th": f"✅ พบ model ที่: {model_path.name}",
                "en": f"✅ Model found: {model_path.name}",
                "zh": f"✅ 找到模型：{model_path.name}"
            }
            st.caption(path_info.get(lang, path_info["th"]))
        else:
            path_warning = {
                "th": f"⚠️ ไม่พบ {model_size} ใน pretrained/yolo/",
                "en": f"⚠️ {model_size} not found in pretrained/yolo/",
                "zh": f"⚠️ 在 pretrained/yolo/ 中未找到 {model_size}"
            }
            st.caption(path_warning.get(lang, path_warning["th"]))
        
        conf_threshold = st.slider(
            "Confidence Threshold",
            0.1, 0.9, default_conf, 0.05
        )
        
        # Advanced parameters
        advanced_params = {}
        if advanced_mode:
            st.markdown("---")
            advanced_params['iou_threshold'] = st.slider("IOU Threshold", 0.1, 0.9, default_iou, 0.05)
            advanced_params['max_det'] = st.slider("Max Detections", 10, 1000, default_max_det)
        
        # Fine-tune section
        st.divider()
        finetune_labels = {
            "th": "🔄 Fine-tune YOLO",
            "en": "🔄 Fine-tune YOLO",
            "zh": "🔄 微调 YOLO"
        }
        st.subheader(finetune_labels.get(lang, finetune_labels["th"]))
        
        finetune_help = {
            "th": "อัพโหลด dataset ในรูปแบบ YOLO เพื่อ fine-tune model",
            "en": "Upload dataset in YOLO format to fine-tune model",
            "zh": "上传 YOLO 格式的数据集以微调模型"
        }
        st.caption(finetune_help.get(lang, finetune_help["th"]))
        
        # Load Model Section
        st.divider()
        load_model_labels = {
            "th": "📂 โหลด YOLO Model",
            "en": "📂 Load YOLO Model",
            "zh": "📂 加载 YOLO 模型"
        }
        st.subheader(load_model_labels.get(lang, load_model_labels["th"]))
        
        load_help = {
            "th": "อัปโหลดไฟล์ .pt (YOLO) เพื่อใช้งานหรือ retrain",
            "en": "Upload .pt (YOLO) file to use or retrain",
            "zh": "上传 .pt (YOLO) 文件以使用或重新训练"
        }
        st.caption(load_help.get(lang, load_help["th"]))
        
        uploaded_yolo_model = st.file_uploader(
            load_model_labels.get(lang, load_model_labels["th"]),
            type=['pt'],
            key='yolo_model_uploader',
            label_visibility="collapsed"
        )
        
        if uploaded_yolo_model is not None:
            st.session_state.loaded_yolo_model_file = uploaded_yolo_model
            load_success = {
                "th": f"✅ โหลดไฟล์ {uploaded_yolo_model.name} สำเร็จ",
                "en": f"✅ Loaded {uploaded_yolo_model.name} successfully",
                "zh": f"✅ 成功加载 {uploaded_yolo_model.name}"
            }
            st.success(load_success.get(lang, load_success["th"]))
        
        enable_finetune = st.checkbox(
            "Enable Fine-tuning" if lang == "en" else ("เปิดใช้งาน Fine-tuning" if lang == "th" else "启用微调"),
            value=False,
            key="enable_yolo_finetune"
        )
        
        if enable_finetune:
            finetune_info = {
                "th": """
                📁 **รูปแบบ Dataset:**
                - สร้างไฟล์ `data.yaml` ที่ระบุ path และ classes
                - จัดโครงสร้าง: `images/train/`, `images/val/`, `labels/train/`, `labels/val/`
                - Labels: `class_id x_center y_center width height` (normalized 0-1)
                """,
                "en": """
                📁 **Dataset Format:**
                - Create `data.yaml` file specifying paths and classes
                - Structure: `images/train/`, `images/val/`, `labels/train/`, `labels/val/`
                - Labels: `class_id x_center y_center width height` (normalized 0-1)
                """,
                "zh": """
                📁 **数据集格式:**
                - 创建 `data.yaml` 文件指定路径和类别
                - 结构: `images/train/`, `images/val/`, `labels/train/`, `labels/val/`
                - 标签: `class_id x_center y_center width height` (归一化 0-1)
                """
            }
            st.info(finetune_info.get(lang, finetune_info["th"]))
            
            yaml_upload_label = {
                "th": "อัพโหลด data.yaml",
                "en": "Upload data.yaml",
                "zh": "上传 data.yaml"
            }
            uploaded_yaml = st.file_uploader(
                yaml_upload_label.get(lang, yaml_upload_label["th"]),
                type=['yaml', 'yml'],
                key='yolo_yaml_uploader'
            )
            
            if uploaded_yaml:
                st.session_state.yolo_yaml_file = uploaded_yaml
                yaml_success = {
                    "th": f"✅ โหลด {uploaded_yaml.name} สำเร็จ",
                    "en": f"✅ Loaded {uploaded_yaml.name} successfully",
                    "zh": f"✅ 成功加载 {uploaded_yaml.name}"
                }
                st.success(yaml_success.get(lang, yaml_success["th"]))
    
    upload_labels = {
        "th": "อัพโหลดภาพ",
        "en": "Upload Image",
        "zh": "上传图像"
    }
    uploaded_file = st.file_uploader(
        upload_labels.get(lang, upload_labels["th"]),
        type=['png', 'jpg', 'jpeg']
    )
    
    if uploaded_file:
        loading_msgs = {
            "th": "📷 กำลังโหลดภาพ...",
            "en": "📷 Loading image...",
            "zh": "📷 正在加载图像..."
        }
        with st.spinner(loading_msgs.get(lang, loading_msgs["th"])):
            image = Image.open(uploaded_file)
        
        success_load = {
            "th": f"✅ โหลดภาพสำเร็จ: {uploaded_file.name}",
            "en": f"✅ Image loaded: {uploaded_file.name}",
            "zh": f"✅ 图像加载成功：{uploaded_file.name}"
        }
        st.success(success_load.get(lang, success_load["th"]))
        
        original_labels = {
            "th": "📷 ภาพต้นฉบับ",
            "en": "📷 Original Image",
            "zh": "📷 原始图像"
        }
        st.subheader(original_labels.get(lang, original_labels["th"]))
        st.image(image, caption=uploaded_file.name, use_container_width=True)
        
        detect_labels = {
            "th": "🔍 ตรวจจับวัตถุ",
            "en": "🔍 Detect Objects",
            "zh": "🔍 检测物体"
        }
        if st.button(detect_labels.get(lang, detect_labels["th"]), type="primary"):
            model_loading = {
                "th": f"🔄 กำลังโหลด {model_size}...",
                "en": f"🔄 Loading {model_size}...",
                "zh": f"🔄 正在加载 {model_size}..."
            }
            with st.spinner(model_loading.get(lang, model_loading["th"])):
                try:
                    from pathlib import Path
                    
                    # Try to load from local directory first
                    yolo_dir = Path(__file__).resolve().parents[3] / "pretrained" / "yolo"
                    local_model_path = yolo_dir / model_size
                    
                    if local_model_path.exists():
                        model = YOLO(str(local_model_path))
                        local_success = {
                            "th": f"✅ โหลด model จาก local: {model_size}",
                            "en": f"✅ Loaded model from local: {model_size}",
                            "zh": f"✅ 从本地加载模型：{model_size}"
                        }
                        st.info(local_success.get(lang, local_success["th"]))
                    else:
                        # Fallback to downloading
                        model = YOLO(model_size)
                        download_info = {
                            "th": f"⚠️ ดาวน์โหลด {model_size} จาก internet",
                            "en": f"⚠️ Downloading {model_size} from internet",
                            "zh": f"⚠️ 从互联网下载 {model_size}"
                        }
                        st.warning(download_info.get(lang, download_info["th"]))
                        
                except Exception as e:
                    error_load = {
                        "th": f"❌ ไม่สามารถโหลดโมเดลได้: {e}",
                        "en": f"❌ Failed to load model: {e}",
                        "zh": f"❌ 无法加载模型：{e}"
                    }
                    st.error(error_load.get(lang, error_load["th"]))
                    return
            
            detecting_msgs = {
                "th": "🎯 กำลังตรวจจับวัตถุ...",
                "en": "🎯 Detecting objects...",
                "zh": "🎯 正在检测物体..."
            }
            with st.spinner(detecting_msgs.get(lang, detecting_msgs["th"])):
                try:
                    result = detect_objects_yolo(model, image, conf_threshold, advanced_params if advanced_mode else {})
                    
                    complete_msgs = {
                        "th": "✅ ตรวจจับเสร็จสิ้น!",
                        "en": "✅ Detection complete!",
                        "zh": "✅ 检测完成！"
                    }
                    st.success(complete_msgs.get(lang, complete_msgs["th"]))
                    
                    display_detection_results(result, uploaded_file, lang)
                    
                    st.session_state.trained_model = model
                    st.session_state.model_info = {
                        'type': 'object_detection',
                        'model_name': model_size,
                        'conf_threshold': conf_threshold
                    }
                    
                    # Download model button
                    _display_download_yolo_model(model, model_size, lang)
                    
                except Exception as e:
                    error_detect = {
                        "th": f"❌ เกิดข้อผิดพลาดในการตรวจจับ: {e}",
                        "en": f"❌ Detection error: {e}",
                        "zh": f"❌ 检测错误：{e}"
                    }
                    st.error(error_detect.get(lang, error_detect["th"]))
    
    # Retrain section for loaded model
    if 'loaded_yolo_model_file' in st.session_state and st.session_state.loaded_yolo_model_file is not None:
        st.divider()
        retrain_header = {
            "th": "🔄 Retrain YOLO Model",
            "en": "🔄 Retrain YOLO Model",
            "zh": "🔄 重新训练 YOLO 模型"
        }
        st.subheader(retrain_header.get(lang, retrain_header["th"]))
        
        retrain_info = {
            "th": "ฝึกต่อจาก weights เดิมด้วย dataset ใหม่ (ต้องมี data.yaml)",
            "en": "Continue training from existing weights with new dataset (requires data.yaml)",
            "zh": "使用新数据集从现有权重继续训练（需要 data.yaml）"
        }
        st.info(retrain_info.get(lang, retrain_info["th"]))
        
        # Upload data.yaml for retrain
        yaml_retrain_label = {
            "th": "อัพโหลด data.yaml สำหรับ Retrain",
            "en": "Upload data.yaml for Retrain",
            "zh": "上传用于重新训练的 data.yaml"
        }
        uploaded_yaml_retrain = st.file_uploader(
            yaml_retrain_label.get(lang, yaml_retrain_label["th"]),
            type=['yaml', 'yml'],
            key='yolo_yaml_retrain_uploader'
        )
        
        if uploaded_yaml_retrain:
            col_ep, col_bs = st.columns(2)
            with col_ep:
                retrain_epochs = st.slider("Additional Epochs", 10, 100, 20, key="yolo_retrain_epochs")
            with col_bs:
                retrain_batch = st.selectbox("Batch Size", [8, 16, 32], index=1, key="yolo_retrain_batch")
            
            retrain_lr = st.slider("Learning Rate", 0.0001, 0.01, 0.001, step=0.0001, format="%.4f", key="yolo_retrain_lr")
            
            retrain_btn = {
                "th": "🔄 เริ่ม Retrain",
                "en": "🔄 Start Retrain",
                "zh": "🔄 开始重新训练"
            }
            if st.button(retrain_btn.get(lang, retrain_btn["th"]), type="secondary", key="yolo_retrain_btn"):
                retrain_msgs = {
                    "th": "กำลัง retrain model...",
                    "en": "Retraining model...",
                    "zh": "正在重新训练模型..."
                }
                with st.spinner(retrain_msgs.get(lang, retrain_msgs["th"])):
                    result = retrain_yolo_model(
                        st.session_state.loaded_yolo_model_file,
                        uploaded_yaml_retrain,
                        retrain_epochs,
                        retrain_batch,
                        retrain_lr,
                        lang
                    )
                    if result:
                        retrain_success = {
                            "th": "✅ Retrain สำเร็จ!",
                            "en": "✅ Retrain complete!",
                            "zh": "✅ 重新训练完成！"
                        }
                        st.success(retrain_success.get(lang, retrain_success["th"]))
                        display_finetune_results(result, lang)
                        _display_download_yolo_model(result['model'], "retrained_model", lang)
    
    # Fine-tune section in main area
    if 'yolo_yaml_file' in st.session_state and st.session_state.yolo_yaml_file is not None and enable_finetune:
        st.divider()
        finetune_header = {
            "th": "🔄 Fine-tune YOLO Model",
            "en": "🔄 Fine-tune YOLO Model",
            "zh": "🔄 微调 YOLO 模型"
        }
        st.subheader(finetune_header.get(lang, finetune_header["th"]))
        
        col_ep, col_bs = st.columns(2)
        with col_ep:
            default_epochs = finetune_config.get('epochs', 50)
            finetune_epochs = st.slider("Epochs", 10, 100, default_epochs, key="yolo_finetune_epochs")
        with col_bs:
            default_batch = finetune_config.get('batch_size', 16)
            batch_options = [8, 16, 32]
            default_batch_idx = batch_options.index(default_batch) if default_batch in batch_options else 1
            finetune_batch = st.selectbox("Batch Size", batch_options, index=default_batch_idx, key="yolo_finetune_batch")
        
        default_lr = finetune_config.get('learning_rate', 0.001)
        finetune_lr = st.slider("Learning Rate", 0.0001, 0.01, default_lr, step=0.0001, format="%.4f", key="yolo_finetune_lr")
        
        finetune_btn = {
            "th": "🚀 เริ่ม Fine-tune",
            "en": "🚀 Start Fine-tuning",
            "zh": "🚀 开始微调"
        }
        if st.button(finetune_btn.get(lang, finetune_btn["th"]), type="primary", key="yolo_finetune_btn"):
            finetune_msgs = {
                "th": "กำลัง fine-tune model...",
                "en": "Fine-tuning model...",
                "zh": "正在微调模型..."
            }
            with st.spinner(finetune_msgs.get(lang, finetune_msgs["th"])):
                result = finetune_yolo_model(
                    model_size,
                    st.session_state.yolo_yaml_file,
                    finetune_epochs,
                    finetune_batch,
                    finetune_lr,
                    lang
                )
                if result:
                    finetune_success = {
                        "th": "✅ Fine-tune สำเร็จ!",
                        "en": "✅ Fine-tuning complete!",
                        "zh": "✅ 微调完成！"
                    }
                    st.success(finetune_success.get(lang, finetune_success["th"]))
                    display_finetune_results(result, lang)
    
    # Guide section
    guide_title = {
        "th": "📚 คู่มือ YOLO Object Detection",
        "en": "📚 YOLO Object Detection Guide",
        "zh": "📚 YOLO 目标检测指南"
    }
    with st.expander(guide_title.get(lang, guide_title["th"])):
        if lang == "th":
            st.markdown("""
            ### 🎯 YOLO Models
            
            | Model | ขนาด | ความเร็ว | ความแม่นยำ | แนะนำสำหรับ |
            |---|---|---|---|---|
            | **YOLOv8n** | 6.3 MB | ⚡⚡⚡ | ⭐⭐⭐ | **เร็วที่สุด**, Edge devices, Real-time |
            | **YOLOv8s** | 22.5 MB | ⚡⚡ | ⭐⭐⭐⭐ | **สมดุล**, General purpose |
            | **YOLOv8m** | 52.0 MB | ⚡ | ⭐⭐⭐⭐⭐ | **แม่นยำสูง**, Server deployment |
            
            ### 🔄 Fine-tuning
            
            **เมื่อไหร่ควร Fine-tune:**
            - ต้องการตรวจจับวัตถุที่ไม่อยู่ใน COCO dataset
            - ต้องการเพิ่มความแม่นยำสำหรับ domain เฉพาะ
            - มี custom dataset ของตัวเอง
            
            **รูปแบบ data.yaml:**
            ```yaml
            path: /path/to/dataset
            train: images/train
            val: images/val
            names:
              0: class1
              1: class2
            ```
            """)
        elif lang == "en":
            st.markdown("""
            ### 🎯 YOLO Models
            
            | Model | Size | Speed | Accuracy | Recommended For |
            |---|---|---|---|---|
            | **YOLOv8n** | 6.3 MB | ⚡⚡⚡ | ⭐⭐⭐ | **Fastest**, Edge devices, Real-time |
            | **YOLOv8s** | 22.5 MB | ⚡⚡ | ⭐⭐⭐⭐ | **Balanced**, General purpose |
            | **YOLOv8m** | 52.0 MB | ⚡ | ⭐⭐⭐⭐⭐ | **High accuracy**, Server deployment |
            
            ### 🔄 Fine-tuning
            
            **When to Fine-tune:**
            - Need to detect objects not in COCO dataset
            - Want to improve accuracy for specific domain
            - Have your own custom dataset
            
            **data.yaml format:**
            ```yaml
            path: /path/to/dataset
            train: images/train
            val: images/val
            names:
              0: class1
              1: class2
            ```
            """)
        else:
            st.markdown("""
            ### 🎯 YOLO 模型
            
            | 模型 | 大小 | 速度 | 准确度 | 推荐用于 |
            |---|---|---|---|---|
            | **YOLOv8n** | 6.3 MB | ⚡⚡⚡ | ⭐⭐⭐ | **最快**, 边缘设备, 实时 |
            | **YOLOv8s** | 22.5 MB | ⚡⚡ | ⭐⭐⭐⭐ | **平衡**, 通用 |
            | **YOLOv8m** | 52.0 MB | ⚡ | ⭐⭐⭐⭐⭐ | **高准确度**, 服务器部署 |
            
            ### 🔄 微调
            
            **何时微调:**
            - 需要检测不在 COCO 数据集中的物体
            - 想要提高特定领域的准确度
            - 有自己的自定义数据集
            
            **data.yaml 格式:**
            ```yaml
            path: /path/to/dataset
            train: images/train
            val: images/val
            names:
              0: class1
              1: class2
            ```
            """)


def finetune_yolo_model(base_model, yaml_file, epochs, batch_size, learning_rate, lang="th"):
    """Fine-tune YOLO model with custom dataset"""
    try:
        import tempfile
        import os
        import yaml
        from pathlib import Path
        
        # Save yaml file temporarily
        yaml_file.seek(0)
        yaml_content = yaml_file.read().decode('utf-8')
        
        # Parse yaml to validate
        try:
            data_config = yaml.safe_load(yaml_content)
        except Exception as e:
            yaml_error = {
                "th": f"❌ ไฟล์ YAML ไม่ถูกต้อง: {e}",
                "en": f"❌ Invalid YAML file: {e}",
                "zh": f"❌ YAML 文件无效：{e}"
            }
            st.error(yaml_error.get(lang, yaml_error["th"]))
            return None
        
        # Validate required fields
        required_fields = ['path', 'train', 'val', 'names']
        missing_fields = [f for f in required_fields if f not in data_config]
        if missing_fields:
            missing_error = {
                "th": f"❌ ขาด fields ที่จำเป็น: {', '.join(missing_fields)}",
                "en": f"❌ Missing required fields: {', '.join(missing_fields)}",
                "zh": f"❌ 缺少必需字段：{', '.join(missing_fields)}"
            }
            st.error(missing_error.get(lang, missing_error["th"]))
            return None
        
        # Save yaml to temp file
        with tempfile.NamedTemporaryFile(mode='w', delete=False, suffix='.yaml') as tmp:
            tmp.write(yaml_content)
            yaml_path = tmp.name
        
        # Load base model from local directory first
        yolo_dir = Path(__file__).resolve().parents[3] / "pretrained" / "yolo"
        local_model_path = yolo_dir / base_model
        
        if local_model_path.exists():
            model = YOLO(str(local_model_path))
        else:
            model = YOLO(base_model)
        
        # Show training info
        training_info = {
            "th": f"📊 เริ่ม Fine-tune: {len(data_config['names'])} classes, {epochs} epochs",
            "en": f"📊 Starting Fine-tune: {len(data_config['names'])} classes, {epochs} epochs",
            "zh": f"📊 开始微调：{len(data_config['names'])} 个类别，{epochs} 轮"
        }
        st.info(training_info.get(lang, training_info["th"]))
        
        # Progress tracking
        progress_bar = st.progress(0)
        status_text = st.empty()
        
        # Train model
        try:
            results = model.train(
                data=yaml_path,
                epochs=epochs,
                batch=batch_size,
                lr0=learning_rate,
                verbose=False,
                exist_ok=True
            )
            
            progress_bar.progress(1.0)
            status_text.text("Training complete!")
            
            # Clean up
            os.unlink(yaml_path)
            
            # Store model
            st.session_state.trained_model = model
            st.session_state.model_info = {
                'type': 'object_detection_finetuned',
                'model_name': f'{base_model}_finetuned',
                'epochs': epochs,
                'classes': data_config['names']
            }
            
            return {
                'model': model,
                'results': results,
                'classes': data_config['names'],
                'epochs': epochs
            }
            
        except Exception as e:
            os.unlink(yaml_path)
            raise e
        
    except Exception as e:
        from utils.error_handler import display_training_error
        display_training_error(e, lang)
        return None


def display_finetune_results(result, lang="th"):
    """Display fine-tuning results"""
    results_header = {
        "th": "📈 ผลลัพธ์ Fine-tuning",
        "en": "📈 Fine-tuning Results",
        "zh": "📈 微调结果"
    }
    st.subheader(results_header.get(lang, results_header["th"]))
    
    col1, col2, col3 = st.columns(3)
    
    with col1:
        epochs_label = {
            "th": "Epochs ที่ฝึก",
            "en": "Epochs Trained",
            "zh": "训练轮数"
        }
        st.metric(epochs_label.get(lang, epochs_label["th"]), result['epochs'])
    
    with col2:
        classes_label = {
            "th": "จำนวน Classes",
            "en": "Number of Classes",
            "zh": "类别数量"
        }
        st.metric(classes_label.get(lang, classes_label["th"]), len(result['classes']))
    
    with col3:
        status_label = {
            "th": "สถานะ",
            "en": "Status",
            "zh": "状态"
        }
        st.metric(status_label.get(lang, status_label["th"]), "✅ Complete")
    
    # Show classes
    classes_header = {
        "th": "📋 Classes ที่ฝึก",
        "en": "📋 Trained Classes",
        "zh": "📋 训练的类别"
    }
    st.markdown(f"**{classes_header.get(lang, classes_header['th'])}**")
    
    if isinstance(result['classes'], dict):
        classes_list = list(result['classes'].values())
    else:
        classes_list = result['classes']
    
    st.write(", ".join(str(c) for c in classes_list))
    
    # Download fine-tuned model
    download_header = {
        "th": "💾 ดาวน์โหลด Model",
        "en": "💾 Download Model",
        "zh": "💾 下载模型"
    }
    st.subheader(download_header.get(lang, download_header["th"]))
    
    download_info = {
        "th": "💡 Model ที่ fine-tune แล้วจะถูกบันทึกใน `runs/detect/train/weights/best.pt`",
        "en": "💡 Fine-tuned model is saved at `runs/detect/train/weights/best.pt`",
        "zh": "💡 微调后的模型保存在 `runs/detect/train/weights/best.pt`"
    }
    st.info(download_info.get(lang, download_info["th"]))


def _display_download_yolo_model(model, model_name, lang="th"):
    """Display download button for YOLO model"""
    download_header = {
        "th": "💾 ดาวน์โหลด YOLO Model",
        "en": "💾 Download YOLO Model",
        "zh": "💾 下载 YOLO 模型"
    }
    st.subheader(download_header.get(lang, download_header["th"]))
    
    try:
        import tempfile
        import os
        
        # Save model to temporary file
        with tempfile.NamedTemporaryFile(delete=False, suffix='.pt') as tmp:
            model.save(tmp.name)
            tmp_path = tmp.name
        
        # Read file for download
        with open(tmp_path, 'rb') as f:
            model_bytes = f.read()
        
        # Clean up temp file
        os.unlink(tmp_path)
        
        download_label = {
            "th": f"📥 ดาวน์โหลด {model_name}",
            "en": f"📥 Download {model_name}",
            "zh": f"📥 下载 {model_name}"
        }
        
        st.download_button(
            label=download_label.get(lang, download_label["th"]),
            data=model_bytes,
            file_name=f"{model_name.replace('.pt', '')}_trained.pt",
            mime="application/octet-stream",
            use_container_width=True
        )
        
        info_msg = {
            "th": "💡 บันทึก model แล้วสามารถนำไปใช้งานหรือ retrain ต่อได้",
            "en": "💡 Saved model can be used or retrained later",
            "zh": "💡 保存的模型可以使用或稍后重新训练"
        }
        st.info(info_msg.get(lang, info_msg["th"]))
        
    except Exception as e:
        error_msg = {
            "th": f"❌ ไม่สามารถบันทึก model: {e}",
            "en": f"❌ Failed to save model: {e}",
            "zh": f"❌ 无法保存模型：{e}"
        }
        st.error(error_msg.get(lang, error_msg["th"]))


def retrain_yolo_model(uploaded_model_file, yaml_file, epochs, batch_size, learning_rate, lang="th"):
    """Retrain/Continue training YOLO model"""
    try:
        import tempfile
        import os
        import yaml as yaml_lib
        from pathlib import Path
        
        # Save uploaded model to temp file
        with tempfile.NamedTemporaryFile(delete=False, suffix='.pt') as tmp_model:
            tmp_model.write(uploaded_model_file.read())
            model_path = tmp_model.name
        
        # Load model
        model = YOLO(model_path)
        
        # Save yaml file temporarily
        yaml_file.seek(0)
        yaml_content = yaml_file.read().decode('utf-8')
        
        # Parse yaml to validate
        try:
            data_config = yaml_lib.safe_load(yaml_content)
        except Exception as e:
            os.unlink(model_path)
            yaml_error = {
                "th": f"❌ ไฟล์ YAML ไม่ถูกต้อง: {e}",
                "en": f"❌ Invalid YAML file: {e}",
                "zh": f"❌ YAML 文件无效：{e}"
            }
            st.error(yaml_error.get(lang, yaml_error["th"]))
            return None
        
        # Validate required fields
        required_fields = ['path', 'train', 'val', 'names']
        missing_fields = [f for f in required_fields if f not in data_config]
        if missing_fields:
            os.unlink(model_path)
            missing_error = {
                "th": f"❌ ขาด fields ที่จำเป็น: {', '.join(missing_fields)}",
                "en": f"❌ Missing required fields: {', '.join(missing_fields)}",
                "zh": f"❌ 缺少必需字段：{', '.join(missing_fields)}"
            }
            st.error(missing_error.get(lang, missing_error["th"]))
            return None
        
        # Save yaml to temp file
        with tempfile.NamedTemporaryFile(mode='w', delete=False, suffix='.yaml') as tmp_yaml:
            tmp_yaml.write(yaml_content)
            yaml_path = tmp_yaml.name
        
        # Show training info
        training_info = {
            "th": f"📊 เริ่ม Retrain: {len(data_config['names'])} classes, {epochs} epochs",
            "en": f"📊 Starting Retrain: {len(data_config['names'])} classes, {epochs} epochs",
            "zh": f"📊 开始重新训练：{len(data_config['names'])} 个类别，{epochs} 轮"
        }
        st.info(training_info.get(lang, training_info["th"]))
        
        # Progress tracking
        progress_bar = st.progress(0)
        status_text = st.empty()
        
        # Train model (continue training)
        try:
            results = model.train(
                data=yaml_path,
                epochs=epochs,
                batch=batch_size,
                lr0=learning_rate,
                verbose=False,
                exist_ok=True,
                resume=False  # Start fresh with new data
            )
            
            progress_bar.progress(1.0)
            status_text.text("Retrain complete!")
            
            # Clean up
            os.unlink(model_path)
            os.unlink(yaml_path)
            
            # Store model
            st.session_state.trained_model = model
            st.session_state.model_info = {
                'type': 'object_detection_retrained',
                'model_name': uploaded_model_file.name,
                'epochs': epochs,
                'classes': data_config['names']
            }
            
            return {
                'model': model,
                'results': results,
                'classes': data_config['names'],
                'epochs': epochs
            }
            
        except Exception as e:
            os.unlink(model_path)
            os.unlink(yaml_path)
            raise e
        
    except Exception as e:
        from utils.error_handler import display_training_error
        display_training_error(e, lang)
        return None
