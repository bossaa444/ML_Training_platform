"""
Audio/Sound Analysis Module
รองรับ Audio Classification, Speech Recognition, Sound Event Detection
"""

import streamlit as st
import numpy as np
import pandas as pd
from PIL import Image
import io

# Import config loader
try:
    from utils.config_loader import get_audio_config, get_training_config
    CONFIG_AVAILABLE = True
except ImportError:
    CONFIG_AVAILABLE = False

# Check for audio libraries
try:
    import librosa
    import librosa.display
    LIBROSA_AVAILABLE = True
except ImportError:
    LIBROSA_AVAILABLE = False

try:
    import soundfile as sf
    SOUNDFILE_AVAILABLE = True
except ImportError:
    SOUNDFILE_AVAILABLE = False

try:
    from sklearn.model_selection import train_test_split
    from sklearn.ensemble import RandomForestClassifier, GradientBoostingClassifier
    from sklearn.svm import SVC
    from sklearn.metrics import accuracy_score, classification_report, confusion_matrix
    import matplotlib.pyplot as plt
    import seaborn as sns
    SKLEARN_AVAILABLE = True
except ImportError:
    SKLEARN_AVAILABLE = False


def extract_audio_features(audio_data, sr):
    """Extract features from audio data"""
    features = {}
    
    # MFCCs (Mel-frequency cepstral coefficients)
    mfccs = librosa.feature.mfcc(y=audio_data, sr=sr, n_mfcc=13)
    features['mfcc_mean'] = np.mean(mfccs, axis=1)
    features['mfcc_std'] = np.std(mfccs, axis=1)
    
    # Spectral features
    spectral_centroids = librosa.feature.spectral_centroid(y=audio_data, sr=sr)[0]
    features['spectral_centroid_mean'] = np.mean(spectral_centroids)
    features['spectral_centroid_std'] = np.std(spectral_centroids)
    
    spectral_rolloff = librosa.feature.spectral_rolloff(y=audio_data, sr=sr)[0]
    features['spectral_rolloff_mean'] = np.mean(spectral_rolloff)
    
    # Zero crossing rate
    zcr = librosa.feature.zero_crossing_rate(audio_data)[0]
    features['zcr_mean'] = np.mean(zcr)
    features['zcr_std'] = np.std(zcr)
    
    # Chroma features
    chroma = librosa.feature.chroma_stft(y=audio_data, sr=sr)
    features['chroma_mean'] = np.mean(chroma, axis=1)
    
    # RMS Energy
    rms = librosa.feature.rms(y=audio_data)[0]
    features['rms_mean'] = np.mean(rms)
    features['rms_std'] = np.std(rms)
    
    return features


def plot_audio_waveform(audio_data, sr):
    """Plot audio waveform"""
    fig, ax = plt.subplots(figsize=(12, 4))
    librosa.display.waveshow(audio_data, sr=sr, ax=ax)
    ax.set_title('Audio Waveform')
    ax.set_xlabel('Time (s)')
    ax.set_ylabel('Amplitude')
    return fig


def plot_spectrogram(audio_data, sr):
    """Plot spectrogram"""
    fig, ax = plt.subplots(figsize=(12, 4))
    D = librosa.amplitude_to_db(np.abs(librosa.stft(audio_data)), ref=np.max)
    img = librosa.display.specshow(D, sr=sr, x_axis='time', y_axis='hz', ax=ax)
    ax.set_title('Spectrogram')
    fig.colorbar(img, ax=ax, format='%+2.0f dB')
    return fig


def plot_mfcc(audio_data, sr):
    """Plot MFCC features"""
    fig, ax = plt.subplots(figsize=(12, 4))
    mfccs = librosa.feature.mfcc(y=audio_data, sr=sr, n_mfcc=13)
    img = librosa.display.specshow(mfccs, sr=sr, x_axis='time', ax=ax)
    ax.set_title('MFCC Features')
    ax.set_ylabel('MFCC Coefficients')
    fig.colorbar(img, ax=ax)
    return fig


def handle_audio_data(problem_type, sidebar=None, lang="th"):
    """Main function สำหรับ Audio/Sound Analysis"""
    headers = {
        "th": "🎵 ข้อมูลเสียง (Audio/Sound Analysis)",
        "en": "🎵 Audio/Sound Analysis",
        "zh": "🎵 音频分析"
    }
    st.header(headers.get(lang, headers["th"]))
    
    if not LIBROSA_AVAILABLE:
        error_msgs = {
            "th": "❌ ไม่พบ librosa! กรุณาติดตั้ง: `pip install librosa soundfile`",
            "en": "❌ librosa not found! Please install: `pip install librosa soundfile`",
            "zh": "❌ 未找到 librosa！请安装：`pip install librosa soundfile`"
        }
        st.error(error_msgs.get(lang, error_msgs["th"]))
        st.code("pip install librosa soundfile matplotlib")
        return
    
    # Load config
    audio_config = {}
    if CONFIG_AVAILABLE:
        audio_config = get_audio_config()
    
    # Get default values from config
    default_config = audio_config.get('default', {})
    default_sample_rate = default_config.get('sample_rate', 22050)
    default_test_size = default_config.get('test_size', 0.2)
    features_config = audio_config.get('features', {})
    
    info_msgs = {
        "th": "🎵 อัพโหลดไฟล์เสียงสำหรับการวิเคราะห์และจำแนกประเภท",
        "en": "🎵 Upload audio files for analysis and classification",
        "zh": "🎵 上传音频文件进行分析和分类"
    }
    st.info(info_msgs.get(lang, info_msgs["th"]))
    
    # Sidebar settings
    if sidebar is None:
        sidebar = st.sidebar
    
    with sidebar:
        st.divider()
        settings_labels = {
            "th": "🎵 Audio Settings",
            "en": "🎵 Audio Settings",
            "zh": "🎵 音频设置"
        }
        st.subheader(settings_labels.get(lang, settings_labels["th"]))
        
        # Analysis type
        analysis_labels = {
            "th": "ประเภทการวิเคราะห์",
            "en": "Analysis Type",
            "zh": "分析类型"
        }
        analysis_help = {
            "th": "ℹ️ **ประเภทการวิเคราะห์**\n\n• **Audio Classification** - จำแนกประเภทเสียง\n• **Feature Extraction** - สกัดคุณลักษณะเสียง\n• **Sound Event Detection** - ตรวจจับเหตุการณ์เสียง",
            "en": "ℹ️ **Analysis Type**\n\n• **Audio Classification** - Classify audio types\n• **Feature Extraction** - Extract audio features\n• **Sound Event Detection** - Detect sound events",
            "zh": "ℹ️ **分析类型**\n\n• **Audio Classification** - 音频分类\n• **Feature Extraction** - 提取音频特征\n• **Sound Event Detection** - 检测声音事件"
        }
        analysis_type = st.selectbox(
            analysis_labels.get(lang, analysis_labels["th"]),
            ["Audio Classification", "Feature Extraction", "Sound Event Detection"],
            help=analysis_help.get(lang, analysis_help["th"])
        )
        
        # Model selection for classification
        if analysis_type == "Audio Classification" and problem_type == "Classification (จำแนกประเภท)":
            model_labels = {
                "th": "เลือก ML Model",
                "en": "Select ML Model",
                "zh": "选择机器学习模型"
            }
            model_help = {
                "th": "ℹ️ **ML Models สำหรับ Audio**\n\n• **Random Forest** - แม่นยำ ทนทาน\n• **Gradient Boosting** - แม่นยำสูง\n• **SVM** - ดีกับข้อมูลมิติสูง",
                "en": "ℹ️ **ML Models for Audio**\n\n• **Random Forest** - Accurate, robust\n• **Gradient Boosting** - High accuracy\n• **SVM** - Good for high-dimensional data",
                "zh": "ℹ️ **音频机器学习模型**\n\n• **Random Forest** - 准确、稳健\n• **Gradient Boosting** - 高准确度\n• **SVM** - 适合高维数据"
            }
            model_choice = st.selectbox(
                model_labels.get(lang, model_labels["th"]),
                ["Random Forest", "Gradient Boosting", "SVM"],
                help=model_help.get(lang, model_help["th"])
            )
        
        # Feature extraction options
        feature_labels = {
            "th": "**🔧 Feature Extraction**",
            "en": "**🔧 Feature Extraction**",
            "zh": "**🔧 特征提取**"
        }
        st.markdown(feature_labels.get(lang, feature_labels["th"]))
        
        # Get default feature settings from config
        mfcc_config = features_config.get('mfcc', {})
        spectral_config = features_config.get('spectral', {})
        chroma_config = features_config.get('chroma', {})
        zcr_config = features_config.get('zcr', {})
        
        extract_mfcc = st.checkbox("MFCC", value=mfcc_config.get('enabled', True), help="Mel-frequency cepstral coefficients")
        extract_spectral = st.checkbox("Spectral Features", value=spectral_config.get('enabled', True), help="Spectral centroid, rolloff")
        extract_chroma = st.checkbox("Chroma Features", value=chroma_config.get('enabled', True), help="Pitch class profiles")
        extract_zcr = st.checkbox("Zero Crossing Rate", value=zcr_config.get('enabled', True), help="Rate of sign changes")
    
    # File upload
    upload_labels = {
        "th": "อัพโหลดไฟล์เสียง (หลายไฟล์)",
        "en": "Upload Audio Files (Multiple)",
        "zh": "上传音频文件（多个）"
    }
    upload_help = {
        "th": "รองรับ WAV, MP3, FLAC, OGG",
        "en": "Supports WAV, MP3, FLAC, OGG",
        "zh": "支持 WAV、MP3、FLAC、OGG"
    }
    uploaded_files = st.file_uploader(
        upload_labels.get(lang, upload_labels["th"]),
        type=['wav', 'mp3', 'flac', 'ogg'],
        accept_multiple_files=True,
        help=upload_help.get(lang, upload_help["th"])
    )
    
    if uploaded_files and len(uploaded_files) > 0:
        success_upload = {
            "th": f"✅ อัพโหลด {len(uploaded_files)} ไฟล์เสียง",
            "en": f"✅ Uploaded {len(uploaded_files)} audio files",
            "zh": f"✅ 已上传 {len(uploaded_files)} 个音频文件"
        }
        st.success(success_upload.get(lang, success_upload["th"]))
        
        # Process first file for visualization
        sample_analysis_labels = {
            "th": "🎧 ตัวอย่างการวิเคราะห์",
            "en": "🎧 Sample Analysis",
            "zh": "🎧 分析示例"
        }
        st.subheader(sample_analysis_labels.get(lang, sample_analysis_labels["th"]))
        
        loading_sample_msgs = {
            "th": "🎵 กำลังโหลดและวิเคราะห์เสียง...",
            "en": "🎵 Loading and analyzing audio...",
            "zh": "🎵 正在加载和分析音频..."
        }
        with st.spinner(loading_sample_msgs.get(lang, loading_sample_msgs["th"])):
            try:
                # Load audio file
                audio_bytes = uploaded_files[0].read()
                audio_data, sr = librosa.load(io.BytesIO(audio_bytes), sr=None)
                
                success_load = {
                    "th": f"✅ โหลดเสียงสำเร็จ: {uploaded_files[0].name}",
                    "en": f"✅ Audio loaded: {uploaded_files[0].name}",
                    "zh": f"✅ 音频加载成功：{uploaded_files[0].name}"
                }
                st.success(success_load.get(lang, success_load["th"]))
                
                info_audio = {
                    "th": f"📊 Sample Rate: {sr} Hz, Duration: {len(audio_data)/sr:.2f} seconds",
                    "en": f"📊 Sample Rate: {sr} Hz, Duration: {len(audio_data)/sr:.2f} seconds",
                    "zh": f"📊 采样率: {sr} Hz, 时长: {len(audio_data)/sr:.2f} 秒"
                }
                st.info(info_audio.get(lang, info_audio["th"]))
                
                # Audio player
                st.audio(audio_bytes, format='audio/wav')
                
                # Visualizations
                tab1, tab2, tab3, tab4 = st.tabs(["🌊 Waveform", "📊 Spectrogram", "🎼 MFCC", "📈 Features"])
                
                with tab1:
                    st.pyplot(plot_audio_waveform(audio_data, sr))
                    plt.close()
                
                with tab2:
                    st.pyplot(plot_spectrogram(audio_data, sr))
                    plt.close()
                
                with tab3:
                    st.pyplot(plot_mfcc(audio_data, sr))
                    plt.close()
                
                with tab4:
                    st.markdown("### 🔍 Extracted Features")
                    features = extract_audio_features(audio_data, sr)
                    
                    col1, col2 = st.columns(2)
                    with col1:
                        st.metric("Spectral Centroid (Mean)", f"{features['spectral_centroid_mean']:.2f} Hz")
                        st.metric("Zero Crossing Rate (Mean)", f"{features['zcr_mean']:.4f}")
                        st.metric("RMS Energy (Mean)", f"{features['rms_mean']:.4f}")
                    
                    with col2:
                        st.metric("Spectral Rolloff (Mean)", f"{features['spectral_rolloff_mean']:.2f} Hz")
                        st.metric("ZCR Std Dev", f"{features['zcr_std']:.4f}")
                        st.metric("RMS Std Dev", f"{features['rms_std']:.4f}")
                    
                    # MFCC coefficients
                    st.markdown("**MFCC Coefficients (Mean)**")
                    mfcc_df = pd.DataFrame({
                        'Coefficient': [f'MFCC {i+1}' for i in range(len(features['mfcc_mean']))],
                        'Mean': features['mfcc_mean'],
                        'Std': features['mfcc_std']
                    })
                    st.dataframe(mfcc_df, use_container_width=True)
                
            except Exception as e:
                error_load = {
                    "th": f"❌ เกิดข้อผิดพลาดในการโหลดเสียง: {e}",
                    "en": f"❌ Error loading audio: {e}",
                    "zh": f"❌ 加载音频时出错：{e}"
                }
                st.error(error_load.get(lang, error_load["th"]))
                import traceback
                st.code(traceback.format_exc())
        
        # Classification section
        if analysis_type == "Audio Classification" and len(uploaded_files) > 1:
            st.markdown("---")
            classification_labels = {
                "th": "🎯 Audio Classification",
                "en": "🎯 Audio Classification",
                "zh": "🎯 音频分类"
            }
            st.subheader(classification_labels.get(lang, classification_labels["th"]))
            
            tip_msgs = {
                "th": "💡 **คำแนะนำ:** ตั้งชื่อไฟล์ในรูปแบบ `classname_001.wav` (เช่น music_1.wav, speech_2.wav)",
                "en": "💡 **Tip:** Name files in format `classname_001.wav` (e.g., music_1.wav, speech_2.wav)",
                "zh": "💡 **提示：** 文件命名格式为 `classname_001.wav`（例如 music_1.wav、speech_2.wav）"
            }
            st.info(tip_msgs.get(lang, tip_msgs["th"]))
            
            train_button_labels = {
                "th": "🚀 เริ่มฝึก Model",
                "en": "🚀 Train Model",
                "zh": "🚀 开始训练模型"
            }
            if st.button(train_button_labels.get(lang, train_button_labels["th"]), type="primary"):
                warning_msgs = {
                    "th": "🚧 Audio Classification training กำลังพัฒนา",
                    "en": "🚧 Audio Classification training is under development",
                    "zh": "🚧 音频分类训练正在开发中"
                }
                st.warning(warning_msgs.get(lang, warning_msgs["th"]))
                
                features_coming = {
                    "th": """
                **ฟีเจอร์ที่จะมี:**
                - สกัด features จากทุกไฟล์
                - ฝึก ML model (Random Forest, SVM, etc.)
                - แสดง Confusion Matrix
                - ทดสอบกับเสียงใหม่
                """,
                    "en": """
                **Coming features:**
                - Extract features from all files
                - Train ML model (Random Forest, SVM, etc.)
                - Display Confusion Matrix
                - Test with new audio
                """,
                    "zh": """
                **即将推出的功能：**
                - 从所有文件提取特征
                - 训练机器学习模型（Random Forest、SVM等）
                - 显示混淆矩阵
                - 测试新音频
                """
                }
                st.markdown(features_coming.get(lang, features_coming["th"]))
    
    # Information section
    guide_title = {
        "th": "📚 คู่มือ Audio Analysis",
        "en": "📚 Audio Analysis Guide",
        "zh": "📚 音频分析指南"
    }
    with st.expander(guide_title.get(lang, guide_title["th"])):
        if lang == "th":
            st.markdown("""
            ### 🎵 Audio Features
            
            **MFCC (Mel-Frequency Cepstral Coefficients)**
            - คุณลักษณะที่สำคัญที่สุดสำหรับเสียง
            - จับลักษณะของ timbre และ texture
            - ใช้ใน speech recognition, music classification
            
            **Spectral Features**
            - **Spectral Centroid**: จุดศูนย์กลางของ spectrum (brightness)
            - **Spectral Rolloff**: ความถี่ที่มี 85% ของพลังงาน
            - **Spectral Bandwidth**: ความกว้างของ spectrum
            
            **Zero Crossing Rate (ZCR)**
            - อัตราการเปลี่ยนเครื่องหมายของสัญญาณ
            - สูง = เสียงแหลม, ต่ำ = เสียงทุ้ม
            
            **Chroma Features**
            - แสดง pitch class (C, C#, D, ...)
            - ใช้ใน music analysis
            
            **RMS Energy**
            - พลังงานของสัญญาณ
            - บ่งบอกความดัง
            
            ### 🎯 Use Cases
            - **Music Genre Classification**: จำแนกประเภทเพลง
            - **Speech Recognition**: รู้จำเสียงพูด
            - **Sound Event Detection**: ตรวจจับเสียงผิดปกติ
            - **Emotion Recognition**: รู้จำอารมณ์จากเสียง
            - **Speaker Identification**: ระบุตัวตนผู้พูด
            """)
        elif lang == "en":
            st.markdown("""
            ### 🎵 Audio Features
            
            **MFCC (Mel-Frequency Cepstral Coefficients)**
            - Most important features for audio
            - Captures timbre and texture characteristics
            - Used in speech recognition, music classification
            
            **Spectral Features**
            - **Spectral Centroid**: Center of spectrum (brightness)
            - **Spectral Rolloff**: Frequency containing 85% of energy
            - **Spectral Bandwidth**: Width of spectrum
            
            **Zero Crossing Rate (ZCR)**
            - Rate of signal sign changes
            - High = sharp sound, Low = deep sound
            
            **Chroma Features**
            - Shows pitch class (C, C#, D, ...)
            - Used in music analysis
            
            **RMS Energy**
            - Signal energy
            - Indicates loudness
            
            ### 🎯 Use Cases
            - **Music Genre Classification**: Classify music types
            - **Speech Recognition**: Recognize speech
            - **Sound Event Detection**: Detect abnormal sounds
            - **Emotion Recognition**: Recognize emotions from voice
            - **Speaker Identification**: Identify speakers
            """)
        else:  # Chinese
            st.markdown("""
            ### 🎵 音频特征
            
            **MFCC（梅尔频率倒谱系数）**
            - 音频最重要的特征
            - 捕捉音色和纹理特征
            - 用于语音识别、音乐分类
            
            **频谱特征**
            - **频谱质心**: 频谱中心（亮度）
            - **频谱滚降**: 包含85%能量的频率
            - **频谱带宽**: 频谱宽度
            
            **过零率 (ZCR)**
            - 信号符号变化率
            - 高 = 尖锐声音，低 = 低沉声音
            
            **色度特征**
            - 显示音高类别 (C, C#, D, ...)
            - 用于音乐分析
            
            **RMS能量**
            - 信号能量
            - 表示响度
            
            ### 🎯 应用场景
            - **音乐流派分类**: 分类音乐类型
            - **语音识别**: 识别语音
            - **声音事件检测**: 检测异常声音
            - **情感识别**: 从声音识别情感
            - **说话人识别**: 识别说话人
            """)
