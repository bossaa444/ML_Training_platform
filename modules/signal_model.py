"""
Signal Analysis Module
รองรับ Time Series Analysis, Signal Processing, Anomaly Detection
"""

import streamlit as st
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import seaborn as sns
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import StandardScaler
from sklearn.metrics import accuracy_score, mean_squared_error, r2_score, classification_report, confusion_matrix

# Import config loader
try:
    from utils.config_loader import get_signal_config, get_training_config
    CONFIG_AVAILABLE = True
except ImportError:
    CONFIG_AVAILABLE = False

# Check for signal processing libraries
try:
    from scipy import signal as scipy_signal
    from scipy.fft import fft, fftfreq
    SCIPY_AVAILABLE = True
except ImportError:
    SCIPY_AVAILABLE = False

try:
    from sklearn.ensemble import RandomForestClassifier, RandomForestRegressor, IsolationForest
    from sklearn.svm import SVC, SVR, OneClassSVM
    SKLEARN_AVAILABLE = True
except ImportError:
    SKLEARN_AVAILABLE = False


def extract_signal_features(signal_data):
    """Extract features from signal data"""
    features = {}
    
    # Time domain features
    features['mean'] = np.mean(signal_data)
    features['std'] = np.std(signal_data)
    features['var'] = np.var(signal_data)
    features['min'] = np.min(signal_data)
    features['max'] = np.max(signal_data)
    features['range'] = features['max'] - features['min']
    features['rms'] = np.sqrt(np.mean(signal_data**2))
    features['peak_to_peak'] = np.ptp(signal_data)
    features['crest_factor'] = features['max'] / features['rms'] if features['rms'] != 0 else 0
    features['skewness'] = pd.Series(signal_data).skew()
    features['kurtosis'] = pd.Series(signal_data).kurtosis()
    
    # Frequency domain features (if scipy available)
    if SCIPY_AVAILABLE:
        fft_vals = fft(signal_data)
        fft_freq = fftfreq(len(signal_data))
        power_spectrum = np.abs(fft_vals)**2
        
        features['dominant_freq'] = np.abs(fft_freq[np.argmax(power_spectrum)])
        features['spectral_energy'] = np.sum(power_spectrum)
        features['spectral_entropy'] = -np.sum(power_spectrum * np.log(power_spectrum + 1e-10))
    
    return features


def plot_signal_waveform(signal_data, sampling_rate=None):
    """Plot signal waveform"""
    fig, ax = plt.subplots(figsize=(12, 4))
    if sampling_rate:
        time = np.arange(len(signal_data)) / sampling_rate
        ax.plot(time, signal_data)
        ax.set_xlabel('Time (s)')
    else:
        ax.plot(signal_data)
        ax.set_xlabel('Sample')
    ax.set_ylabel('Amplitude')
    ax.set_title('Signal Waveform')
    ax.grid(True, alpha=0.3)
    return fig


def plot_fft(signal_data, sampling_rate=None):
    """Plot FFT spectrum"""
    if not SCIPY_AVAILABLE:
        return None
    
    fig, ax = plt.subplots(figsize=(12, 4))
    
    fft_vals = fft(signal_data)
    if sampling_rate:
        fft_freq = fftfreq(len(signal_data), 1/sampling_rate)
    else:
        fft_freq = fftfreq(len(signal_data))
    
    # Plot only positive frequencies
    positive_freq_idx = fft_freq > 0
    ax.plot(fft_freq[positive_freq_idx], np.abs(fft_vals[positive_freq_idx]))
    ax.set_xlabel('Frequency (Hz)' if sampling_rate else 'Normalized Frequency')
    ax.set_ylabel('Magnitude')
    ax.set_title('FFT Spectrum')
    ax.grid(True, alpha=0.3)
    return fig


def plot_spectrogram(signal_data, sampling_rate=None):
    """Plot spectrogram"""
    if not SCIPY_AVAILABLE:
        return None
    
    fig, ax = plt.subplots(figsize=(12, 4))
    
    if sampling_rate:
        f, t, Sxx = scipy_signal.spectrogram(signal_data, sampling_rate)
    else:
        f, t, Sxx = scipy_signal.spectrogram(signal_data)
    
    im = ax.pcolormesh(t, f, 10 * np.log10(Sxx + 1e-10), shading='gouraud', cmap='viridis')
    ax.set_ylabel('Frequency (Hz)' if sampling_rate else 'Normalized Frequency')
    ax.set_xlabel('Time (s)' if sampling_rate else 'Sample')
    ax.set_title('Spectrogram')
    fig.colorbar(im, ax=ax, label='Power (dB)')
    return fig


def handle_signal_data(problem_type, sidebar=None, lang="th"):
    """Main function สำหรับ Signal Analysis"""
    headers = {
        "th": "📡 ข้อมูลสัญญาณ (Signal Analysis)",
        "en": "📡 Signal Analysis",
        "zh": "📡 信号分析"
    }
    st.header(headers.get(lang, headers["th"]))
    
    if not SCIPY_AVAILABLE:
        scipy_warnings = {
            "th": "⚠️ ไม่พบ scipy! ฟีเจอร์บางอย่างอาจไม่ทำงาน",
            "en": "⚠️ scipy not found! Some features may not work",
            "zh": "⚠️ 未找到 scipy！某些功能可能无法使用"
        }
        st.warning(scipy_warnings.get(lang, scipy_warnings["th"]))
        st.code("pip install scipy")
    
    # Load config
    signal_config = {}
    if CONFIG_AVAILABLE:
        signal_config = get_signal_config()
    
    # Get default values from config
    default_config = signal_config.get('default', {})
    default_test_size = default_config.get('test_size', 0.2)
    default_sampling_rate = default_config.get('sampling_rate', None)
    features_config = signal_config.get('features', {})
    models_config = signal_config.get('models', {})
    
    info_msgs = {
        "th": "📡 อัพโหลดข้อมูลสัญญาณสำหรับการวิเคราะห์ (CSV, Time Series)",
        "en": "📡 Upload signal data for analysis (CSV, Time Series)",
        "zh": "📡 上传信号数据进行分析（CSV、时间序列）"
    }
    st.info(info_msgs.get(lang, info_msgs["th"]))
    
    # Sidebar settings
    if sidebar is None:
        sidebar = st.sidebar
    
    with sidebar:
        st.divider()
        settings_labels = {
            "th": "📡 Signal Settings",
            "en": "📡 Signal Settings",
            "zh": "📡 信号设置"
        }
        st.subheader(settings_labels.get(lang, settings_labels["th"]))
        
        # Analysis type
        analysis_labels = {
            "th": "ประเภทการวิเคราะห์",
            "en": "Analysis Type",
            "zh": "分析类型"
        }
        analysis_type = st.selectbox(
            analysis_labels.get(lang, analysis_labels["th"]),
            ["Signal Classification", "Anomaly Detection", "Time Series Forecasting", "Feature Extraction"]
        )
        
        # Sampling rate
        sampling_labels = {
            "th": "มี Sampling Rate",
            "en": "Has Sampling Rate",
            "zh": "有采样率"
        }
        has_sampling_rate = st.checkbox(sampling_labels.get(lang, sampling_labels["th"]), value=False)
        sampling_rate = None
        if has_sampling_rate:
            sampling_rate = st.number_input("Sampling Rate (Hz)", min_value=1, value=1000, step=100)
        
        # Model selection
        if analysis_type == "Signal Classification":
            model_labels = {
                "th": "เลือก ML Model",
                "en": "Select ML Model",
                "zh": "选择机器学习模型"
            }
            model_choice = st.selectbox(
                model_labels.get(lang, model_labels["th"]),
                ["Random Forest", "SVM", "Gradient Boosting"]
            )
        elif analysis_type == "Anomaly Detection":
            anomaly_labels = {
                "th": "เลือก Anomaly Detection Model",
                "en": "Select Anomaly Detection Model",
                "zh": "选择异常检测模型"
            }
            model_choice = st.selectbox(
                anomaly_labels.get(lang, anomaly_labels["th"]),
                ["Isolation Forest", "One-Class SVM", "Statistical Method"]
            )
    
    # File upload
    upload_labels = {
        "th": "อัพโหลดไฟล์ CSV",
        "en": "Upload CSV File",
        "zh": "上传 CSV 文件"
    }
    uploaded_file = st.file_uploader(
        upload_labels.get(lang, upload_labels["th"]),
        type=['csv']
    )
    
    if uploaded_file is not None:
        loading_msgs = {
            "th": "📡 กำลังโหลดและวิเคราะห์สัญญาณ...",
            "en": "📡 Loading and analyzing signal...",
            "zh": "📡 正在加载和分析信号..."
        }
        with st.spinner(loading_msgs.get(lang, loading_msgs["th"])):
            df = pd.read_csv(uploaded_file)
        
        success_msgs = {
            "th": f"✅ โหลดข้อมูลสำเร็จ: {len(df)} samples, {len(df.columns)} channels",
            "en": f"✅ Data loaded: {len(df)} samples, {len(df.columns)} channels",
            "zh": f"✅ 数据加载成功：{len(df)} 个样本，{len(df.columns)} 个通道"
        }
        st.success(success_msgs.get(lang, success_msgs["th"]))
        
        # Show data preview
        sample_labels = {
            "th": "📊 ตัวอย่างข้อมูล",
            "en": "📊 Data Sample",
            "zh": "📊 数据样本"
        }
        st.subheader(sample_labels.get(lang, sample_labels["th"]))
        st.dataframe(df.head(10))
        
        # Select signal column
        column_labels = {
            "th": "เลือกคอลัมน์สัญญาณ",
            "en": "Select Signal Column",
            "zh": "选择信号列"
        }
        signal_column = st.selectbox(column_labels.get(lang, column_labels["th"]), df.columns)
        
        if signal_column:
            signal_data = df[signal_column].values
            
            # Visualizations
            analysis_labels = {
                "th": "📈 การวิเคราะห์สัญญาณ",
                "en": "📈 Signal Analysis",
                "zh": "📈 信号分析"
            }
            st.subheader(analysis_labels.get(lang, analysis_labels["th"]))
            
            tab1, tab2, tab3, tab4 = st.tabs(["📊 Waveform", "🌈 FFT Spectrum", "🎨 Spectrogram", "📋 Features"])
            
            with tab1:
                st.pyplot(plot_signal_waveform(signal_data, sampling_rate))
                plt.close()
            
            with tab2:
                if SCIPY_AVAILABLE:
                    st.pyplot(plot_fft(signal_data, sampling_rate))
                    plt.close()
                else:
                    fft_warnings = {
                        "th": "⚠️ ต้องการ scipy สำหรับ FFT analysis",
                        "en": "⚠️ scipy required for FFT analysis",
                        "zh": "⚠️ FFT 分析需要 scipy"
                    }
                    st.warning(fft_warnings.get(lang, fft_warnings["th"]))
            
            with tab3:
                if SCIPY_AVAILABLE:
                    st.pyplot(plot_spectrogram(signal_data, sampling_rate))
                    plt.close()
                else:
                    spec_warnings = {
                        "th": "⚠️ ต้องการ scipy สำหรับ Spectrogram",
                        "en": "⚠️ scipy required for Spectrogram",
                        "zh": "⚠️ 频谱图需要 scipy"
                    }
                    st.warning(spec_warnings.get(lang, spec_warnings["th"]))
            
            with tab4:
                st.markdown("### 🔍 Extracted Features")
                features = extract_signal_features(signal_data)
                
                # Time domain features
                st.markdown("**⏱️ Time Domain Features**")
                col1, col2, col3 = st.columns(3)
                with col1:
                    st.metric("Mean", f"{features['mean']:.4f}")
                    st.metric("Std Dev", f"{features['std']:.4f}")
                    st.metric("RMS", f"{features['rms']:.4f}")
                with col2:
                    st.metric("Min", f"{features['min']:.4f}")
                    st.metric("Max", f"{features['max']:.4f}")
                    st.metric("Range", f"{features['range']:.4f}")
                with col3:
                    st.metric("Peak-to-Peak", f"{features['peak_to_peak']:.4f}")
                    st.metric("Crest Factor", f"{features['crest_factor']:.4f}")
                    st.metric("Variance", f"{features['var']:.4f}")
                
                # Statistical features
                st.markdown("**📊 Statistical Features**")
                col1, col2 = st.columns(2)
                with col1:
                    st.metric("Skewness", f"{features['skewness']:.4f}")
                with col2:
                    st.metric("Kurtosis", f"{features['kurtosis']:.4f}")
                
                # Frequency domain features
                if SCIPY_AVAILABLE and 'dominant_freq' in features:
                    st.markdown("**🌈 Frequency Domain Features**")
                    col1, col2, col3 = st.columns(3)
                    with col1:
                        st.metric("Dominant Frequency", f"{features['dominant_freq']:.2f} Hz" if sampling_rate else f"{features['dominant_freq']:.4f}")
                    with col2:
                        st.metric("Spectral Energy", f"{features['spectral_energy']:.2e}")
                    with col3:
                        st.metric("Spectral Entropy", f"{features['spectral_entropy']:.4f}")
            
            # Analysis section
            if analysis_type in ["Signal Classification", "Anomaly Detection"]:
                st.markdown("---")
                st.subheader(f"🎯 {analysis_type}")
                
                start_labels = {
                    "th": "🚀 เริ่มการวิเคราะห์",
                    "en": "🚀 Start Analysis",
                    "zh": "🚀 开始分析"
                }
                if st.button(start_labels.get(lang, start_labels["th"]), type="primary"):
                    dev_warnings = {
                        "th": f"🚧 {analysis_type} กำลังพัฒนา",
                        "en": f"🚧 {analysis_type} is under development",
                        "zh": f"🚧 {analysis_type} 正在开发中"
                    }
                    st.warning(dev_warnings.get(lang, dev_warnings["th"]))
    
    # Information section
    guide_title = {
        "th": "📚 คู่มือ Signal Analysis",
        "en": "📚 Signal Analysis Guide",
        "zh": "📚 信号分析指南"
    }
    with st.expander(guide_title.get(lang, guide_title["th"])):
        if lang == "th":
            st.markdown("""
            ### 📡 Signal Features
            
            **Time Domain Features**
            - **Mean/Std**: ค่าเฉลี่ยและความแปรปรวน
            - **RMS**: Root Mean Square - พลังงานของสัญญาณ
            - **Peak-to-Peak**: ความแตกต่างระหว่างจุดสูงสุดและต่ำสุด
            - **Crest Factor**: อัตราส่วน Peak/RMS - บ่งบอกความแหลมของสัญญาณ
            
            **Frequency Domain Features**
            - **FFT**: Fast Fourier Transform - แปลงสัญญาณเป็น frequency domain
            - **Dominant Frequency**: ความถี่ที่มีพลังงานสูงสุด
            - **Spectral Energy**: พลังงานรวมใน frequency domain
            - **Spectral Entropy**: ความไม่เป็นระเบียบของ spectrum
            
            **Statistical Features**
            - **Skewness**: ความเบ้ของการกระจาย (0 = สมมาตร)
            - **Kurtosis**: ความแหลมของการกระจาย (0 = normal distribution)
            
            ### 🎯 Use Cases
            - **Vibration Analysis**: วิเคราะห์การสั่นสะเทือนของเครื่องจักร
            - **ECG/EEG Analysis**: วิเคราะห์สัญญาณหัวใจและสมอง
            - **Sensor Data Analysis**: วิเคราะห์ข้อมูลจาก sensors
            - **Fault Detection**: ตรวจจับความผิดปกติในระบบ
            - **Quality Control**: ควบคุมคุณภาพผลิตภัณฑ์
            - **Predictive Maintenance**: ทำนายการบำรุงรักษา
            """)
        elif lang == "en":
            st.markdown("""
            ### 📡 Signal Features
            
            **Time Domain Features**
            - **Mean/Std**: Average and variance
            - **RMS**: Root Mean Square - signal energy
            - **Peak-to-Peak**: Difference between highest and lowest points
            - **Crest Factor**: Peak/RMS ratio - indicates signal sharpness
            
            **Frequency Domain Features**
            - **FFT**: Fast Fourier Transform - converts signal to frequency domain
            - **Dominant Frequency**: Frequency with highest energy
            - **Spectral Energy**: Total energy in frequency domain
            - **Spectral Entropy**: Disorder of spectrum
            
            **Statistical Features**
            - **Skewness**: Distribution asymmetry (0 = symmetric)
            - **Kurtosis**: Distribution sharpness (0 = normal distribution)
            
            ### 🎯 Use Cases
            - **Vibration Analysis**: Analyze machine vibrations
            - **ECG/EEG Analysis**: Analyze heart and brain signals
            - **Sensor Data Analysis**: Analyze sensor data
            - **Fault Detection**: Detect system anomalies
            - **Quality Control**: Product quality control
            - **Predictive Maintenance**: Predict maintenance needs
            """)
        else:  # Chinese
            st.markdown("""
            ### 📡 信号特征
            
            **时域特征**
            - **Mean/Std**: 平均值和方差
            - **RMS**: 均方根 - 信号能量
            - **Peak-to-Peak**: 最高点和最低点之间的差异
            - **Crest Factor**: Peak/RMS比率 - 表示信号尖锐度
            
            **频域特征**
            - **FFT**: 快速傅里叶变换 - 将信号转换为频域
            - **Dominant Frequency**: 能量最高的频率
            - **Spectral Energy**: 频域总能量
            - **Spectral Entropy**: 频谱的无序度
            
            **统计特征**
            - **Skewness**: 分布不对称性 (0 = 对称)
            - **Kurtosis**: 分布尖锐度 (0 = 正态分布)
            
            ### 🎯 应用场景
            - **振动分析**: 分析机器振动
            - **ECG/EEG分析**: 分析心脏和大脑信号
            - **传感器数据分析**: 分析传感器数据
            - **故障检测**: 检测系统异常
            - **质量控制**: 产品质量控制
            - **预测性维护**: 预测维护需求
            """)
