"""
Resource Monitor Module
แสดงสถานะ CPU, RAM, GPU ของ Server
"""

import streamlit as st

try:
    import psutil
    PSUTIL_AVAILABLE = True
except ImportError:
    PSUTIL_AVAILABLE = False

try:
    import GPUtil
    GPUTIL_AVAILABLE = True
except ImportError:
    GPUTIL_AVAILABLE = False


def get_cpu_info():
    """Get CPU usage information"""
    if not PSUTIL_AVAILABLE:
        return None
    
    return {
        'percent': psutil.cpu_percent(interval=0.1),
        'count': psutil.cpu_count(),
        'count_logical': psutil.cpu_count(logical=True),
        'freq': psutil.cpu_freq()
    }


def get_memory_info():
    """Get RAM usage information"""
    if not PSUTIL_AVAILABLE:
        return None
    
    mem = psutil.virtual_memory()
    return {
        'total': mem.total / (1024**3),  # GB
        'available': mem.available / (1024**3),  # GB
        'used': mem.used / (1024**3),  # GB
        'percent': mem.percent
    }


def get_gpu_info():
    """Get GPU usage information"""
    if not GPUTIL_AVAILABLE:
        return None
    
    try:
        gpus = GPUtil.getGPUs()
        if not gpus:
            return None
        
        gpu_info = []
        for gpu in gpus:
            gpu_info.append({
                'id': gpu.id,
                'name': gpu.name,
                'load': gpu.load * 100,  # percent
                'memory_total': gpu.memoryTotal,  # MB
                'memory_used': gpu.memoryUsed,  # MB
                'memory_free': gpu.memoryFree,  # MB
                'memory_percent': (gpu.memoryUsed / gpu.memoryTotal) * 100 if gpu.memoryTotal > 0 else 0,
                'temperature': gpu.temperature
            })
        return gpu_info
    except Exception:
        return None


def check_tensorflow_gpu():
    """Check if TensorFlow can see GPU"""
    try:
        import tensorflow as tf
        gpus = tf.config.list_physical_devices('GPU')
        return len(gpus) > 0, gpus
    except Exception:
        return False, []


def check_pytorch_gpu():
    """Check if PyTorch can see GPU"""
    try:
        import torch
        available = torch.cuda.is_available()
        device_count = torch.cuda.device_count() if available else 0
        device_name = torch.cuda.get_device_name(0) if available and device_count > 0 else None
        return available, device_count, device_name
    except Exception:
        return False, 0, None


def display_resource_monitor(lang="th"):
    """Display resource monitor in sidebar or main area"""
    
    headers = {
        "th": "📊 Server Resources",
        "en": "📊 Server Resources",
        "zh": "📊 服务器资源"
    }
    
    with st.expander(headers.get(lang, headers["th"]), expanded=False):
        if not PSUTIL_AVAILABLE:
            install_msg = {
                "th": "⚠️ ติดตั้ง psutil เพื่อดู resource: `pip install psutil gputil`",
                "en": "⚠️ Install psutil to view resources: `pip install psutil gputil`",
                "zh": "⚠️ 安装 psutil 以查看资源：`pip install psutil gputil`"
            }
            st.warning(install_msg.get(lang, install_msg["th"]))
            return
        
        # CPU Info
        cpu_info = get_cpu_info()
        if cpu_info:
            cpu_label = {
                "th": "🖥️ CPU",
                "en": "🖥️ CPU",
                "zh": "🖥️ CPU"
            }
            st.markdown(f"**{cpu_label.get(lang, cpu_label['th'])}**")
            
            col1, col2 = st.columns(2)
            with col1:
                st.metric("Usage", f"{cpu_info['percent']:.1f}%")
            with col2:
                st.metric("Cores", f"{cpu_info['count']} ({cpu_info['count_logical']} logical)")
            
            # CPU progress bar
            st.progress(cpu_info['percent'] / 100)
        
        st.divider()
        
        # Memory Info
        mem_info = get_memory_info()
        if mem_info:
            mem_label = {
                "th": "💾 RAM",
                "en": "💾 RAM",
                "zh": "💾 内存"
            }
            st.markdown(f"**{mem_label.get(lang, mem_label['th'])}**")
            
            col1, col2, col3 = st.columns(3)
            with col1:
                st.metric("Used", f"{mem_info['used']:.1f} GB")
            with col2:
                st.metric("Available", f"{mem_info['available']:.1f} GB")
            with col3:
                st.metric("Total", f"{mem_info['total']:.1f} GB")
            
            # Memory progress bar
            st.progress(mem_info['percent'] / 100)
        
        st.divider()
        
        # GPU Info
        gpu_label = {
            "th": "🎮 GPU",
            "en": "🎮 GPU",
            "zh": "🎮 GPU"
        }
        st.markdown(f"**{gpu_label.get(lang, gpu_label['th'])}**")
        
        gpu_info = get_gpu_info()
        if gpu_info:
            for gpu in gpu_info:
                st.markdown(f"**{gpu['name']}** (GPU {gpu['id']})")
                
                col1, col2, col3 = st.columns(3)
                with col1:
                    st.metric("Load", f"{gpu['load']:.1f}%")
                with col2:
                    st.metric("Memory", f"{gpu['memory_used']:.0f}/{gpu['memory_total']:.0f} MB")
                with col3:
                    st.metric("Temp", f"{gpu['temperature']}°C" if gpu['temperature'] else "N/A")
                
                # GPU memory progress bar
                st.progress(gpu['memory_percent'] / 100)
        else:
            no_gpu_msg = {
                "th": "❌ ไม่พบ GPU หรือไม่ได้ติดตั้ง GPUtil",
                "en": "❌ No GPU found or GPUtil not installed",
                "zh": "❌ 未找到 GPU 或未安装 GPUtil"
            }
            st.warning(no_gpu_msg.get(lang, no_gpu_msg["th"]))
        
        st.divider()
        
        # Framework GPU Status
        framework_label = {
            "th": "🔧 Framework GPU Status",
            "en": "🔧 Framework GPU Status",
            "zh": "🔧 框架 GPU 状态"
        }
        st.markdown(f"**{framework_label.get(lang, framework_label['th'])}**")
        
        col1, col2 = st.columns(2)
        
        with col1:
            tf_available, tf_gpus = check_tensorflow_gpu()
            if tf_available:
                st.success(f"✅ TensorFlow: {len(tf_gpus)} GPU(s)")
            else:
                st.warning("⚠️ TensorFlow: CPU only")
        
        with col2:
            pt_available, pt_count, pt_name = check_pytorch_gpu()
            if pt_available:
                st.success(f"✅ PyTorch: {pt_count} GPU(s)")
            else:
                st.warning("⚠️ PyTorch: CPU only")


def display_resource_sidebar(lang="th"):
    """Display compact resource info in sidebar"""
    if not PSUTIL_AVAILABLE:
        return
    
    cpu_info = get_cpu_info()
    mem_info = get_memory_info()
    
    st.sidebar.divider()
    
    resource_label = {
        "th": "📊 Resources",
        "en": "📊 Resources",
        "zh": "📊 资源"
    }
    st.sidebar.markdown(f"**{resource_label.get(lang, resource_label['th'])}**")
    
    if cpu_info:
        cpu_color = "🟢" if cpu_info['percent'] < 70 else ("🟡" if cpu_info['percent'] < 90 else "🔴")
        st.sidebar.caption(f"{cpu_color} CPU: {cpu_info['percent']:.0f}%")
    
    if mem_info:
        mem_color = "🟢" if mem_info['percent'] < 70 else ("🟡" if mem_info['percent'] < 90 else "🔴")
        st.sidebar.caption(f"{mem_color} RAM: {mem_info['percent']:.0f}% ({mem_info['used']:.1f}/{mem_info['total']:.1f} GB)")
    
    gpu_info = get_gpu_info()
    if gpu_info:
        for gpu in gpu_info:
            gpu_color = "🟢" if gpu['load'] < 70 else ("🟡" if gpu['load'] < 90 else "🔴")
            st.sidebar.caption(f"{gpu_color} GPU: {gpu['load']:.0f}% | {gpu['memory_used']:.0f}MB")
    else:
        st.sidebar.caption("⚪ GPU: N/A")
