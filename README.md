# ML-Training-platform

## Features

- Supports machine learning tasks across tabular data, text, images, audio, signals, and YOLO-based object detection.
- Offers problem types such as classification, regression, and recognition, depending on the selected data type and module.
- Provides task-specific models and training methods, including scikit-learn and boosting models for tabular data, TF-IDF and Transformer models for text, CNN and transfer learning for images, and models for audio and signal analysis.
- Lets users configure training parameters and model settings, then review results using evaluation metrics and visualizations.
- Supports saving or downloading models in modules that provide these features, and reusing saved weights for further training where applicable.
- Provides a Streamlit web application with Thai, English, and Chinese language support, plus system resource monitoring when the required components are available.
- Includes Docker and Docker Compose configurations for CPU and NVIDIA GPU deployments.

## Benefits

- Makes it easier to start training models through a web interface without implementing the entire training workflow from scratch.
- Brings workflows for multiple data types together in one application, reducing the need to switch between tools.
- Simplifies reviewing evaluation results and adjusting settings to identify an approach that better fits the data.
- Helps learners and developers explore AI/ML concepts step by step, from data preparation through results evaluation.
- Facilitates reuse or further training of saved models when supported by the selected module.

# Tech Stack

- **Language:** Python 3.10
- **Web application:** Streamlit
- **Machine learning:** scikit-learn, XGBoost, LightGBM, CatBoost
- **Deep learning and computer vision:** TensorFlow, PyTorch, torchvision, Ultralytics YOLO, OpenCV, Pillow
- **Data processing and visualization:** pandas, NumPy, SciPy, librosa, soundfile, Matplotlib, Seaborn, Plotly
- **Configuration and system monitoring:** PyYAML, psutil, GPUtil
- **Deployment:** Docker and Docker Compose, with CPU and NVIDIA GPU configurations

# Workflow

1. Select a data type and problem type in the Streamlit application.
2. Upload the dataset or provide the files required for the selected task.
3. Configure the data and model parameters.
4. Prepare the data and train or fine-tune a model using the corresponding module.
5. Review the training results and evaluation metrics.
6. Save or download the resulting model when supported; use saved weights for a later retraining session when applicable.

# Mermaid Chart

```mermaid
flowchart TD
    A[Open Streamlit application] --> B[Select data type and problem type]
    B --> C[Upload dataset or task files]
    C --> D[Configure data and model parameters]
    D --> E[Validate and prepare data]
    E --> F{Select task-specific module}
    F --> G[Tabular]
    F --> H[Image]
    F --> I[Text]
    F --> J[Audio or signal]
    F --> K[Object detection]
    G --> L[Train or fine-tune model]
    H --> L
    I --> L
    J --> L
    K --> L
    L --> M[Review results and metrics]
    M --> N[Save or download model when supported]
    N --> O[Optionally retrain from saved weights]
```
