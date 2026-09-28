"""
AI Model Training Platform - Modules
แยก modules ตามประเภท model เพื่อความเป็นระเบียบ
"""

from .tabular_model import handle_tabular_data
from .text_model import handle_text_data
from .image_model import handle_image_data
from .audio_model import handle_audio_data
from .signal_model import handle_signal_data
from .object_detection import handle_object_detection

__all__ = [
    'handle_tabular_data',
    'handle_text_data',
    'handle_image_data',
    'handle_audio_data',
    'handle_signal_data',
    'handle_object_detection'
]
