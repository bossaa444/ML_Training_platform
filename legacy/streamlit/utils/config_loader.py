"""
Config Loader Module
โหลดและจัดการ configuration จากไฟล์ YAML
"""

import os
import yaml
import streamlit as st
from pathlib import Path


# Default config path
CONFIG_DIR = Path(__file__).parent.parent / "config"
DEFAULT_CONFIG_FILE = CONFIG_DIR / "models_config.yaml"


def load_config(config_path=None):
    """Load configuration from YAML file"""
    if config_path is None:
        config_path = DEFAULT_CONFIG_FILE
    
    try:
        with open(config_path, 'r', encoding='utf-8') as f:
            config = yaml.safe_load(f)
        return config
    except FileNotFoundError:
        st.warning(f"Config file not found: {config_path}")
        return {}
    except yaml.YAMLError as e:
        st.error(f"Error parsing config file: {e}")
        return {}


def get_config(section=None, subsection=None, key=None):
    """Get configuration value with optional section/subsection/key"""
    # Cache config in session state
    if 'app_config' not in st.session_state:
        st.session_state.app_config = load_config()
    
    config = st.session_state.app_config
    
    if section is None:
        return config
    
    if section not in config:
        return {}
    
    result = config[section]
    
    if subsection is not None:
        if subsection not in result:
            return {}
        result = result[subsection]
    
    if key is not None:
        return result.get(key, None)
    
    return result


def get_tabular_config(model_type=None, problem_type="classification"):
    """Get tabular model configuration"""
    config = get_config("tabular")
    
    if not config:
        return get_default_tabular_config()
    
    result = {**config.get("default", {})}
    
    if problem_type.lower() in ["classification", "จำแนกประเภท", "分类"]:
        models_config = config.get("classification", {})
    else:
        models_config = config.get("regression", {})
    
    if model_type:
        model_key = model_type.lower().replace(" ", "_").replace("(", "").replace(")", "")
        if model_key in models_config:
            result.update(models_config[model_key])
    
    return result


def get_image_config(model_type=None):
    """Get image model configuration"""
    config = get_config("image")
    
    if not config:
        return get_default_image_config()
    
    result = {**config.get("default", {})}
    
    if model_type:
        model_key = model_type.lower().replace(" ", "_")
        models_config = config.get("models", {})
        if model_key in models_config:
            result.update(models_config[model_key])
    
    return result


def get_text_config(model_type=None):
    """Get text model configuration"""
    config = get_config("text")
    
    if not config:
        return get_default_text_config()
    
    result = {**config.get("default", {})}
    result["tfidf"] = config.get("tfidf", {})
    
    if model_type:
        model_key = model_type.lower().replace(" ", "_")
        models_config = config.get("models", {})
        if model_key in models_config:
            result.update(models_config[model_key])
    
    return result


def get_audio_config():
    """Get audio model configuration"""
    config = get_config("audio")
    
    if not config:
        return get_default_audio_config()
    
    return config


def get_signal_config():
    """Get signal model configuration"""
    config = get_config("signal")
    
    if not config:
        return get_default_signal_config()
    
    return config


def get_yolo_config(model_size=None):
    """Get YOLO/Object Detection configuration"""
    config = get_config("object_detection")
    
    if not config:
        return get_default_yolo_config()
    
    result = {**config.get("default", {})}
    result["fine_tune"] = config.get("fine_tune", {})
    
    if model_size:
        model_key = model_size.lower().replace(".pt", "")
        models_config = config.get("models", {})
        if model_key in models_config:
            result["model_info"] = models_config[model_key]
    
    return result


def get_training_config():
    """Get general training configuration"""
    return get_config("training") or {}


def get_ui_config():
    """Get UI configuration"""
    return get_config("ui") or {}


# ===== DEFAULT CONFIGS (fallback) =====

def get_default_tabular_config():
    """Default tabular config if YAML not found"""
    return {
        "test_size": 0.2,
        "random_state": 42,
        "validation_split": 0.2
    }


def get_default_image_config():
    """Default image config if YAML not found"""
    return {
        "img_size": [224, 224],
        "test_size": 0.2,
        "validation_split": 0.2,
        "batch_size": 32,
        "epochs": 10,
        "learning_rate": 0.001
    }


def get_default_text_config():
    """Default text config if YAML not found"""
    return {
        "test_size": 0.2,
        "max_features": 5000,
        "tfidf": {
            "ngram_range": [1, 2],
            "min_df": 1,
            "max_df": 1.0
        }
    }


def get_default_audio_config():
    """Default audio config if YAML not found"""
    return {
        "default": {
            "sample_rate": 22050,
            "test_size": 0.2
        },
        "features": {
            "mfcc": {"n_mfcc": 13, "enabled": True},
            "spectral": {"enabled": True},
            "chroma": {"enabled": True},
            "zcr": {"enabled": True}
        }
    }


def get_default_signal_config():
    """Default signal config if YAML not found"""
    return {
        "default": {
            "test_size": 0.2
        }
    }


def get_default_yolo_config():
    """Default YOLO config if YAML not found"""
    return {
        "conf_threshold": 0.25,
        "iou_threshold": 0.45,
        "max_det": 300,
        "fine_tune": {
            "epochs": 50,
            "batch_size": 16,
            "learning_rate": 0.001
        }
    }


def reload_config():
    """Reload configuration from file"""
    if 'app_config' in st.session_state:
        del st.session_state.app_config
    return load_config()


def save_config(config, config_path=None):
    """Save configuration to YAML file"""
    if config_path is None:
        config_path = DEFAULT_CONFIG_FILE
    
    try:
        # Ensure directory exists
        os.makedirs(os.path.dirname(config_path), exist_ok=True)
        
        with open(config_path, 'w', encoding='utf-8') as f:
            yaml.dump(config, f, default_flow_style=False, allow_unicode=True, sort_keys=False)
        
        # Update session state
        st.session_state.app_config = config
        return True
    except Exception as e:
        st.error(f"Error saving config: {e}")
        return False


def display_config_editor(lang="th"):
    """Display config editor in Streamlit with form interface"""
    config = get_config()
    
    # Create tabs for different model types
    tab_labels = {
        "th": ["📊 Tabular", "🖼️ Image", "📝 Text", "🎵 Audio", "📡 Signal", "🎯 YOLO", "📄 YAML"],
        "en": ["📊 Tabular", "🖼️ Image", "📝 Text", "🎵 Audio", "📡 Signal", "🎯 YOLO", "📄 YAML"],
        "zh": ["📊 表格", "🖼️ 图像", "📝 文本", "🎵 音频", "📡 信号", "🎯 YOLO", "📄 YAML"]
    }
    
    tabs = st.tabs(tab_labels.get(lang, tab_labels["th"]))
    
    # Tab 1: Tabular Config
    with tabs[0]:
        _display_tabular_config_form(config, lang)
    
    # Tab 2: Image Config
    with tabs[1]:
        _display_image_config_form(config, lang)
    
    # Tab 3: Text Config
    with tabs[2]:
        _display_text_config_form(config, lang)
    
    # Tab 4: Audio Config
    with tabs[3]:
        _display_audio_config_form(config, lang)
    
    # Tab 5: Signal Config
    with tabs[4]:
        _display_signal_config_form(config, lang)
    
    # Tab 6: YOLO Config
    with tabs[5]:
        _display_yolo_config_form(config, lang)
    
    # Tab 7: Advanced YAML Editor
    with tabs[6]:
        _display_yaml_editor(config, lang)


def _display_tabular_config_form(config, lang="th"):
    """Display tabular config form"""
    st.markdown("### 📊 Tabular Models Configuration")
    
    tabular_config = config.get('tabular', {})
    default_config = tabular_config.get('default', {})
    
    with st.form("tabular_config_form"):
        st.markdown("**Default Settings**")
        col1, col2, col3 = st.columns(3)
        
        with col1:
            test_size = st.slider("Test Size", 0.1, 0.5, default_config.get('test_size', 0.2), 0.05)
        with col2:
            random_state = st.number_input("Random State", 0, 100, default_config.get('random_state', 42))
        with col3:
            validation_split = st.slider("Validation Split", 0.1, 0.3, default_config.get('validation_split', 0.2), 0.05)
        
        st.markdown("---")
        st.markdown("**Neural Network Settings**")
        nn_config = tabular_config.get('classification', {}).get('neural_network', {})
        
        col1, col2 = st.columns(2)
        with col1:
            nn_epochs = st.number_input("Epochs", 10, 500, nn_config.get('epochs', 100), 10)
            nn_batch = st.selectbox("Batch Size", [16, 32, 64, 128], index=1)
        with col2:
            nn_lr = st.number_input("Learning Rate", 0.0001, 0.01, nn_config.get('learning_rate', 0.001), 0.0001, format="%.4f")
            nn_dropout = st.slider("Dropout", 0.0, 0.7, nn_config.get('dropout', 0.3), 0.1)
        
        save_label = {"th": "💾 บันทึกการตั้งค่า", "en": "💾 Save Settings", "zh": "💾 保存设置"}
        if st.form_submit_button(save_label.get(lang, save_label["th"]), type="primary"):
            # Update config
            if 'tabular' not in config:
                config['tabular'] = {}
            config['tabular']['default'] = {
                'test_size': test_size,
                'random_state': random_state,
                'validation_split': validation_split
            }
            if 'classification' not in config['tabular']:
                config['tabular']['classification'] = {}
            if 'neural_network' not in config['tabular']['classification']:
                config['tabular']['classification']['neural_network'] = {}
            
            config['tabular']['classification']['neural_network'].update({
                'epochs': nn_epochs,
                'batch_size': nn_batch,
                'learning_rate': nn_lr,
                'dropout': nn_dropout
            })
            
            if save_config(config):
                st.success("✅ Tabular config saved!")
                st.rerun()


def _display_image_config_form(config, lang="th"):
    """Display image config form"""
    st.markdown("### 🖼️ Image Models Configuration")
    
    image_config = config.get('image', {})
    default_config = image_config.get('default', {})
    retrain_config = image_config.get('retrain', {})
    
    with st.form("image_config_form"):
        st.markdown("**Default Training Settings**")
        col1, col2, col3 = st.columns(3)
        
        with col1:
            img_size = st.selectbox("Image Size", [128, 224, 299], index=1)
            epochs = st.number_input("Epochs", 5, 100, default_config.get('epochs', 10), 5)
        with col2:
            batch_size = st.selectbox("Batch Size", [8, 16, 32, 64], index=2)
            test_size = st.slider("Test Size", 0.1, 0.5, default_config.get('test_size', 0.2), 0.05)
        with col3:
            learning_rate = st.number_input("Learning Rate", 0.0001, 0.01, default_config.get('learning_rate', 0.001), 0.0001, format="%.4f")
            validation_split = st.slider("Validation Split", 0.1, 0.3, default_config.get('validation_split', 0.2), 0.05)
        
        st.markdown("---")
        st.markdown("**Retrain Settings**")
        col1, col2 = st.columns(2)
        with col1:
            retrain_epochs = st.number_input("Retrain Epochs", 5, 100, retrain_config.get('epochs', 10), 5)
        with col2:
            retrain_lr = st.number_input("Retrain Learning Rate", 0.0001, 0.01, retrain_config.get('learning_rate', 0.0005), 0.0001, format="%.4f")
        
        save_label = {"th": "💾 บันทึกการตั้งค่า", "en": "💾 Save Settings", "zh": "💾 保存设置"}
        if st.form_submit_button(save_label.get(lang, save_label["th"]), type="primary"):
            if 'image' not in config:
                config['image'] = {}
            
            config['image']['default'] = {
                'img_size': [img_size, img_size],
                'test_size': test_size,
                'validation_split': validation_split,
                'batch_size': batch_size,
                'epochs': epochs,
                'learning_rate': learning_rate
            }
            config['image']['retrain'] = {
                'epochs': retrain_epochs,
                'learning_rate': retrain_lr
            }
            
            if save_config(config):
                st.success("✅ Image config saved!")
                st.rerun()


def _display_text_config_form(config, lang="th"):
    """Display text config form"""
    st.markdown("### 📝 Text Models Configuration")
    
    text_config = config.get('text', {})
    default_config = text_config.get('default', {})
    tfidf_config = text_config.get('tfidf', {})
    
    with st.form("text_config_form"):
        st.markdown("**Default Settings**")
        col1, col2 = st.columns(2)
        
        with col1:
            max_features = st.number_input("Max Features", 100, 20000, default_config.get('max_features', 5000), 100)
            test_size = st.slider("Test Size", 0.1, 0.5, default_config.get('test_size', 0.2), 0.05)
        
        with col2:
            ngram_options = ["(1,1)", "(1,2)", "(1,3)", "(2,2)"]
            current_ngram = tfidf_config.get('ngram_range', [1, 2])
            ngram_str = f"({current_ngram[0]},{current_ngram[1]})"
            ngram_idx = ngram_options.index(ngram_str) if ngram_str in ngram_options else 1
            ngram_range = st.selectbox("N-gram Range", ngram_options, index=ngram_idx)
        
        st.markdown("**TF-IDF Settings**")
        col1, col2, col3 = st.columns(3)
        with col1:
            min_df = st.number_input("Min Document Frequency", 1, 10, tfidf_config.get('min_df', 1))
        with col2:
            max_df = st.slider("Max Document Frequency", 0.5, 1.0, tfidf_config.get('max_df', 1.0), 0.05)
        with col3:
            use_idf = st.checkbox("Use IDF", value=tfidf_config.get('use_idf', True))
        
        save_label = {"th": "💾 บันทึกการตั้งค่า", "en": "💾 Save Settings", "zh": "💾 保存设置"}
        if st.form_submit_button(save_label.get(lang, save_label["th"]), type="primary"):
            # Parse ngram_range
            ngram_parts = ngram_range.strip("()").split(",")
            ngram_list = [int(ngram_parts[0]), int(ngram_parts[1])]
            
            if 'text' not in config:
                config['text'] = {}
            
            config['text']['default'] = {
                'test_size': test_size,
                'max_features': max_features
            }
            config['text']['tfidf'] = {
                'ngram_range': ngram_list,
                'min_df': min_df,
                'max_df': max_df,
                'use_idf': use_idf
            }
            
            if save_config(config):
                st.success("✅ Text config saved!")
                st.rerun()


def _display_audio_config_form(config, lang="th"):
    """Display audio config form"""
    st.markdown("### 🎵 Audio Models Configuration")
    
    audio_config = config.get('audio', {})
    default_config = audio_config.get('default', {})
    
    with st.form("audio_config_form"):
        col1, col2 = st.columns(2)
        
        with col1:
            sample_rate = st.number_input("Sample Rate (Hz)", 8000, 48000, default_config.get('sample_rate', 22050), 1000)
        with col2:
            test_size = st.slider("Test Size", 0.1, 0.5, default_config.get('test_size', 0.2), 0.05)
        
        save_label = {"th": "💾 บันทึกการตั้งค่า", "en": "💾 Save Settings", "zh": "💾 保存设置"}
        if st.form_submit_button(save_label.get(lang, save_label["th"]), type="primary"):
            if 'audio' not in config:
                config['audio'] = {}
            
            config['audio']['default'] = {
                'sample_rate': sample_rate,
                'test_size': test_size
            }
            
            if save_config(config):
                st.success("✅ Audio config saved!")
                st.rerun()


def _display_signal_config_form(config, lang="th"):
    """Display signal config form"""
    st.markdown("### 📡 Signal Models Configuration")
    
    signal_config = config.get('signal', {})
    default_config = signal_config.get('default', {})
    
    with st.form("signal_config_form"):
        test_size = st.slider("Test Size", 0.1, 0.5, default_config.get('test_size', 0.2), 0.05)
        
        save_label = {"th": "💾 บันทึกการตั้งค่า", "en": "💾 Save Settings", "zh": "💾 保存设置"}
        if st.form_submit_button(save_label.get(lang, save_label["th"]), type="primary"):
            if 'signal' not in config:
                config['signal'] = {}
            
            config['signal']['default'] = {
                'test_size': test_size
            }
            
            if save_config(config):
                st.success("✅ Signal config saved!")
                st.rerun()


def _display_yolo_config_form(config, lang="th"):
    """Display YOLO config form"""
    st.markdown("### 🎯 YOLO Configuration")
    
    yolo_config = config.get('object_detection', {})
    default_config = yolo_config.get('default', {})
    finetune_config = yolo_config.get('fine_tune', {})
    
    with st.form("yolo_config_form"):
        st.markdown("**Detection Settings**")
        col1, col2, col3 = st.columns(3)
        
        with col1:
            conf_threshold = st.slider("Confidence Threshold", 0.1, 0.9, default_config.get('conf_threshold', 0.25), 0.05)
        with col2:
            iou_threshold = st.slider("IOU Threshold", 0.1, 0.9, default_config.get('iou_threshold', 0.45), 0.05)
        with col3:
            max_det = st.number_input("Max Detections", 10, 1000, default_config.get('max_det', 300), 10)
        
        st.markdown("---")
        st.markdown("**Fine-tune Settings**")
        col1, col2, col3 = st.columns(3)
        
        with col1:
            ft_epochs = st.number_input("Epochs", 10, 200, finetune_config.get('epochs', 50), 10)
        with col2:
            ft_batch = st.selectbox("Batch Size", [8, 16, 32, 64], index=1)
        with col3:
            ft_lr = st.number_input("Learning Rate", 0.0001, 0.01, finetune_config.get('learning_rate', 0.001), 0.0001, format="%.4f")
        
        save_label = {"th": "💾 บันทึกการตั้งค่า", "en": "💾 Save Settings", "zh": "💾 保存设置"}
        if st.form_submit_button(save_label.get(lang, save_label["th"]), type="primary"):
            if 'object_detection' not in config:
                config['object_detection'] = {}
            
            config['object_detection']['default'] = {
                'conf_threshold': conf_threshold,
                'iou_threshold': iou_threshold,
                'max_det': max_det
            }
            config['object_detection']['fine_tune'] = {
                'epochs': ft_epochs,
                'batch_size': ft_batch,
                'learning_rate': ft_lr
            }
            
            if save_config(config):
                st.success("✅ YOLO config saved!")
                st.rerun()


def _display_yaml_editor(config, lang="th"):
    """Display advanced YAML editor"""
    st.markdown("### 📄 Advanced YAML Editor")
    
    info_label = {
        "th": "⚠️ สำหรับผู้ใช้ขั้นสูง - แก้ไข YAML โดยตรง",
        "en": "⚠️ For advanced users - Edit YAML directly",
        "zh": "⚠️ 高级用户 - 直接编辑 YAML"
    }
    st.info(info_label.get(lang, info_label["th"]))
    
    # Convert config to YAML string for editing
    config_str = yaml.dump(config, default_flow_style=False, allow_unicode=True, sort_keys=False)
    
    edited_config = st.text_area(
        "YAML Configuration",
        value=config_str,
        height=400,
        key="yaml_editor"
    )
    
    col1, col2 = st.columns(2)
    
    with col1:
        save_label = {"th": "💾 บันทึก", "en": "💾 Save", "zh": "💾 保存"}
        if st.button(save_label.get(lang, save_label["th"]), key="yaml_save"):
            try:
                new_config = yaml.safe_load(edited_config)
                if save_config(new_config):
                    st.success("✅ Config saved successfully!")
                    st.rerun()
            except yaml.YAMLError as e:
                st.error(f"Invalid YAML: {e}")
    
    with col2:
        reload_label = {"th": "🔄 โหลดใหม่", "en": "🔄 Reload", "zh": "🔄 重新加载"}
        if st.button(reload_label.get(lang, reload_label["th"]), key="yaml_reload"):
            reload_config()
            st.success("✅ Config reloaded!")
            st.rerun()
