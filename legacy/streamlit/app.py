"""
AI Model Training Platform - Main Application
แยก modules ออกเป็นไฟล์ต่างหากเพื่อความเป็นระเบียบ
Multi-language support: Thai, English, Chinese
"""

import os
import warnings

# Suppress TensorFlow warnings
os.environ['TF_CPP_MIN_LOG_LEVEL'] = '2'  # 0=all, 1=info, 2=warning, 3=error
os.environ['TF_ENABLE_ONEDNN_OPTS'] = '0'  # Disable oneDNN custom operations
warnings.filterwarnings('ignore', category=DeprecationWarning)
warnings.filterwarnings('ignore', category=FutureWarning)

import streamlit as st

st.set_page_config(page_title="AI Model Trainer", layout="wide", page_icon="🤖")

# Initialize session state for language
if 'language' not in st.session_state:
    st.session_state.language = 'th'  # Default to Thai

# Import language utilities
from utils.languages import get_text, get_language_options, DATA_TYPE_HELP, PROBLEM_TYPE_HELP

# Import resource monitor
try:
    from utils.resource_monitor import display_resource_sidebar, display_resource_monitor
    RESOURCE_MONITOR_AVAILABLE = True
except ImportError:
    RESOURCE_MONITOR_AVAILABLE = False

# Import config loader
try:
    from utils.config_loader import display_config_editor, get_config, reload_config
    CONFIG_LOADER_AVAILABLE = True
except ImportError:
    CONFIG_LOADER_AVAILABLE = False

# Get current language
lang = st.session_state.language

# Show loading indicator while importing modules
with st.spinner(get_text(lang, "loading_system")):
    from model_guide import QUICK_START_GUIDE, DECISION_TREE, get_guide

# Initialize session state
if 'trained_model' not in st.session_state:
    st.session_state.trained_model = None
if 'model_info' not in st.session_state:
    st.session_state.model_info = {}


def main():
    lang = st.session_state.language
    
    # Sidebar (moved to top)
    with st.sidebar:
        st.title(get_text(lang, "app_title"))
        st.markdown(get_text(lang, "app_subtitle"))
        st.divider()
        
        # Language selector
        st.subheader(get_text(lang, "language"))
        language_options = get_language_options()
        selected_lang = st.selectbox(
            "",
            options=list(language_options.keys()),
            format_func=lambda x: language_options[x],
            index=list(language_options.keys()).index(st.session_state.language),
            key="lang_selector",
            label_visibility="collapsed"
        )
        
        # Update language if changed
        if selected_lang != st.session_state.language:
            st.session_state.language = selected_lang
            st.rerun()
        
        st.divider()
        st.header(get_text(lang, "settings"))
        
        # Data type options based on language
        data_type_options = {
            "th": [
                "ตัวเลข (Tabular)", 
                "ข้อความ (Text)", 
                "ภาพ (Image)", 
                "เสียง (Audio/Sound)",
                "สัญญาณ (Signal)",
                "Object Detection (YOLO)"
            ],
            "en": [
                "Tabular Data",
                "Text Data",
                "Image Data",
                "Audio/Sound Data",
                "Signal Data",
                "Object Detection (YOLO)"
            ],
            "zh": [
                "表格数据",
                "文本数据",
                "图像数据",
                "音频数据",
                "信号数据",
                "目标检测 (YOLO)"
            ]
        }
        
        # Problem type options based on language
        problem_type_options = {
            "th": ["Classification (จำแนกประเภท)", "Regression (ทำนายค่า)", "Recognition (รู้จำ/ตรวจจับ)"],
            "en": ["Classification", "Regression", "Recognition"],
            "zh": ["分类", "回归", "识别"]
        }
        
        data_type = st.selectbox(
            get_text(lang, "data_type"),
            data_type_options[lang],
            help=DATA_TYPE_HELP[lang]
        )
        
        problem_type = st.selectbox(
            get_text(lang, "problem_type"),
            problem_type_options[lang],
            help=PROBLEM_TYPE_HELP[lang]
        )
        
        # Pass sidebar to modules for their settings
        sidebar_placeholder = st.container()
        
        # Resource monitor in sidebar
        if RESOURCE_MONITOR_AVAILABLE:
            display_resource_sidebar(lang)
    
    # Guide section in main area (tabs)
    tab_labels = [
        get_text(lang, "tab_home"),
        get_text(lang, "tab_guide"),
        get_text(lang, "tab_decision"),
        "📊 Server Status" if lang == "en" else ("📊 สถานะ Server" if lang == "th" else "📊 服务器状态"),
        "⚙️ Config" if lang == "en" else ("⚙️ ตั้งค่า" if lang == "th" else "⚙️ 配置")
    ]
    tab1, tab2, tab3, tab4, tab5 = st.tabs(tab_labels)
    
    with tab2:
        st.markdown(get_guide(lang, "quick_start"))
    
    with tab3:
        st.markdown(get_guide(lang, "decision_tree"))
    
    with tab4:
        # Server status tab
        if RESOURCE_MONITOR_AVAILABLE:
            display_resource_monitor(lang)
        else:
            install_msg = {
                "th": "⚠️ ติดตั้ง psutil และ gputil เพื่อดูสถานะ server: `pip install psutil gputil`",
                "en": "⚠️ Install psutil and gputil to view server status: `pip install psutil gputil`",
                "zh": "⚠️ 安装 psutil 和 gputil 以查看服务器状态：`pip install psutil gputil`"
            }
            st.warning(install_msg.get(lang, install_msg["th"]))
    
    with tab5:
        # Config tab
        config_header = {
            "th": "⚙️ การตั้งค่า Model Configuration",
            "en": "⚙️ Model Configuration Settings",
            "zh": "⚙️ 模型配置设置"
        }
        st.header(config_header.get(lang, config_header["th"]))
        
        if CONFIG_LOADER_AVAILABLE:
            config_info = {
                "th": "📝 ตั้งค่า default parameters สำหรับ models ต่างๆ การเปลี่ยนแปลงจะมีผลกับการฝึก model ครั้งถัดไป",
                "en": "📝 Configure default parameters for various models. Changes will take effect on the next training session.",
                "zh": "📝 配置各种模型的默认参数。更改将在下次训练时生效。"
            }
            st.info(config_info.get(lang, config_info["th"]))
            
            # Display config editor with form interface
            display_config_editor(lang)
            
        else:
            config_not_available = {
                "th": "⚠️ Config loader ไม่พร้อมใช้งาน กรุณาตรวจสอบไฟล์ `utils/config_loader.py`",
                "en": "⚠️ Config loader not available. Please check `utils/config_loader.py`",
                "zh": "⚠️ 配置加载器不可用。请检查 `utils/config_loader.py`"
            }
            st.warning(config_not_available.get(lang, config_not_available["th"]))
    
    with tab1:
        # Map display names to internal names
        data_type_map = {
            # Thai
            "ตัวเลข (Tabular)": "tabular",
            "ข้อความ (Text)": "text",
            "ภาพ (Image)": "image",
            "เสียง (Audio/Sound)": "audio",
            "สัญญาณ (Signal)": "signal",
            "Object Detection (YOLO)": "object_detection",
            # English
            "Tabular Data": "tabular",
            "Text Data": "text",
            "Image Data": "image",
            "Audio/Sound Data": "audio",
            "Signal Data": "signal",
            # Chinese
            "表格数据": "tabular",
            "文本数据": "text",
            "图像数据": "image",
            "音频数据": "audio",
            "信号数据": "signal",
            "目标检测 (YOLO)": "object_detection"
        }
        
        data_type_internal = data_type_map.get(data_type, "tabular")
        
        # Main content - เรียกใช้ modules with sidebar and loading indicators
        module_name = data_type.split("(")[0].strip() if "(" in data_type else data_type
        with st.spinner(get_text(lang, "loading_module").format(module_name)):
            if data_type_internal == "tabular":
                from modules.tabular_model import handle_tabular_data
                handle_tabular_data(problem_type, sidebar_placeholder, lang)
            elif data_type_internal == "text":
                from modules.text_model import handle_text_data
                handle_text_data(problem_type, sidebar_placeholder, lang)
            elif data_type_internal == "image":
                from modules.image_model import handle_image_data
                handle_image_data(problem_type, sidebar_placeholder, lang)
            elif data_type_internal == "audio":
                from modules.audio_model import handle_audio_data
                handle_audio_data(problem_type, sidebar_placeholder, lang)
            elif data_type_internal == "signal":
                from modules.signal_model import handle_signal_data
                handle_signal_data(problem_type, sidebar_placeholder, lang)
            else:  # Object Detection
                from modules.object_detection import handle_object_detection
                handle_object_detection(problem_type, sidebar_placeholder, lang)


if __name__ == "__main__":
    main()
