"""
Notification utilities for model training completion
"""

import streamlit as st


def play_success_sound():
    """Play success sound when model training completes"""
    # HTML audio element with success sound
    sound_html = """
    <audio autoplay>
        <source src="data:audio/wav;base64,UklGRnoGAABXQVZFZm10IBAAAAABAAEAQB8AAEAfAAABAAgAZGF0YQoGAACBhYqFbF1fdJivrJBhNjVgodDbq2EcBj+a2/LDciUFLIHO8tiJNwgZaLvt559NEAxQp+PwtmMcBjiR1/LMeSwFJHfH8N2QQAoUXrTp66hVFApGn+DyvmwhBSuBzvLZiTYIGGS57OihUBELTKXh8bllHAU2jdXvz3kpBSh+zPDajzsKElyx6OyrWBQLSKDf8sFuIwUrgc7y2Yk2CBhkuezooVARDEyl4fG5ZRwFNo3V7895KQUofsrw2o87ChJcr+jrq1gVC0ig3/LBbiMFK4HO8tmJNggYZLns6KFQEQxMpeHxuWUcBTaN1e/PeSkFKH7K8NqPOwoSXK/o66tYFQtIoN/ywW4jBSuBzvLZiTYIGGS57OihUBEMTKXh8bllHAU2jdXvz3kpBSh+yvDajzsKElyx6OyrWBULSKDf8sFuIwUrgc7y2Yk2CBhkuezooVARDEyl4fG5ZRwFNo3V7895KQUofsrw2o87ChJcr+jrq1gVC0ig3/LBbiMFK4HO8tmJNggYZLns6KFQEQxMpeHxuWUcBTaN1e/PeSkFKH7K8NqPOwoSXK/o66tYFQtIoN/ywW4jBSuBzvLZiTYIGGS57OihUBEMTKXh8bllHAU2jdXvz3kpBSh+yvDajzsKElyx6OyrWBULSKDf8sFuIwUrgc7y2Yk2CBhkuezooVARDEyl4fG5ZRwFNo3V7895KQUofsrw2o87ChJcr+jrq1gVC0ig3/LBbiMFK4HO8tmJNggYZLns6KFQEQxMpeHxuWUcBTaN1e/PeSkFKH7K8NqPOwoSXK/o66tYFQtIoN/ywW4jBQ==" type="audio/wav">
    </audio>
    """
    st.markdown(sound_html, unsafe_allow_html=True)


def show_success_modal(model_name, accuracy=None, metrics=None):
    """Show success modal dialog when training completes"""
    
    # Create modal using st.dialog (Streamlit 1.31+)
    @st.dialog("🎉 ฝึก Model สำเร็จ!", width="large")
    def success_dialog():
        st.success("✅ การฝึก Model เสร็จสมบูรณ์!")
        
        st.markdown(f"### 🤖 Model: **{model_name}**")
        
        if accuracy is not None:
            st.metric("🎯 Accuracy", f"{accuracy:.4f}", 
                     delta=f"{(accuracy - 0.5) * 100:.1f}% above baseline")
        
        if metrics:
            st.markdown("### 📊 Metrics Summary")
            cols = st.columns(len(metrics))
            for idx, (metric_name, metric_value) in enumerate(metrics.items()):
                with cols[idx]:
                    st.metric(metric_name, f"{metric_value:.4f}")
        
        st.balloons()
        
        st.markdown("---")
        st.info("💡 **Next Steps:**\n"
                "- ดูผลลัพธ์ด้านล่าง\n"
                "- ดาวน์โหลด model\n"
                "- ทดสอบกับข้อมูลใหม่")
        
        if st.button("ปิด", type="primary", use_container_width=True):
            st.rerun()
    
    return success_dialog


def show_training_progress(current_epoch, total_epochs, current_loss=None):
    """Show training progress bar"""
    progress = current_epoch / total_epochs
    st.progress(progress, text=f"Epoch {current_epoch}/{total_epochs}")
    
    if current_loss is not None:
        st.caption(f"Current Loss: {current_loss:.4f}")


def show_completion_notification(model_type, model_name, metrics):
    """Show completion notification with sound and visual feedback"""
    
    # Play sound
    play_success_sound()
    
    # Show balloons
    st.balloons()
    
    # Show success message
    st.success(f"🎉 ฝึก {model_name} สำเร็จ!")
    
    # Show metrics in expander
    with st.expander("📊 ดูผลลัพธ์", expanded=True):
        cols = st.columns(len(metrics))
        for idx, (metric_name, metric_value) in enumerate(metrics.items()):
            with cols[idx]:
                if isinstance(metric_value, float):
                    st.metric(metric_name, f"{metric_value:.4f}")
                else:
                    st.metric(metric_name, metric_value)
